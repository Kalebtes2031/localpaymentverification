from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.schemas.verification import BankCode, VerificationResponse
from app.services.pipeline import verify_payment

router = APIRouter(tags=["verifications"], dependencies=[Depends(require_api_key)])


class ReferenceVerifyRequest(BaseModel):
    bank: BankCode
    reference_number: str
    receipt_url: Optional[str] = None
    expected_amount: Optional[Decimal] = None
    expected_receiver_account: Optional[str] = None
    expected_receiver_name: Optional[str] = None
    sender_account: Optional[str] = None
    order_created_at: Optional[datetime] = None
    used_references: Optional[List[str]] = None


@router.post("/verify/reference", response_model=VerificationResponse)
async def verify_by_reference(
    payload: ReferenceVerifyRequest,
    settings: Settings = Depends(get_settings),
) -> VerificationResponse:
    return await verify_payment(
        settings,
        bank=payload.bank,
        reference_number=payload.reference_number,
        receipt_url=payload.receipt_url,
        expected_amount=payload.expected_amount,
        expected_receiver_account=payload.expected_receiver_account,
        expected_receiver_name=payload.expected_receiver_name,
        sender_account=payload.sender_account,
        order_created_at=payload.order_created_at,
        used_references=payload.used_references,
    )


@router.post("/verify", response_model=VerificationResponse)
async def verify_receipt_upload(
    file: Optional[UploadFile] = File(default=None),
    bank: Optional[BankCode] = Form(default=None),
    reference_number: Optional[str] = Form(default=None),
    receipt_url: Optional[str] = Form(default=None),
    expected_amount: Optional[Decimal] = Form(default=None),
    expected_receiver_account: Optional[str] = Form(default=None),
    expected_receiver_name: Optional[str] = Form(default=None),
    sender_account: Optional[str] = Form(default=None),
    order_created_at: Optional[datetime] = Form(default=None),
    x_ocr_provider: Optional[str] = Header(default=None, alias="X-OCR-Provider"),
    x_ocr_api_key: Optional[str] = Header(default=None, alias="X-OCR-API-Key"),
    settings: Settings = Depends(get_settings),
) -> VerificationResponse:
    if not file and not reference_number and not receipt_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a receipt 'file', 'reference_number', or 'receipt_url'.",
        )

    image_bytes = await file.read() if file else None
    mime_type = (file.content_type or "image/jpeg") if file else "image/jpeg"

    return await verify_payment(
        settings,
        bank=bank,
        reference_number=reference_number,
        receipt_url=receipt_url,
        image_bytes=image_bytes,
        mime_type=mime_type,
        expected_amount=expected_amount,
        expected_receiver_account=expected_receiver_account,
        expected_receiver_name=expected_receiver_name,
        sender_account=sender_account,
        order_created_at=order_created_at,
        ocr_provider_override=x_ocr_provider,
        ocr_api_key_override=x_ocr_api_key,
    )
