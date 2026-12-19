from app.core.config import Settings
from app.ocr.base import OCRProvider
from app.ocr.gemini_provider import GeminiOCRProvider
from app.ocr.noop_provider import NoOpOCRProvider
from app.ocr.openai_provider import OpenAIOCRProvider


def get_ocr_provider(settings: Settings) -> OCRProvider:
    provider = (settings.OCR_PROVIDER or "noop").strip().lower()
    if provider == "openai":
        return OpenAIOCRProvider(api_key=settings.OPENAI_API_KEY, model=settings.OPENAI_MODEL)
    if provider == "gemini":
        return GeminiOCRProvider(api_key=settings.GEMINI_API_KEY, model=settings.GEMINI_MODEL)
    return NoOpOCRProvider()
