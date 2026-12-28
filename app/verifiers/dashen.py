from typing import Optional

import httpx

from app.schemas.verification import BankCode, BankReceiptData
from app.verifiers.base import BankVerifier


class DashenVerifier(BankVerifier):
    bank_code = BankCode.DASHEN
    BASE_URL = "https://receipts.dashenbanksc.com/receipt/{ref}"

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
        url = receipt_url if (receipt_url and "dashenbanksc.com" in receipt_url) else self.BASE_URL.format(ref=ref)
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,*/*",
        }
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp, err_name = await self.fetch_with_retry(client, url, headers=headers, retries=1)

        if resp is None:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=err_name or "HTTP_ERROR",
                raw_source="dashen_http_error",
            )

        if resp.status_code != 200:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=f"HTTP_{resp.status_code}",
                raw_source="dashen_non_200",
            )

        return self.parse_html(resp.text, reference_number=ref, portal_url=url)

    def parse_html(self, html: str, *, reference_number: str, portal_url: str) -> BankReceiptData:
        lines = self.html_lines(html)

        sender_name = self.value_after_label(lines, r"^Sender Name:?$")
        sender_account = self.value_after_label(lines, r"^Sender Account Number:?$")
        receiver_name = self.value_after_label(lines, r"^Receiver Name:?$")
        receiver_account = self.value_after_label(lines, r"^Receiver Account Number:?$")
        tx_ref = self.value_after_label(lines, r"^Transaction Reference:?$") or reference_number
        date_raw = self.value_after_label(lines, r"^Transaction Date:?$")
        amount_raw = self.value_after_label(lines, r"^Transaction Amount:?$")
        fee_raw = self.value_after_label(lines, r"^Service Charge:?$")

        tx_date = self.parse_datetime_formats(
            date_raw,
            [
                "%b %d, %Y, %I:%M:%S %p",
                "%b %d, %Y %I:%M:%S %p",
                "%d/%m/%Y %I:%M:%S %p",
                "%Y-%m-%d %H:%M:%S",
            ],
        )

        settled = self.parse_decimal(amount_raw)
        has_receipt = bool(settled is not None and (receiver_name or receiver_account))

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=tx_ref,
            portal_url=portal_url,
            portal_reachable=has_receipt,
            status="Completed" if has_receipt else "Unparsed",
            is_completed=has_receipt,
            settled_amount=settled,
            service_fee=self.parse_decimal(fee_raw),
            currency="ETB",
            receiver_account=receiver_account,
            receiver_name=receiver_name,
            sender_account=sender_account,
            sender_name=sender_name,
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source="dashen_html",
        )
