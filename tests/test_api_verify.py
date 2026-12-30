from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.schemas.verification import BankCode, OCRResult

FIXTURES = Path(__file__).parent / "fixtures"


def test_verify_by_reference_telebirr_end_to_end():
    html = (FIXTURES / "telebirr_receipt.html").read_text(encoding="utf-8")
    mock_resp = MagicMock(status_code=200, text=html)
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(return_value=mock_resp)

    app.dependency_overrides[get_settings] = lambda: Settings(API_KEYS="")
    try:
        client = TestClient(app)
        with patch("app.verifiers.telebirr.httpx.AsyncClient", return_value=mock_client):
            res = client.post(
                "/v1/verify/reference",
                json={
                    "bank": "TELEBIRR",
                    "reference_number": "DLG7NE2OV3",
                    "expected_amount": "10.00",
                    "expected_receiver_account": "0921810111",
                    "expected_receiver_name": "Hirut Mengistu",
                },
            )
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "verified"
    assert body["bank_receipt"]["settled_amount"] == "10"
    assert body["match"]["matched"] is True


def test_verify_upload_with_mocked_ocr_and_dashen_portal():
    html = (FIXTURES / "dashen_receipt.html").read_text(encoding="utf-8")
    mock_resp = MagicMock(status_code=200, text=html)
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(return_value=mock_resp)

    mock_ocr = AsyncMock()
    mock_ocr.extract = AsyncMock(
        return_value=OCRResult(
            provider="openai",
            sender_bank=BankCode.DASHEN,
            transaction_reference="099LTWS2635000Wq",
            amount=Decimal("100.00"),
        )
    )

    app.dependency_overrides[get_settings] = lambda: Settings(API_KEYS="", OCR_PROVIDER="openai", OPENAI_API_KEY="sk-test")
    try:
        client = TestClient(app)
        with (
            patch("app.services.pipeline.get_ocr_provider", return_value=mock_ocr),
            patch("app.verifiers.dashen.httpx.AsyncClient", return_value=mock_client),
        ):
            res = client.post(
                "/v1/verify",
                files={"file": ("receipt.jpg", b"fake-jpeg-bytes", "image/jpeg")},
                data={
                    "expected_amount": "100.00",
                    "expected_receiver_account": "0942190828",
                    "expected_receiver_name": "Kaleb Tesfaye Ayele",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "verified"
    assert body["bank"] == "DASHEN"
    assert body["reference_number"] == "099LTWS2635000Wq"
    assert body["match"]["matched"] is True


def test_verify_upload_requires_input():
    app.dependency_overrides[get_settings] = lambda: Settings(API_KEYS="")
    try:
        client = TestClient(app)
        res = client.post("/v1/verify")
        assert res.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_byok_headers_override_default_ocr_provider():
    from app.core.config import Settings
    from app.ocr.gemini_provider import GeminiOCRProvider
    from app.ocr.openai_provider import OpenAIOCRProvider
    from app.ocr.registry import get_ocr_provider

    base = Settings(OCR_PROVIDER="noop")
    p1 = get_ocr_provider(base, provider_override="openai", api_key_override="sk-byok")
    assert isinstance(p1, OpenAIOCRProvider)
    assert p1.api_key == "sk-byok"

    p2 = get_ocr_provider(base, provider_override="gemini", api_key_override="gem-byok")
    assert isinstance(p2, GeminiOCRProvider)
    assert p2.api_key == "gem-byok"


def test_cropped_telebirr_receipt_inferred_when_ocr_returns_other():
    from app.services.pipeline import _infer_bank_from_ocr

    ocr = OCRResult(
        provider="openai",
        sender_bank=BankCode.OTHER,
        transaction_reference="DL35224CUF",
        transaction_date_raw="2026/12/03 09:34:27",
    )
    assert _infer_bank_from_ocr(ocr) == BankCode.TELEBIRR


def test_parse_qr_payload_handles_cbe_mbreceipt_and_mbreciept():
    from app.services.qr_decoder import parse_qr_payload

    b1, ref1, url1 = parse_qr_payload("https://mbreceipt.cbe.com.et/v2-hfHCxP0jo6W3QOMFoxtG")
    assert b1 == BankCode.CBE
    assert ref1 == "v2-hfHCxP0jo6W3QOMFoxtG"
    assert url1 == "https://mbreciept.cbe.com.et/v2-hfHCxP0jo6W3QOMFoxtG"

    b2, ref2, _ = parse_qr_payload("https://transactioninfo.ethiotelecom.et/receipt/DLG7NE2OV3")
    assert b2 == BankCode.TELEBIRR
    assert ref2 == "DLG7NE2OV3"
