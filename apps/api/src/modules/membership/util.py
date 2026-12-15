import re
import secrets
import string
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from oguild.response import Error

from src.utils.sanitizer import parse_datetime


def normalize_plan_name(plan_name: Optional[str]) -> str:
    """Normalize membership plan name."""

    if not plan_name:
        return ""

    normalized = str(plan_name)
    normalized = re.sub(r"\s+Male\s+", " ", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+Female\s+", " ", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"^\s*Male\s+", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+Male\s*$", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"^\s*Female\s+", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+Female\s*$", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(
        r"\s+Membership\s*$", "", normalized, flags=re.IGNORECASE
    )
    normalized = re.sub(r"\s+", " ", normalized).strip()

    return normalized


def generate_membership_number(first_name: str, last_name: str) -> str:
    """Generate a unique membership number format."""

    prefix = "TYB"
    random_suffix = secrets.token_hex(5).upper()[:9]
    return f"{prefix}{random_suffix}"


def build_tybid_prefix(
    last_name: str = "",
    first_name: str = "",
    middle_name: str = "",
) -> str:
    """Build the prefix for the TYBID based on name priority."""

    clean_last = re.sub(r"[^A-Z]", "", (last_name or "").upper())
    clean_first = re.sub(r"[^A-Z]", "", (first_name or "").upper())
    clean_middle = re.sub(r"[^A-Z]", "", (middle_name or "").upper())

    if clean_last:
        return clean_last[0]
    elif clean_first:
        return clean_first[0]
    elif clean_middle:
        return clean_middle[0]
    else:
        return "X"


def is_initial_only(name: str) -> bool:
    """Check if a name is only an initial."""
    if not name:
        return False
    cleaned = name.strip().rstrip(".")
    return len(cleaned) == 1 and cleaned.isalpha()


def get_value_by_variations(data: Dict[str, Any], *variations: str) -> str:
    """Get value from data dict by checking multiple key variations."""
    from src.services.excel import ExcelService

    for variation in variations:
        if variation in data:
            value = (data.get(variation) or "").strip()
            if value:
                return value

    normalized_data = {
        ExcelService._normalize_column_name(k): v for k, v in data.items()
    }
    for variation in variations:
        normalized_variation = ExcelService._normalize_column_name(variation)
        if normalized_variation in normalized_data:
            value = str(normalized_data[normalized_variation]).strip()
            if value:
                return value

    return ""


def to_date(value: Any, field_name: str) -> Optional[date]:
    """Convert value to date object."""

    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        try:
            parsed_value = parse_datetime(value)
        except Exception:
            raise Error(f"Invalid {field_name} format: {value}", 400)
        if isinstance(parsed_value, datetime):
            return parsed_value.date()
        if isinstance(parsed_value, date):
            return parsed_value
    raise Error(f"Invalid {field_name} format", 400)


def extract_year(date_value: Any) -> Optional[int]:
    """Extract year from date value."""

    if not date_value:
        return None
    if hasattr(date_value, "year"):
        return date_value.year
    if isinstance(date_value, str):
        try:
            dt = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            return dt.year
        except:
            try:
                dt = datetime.strptime(date_value, "%Y-%m-%d")
                return dt.year
            except:
                return None
    return None


def _club_today() -> date:
    from .active import club_today

    return club_today()


def get_status_for_year(
    memberships: List[Dict[str, Any]],
    year: int,
    empty_status_text: str = "Unpaid",
    today: Optional[date] = None,
) -> str:
    """Determine membership status for a specific year."""

    if not memberships:
        return empty_status_text if empty_status_text else ""

    def get_sort_key(m):
        start = m.get("start_date")
        if start:
            y = extract_year(start)
            return y if y else 0
        return 0

    for membership in sorted(memberships, key=get_sort_key, reverse=True):
        start_date = membership.get("start_date")
        end_date = membership.get("end_date")
        status = (membership.get("status") or "").lower()

        start_year = extract_year(start_date)
        end_year = extract_year(end_date)

        if start_year and start_year > year:
            continue
        if end_year and end_year < year:
            continue

        if status:
            # A held year that is over reads "Expired (2025)", so lapsed
            # history is distinguishable from someone's current state.
            if status in ("active", "expired"):
                end = to_date(end_date, "end_date") if end_date else None
                if end is not None and end < (today or _club_today()):
                    return f"Expired ({end.year})"
            return status.title()
        else:
            return empty_status_text if empty_status_text else ""

    return empty_status_text if empty_status_text else ""


