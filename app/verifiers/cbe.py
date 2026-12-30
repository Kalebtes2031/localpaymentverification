from io import BytesIO
import re
from typing import Optional

import httpx
from pypdf import PdfReader

from app.schemas.verification import BankCode, BankReceiptData
from app.verifiers.base import BankVerifier


class CBEVerifier(BankVerifier):
    bank_code = BankCode.CBE
    APPS_PDF_URL = "https://apps.cbe.com.et:100/?id={ref}{suffix}"
    MB_API_URL = "https://mbreciept.cbe.com.et/api/receipt/{token}"

    @staticmethod
    def _extract_mb_token(reference_number: str, receipt_url: Optional[str]) -> Optional[str]:
        if receipt_url:
            lower = receipt_url.lower()
            if "mbreciept.cbe.com.et" in lower or "mbreceipt.cbe.com.et" in lower:
                token = receipt_url.rstrip("/").split("/")[-1]
                if token:
                    return token
        ref = reference_number.strip()
        if ref.startswith("v2-") or ref.startswith("v1-"):
            return ref
        return None

    async def verify(
        self,
        reference_number: str,
        *,
        receipt_url: Optional[str] = None,
        receiver_account: Optional[str] = None,
        sender_account: Optional[str] = None,
        timeout: int = 20,
    ) -> BankReceiptData:
        ref = reference_number.strip()
        mb_token = self._extract_mb_token(ref, receipt_url)

        if mb_token:
            url = self.MB_API_URL.format(token=mb_token)
            is_mb_api = True
        elif receipt_url and "apps.cbe.com.et" in receipt_url.lower() and "id=" in receipt_url.lower():
            url = receipt_url
            is_mb_api = False
        else:
            digits = re.sub(r"\D", "", receiver_account or "")
            if len(digits) < 8:
                return BankReceiptData(
                    bank=self.bank_code,
                    reference_number=ref,
                    portal_url="",
                    portal_reachable=False,
                    status="MISSING_RECEIVER_ACCOUNT_SUFFIX",
                    raw_source="cbe_missing_suffix",
                )
            url = self.APPS_PDF_URL.format(ref=ref, suffix=digits[-8:])
            is_mb_api = False

        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, verify=False) as client:
            resp, err_name = await self.fetch_with_retry(client, url, headers=headers, retries=1)

        if resp is None:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=err_name or "HTTP_ERROR",
                raw_source="cbe_http_error",
            )

        if resp.status_code != 200:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=f"HTTP_{resp.status_code}",
                raw_source="cbe_non_200",
            )

        if is_mb_api or "application/json" in resp.headers.get("content-type", "").lower():
            return self.parse_mb_json(resp.json(), reference_number=ref, portal_url=url)
        if resp.content.startswith(b"%PDF"):
            return self.parse_pdf_bytes(resp.content, reference_number=ref, portal_url=url)
        return self.parse_html(resp.text, reference_number=ref, portal_url=url)

    def parse_mb_json(self, data: dict, *, reference_number: str, portal_url: str) -> BankReceiptData:
        payment = data.get("payment") or {}
        status = (payment.get("status") or "").strip()
        is_completed = status.upper() in {"COMPLETED", "SUCCESS", "SUCCESSFUL"}
        date_raw = payment.get("dateTime")
        tx_date = self.parse_datetime_formats(
            date_raw,
            [
                "%b %d, %Y, %I:%M %p",
                "%b %d, %Y %I:%M %p",
                "%b %d, %Y, %I:%M:%S %p",
                "%Y-%m-%d %H:%M:%S",
            ],
        )
        settled = self.parse_decimal(payment.get("amount"))
        total_debited = self.parse_decimal(payment.get("totalDebited"))
        fee = self.parse_decimal(payment.get("totalCharge"))

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=payment.get("referenceNo") or reference_number,
            portal_url=portal_url,
            portal_reachable=bool(settled is not None),
            status=status,
            is_completed=is_completed,
            settled_amount=settled,
            total_paid_amount=total_debited,
            service_fee=fee,
            currency="ETB",
            sender_name=payment.get("payer"),
            sender_account=payment.get("payerAccount"),
            receiver_name=payment.get("receiver"),
            receiver_account=payment.get("receiverAccount"),
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source="cbe_mb_json",
        )

    def parse_pdf_bytes(self, pdf_bytes: bytes, *, reference_number: str, portal_url: str) -> BankReceiptData:
        reader = PdfReader(BytesIO(pdf_bytes))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return self._parse_cbe_text(text, reference_number=reference_number, portal_url=portal_url, raw_source="cbe_pdf")

    def parse_html(self, html: str, *, reference_number: str, portal_url: str) -> BankReceiptData:
        text = "\n".join(self.html_lines(html))
        return self._parse_cbe_text(text, reference_number=reference_number, portal_url=portal_url, raw_source="cbe_html")

    def _parse_cbe_text(self, text: str, *, reference_number: str, portal_url: str, raw_source: str) -> BankReceiptData:
        payer_m = re.search(r"Payer\s*:?\s*([^\n]+)", text, re.I)
        receiver_m = re.search(r"Receiver\s*:?\s*([^\n]+)", text, re.I)
        acct_matches = re.findall(r"(1\*+\d{4}|ETB[0-9*]+)", text, re.I)
        amt_m = re.search(r"Transferred Amount\s*:?\s*([0-9,]+\.\d{2})\s*ETB", text, re.I) or re.search(
            r"Amount\s*:?\s*(?:ETB\s*)?([0-9,]+\.\d{2})", text, re.I
        )
        ref_m = re.search(r"\b(FT[A-Z0-9]{8,14})\b", text)
        date_m = re.search(r"Payment Date\s*&?\s*Time\s*:?\s*([^\n]+)", text, re.I)

        date_raw = date_m.group(1).strip() if date_m else None
        tx_date = self.parse_datetime_formats(
            date_raw,
            ["%m/%d/%Y, %I:%M:%S %p", "%d/%m/%Y, %I:%M:%S %p", "%Y-%m-%d %H:%M:%S"],
        )
        settled = self.parse_decimal(amt_m.group(1)) if amt_m else None
        found = settled is not None

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=ref_m.group(1) if ref_m else reference_number,
            portal_url=portal_url,
            portal_reachable=found,
            status="Completed" if found else "Unparsed",
            is_completed=found,
            settled_amount=settled,
            currency="ETB",
            sender_name=payer_m.group(1).strip() if payer_m else None,
            receiver_name=receiver_m.group(1).strip() if receiver_m else None,
            sender_account=acct_matches[0] if len(acct_matches) >= 1 else None,
            receiver_account=acct_matches[1] if len(acct_matches) >= 2 else None,
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source=raw_source,
        )
