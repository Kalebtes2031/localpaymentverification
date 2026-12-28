import re
from typing import Optional

import httpx

from app.schemas.verification import BankCode, BankReceiptData
from app.verifiers.base import BankVerifier


class TelebirrVerifier(BankVerifier):
    bank_code = BankCode.TELEBIRR
    BASE_URL = "https://transactioninfo.ethiotelecom.et/receipt/{ref}"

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
        url = receipt_url if (receipt_url and "transactioninfo.ethiotelecom.et" in receipt_url) else self.BASE_URL.format(ref=ref)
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
                raw_source="telebirr_http_error",
            )

        if resp.status_code != 200:
            return BankReceiptData(
                bank=self.bank_code,
                reference_number=ref,
                portal_url=url,
                portal_reachable=False,
                status=f"HTTP_{resp.status_code}",
                raw_source="telebirr_non_200",
            )

        return self.parse_html(resp.text, reference_number=ref, portal_url=url)

    def parse_html(self, html: str, *, reference_number: str, portal_url: str) -> BankReceiptData:
        lines = self.html_lines(html)
        joined = "\n".join(lines)

        payer_name = self.value_after_label(lines, r"^.*Payer Name$")
        payer_account = self.value_after_label(lines, r"^.*Payer telebirr no\.?$")
        receiver_name = self.value_after_label(lines, r"^.*Credited Party name$")
        receiver_account = self.value_after_label(lines, r"^.*Credited party account no$")
        tx_status = self.value_after_label(lines, r"^.*transaction status$") or ""

        # Invoice table row: <REF> \n <dd-mm-YYYY HH:MM:SS> \n <amount> Birr
        inv_match = re.search(
            r"\b([A-Z0-9]{8,16})\b\s*\n\s*(\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2}:\d{2})\s*\n\s*([0-9.,]+)\s*Birr",
            joined,
        )
        settled_raw = inv_match.group(3) if inv_match else self.value_after_label(lines, r"Settled Amount")
        date_raw = inv_match.group(2) if inv_match else None
        invoice_no = inv_match.group(1) if inv_match else reference_number

        total_paid_raw = self.value_after_label(lines, r"Total Paid Amount")
        service_fee_raw = self.value_after_label(lines, r"Service fee$")

        tx_date = self.parse_datetime_formats(
            date_raw,
            ["%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S"],
        )

        is_completed = tx_status.strip().lower() in {"completed", "success", "successful"}

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=invoice_no,
            portal_url=portal_url,
            portal_reachable=bool(inv_match or receiver_name or tx_status),
            status=tx_status,
            is_completed=is_completed,
            settled_amount=self.parse_decimal(settled_raw),
            total_paid_amount=self.parse_decimal(total_paid_raw),
            service_fee=self.parse_decimal(service_fee_raw),
            currency="ETB",
            receiver_account=receiver_account,
            receiver_name=receiver_name,
            sender_account=payer_account,
            sender_name=payer_name,
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source="telebirr_html",
        )
