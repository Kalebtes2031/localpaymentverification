from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.verification import BankCode
from app.verifiers.boa import BOAVerifier
from app.verifiers.cbe import CBEVerifier
from app.verifiers.dashen import DashenVerifier
from app.verifiers.registry import get_verifier
from app.verifiers.telebirr import TelebirrVerifier

FIXTURES = Path(__file__).parent / "fixtures"


def test_telebirr_parses_settled_amount_separate_from_total_paid():
    html = (FIXTURES / "telebirr_receipt.html").read_text(encoding="utf-8")
    verifier = TelebirrVerifier()
    data = verifier.parse_html(
        html,
        reference_number="DLG7NE2OV3",
        portal_url="https://transactioninfo.ethiotelecom.et/receipt/DLG7NE2OV3",
    )
    assert data.bank == BankCode.TELEBIRR
    assert data.portal_reachable is True
    assert data.is_completed is True
    assert data.reference_number == "DLG7NE2OV3"
    assert data.settled_amount == Decimal("10")
    assert data.total_paid_amount == Decimal("11")
    assert data.service_fee == Decimal("1.00")
    assert data.receiver_account == "2519****0111"
    assert data.receiver_name == "Hirut Mengistu Abegaz"
    assert data.transaction_date is not None


def test_dashen_parses_real_html_structure():
    html = (FIXTURES / "dashen_receipt.html").read_text(encoding="utf-8")
    verifier = DashenVerifier()
    data = verifier.parse_html(
        html,
        reference_number="099LTWS2635000Wq",
        portal_url="https://receipts.dashenbanksc.com/receipt/099LTWS2635000Wq",
    )
    assert data.bank == BankCode.DASHEN
    assert data.portal_reachable is True
    assert data.is_completed is True
    assert data.reference_number == "099LTWS2635000Wq"
    assert data.settled_amount == Decimal("100.00")
    assert data.service_fee == Decimal("5.00")
    assert data.receiver_account == "+251******828"
    assert data.receiver_name == "Kaleb Tesfaye Ayele"
    assert data.transaction_date is not None


def test_cbe_parses_text_and_requires_suffix_for_ft_lookup():
    verifier = CBEVerifier()
    sample_text = (
        "Payer: Abebe Kebede\n"
        "Account: 1****1234\n"
        "Receiver: Kaleb Tesfaye\n"
        "Account: 1****5704\n"
        "Payment Date & Time: 12/16/2026, 02:09:31 PM\n"
        "Reference No: FT26350ABC12\n"
        "Transferred Amount: 2,500.00 ETB\n"
    )
    data = verifier._parse_cbe_text(
        sample_text,
        reference_number="FT26350ABC12",
        portal_url="https://apps.cbe.com.et:100/?id=FT26350ABC1200005704",
        raw_source="cbe_pdf",
    )
    assert data.is_completed is True
    assert data.settled_amount == Decimal("2500.00")
    assert data.receiver_account == "1****5704"
    assert data.reference_number == "FT26350ABC12"


async def test_cbe_missing_suffix_returns_unreachable():
    verifier = CBEVerifier()
    data = await verifier.verify("FT26350ABC12", receiver_account="")
    assert data.portal_reachable is False
    assert data.status == "MISSING_RECEIVER_ACCOUNT_SUFFIX"


def test_boa_parses_api_json_and_requires_sender_suffix():
    sample_json = {
        "header": {"status": "success"},
        "body": [
            {
                "Source Account Name": "ANDUALEM LEGESSE TAYE",
                "Receiver's Account": "1**********08",
                "Service Charge": "0.6",
                "Source Account": "2*****43",
                "Payer's Name": "ANDUALEM LEGESSE TAYE",
                "Transferred Amount": "100.00",
                "currency": "ETB",
                "Transaction Reference": "FT263640Q7TJ",
                "Transaction Date": "30/12/26 08:26",
                "Receiver's Name": "Mr Andualem Legesse Taye",
                "Total Amount including VAT": "100.72",
            }
        ],
    }
    verifier = BOAVerifier()
    data = verifier.parse_api_json(
        sample_json,
        reference_number="FT263640Q7TJ",
        portal_url="https://cs.bankofabyssinia.com/api/onlineSlip/getDetails/?id=FT263640Q7TJ69743",
    )
    assert data.portal_reachable is True
    assert data.is_completed is True
    assert data.settled_amount == Decimal("100.00")
    assert data.total_paid_amount == Decimal("100.72")
    assert data.receiver_name == "Mr Andualem Legesse Taye"
    assert data.receiver_account == "1**********08"
    assert data.raw_source == "boa_api_json"


async def test_boa_missing_or_masked_sender_suffix_returns_unreachable():
    verifier = BOAVerifier()
    d1 = await verifier.verify("FT263640Q7TJ", sender_account="2****743")
    assert d1.portal_reachable is False
    assert d1.status == "MISSING_SENDER_ACCOUNT_SUFFIX"


async def test_telebirr_handles_non_200_gracefully():
    mock_resp = MagicMock(status_code=404, text="Not Found")
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(return_value=mock_resp)

    with patch("app.verifiers.telebirr.httpx.AsyncClient", return_value=mock_client):
        data = await get_verifier(BankCode.TELEBIRR).verify("INVALIDREF")

    assert data.portal_reachable is False
    assert data.status == "HTTP_404"


async def test_telebirr_retries_once_on_transient_timeout():
    import httpx

    html = (FIXTURES / "telebirr_receipt.html").read_text(encoding="utf-8")
    mock_resp = MagicMock(status_code=200, text=html)
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.get = AsyncMock(
        side_effect=[httpx.ConnectTimeout("timed out"), mock_resp]
    )

    with (
        patch("app.verifiers.telebirr.httpx.AsyncClient", return_value=mock_client),
        patch("app.verifiers.base.asyncio.sleep", new=AsyncMock()),
    ):
        data = await get_verifier(BankCode.TELEBIRR).verify("DLG7NE2OV3")

    assert data.portal_reachable is True
    assert data.settled_amount == Decimal("10")


def test_cbe_parses_mbreciept_json():
    verifier = CBEVerifier()
    sample_json = {
        "payment": {
            "payer": "Andualem Legesse Taye",
            "payerAccount": "1****5518",
            "receiver": "Andualem Legesse Taye",
            "receiverAccount": "1****1808",
            "dateTime": "Dec 30, 2026, 6:25 AM",
            "referenceNo": "FT26364N283P",
            "amount": "100.00 ETB",
            "totalCharge": "0.00 ETB",
            "totalDebited": "100.00 ETB",
            "status": "COMPLETED",
        }
    }
    data = verifier.parse_mb_json(
        sample_json,
        reference_number="v2-hfHCxP0jo6W3QOMFoxtG",
        portal_url="https://mbreciept.cbe.com.et/api/receipt/v2-hfHCxP0jo6W3QOMFoxtG",
    )
    assert data.portal_reachable is True
    assert data.is_completed is True
    assert data.reference_number == "FT26364N283P"
    assert data.settled_amount == Decimal("100.00")
    assert data.receiver_account == "1****1808"
    assert data.receiver_name == "Andualem Legesse Taye"
    assert data.raw_source == "cbe_mb_json"
