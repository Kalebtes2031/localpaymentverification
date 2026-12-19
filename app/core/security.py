import secrets
from typing import Optional

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(
    api_key: Optional[str] = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> Optional[str]:
    """Enforce X-API-Key when API_KEYS is configured; allow open access in dev when empty."""
    allowed = settings.api_keys_list
    if not allowed:
        return None
    if not api_key or not any(secrets.compare_digest(api_key, valid) for valid in allowed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key.",
        )
    return api_key
