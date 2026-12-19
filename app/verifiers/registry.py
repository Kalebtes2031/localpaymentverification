from app.schemas.verification import BankCode
from app.verifiers.base import BankVerifier
from app.verifiers.boa import BOAVerifier
from app.verifiers.cbe import CBEVerifier
from app.verifiers.dashen import DashenVerifier
from app.verifiers.telebirr import TelebirrVerifier

_REGISTRY = {
    BankCode.TELEBIRR: TelebirrVerifier(),
    BankCode.DASHEN: DashenVerifier(),
    BankCode.CBE: CBEVerifier(),
    BankCode.BOA: BOAVerifier(),
}


def get_verifier(bank: BankCode) -> BankVerifier:
    verifier = _REGISTRY.get(bank)
    if verifier is None:
        raise ValueError(f"Unsupported bank for live verification: {bank.value}")
    return verifier
