"""Deterministic PII scrubber for outbound LLM payloads."""

import re

_CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_CNPJ_RE = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Bank agency/account references such as "Ag. 1234-5", "Agência: 0001", "Conta 12345-6", "C/C 99.887-1".
_BANK_ACCOUNT_RE = re.compile(
    r"\b(?:ag(?:[eê]ncia|\.)?|conta(?:\s+corrente)?|c/c)\s*[:\-]?\s*\d[\d.\-/]{2,}\d\b",
    flags=re.IGNORECASE,
)


def _digits_only(value: str) -> str:
    return re.sub(r"\D", "", value)


def scrub_pii(text: str, *, safe_public_cnpjs: frozenset[str] = frozenset()) -> str:
    """Redacts CPFs, CNPJs, bank account references, and emails before external inference.

    Public fund CNPJs are preserved only when explicitly flagged safe by the caller, given as
    14-digit strings without punctuation (e.g. ``frozenset({"11728688000147"})``).
    """

    def _redact_cnpj(match: re.Match[str]) -> str:
        if _digits_only(match.group(0)) in safe_public_cnpjs:
            return match.group(0)
        return "[REDACTED-CNPJ]"

    scrubbed = _CPF_RE.sub("[REDACTED-CPF]", text)
    scrubbed = _CNPJ_RE.sub(_redact_cnpj, scrubbed)
    scrubbed = _BANK_ACCOUNT_RE.sub("[REDACTED-ACCOUNT]", scrubbed)
    return _EMAIL_RE.sub("[REDACTED-EMAIL]", scrubbed)
