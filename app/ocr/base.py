from abc import ABC, abstractmethod

from app.schemas.verification import OCRResult

OCR_SYSTEM_PROMPT = (
    "You are an expert Ethiopian bank receipt OCR extractor. "
    "Extract exact fields from the receipt image. "
    "Pay extreme attention to distinguishing zero '0' vs letter 'O', "
    "and digit '1' vs letter 'I' or 'l' in transaction references. "
    "Return exact characters as printed."
)


class OCRProvider(ABC):
    name: str

    @abstractmethod
    async def extract(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> OCRResult:
        """Extract structured receipt fields from raw image bytes."""
