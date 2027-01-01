from datetime import datetime
from decimal import Decimal
import re
from typing import Iterable, Optional

import httpx

from app.core.config import Settings
from app.ocr.registry import get_ocr_provider
from app.schemas.verification import (
    BankCode,
    OCRResult,
    VerificationResponse,
    VerificationStatus,
)
from app.services.matcher import evaluate_match
from app.services.qr_decoder import decode_qr_from_bytes, parse_qr_payload
from app.verifiers.registry import get_verifier


def _infer_bank_from_ocr(ocr: OCRResult) -> BankCode:
    """Infer bank when OCR returned OTHER (e.g. cropped logo) using URL/reference/date clues."""
    url = (ocr.receipt_url or "").lower()
    ref = (ocr.transaction_reference or "").strip()
    date_raw = (ocr.transaction_date_raw or "").strip()

    if "transactioninfo.ethiotelecom.et" in url:
        return BankCode.TELEBIRR
    if "mbreciept.cbe.com.et" in url or "apps.cbe.com.et" in url:
        return BankCode.CBE
    if "dashenbanksc.com" in url or "LTWS" in ref.upper():
        return BankCode.DASHEN
    if "bankofabyssinia.com" in url:
        return BankCode.BOA

    # Cropped Telebirr app receipt: 10-char alphanumeric ID + YYYY/MM/DD HH:MM:SS
    if re.fullmatch(r"[A-Z0-9]{10}", ref) and re.match(r"^\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}$", date_raw):
        return BankCode.TELEBIRR

    return BankCode.OTHER


async def verify_payment(
    settings: Settings,
    *,
    bank: Optional[BankCode] = None,
    reference_number: Optional[str] = None,
    receipt_url: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    mime_type: str = "image/jpeg",
    expected_amount: Optional[Decimal] = None,
    expected_receiver_account: Optional[str] = None,
    expected_receiver_name: Optional[str] = None,
    sender_account: Optional[str] = None,
    order_created_at: Optional[datetime] = None,
    used_references: Optional[Iterable[str]] = None,
    ocr_provider_override: Optional[str] = None,
    ocr_api_key_override: Optional[str] = None,
) -> VerificationResponse:
    ocr_result: Optional[OCRResult] = None
    target_bank = bank
    target_ref = (reference_number or "").strip() or None
    target_url = (receipt_url or "").strip() or None
    target_sender = sender_account

    # Try free, fast QR code extraction first when an image is provided
    if image_bytes and (not target_url or not target_ref or not target_bank or target_bank == BankCode.OTHER):
        qr_text = decode_qr_from_bytes(image_bytes)
        qr_bank, qr_ref, qr_url = parse_qr_payload(qr_text)
        if qr_bank:
            if not target_bank or target_bank == BankCode.OTHER:
                target_bank = qr_bank
            target_ref = target_ref or qr_ref
            target_url = target_url or qr_url

    # Run OCR if we are missing either bank or reference_number (and an image was provided)
    if image_bytes and (not target_ref or not target_bank or target_bank == BankCode.OTHER):
        ocr_provider = get_ocr_provider(
            settings,
            provider_override=ocr_provider_override,
            api_key_override=ocr_api_key_override,
        )
        try:
            ocr_result = await ocr_provider.extract(image_bytes, mime_type=mime_type)
        except httpx.HTTPStatusError as exc:
            return VerificationResponse(
                status=VerificationStatus.UNREACHABLE,
                bank=target_bank or BankCode.OTHER,
                reference_number=target_ref,
                error=f"OCR provider ({ocr_provider.name}) returned HTTP {exc.response.status_code}.",
            )
        except (httpx.HTTPError, ValueError) as exc:
            return VerificationResponse(
                status=VerificationStatus.UNREACHABLE,
                bank=target_bank or BankCode.OTHER,
                reference_number=target_ref,
                error=f"OCR provider ({ocr_provider.name}) failed: {type(exc).__name__}.",
            )
        if not target_bank or target_bank == BankCode.OTHER:
            target_bank = ocr_result.sender_bank
            if target_bank == BankCode.OTHER:
                target_bank = _infer_bank_from_ocr(ocr_result)
        target_ref = target_ref or ocr_result.transaction_reference
        target_url = target_url or ocr_result.receipt_url
        target_sender = target_sender or ocr_result.sender_account

    if not target_bank or target_bank == BankCode.OTHER:
        return VerificationResponse(
            status=VerificationStatus.PARSE_FAILED,
            bank=BankCode.OTHER,
            reference_number=target_ref,
            ocr=ocr_result,
            error="Could not determine sender bank. Provide 'bank' or enable an OCR provider.",
        )

    if not target_ref and not target_url:
        return VerificationResponse(
            status=VerificationStatus.PARSE_FAILED,
            bank=target_bank,
            ocr=ocr_result,
            error="Could not extract transaction reference or receipt URL.",
        )

    try:
        verifier = get_verifier(target_bank)
    except ValueError as exc:
        return VerificationResponse(
            status=VerificationStatus.PARSE_FAILED,
            bank=target_bank,
            reference_number=target_ref,
            ocr=ocr_result,
            error=str(exc),
        )

    bank_data = await verifier.verify(
        target_ref or "",
        receipt_url=target_url,
        receiver_account=expected_receiver_account,
        sender_account=target_sender,
        timeout=settings.HTTP_TIMEOUT_SECONDS,
    )

    if not bank_data.portal_reachable:
        return VerificationResponse(
            status=VerificationStatus.UNREACHABLE,
            bank=target_bank,
            reference_number=target_ref,
            ocr=ocr_result,
            bank_receipt=bank_data,
            error=f"Bank portal unreachable or unparsed ({bank_data.status or bank_data.raw_source}).",
        )

    match_res = evaluate_match(
        bank_data,
        expected_amount=expected_amount,
        expected_receiver_account=expected_receiver_account,
        expected_receiver_name=expected_receiver_name,
        order_created_at=order_created_at,
        used_references=used_references,
        amount_tolerance=settings.AMOUNT_TOLERANCE_ETB,
        time_skew_minutes=settings.PAYMENT_TIME_SKEW_MINUTES,
    )

    final_status = VerificationStatus.VERIFIED if match_res.matched else VerificationStatus.UNMATCHED
    return VerificationResponse(
        status=final_status,
        bank=target_bank,
        reference_number=bank_data.reference_number,
        ocr=ocr_result,
        bank_receipt=bank_data,
        match=match_res,
    )
