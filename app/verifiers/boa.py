import re
from typing import Optional

import httpx

from app.schemas.verification import BankCode, BankReceiptData
from app.verifiers.base import BankVerifier


class BOAVerifier(BankVerifier):
    bank_code = BankCode.BOA
    BASE_URL = "https://cs.bankofabyssinia.com/slip/?trx={ref}"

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
        url = receipt_url if (receipt_url and "bankofabyssinia.com" in receipt_url) else self.BASE_URL.format(ref=ref)
        if "bankofabyssinia.com" not in url or "trx=" not in url:
            url = self.BASE_URL.format(ref=ref)
        if sender_account:
            digits = re.sub(r"\D", "", sender_account)
            if len(digits) >= 5:
                url = f"{url}&account={digits[-5:]}"

        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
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

        return self.parse_html(resp.text, reference_number=ref, portal_url=url)

    def parse_html(self, html: str, *, reference_number: str, portal_url: str) -> BankReceiptData:
        lines = self.html_lines(html)
        amount_raw = self.value_after_label(lines, r"^(?:Transferred )?Amount:?$")
        receiver_name = self.value_after_label(lines, r"^Receiver'?s? Name:?$")
        receiver_account = self.value_after_label(lines, r"^Receiver'?s? Account:?$")
        sender_name = self.value_after_label(lines, r"^(?:Payer|Sender)'?s? Name:?$")
        date_raw = self.value_after_label(lines, r"^(?:Transaction )?Date:?$")

        settled = self.parse_decimal(amount_raw)
        tx_date = self.parse_datetime_formats(
            date_raw,
            ["%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%b %d, %Y %I:%M:%S %p"],
        )
        found = settled is not None

        return BankReceiptData(
            bank=self.bank_code,
            reference_number=reference_number,
            portal_url=portal_url,
            portal_reachable=found,
            status="Completed" if found else "Unparsed",
            is_completed=found,
            settled_amount=settled,
            currency="ETB",
            receiver_account=receiver_account,
            receiver_name=receiver_name,
            sender_name=sender_name,
            transaction_date=tx_date,
            transaction_date_raw=date_raw,
            raw_source="boa_html",
        )
