"""
Annual-subscription deadline, set by the club in the admin.

Until the deadline, a member who was paid up last year but hasn't yet paid for
this year keeps booking tee times at the member rate. After it they pay the
non-member rate until they pay. The same deadline drives the reminders and the
message on the app's membership screen.

Stored as one row in `settings` (entity_type 'system', key 'membership_renewal'):
no migration, nothing to deploy to change it.
"""
import json
import time
from datetime import date, timedelta
from typing import Any, Dict, Optional

from oguild.response import Error

from .active import _as_date, club_today

SETTINGS_KEY = "membership_renewal"

DEFAULT_MESSAGE = (
    "Pay your {year} annual subscription before {deadline} to keep member tee-time prices."
)
DEFAULT_MESSAGE_AFTER = (
    "The {deadline} deadline has passed, so tee times are charged at the non-member rate. "
    "Pay your {year} annual subscription to get member prices back."
)
DEFAULT_REMINDER_DAYS = 7
MAX_MESSAGE = 300

_CACHE: Dict[str, Any] = {"at": 0.0, "value": None}
_CACHE_SECONDS = 20


def default_deadline(today: Optional[date] = None) -> date:
    """31 March: this year's while it is not past, otherwise next year's."""
    today = today or club_today()
    this_year = date(today.year, 3, 31)
    return this_year if today <= this_year else date(today.year + 1, 3, 31)


def _clean(stored: Optional[Dict[str, Any]], today: Optional[date] = None) -> Dict[str, Any]:
    stored = stored if isinstance(stored, dict) else {}
    deadline = _as_date(stored.get("deadline")) or default_deadline(today)
    try:
        interval = int(stored.get("reminder_interval_days") or DEFAULT_REMINDER_DAYS)
    except (TypeError, ValueError):
        interval = DEFAULT_REMINDER_DAYS
    return {
        # Master switch: off hides the pay card, refuses yearly payments and pauses
        # reminders. People who have already paid keep their membership.
        "payments_enabled": bool(stored.get("payments_enabled", True)),
        "deadline": deadline.isoformat(),
        "reminder_interval_days": min(max(interval, 1), 60),
        "reminders_enabled": bool(stored.get("reminders_enabled", True)),
        "message": str(stored.get("message") or DEFAULT_MESSAGE).strip()[:MAX_MESSAGE],
        "message_after_deadline": str(
            stored.get("message_after_deadline") or DEFAULT_MESSAGE_AFTER
        ).strip()[:MAX_MESSAGE],
    }


async def get_renewal_settings(db, today: Optional[date] = None, fresh: bool = False) -> Dict[str, Any]:
    """The settings with defaults filled in. Cached for a few seconds: tee-time
    pricing asks on every seat."""
    now = time.monotonic()
    if not fresh and _CACHE["value"] is not None and now - _CACHE["at"] < _CACHE_SECONDS:
        return _CACHE["value"]
    rows = await db.select(
        "SELECT setting_value FROM settings WHERE entity_type = 'system' AND setting_key = $1 LIMIT 1",
        (SETTINGS_KEY,),
    )
    value = rows[0].get("setting_value") if rows else None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = None
    result = _clean(value, today)
    _CACHE.update(at=now, value=result)
    return result


def validate_renewal_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if "deadline" in payload:
        d = _as_date(payload.get("deadline"))
        if d is None:
            raise Error("deadline must be a date, e.g. 2027-03-31", 400)
        out["deadline"] = d.isoformat()
    if "reminder_interval_days" in payload:
        try:
            n = int(payload.get("reminder_interval_days"))
        except (TypeError, ValueError):
            raise Error("reminder_interval_days must be a whole number of days", 400)
        if not 1 <= n <= 60:
            raise Error("reminder_interval_days must be between 1 and 60", 400)
        out["reminder_interval_days"] = n
    if "reminders_enabled" in payload:
        out["reminders_enabled"] = bool(payload.get("reminders_enabled"))
    if "payments_enabled" in payload:
        out["payments_enabled"] = bool(payload.get("payments_enabled"))
    for key in ("message", "message_after_deadline"):
        if key in payload:
            text = str(payload.get(key) or "").strip()
            if len(text) > MAX_MESSAGE:
                raise Error(f"{key} can be at most {MAX_MESSAGE} characters", 400)
            out[key] = text
    return out


async def save_renewal_settings(db, payload: Dict[str, Any]) -> Dict[str, Any]:
    changes = validate_renewal_settings(payload or {})
    current = await get_renewal_settings(db, fresh=True)
    merged = {**current, **changes}
    value = json.dumps(merged)
    updated = await db.select(
        """
        UPDATE settings SET setting_value = $2::jsonb, updated_at = CURRENT_TIMESTAMP
        WHERE entity_type = 'system' AND setting_key = $1
        RETURNING id
        """,
        (SETTINGS_KEY, value),
    )
    if not updated:
        await db.commit(
            """
            INSERT INTO settings (entity_type, entity_id, category, setting_key, setting_value)
            VALUES ('system', NULL, 'membership', $1, $2::jsonb)
            """,
            (SETTINGS_KEY, value),
        )
    _CACHE.update(at=0.0, value=None)
    return await get_renewal_settings(db, fresh=True)


def deadline_of(settings: Dict[str, Any]) -> date:
    return _as_date(settings.get("deadline")) or default_deadline()


def grace_open(settings: Dict[str, Any], today: Optional[date] = None) -> bool:
    """True while lapsed members still get member prices."""
    return (today or club_today()) <= deadline_of(settings)


def long_date(d: date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def render_message(settings: Dict[str, Any], today: Optional[date] = None, year: Optional[int] = None) -> str:
    """The admin's message with {year}, {deadline} and {days_left} filled in;
    the after-deadline wording once the deadline has passed."""
    today = today or club_today()
    d = deadline_of(settings)
    template = settings["message"] if today <= d else settings["message_after_deadline"]
    days_left = max((d - today).days, 0)
    values = {"year": year or d.year, "deadline": long_date(d), "days_left": days_left}
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return template
