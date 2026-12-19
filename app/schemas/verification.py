from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class BankCode(str, Enum):
    CBE = "CBE"
    TELEBIRR = "TELEBIRR"
    DASHEN = "DASHEN"
    BOA = "BOA"
    AWASH = "AWASH"
    OTHER = "OTHER"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    UNMATCHED = "unmatched"
    UNREACHABLE = "unreachable"
    PARSE_FAILED = "parse_failed"
    NOT_FOUND = "not_found"


class OCRResult(BaseModel):
    provider: str
    sender_bank: BankCode = BankCode.OTHER
    destination_bank: Optional[str] = None
    transaction_reference: Optional[str] = None
    receipt_url: Optional[str] = None
    amount: Optional[Decimal] = None
    currency: str = "ETB"
    receiver_account: Optional[str] = None
    receiver_name: Optional[str] = None
    sender_account: Optional[str] = None
    sender_name: Optional[str] = None
    transaction_date_raw: Optional[str] = None
    status_text: Optional[str] = None


class BankReceiptData(BaseModel):
    bank: BankCode
    reference_number: str
    portal_url: str
    portal_reachable: bool = True
    status: str = ""
    is_completed: bool = False
    settled_amount: Optional[Decimal] = None
    total_paid_amount: Optional[Decimal] = None
    service_fee: Optional[Decimal] = None
    currency: str = "ETB"
    receiver_account: Optional[str] = None
    receiver_name: Optional[str] = None
    sender_account: Optional[str] = None
    sender_name: Optional[str] = None
    transaction_date: Optional[datetime] = None
    transaction_date_raw: Optional[str] = None
    raw_source: str = ""


class MatchCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class MatchResult(BaseModel):
    matched: bool
    checks: List[MatchCheck] = Field(default_factory=list)
    failure_reasons: List[str] = Field(default_factory=list)


class VerificationResponse(BaseModel):
    status: VerificationStatus
    bank: BankCode
    reference_number: Optional[str] = None
    ocr: Optional[OCRResult] = None
    bank_receipt: Optional[BankReceiptData] = None
    match: Optional[MatchResult] = None
    error: Optional[str] = None
