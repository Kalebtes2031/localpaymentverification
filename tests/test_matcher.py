from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.schemas.verification import BankCode, BankReceiptData
from app.services.matcher import evaluate_match, matches_ethiopian_name, matches_masked_account


def test_masked_account_matching_for_ethiopian_banks_and_phones():
    assert matches_masked_account("+251******828", "0942190828") is True
    assert matches_masked_account("09421**828", "0942190828") is True
    assert matches_masked_account("2519****0111", "0921810111") is True
    assert matches_masked_account("1********5704", "1000123455704") is True
    assert matches_masked_account("2519****9999", "0921810111") is False


def test_ethiopian_two_vs_three_name_matching():
    assert matches_ethiopian_name("Hirut Mengistu Abegaz", "Hirut Mengistu") is True
    assert matches_ethiopian_name("Kaleb Tesfaye Ayele", "KALEB TESFAYE AYELE") is True
    assert matches_ethiopian_name("Abebe Kebede", "Hirut Mengistu") is False


def test_evaluate_match_passes_telebirr_settled_amount_with_timezone_handling():
    # Telebirr local time 16:02:09 (+03:00) == 13:02:09 UTC
    receipt = BankReceiptData(
        bank=BankCode.TELEBIRR,
        reference_number="DLG7NE2OV3",
        portal_url="https://transactioninfo.ethiotelecom.et/receipt/DLG7NE2OV3",
        portal_reachable=True,
        status="Completed",
        is_completed=True,
        settled_amount=Decimal("10.00"),
        total_paid_amount=Decimal("11.00"),
        receiver_account="2519****0111",
        receiver_name="Hirut Mengistu Abegaz",
        transaction_date=datetime(2026, 12, 16, 16, 2, 9),  # naive local +03:00
    )
    order_created_utc = datetime(2026, 12, 16, 13, 0, 0, tzinfo=timezone.utc)

    res = evaluate_match(
        receipt,
        expected_amount=Decimal("10.00"),
        expected_receiver_account="0921810111",
        expected_receiver_name="Hirut Mengistu",
        order_created_at=order_created_utc,
        used_references={"OTHERREF1"},
    )
    assert res.matched is True
    assert res.failure_reasons == []


def test_evaluate_match_rejects_old_receipt_and_duplicate_reference():
    receipt = BankReceiptData(
        bank=BankCode.TELEBIRR,
        reference_number="DLG7NE2OV3",
        portal_url="https://transactioninfo.ethiotelecom.et/receipt/DLG7NE2OV3",
        portal_reachable=True,
        status="Completed",
        is_completed=True,
        settled_amount=Decimal("10.00"),
        receiver_account="2519****0111",
        receiver_name="Hirut Mengistu Abegaz",
        transaction_date=datetime(2026, 12, 16, 16, 2, 9),
    )
    # Order created a day later
    order_created_utc = datetime(2026, 12, 17, 10, 4, 40, tzinfo=timezone.utc)

    res = evaluate_match(
        receipt,
        expected_amount=Decimal("10.00"),
        expected_receiver_account="0921810111",
        expected_receiver_name="Hirut Mengistu",
        order_created_at=order_created_utc,
        used_references={"DLG7NE2OV3"},
    )
    assert res.matched is False
    assert any("reference_unique" in r for r in res.failure_reasons)
    assert any("payment_timestamp" in r for r in res.failure_reasons)
