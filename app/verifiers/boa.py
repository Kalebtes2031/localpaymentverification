import re
from typing import Optional

import httpx

from app.schemas.verification import BankCode, BankReceiptData
from app.verifiers.base import BankVerifier


class BOAVerifier(BankVerifier):
    bank_code = BankCode.BOA
    API_URL = "https://cs.bankofabyssinia.com/api/onlineSlip/getDetails/?id={lookup_id}"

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
        # BOA requires FT reference + 5 unmasked trailing digits of sender account (no '*')
        raw_sender = (sender_account or "").strip()
        if "*" in raw_sender:
            raw_sender = ""
        digits = re.sub(r"\D", "", raw_sender)
        if len(digits) < 5:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url="",
                portal_reachable=False,
                status="MISSING_SENDER_ACCOUNT_SUFFIX",
                raw_source="boa_missing_sender_suffix",
            )

        lookup_id = f"{ref}{digits[-5:]}"
        url = self.API_URL.format(lookup_id=lookup_id)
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
                raw_source="boa_http_error",
            )

        if resp.status_code != 200:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=f"HTTP_{resp.status_code}",
                raw_source="boa_non_200",
            )

        return self.parse_api_json(resp.json(), reference_number=ref, portal_url=url)

    def parse_api_json(self, data: dict, *, reference_number: str, portal_url: str) -> BankReceiptData:
        header = data.get("header") or {}
        body = data.get("body") or []
        row = body[0] if body and isinstance(body, list) else {}

        payer_name = (row.get("Payer's Name") or row.get("Source Account Name") or "").strip()
        if payer_name.lower() == "invalid reference number" or not row.get("Transferred Amount"):
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=reference_number,
                portal_url=portal_url,
                portal_reachable=False,
                status="NOT_FOUND",
                raw_source="boa_invalid_reference",
            )

        settled = self.parse_decimal(row.get("Transferred Amount"))
        total_paid = self.parse_decimal(row.get("Total Amount including VAT"))
        service_charge = self.parse_decimal(row.get("Service Charge"))
        date_raw = row.get("Transaction Date")
        tx_date = self.parse_datetime_formats(
            date_raw,
            ["%d/%m/%y %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"],
        )
        is_ok = (header.get("status") or "").lower() == "success" and settled is not None

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=row.get("Transaction Reference") or reference_number,
            portal_url=portal_url,
            portal_reachable=is_ok,
            status="Completed" if is_ok else "Unparsed",
            is_completed=is_ok,
            settled_amount=settled,
            total_paid_amount=total_paid,
            service_fee=service_charge,
            currency=row.get("currency") or "ETB",
            receiver_account=row.get("Receiver's Account"),
            receiver_name=row.get("Receiver's Name"),
            sender_account=row.get("Source Account"),
            sender_name=payer_name or None,
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source="boa_api_json",
        )
