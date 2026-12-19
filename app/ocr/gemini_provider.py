import base64
import json

import httpx

from app.ocr.base import OCR_SYSTEM_PROMPT, OCRProvider
from app.ocr.openai_provider import _to_bank, _to_decimal
from app.schemas.verification import OCRResult


class GeminiOCRProvider(OCRProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: int = 45):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def extract(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> OCRResult:
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        b64 = base64.b64encode(image_bytes).decode("utf-8")
        prompt = (
            f"{OCR_SYSTEM_PROMPT}\n\n"
            "Return ONLY valid JSON with keys: "
            "sender_bank (CBE|TELEBIRR|DASHEN|BOA|AWASH|OTHER), destination_bank, "
            "transaction_reference, receipt_url, amount, currency, receiver_account, "
            "receiver_name, sender_account, sender_name, transaction_date, status_text."
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": mime_type, "data": b64}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(text)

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
