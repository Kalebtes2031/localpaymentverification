from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
from typing import Iterable, List, Optional, Set

from app.schemas.verification import BankReceiptData, MatchCheck, MatchResult

ETHIOPIA_TZ = timezone(timedelta(hours=3))


def normalize_account_candidates(value: str) -> Set[str]:
    """Return normalized digit/alphanumeric representations for Ethiopian bank & phone numbers."""
    raw = re.sub(r"[\s\-+]", "", value or "")
    digits = re.sub(r"\D", "", raw)
    candidates: Set[str] = set()
    if raw:
        candidates.add(raw)
    if digits:
        candidates.add(digits)
        if digits.startswith("251") and len(digits) == 12:
            candidates.add("0" + digits[3:])
            candidates.add(digits[3:])
        elif digits.startswith("0") and len(digits) == 10:
            candidates.add("251" + digits[1:])
            candidates.add(digits[1:])
    return candidates


def matches_masked_account(observed: Optional[str], expected: Optional[str]) -> bool:
    """Match masked bank/wallet account numbers (e.g. +251******828, 2519****0111, 1****5704)."""
    if not observed or not expected:
        return False

    obs_clean = re.sub(r"[\s\-+]", "", observed)
    exp_candidates = normalize_account_candidates(expected)

    if "*" not in obs_clean:
        obs_candidates = normalize_account_candidates(obs_clean)
        return bool(obs_candidates & exp_candidates)

    parts = [p for p in obs_clean.split("*") if p]
    if not parts:
        return False

    for candidate in exp_candidates:
        if len(parts) >= 2:
            prefix, suffix = parts[0], parts[-1]
            # Handle +251******828 vs 0942190828 where prefix is 251 and candidate is 251942190828
            if candidate.startswith(prefix) and candidate.endswith(suffix):
                return True
        elif len(parts) == 1:
            if candidate.endswith(parts[0]):
                return True
    return False


def _name_tokens(name: Optional[str]) -> List[str]:
    if not name:
        return []
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", name.lower())
    return [t for t in cleaned.split() if t]


def matches_ethiopian_name(observed: Optional[str], expected: Optional[str]) -> bool:
    """Match 2-name vendor records (e.g. 'Hirut Mengistu') against 3-name bank records ('Hirut Mengistu Abegaz')."""
    obs_tokens = _name_tokens(observed)
    exp_tokens = _name_tokens(expected)
    if not obs_tokens or not exp_tokens:
        return False
    obs_set = set(obs_tokens)
    exp_set = set(exp_tokens)
    if exp_set.issubset(obs_set) or obs_set.issubset(exp_set):
        return True
    return False


def _to_aware_ethiopia(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ETHIOPIA_TZ)
    return dt


def evaluate_match(
    receipt: BankReceiptData,
    *,
    expected_amount: Optional[Decimal] = None,
    expected_receiver_account: Optional[str] = None,
    expected_receiver_name: Optional[str] = None,
    order_created_at: Optional[datetime] = None,
    used_references: Optional[Iterable[str]] = None,
    amount_tolerance: Decimal = Decimal("0.05"),
    time_skew_minutes: int = 5,
    allow_missing_receiver_account: bool = False,
) -> MatchResult:
    checks: List[MatchCheck] = []
    failures: List[str] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append(MatchCheck(name=name, passed=passed, detail=detail))
        if not passed:
            failures.append(f"{name}: {detail}")

    # 1. Bank portal reachable & completed
    portal_ok = receipt.portal_reachable and receipt.is_completed
    record(
        "bank_portal_completed",
        portal_ok,
        f"reachable={receipt.portal_reachable}, status={receipt.status!r}",
    )

    # 2. Duplicate reference check (when caller supplies used_references)
    if used_references is not None:
        used_set = {r.strip().upper() for r in used_references if r}
        is_dup = receipt.reference_number.strip().upper() in used_set
        record(
            "reference_unique",
            not is_dup,
            f"reference={receipt.reference_number}",
        )

    # 3. Settled amount check
    if expected_amount is not None:
        if receipt.settled_amount is None:
            record("settled_amount", False, "settled_amount missing from bank receipt")
        else:
            diff = abs(receipt.settled_amount - expected_amount)
            record(
                "settled_amount",
                diff <= amount_tolerance,
                f"settled={receipt.settled_amount} vs expected={expected_amount} (tolerance={amount_tolerance})",
            )

    # 4. Receiver account check (masked + phone normalization)
    if expected_receiver_account:
        if not receipt.receiver_account:
            record(
                "receiver_account",
                allow_missing_receiver_account,
                "receiver_account missing on bank receipt",
            )
        else:
            acct_ok = matches_masked_account(receipt.receiver_account, expected_receiver_account)
            record(
                "receiver_account",
                acct_ok,
                f"observed={receipt.receiver_account!r} vs expected={expected_receiver_account!r}",
            )

    # 5. Receiver name check (2-name vs 3-name Ethiopian names)
    if expected_receiver_name:
        name_ok = matches_ethiopian_name(receipt.receiver_name, expected_receiver_name)
        record(
            "receiver_name",
            name_ok,
            f"observed={receipt.receiver_name!r} vs expected={expected_receiver_name!r}",
        )

    # 6. Payment timestamp >= order_created_at - skew
    if order_created_at is not None:
        if receipt.transaction_date is None:
            record("payment_timestamp", False, "transaction_date missing from bank receipt")
        else:
            tx_dt = _to_aware_ethiopia(receipt.transaction_date)
            ord_dt = _to_aware_ethiopia(order_created_at)
            earliest_allowed = ord_dt - timedelta(minutes=time_skew_minutes)
            record(
                "payment_timestamp",
                tx_dt >= earliest_allowed,
                f"tx={tx_dt.isoformat()} vs earliest_allowed={earliest_allowed.isoformat()}",
            )

    return MatchResult(matched=len(failures) == 0, checks=checks, failure_reasons=failures)