# ---------------------------------------------------------------------------
# Public-response hygiene
# ---------------------------------------------------------------------------

PUBLIC_PAGE_SIZE_MAX = 50

# Keys (compared case/underscore-insensitively) that must never appear in an
# unauthenticated response: contact details, DOB, address, credentials, and
# payment / subscription identifiers.
_PUBLIC_PII_KEYS = {
    # Membership ID doubles as a sign-in identifier: never public.
    "tybid",
    "membershipnumber",
    "email",
    "phone",
    "phonenumber",
    "dateofbirth",
    "dob",
    "address",
    "passwordhash",
    "formurl",
    "payment",
    "payments",
    "paymentid",
    "paymentreference",
    "paystacksubscriptioncode",
    "appleoriginaltransactionid",
    "appleproductid",
    "appleenvironment",
    "appleexpiresat",
    "appleautorenewstatus",
    "authorizationcode",
    "customercode",
    # TYBIDs are login identifiers, visible only to staff and the owner.
    "tybid",
    "tybnumber",
    "accounttybid",
}


def _normalize_key(key: Any) -> str:
    return str(key).replace("_", "").replace("-", "").lower()


def scrub_public_pii(value: Any) -> Any:
    """Recursively drop contact/payment PII keys from a response payload."""
    if isinstance(value, dict):
        return {
            k: scrub_public_pii(v)
            for k, v in value.items()
            if _normalize_key(k) not in _PUBLIC_PII_KEYS
        }
    if isinstance(value, list):
        return [scrub_public_pii(v) for v in value]
    if isinstance(value, tuple):
        return [scrub_public_pii(v) for v in value]
    return value


def clamp_page(value: Any) -> int:
    try:
        page = int(value) if value not in (None, "") else 1
    except (TypeError, ValueError):
        page = 1
    return max(1, page)


def clamp_page_size(
    value: Any, default: int = 20, maximum: int = PUBLIC_PAGE_SIZE_MAX
) -> int:
    try:
        size = int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        size = default
    return max(1, min(size, maximum))


_DIRECTORY_FIELDS = (
    "id",
    "account_id",
    "public_id",
    "title",
    "first_name",
    "middle_name",
    "last_name",
    "username",
    "profile_image_url",
    "handicap",
    "membership_number",
    "status",
    "total_rounds",
)


def to_directory_entry(member: Dict[str, Any]) -> Dict[str, Any]:
    """Reduced member view for non-staff callers (player suggestions)."""
    return {k: member.get(k) for k in _DIRECTORY_FIELDS if k in member}


_MEMBER_ID_KEYS = {"tybid", "membershipnumber"}


def drop_member_ids(value: Any) -> Any:
    """Remove membership IDs (TYBID / membership number) from a public payload."""
    if isinstance(value, dict):
        return {k: drop_member_ids(v) for k, v in value.items() if _normalize_key(k) not in _MEMBER_ID_KEYS}
    if isinstance(value, (list, tuple)):
        return [drop_member_ids(v) for v in value]
    return value


def member_name_key(first_name: Optional[str], last_name: Optional[str]) -> str:
    """How an import recognises a member it already has: first + last name,
    case, spacing and punctuation ignored."""
    clean = lambda v: re.sub(r"[^a-z]", "", str(v or "").lower())
    return f"{clean(first_name)}|{clean(last_name)}"


def attach_linked_members(rows: List[Any], row_ids: List[str], links: List[Dict[str, Any]]) -> List[Any]:
    """Reorder report rows so each family / corporate member follows their
    main member, by their /N suffix (TYB/V020/1 ... /20). `row_ids[i]` is the
    account of `rows[i]`; `links` are {id, primary_account_id, tybid}. A
    linked member whose main member isn't in the report keeps its place."""
    def suffix(tybid: Any) -> int:
        tail = str(tybid or "").rsplit("/", 1)[-1]
        return int(tail) if tail.isdigit() else 0

    present = set(row_ids)
    main_of = {
        str(l["id"]): str(l["primary_account_id"]) for l in links if str(l["primary_account_id"]) in present
    }
    order = {str(l["id"]): suffix(l.get("tybid")) for l in links}
    followers: Dict[str, List[int]] = {}
    for i, rid in enumerate(row_ids):
        if rid in main_of:
            followers.setdefault(main_of[rid], []).append(i)
    out = []
    for i, rid in enumerate(row_ids):
        if rid in main_of:
            continue
        out.append(rows[i])
        for j in sorted(followers.get(rid, []), key=lambda j: order[row_ids[j]]):
            out.append(rows[j])
    return out

