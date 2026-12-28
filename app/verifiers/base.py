from abc import ABC, abstractmethod
import asyncio
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Dict, Iterable, List, Optional, Tuple

from bs4 import BeautifulSoup
import httpx

from app.schemas.verification import BankCode, BankReceiptData


class BankVerifier(ABC):
    bank_code: BankCode

    @abstractmethod
    async def verify(
        self,
        reference_number: str,
        *,
        receipt_url: Optional[str] = None,
        receiver_account: Optional[str] = None,
        sender_account: Optional[str] = None,
        timeout: int = 20,
    ) -> BankReceiptData:
        """Fetch and parse a receipt from the bank's public verification endpoint."""

    @staticmethod
    def html_lines(html: str) -> List[str]:
        soup = BeautifulSoup(html, "html.parser")
        return [re.sub(r"\s+", " ", ln).strip() for ln in soup.get_text("\n").splitlines() if ln.strip()]

    @staticmethod
    def value_after_label(lines: List[str], label_pattern: str) -> Optional[str]:
        regex = re.compile(label_pattern, re.IGNORECASE)
        for idx, line in enumerate(lines):
            if regex.search(line):
                # Handle "Label: Value" on same line
                if ":" in line:
                    after_colon = line.split(":", 1)[1].strip()
                    if after_colon:
                        return after_colon
                # Otherwise take the next non-empty line
                if idx + 1 < len(lines):
                    return lines[idx + 1].strip()
        return None

    @staticmethod
    def parse_decimal(raw: Optional[str]) -> Optional[Decimal]:
        if not raw:
            return None
        cleaned = re.sub(r"[^0-9.]", "", raw.replace(",", ""))
        if not cleaned:
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None

    @staticmethod
    def parse_datetime_formats(raw: Optional[str], formats: Iterable[str]) -> Optional[datetime]:
        if not raw:
            return None
        text = re.sub(r"\s+", " ", raw).strip()
        for fmt in formats:
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        return None

    @staticmethod
    async def fetch_with_retry(
        client: httpx.AsyncClient,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        retries: int = 1,
        backoff_seconds: float = 0.8,
    ) -> Tuple[Optional[httpx.Response], Optional[str]]:
        """Fetch a bank portal URL with a single retry on transient network/timeout errors."""
        last_err: Optional[str] = None
        for attempt in range(retries + 1):
            try:
                resp = await client.get(url, headers=headers)
                return resp, None
            except httpx.HTTPError as exc:
                last_err = type(exc).__name__
                if attempt < retries:
                    await asyncio.sleep(backoff_seconds)
        return None, last_err
