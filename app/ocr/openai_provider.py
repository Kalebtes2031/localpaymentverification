import base64
from decimal import Decimal, InvalidOperation
import json
from typing import Optional

import httpx

from app.ocr.base import OCR_SYSTEM_PROMPT, OCRProvider
from app.schemas.verification import BankCode, OCRResult


def _to_decimal(val: Optional[str]) -> Optional[Decimal]:
    if not val:
        return None
    try:
        return Decimal(str(val).replace(",", "").strip())
    except InvalidOperation:
        return None


def _to_bank(val: Optional[str]) -> BankCode:
    if not val:
        return BankCode.OTHER
    try:
        return BankCode(val.upper().strip())
    except ValueError:
        return BankCode.OTHER


class OpenAIOCRProvider(OCRProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o", timeout: int = 45):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def extract(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> OCRResult:
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is not configured.")

        b64 = base64.b64encode(image_bytes).decode("utf-8")
        schema = {
            "type": "json_schema",
            "json_schema": {
                "name": "receipt_extraction",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "sender_bank": {"type": "string", "enum": ["CBE", "TELEBIRR", "DASHEN", "BOA", "AWASH", "OTHER"]},
                        "destination_bank": {"type": ["string", "null"]},
                        "transaction_reference": {"type": ["string", "null"]},
                        "receipt_url": {"type": ["string", "null"]},
                        "amount": {"type": ["string", "null"]},
                        "currency": {"type": ["string", "null"]},
                        "receiver_account": {"type": ["string", "null"]},
                        "receiver_name": {"type": ["string", "null"]},
                        "sender_account": {"type": ["string", "null"]},
                        "sender_name": {"type": ["string", "null"]},
                        "transaction_date": {"type": ["string", "null"]},
                        "status_text": {"type": ["string", "null"]},
                    },
                    "required": [
                        "sender_bank", "destination_bank", "transaction_reference", "receipt_url",
                        "amount", "currency", "receiver_account", "receiver_name",
                        "sender_account", "sender_name", "transaction_date", "status_text",
                    ],
                    "additionalProperties": False,
                },
            },
        }
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": schema,
            "messages": [
                {"role": "system", "content": OCR_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract all payment receipt fields from this image."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}", "detail": "high"}},
                    ],
                },
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = json.loads(resp.json()["choices"][0]["message"]["content"])

        return OCRResult(
            provider=self.name,
            sender_bank=_to_bank(data.get("sender_bank")),
            destination_bank=data.get("destination_bank"),
            transaction_reference=data.get("transaction_reference"),
            receipt_url=data.get("receipt_url"),
            amount=_to_decimal(data.get("amount")),
            currency=data.get("currency") or "ETB",
            receiver_account=data.get("receiver_account"),
            receiver_name=data.get("receiver_name"),
            sender_account=data.get("sender_account"),
            sender_name=data.get("sender_name"),
            transaction_date_raw=data.get("transaction_date"),
            status_text=data.get("status_text"),
        )
