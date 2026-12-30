from io import BytesIO
import re
from typing import Optional, Tuple
from urllib.parse import parse_qs, urlparse

from app.schemas.verification import BankCode


def decode_qr_from_bytes(image_bytes: bytes) -> Optional[str]:
    """Decode the first QR code found in raw image bytes using zxing-cpp + Pillow, if available."""
    try:
        from PIL import Image
        import zxingcpp
    except ImportError:
        return None

    try:
        img = Image.open(BytesIO(image_bytes))
        results = zxingcpp.read_barcodes(img)
    except Exception:
        return None

    for res in results:
        if getattr(res, "text", None) and res.text.strip():
            return res.text.strip()
    return None


def parse_qr_payload(qr_text: Optional[str]) -> Tuple[Optional[BankCode], Optional[str], Optional[str]]:
    """
    Parse a decoded QR string into (bank_code, reference_or_token, normalized_url).
    Returns (None, None, None) if the QR payload is not a recognized bank receipt URL.
    """
    if not qr_text:
        return None, None, None

    text = qr_text.strip()
    lower = text.lower()

    # CBE mobile receipt viewer (handles both mbreceipt and mbreciept spellings)
    if "mbreceipt.cbe.com.et" in lower or "mbreciept.cbe.com.et" in lower:
        parsed = urlparse(text if text.startswith("http") else f"https://{text}")
        token = parsed.path.strip("/").split("/")[-1]
        if token:
            normalized_url = f"https://mbreciept.cbe.com.et/{token}"
            return BankCode.CBE, token, normalized_url

    # Legacy CBE PDF receipt URL
    if "apps.cbe.com.et" in lower:
        parsed = urlparse(text if text.startswith("http") else f"https://{text}")
        qs = parse_qs(parsed.query)
        raw_id = (qs.get("id") or [""])[0]
        ft_m = re.match(r"^(FT[A-Z0-9]{8,14})", raw_id, re.I)
        ref = ft_m.group(1) if ft_m else (raw_id or None)
        return BankCode.CBE, ref, text

    # Telebirr receipt URL
    if "transactioninfo.ethiotelecom.et" in lower:
        parsed = urlparse(text if text.startswith("http") else f"https://{text}")
        ref = parsed.path.strip("/").split("/")[-1] or None
        return BankCode.TELEBIRR, ref, text

    # Dashen receipt URL
    if "dashenbanksc.com" in lower:
        parsed = urlparse(text if text.startswith("http") else f"https://{text}")
        ref = parsed.path.strip("/").split("/")[-1] or None
        return BankCode.DASHEN, ref, text

    return None, None, None
