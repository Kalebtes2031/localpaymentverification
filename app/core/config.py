from decimal import Decimal
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Local Payment Verification"
    APP_ENV: str = "development"
    DEBUG: bool = True

    API_KEYS: str = ""

    OCR_PROVIDER: str = "noop"  # "noop" | "gemini" | "openai"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    AMOUNT_TOLERANCE_ETB: Decimal = Decimal("0.05")
    PAYMENT_TIME_SKEW_MINUTES: int = 5
    HTTP_TIMEOUT_SECONDS: int = 20

    @property
    def api_keys_list(self) -> List[str]:
        return [k.strip() for k in self.API_KEYS.split(",") if k.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
