from app.ocr.base import OCRProvider
from app.schemas.verification import OCRResult


class NoOpOCRProvider(OCRProvider):
    name = "noop"

    async def extract(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> OCRResult:
        return OCRResult(provider=self.name)
