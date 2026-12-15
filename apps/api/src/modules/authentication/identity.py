"""Sign-in identifier helpers: what kind of identifier a user typed, TYBID
normalisation, and masking contact details for display."""

import re
from typing import Literal, Optional

IdentifierKind = Literal["email", "phone", "tybid"]

# Characters ignored when comparing TYBIDs: "jo/001", "JO 001" and "JO-001"
# all mean "JO001". Must match TYBID_NORMALIZED_SQL below.
_TYBID_IGNORED = re.compile(r"[\s/\-]+")

# SQL twin of normalize_tybid() for matching stored TYBIDs (which are never
# rewritten). Backed by idx_accounts_tybid_normalized.
TYBID_NORMALIZED_SQL = "UPPER(REGEXP_REPLACE(tybid, '[[:space:]/-]+', '', 'g'))"

_PHONE_SHAPE = re.compile(r"\+?[\d\s\-().]+")


# Membership numbers are "TYB/" + the TYBID (TYB/E118 is TYBID E118), so a
# leading TYB is dropped when what follows still looks like a TYBID.
_MEMBERSHIP_PREFIX = re.compile(r"^TYB(?=[A-Z]{1,3}\d+$)")


def normalize_tybid(value: Optional[str]) -> str:
    """"TYB/E118", "tyb e118", "E118" and "e-118" all mean TYBID "E118"."""
    return _MEMBERSHIP_PREFIX.sub("", _TYBID_IGNORED.sub("", str(value or "")).upper())


def classify_identifier(value: str) -> IdentifierKind:
    """Contains "@" -> email; digits (with +, spaces, dashes, brackets) and at
    least 7 digits -> phone; anything else -> TYBID."""
    value = (value or "").strip()
    if "@" in value:
        return "email"
    digits = sum(ch.isdigit() for ch in value)
    if _PHONE_SHAPE.fullmatch(value) and digits >= 7:
        return "phone"
    return "tybid"


def mask_email(email: Optional[str]) -> Optional[str]:
    """"john.doe@gmail.com" -> "j***@gmail.com"."""
    if not email or "@" not in email:
        return None
    local, _, domain = email.strip().partition("@")
    if not local or not domain:
        return None
    return f"{local[0]}***@{domain}"


def mask_phone(phone: Optional[str]) -> Optional[str]:
    """"+2348012345678" -> "+234•••••••78" (keeps country prefix + last 2)."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 4:
        return None
    prefix = "+" + digits[:3] if phone.strip().startswith("+") else digits[:1]
    hidden = len(digits) - (len(prefix.lstrip("+")) + 2)
    return f"{prefix}{'•' * max(hidden, 3)}{digits[-2:]}"


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: Optional[str]) -> str:
    return str(email or "").strip().lower()


def is_valid_email(email: Optional[str]) -> bool:
    return bool(email) and bool(EMAIL_RE.match(email)) and len(email) <= 255


def hash_otp(purpose: str, token_id: str, code: str) -> str:
    """Stored form of a one-time code (same scheme as activation codes:
    sha256 of "<purpose>:<row id>:<code>"), so a database read never yields
    a usable code. The row id salts it, so equal codes hash differently."""
    import hashlib

    return hashlib.sha256(f"{purpose}:{token_id}:{code}".encode()).hexdigest()


def otp_matches(stored_hash: Optional[str], purpose: str, token_id: str, code: Optional[str]) -> bool:
    """Constant-time check of a typed code against hash_otp()'s output."""
    import hmac

    code = str(code or "").strip()
    expected = hash_otp(purpose, str(token_id), code)
    # Compare even when nothing is stored/typed so timing doesn't reveal it.
    ok = hmac.compare_digest(str(stored_hash or ""), expected)
    return bool(stored_hash) and bool(code) and ok


_MEMBERSHIP_NO_PREFIX = re.compile(r"^\s*TYB\s*/\s*", re.IGNORECASE)


def tybid_from_membership_no(value: Optional[str]) -> str:
    """The stored TYBID for something staff or a member typed: "TYB/E118"
    -> "E118", "TYB/AD/001" -> "AD/001"; a bare TYBID is returned as is."""
    return _MEMBERSHIP_NO_PREFIX.sub("", str(value or "")).strip()
