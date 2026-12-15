"""
Centralized System Settings Service.

Provides access to system-wide configuration stored in the `settings` table.
Settings are cached in Redis for performance.
"""


import copy
import json
import re
from datetime import date, datetime, timedelta

from typing import Any, Dict, Optional, Tuple



from oguild.log import Logger



from src import database

from src.core.database import Database

from src.core.manager import BaseManager

from src.services.cache import cache
from src.services.feature_catalog import FEATURES_BY_KEY



logger = Logger("settings").get_logger()



                   

SETTINGS_CACHE_KEY = "system:settings"

SETTINGS_CACHE_TTL = 300             





                           

DEFAULT_CLOSED_REASON = "Course maintenance"

DEFAULT_SETTINGS = {

    "general": {

        "app_name": "TYB Golf",

        "registration_enabled": True,

        "support_email": "",

        "google_play_link": "https://play.google.com/store/apps/details?id=com.tyb.igcc&hl=en",

        "website_link": "https://api.tybigrcc.ng",

        "app_logo_url": "",
        "membership_sync_mode": "auto",
        "deeplinks": {
            "tee_time_payment": "tybgolf://payment-callback?deeplink=%2Fbooking",
            "membership_payment": "tybgolf://payment-callback?deeplink=%2Fmembership",
            "tournament_payment": "tybgolf://payment-callback?deeplink=%2Ftournaments",
            "green_fee_payment": "tybgolf://payment-callback?deeplink=%2Frounds",
            "general_payment": "tybgolf://payment-callback",
        },

    },

    "booking": {

        # How far ahead of a tee time golfers may book it (2 days = 48h); 0 = no limit.
        "booking_window_days": 2,

        "max_players_per_tee_time": 4,

        "max_bookings_per_account_per_day": 4,

    },

    "handicap": {

        "max_handicap": 54.0,

        "min_handicap": 0.0,

        # Shown on scorecards (CR / Slope) — the club's yellow-tee figures.
        "course_rating": 68.0,

        "slope_rating": 118,

        "course_par": 72,

    },

    "payment": {

        "payment_currency": "NGN",

        "green_fee_amount": 10000,

        "green_fee_account_overrides": {},

        "tee_time_account_overrides": {},

        "enforce_guest_green_fee_before_activation": True,

    },

    "notification": {

        "notification_email_enabled": True,

        "notification_push_enabled": True,

        "notification_in_app_enabled": True,

        "payment_notification_emails": [],

    },

    "uploads": {

        "max_file_upload_size_mb": 10,

        "allowed_file_types": ["jpg", "jpeg", "png", "pdf"],

    },

    "security": {

        "password_min_length": 8,

    },

    "cronjobs": {
        "backup_enabled": True,
        "backup_interval_hours": 24,
        "cleanup_expired_bookings_enabled": True,
        "cleanup_interval_minutes": 1,
        "tee_time_reminders_enabled": True,
        "tee_time_reminders_interval_minutes": 5,
        "tee_time_reminder_offsets_minutes": [1440, 60, 15],
        "tee_time_reminder_dispatch_window_minutes": 5,
        "tee_time_auto_generation_enabled": True,
    },

    "tee_time_generation": {

        "member_base_price": 1000.0,

        "non_member_base_price": 10000.0,

        "discount_percentage": 0.0,

        "time_interval_minutes": 10,

        "start_time": "05:30",

        "end_time": "17:30",

        "auto_generate_enabled": True,

        "generate_days_ahead": 7,

    },

    # Daily "book a round" nudge (System Settings -> Notifications). Golfers
    # without a booking in the next `lookahead_days` get one push a day at
    # their own chosen time, or `default_time` (club local time).
    "booking_nudge": {
        "enabled_globally": True,
        "default_time": "08:00",
        "lookahead_days": 7,
    },

    # Daily emailed reports (System Settings -> Reports): yesterday's
    # financial report and app statistics, sent at `time` (club local time)
    # to `recipients`. Off until the club turns them on.
    "reports": {
        "financial_enabled": False,
        "financial_recipients": [],
        "financial_time": "07:00",
        "app_stats_enabled": False,
        "app_stats_recipients": [],
        "app_stats_time": "07:00",
    },

    # Club contact details golfers see in the app's Help & Support (System
    # Settings -> Support), served via GET /config/public/. Blank until the
    # club sets them; the app hides any that are empty. New in-app support
    # requests are also emailed to `email` when it's set.
    "support": {
        "email": "",
        "phone": "",
        "whatsapp": "",
    },
    # Mobile app update policy (System Settings -> App Updates), served to
    # the app before login via GET /config/public/. Installs below the
    # minimum store version are blocked behind an "Update required" screen;
    # force_ota_updates makes the app download published OTA updates in the
    # background; they take effect the next time the app is opened.
    "app_update": {
        "min_android_version": "",
        "min_ios_version": "",
        "android_store_url": "https://play.google.com/store/apps/details?id=com.tyb.igcc",
        "ios_store_url": "",
        "message": "",
        "force_ota_updates": True,
    },

    # Feature flags (System Settings -> Feature flags), served to the app via
    # GET /config/public/. The app buckets each install 0-99 per flag, so a
    # flag at rollout 20 is on for a stable 20% of phones; flags with
    # variants split those phones between them (A/B tests).
    "feature_flags": {"flags": []},

    # Per-weekday tee time pricing and open/closed status. Consulted by
    # generate_tee_times() for every date in a generation range, and by
    # tee-time listing/booking -- a closed day lists nothing and can't be
    # booked even if tee times were generated before it was closed. Monday
    # defaults closed (course maintenance day), Wednesday carries a mid
    # rate, Thu/Sat the higher weekend-adjacent rate. closed_reason is what golfers are shown
    # for a closed day.
    # Each day's `bands` are recurring time windows with their own prices
    # (first band with start <= tee time <= end wins); a women_only band
    # makes its slots bookable by women only.
    "tee_time_pricing": {
        "monday": {"is_open": False, "member_price": 1000.0, "non_member_price": 10000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
        "tuesday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
        "wednesday": {"is_open": True, "member_price": 2000.0, "non_member_price": 12000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
        "thursday": {
            "is_open": True,
            "member_price": 3000.0,
            "non_member_price": 13000.0,
            "closed_reason": DEFAULT_CLOSED_REASON,
            # Ladies Kitty: women only, Thursday mornings; the last Thursday
            # of the month costs more.
            "bands": [
                {
                    "start": "05:30",
                    "end": "12:00",
                    "member_price": 3000.0,
                    "non_member_price": 13000.0,
                    "label": "Ladies Kitty",
                    "women_only": True,
                    "last_of_month": False,
                },
                {
                    "start": "05:30",
                    "end": "12:00",
                    "member_price": 5000.0,
                    "non_member_price": 15000.0,
                    "label": "Ladies Kitty",
                    "women_only": True,
                    "last_of_month": True,
                },
            ],
        },
        "friday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
        "saturday": {"is_open": True, "member_price": 3000.0, "non_member_price": 13000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
        "sunday": {"is_open": True, "member_price": 1000.0, "non_member_price": 10000.0, "closed_reason": DEFAULT_CLOSED_REASON, "bands": []},
    },

}

WEEKDAY_SETTINGS_KEYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)





class SettingsUnavailableError(RuntimeError):
    """
    The stored system settings could not be read. Write paths raise this
    instead of falling back to DEFAULT_SETTINGS -- a fallback there would
    upsert the defaults over the real (merely unreadable) settings.
    """


class SettingsConflictError(RuntimeError):
    """The settings changed since the caller loaded them (stale `version`)."""


class SettingsValidationError(ValueError):
    """A submitted settings value has the wrong type or is out of range."""


_TRUE_STRINGS = {"true", "1", "yes", "on"}
_FALSE_STRINGS = {"false", "0", "no", "off"}


def parse_bool(value: Any, default: bool = False) -> bool:
    """
    Lenient-but-correct boolean read for stored settings. Unlike bool(),
    the string "false" is False. Unrecognized values fall back to `default`.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in _TRUE_STRINGS:
            return True
        if normalized in _FALSE_STRINGS:
            return False
    return default


def parse_bool_strict(value: Any, field: str) -> bool:
    """Boolean parse for submitted values: anything unrecognized is an error."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in _TRUE_STRINGS:
            return True
        if normalized in _FALSE_STRINGS:
            return False
    raise SettingsValidationError(f"{field} must be true or false")


def _parse_number(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise SettingsValidationError(f"{field} must be a number")
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str) and value.strip():
        try:
            number = float(value.strip())
        except ValueError as exc:
            raise SettingsValidationError(f"{field} must be a number") from exc
    else:
        raise SettingsValidationError(f"{field} must be a number")
    if number != number or number in (float("inf"), float("-inf")):
        raise SettingsValidationError(f"{field} must be a finite number")
    return number


def _parse_price(value: Any, field: str) -> float:
    number = _parse_number(value, field)
    if number < 0:
        raise SettingsValidationError(f"{field} must be 0 or more")
    return number


def deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a new dict: `patch` merged into `base`, recursing into nested
    dicts. Lists and scalars in `patch` replace the base value wholesale.
    """
    merged = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


# Values in these keys must stay >= 0 whenever they're written.
_PRICE_KEYS = {
    ("payment", "green_fee_amount"),
    ("tee_time_generation", "member_base_price"),
    ("tee_time_generation", "non_member_base_price"),
}


_SUPPORT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SUPPORT_PHONE_RE = re.compile(r"^[0-9+\- ]*$")


def _coerce_support(values: Dict[str, Any]) -> Dict[str, Any]:
    coerced: Dict[str, Any] = {}
    for key, value in values.items():
        field = f"support.{key}"
        if key not in DEFAULT_SETTINGS["support"]:
            raise SettingsValidationError(f"Unknown setting: {field}")
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise SettingsValidationError(f"{field} must be text")
        value = value.strip()
        if len(value) > 255:
            raise SettingsValidationError(f"{field} is too long")
        if key == "email" and value and not _SUPPORT_EMAIL_RE.match(value):
            raise SettingsValidationError(f"{field} must be a valid email address")
        if key in ("phone", "whatsapp") and value and (
            not _SUPPORT_PHONE_RE.match(value) or not any(ch.isdigit() for ch in value)
        ):
            raise SettingsValidationError(
                f"{field} may only contain digits, spaces, + and -"
            )
        coerced[key] = value
    return coerced


_FLAG_KEY = re.compile(r"^[a-z][a-z0-9_]{1,49}$")
_FLAG_PLATFORMS = ("ios", "android")
FLAG_ACCOUNT_TYPES = ("golfer", "guest", "staff", "starter", "marshal", "admin", "dev")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_MAX_FLAG_ACCOUNTS = 200
_VERSION = re.compile(r"^\d+(\.\d+){0,2}$")


def _coerce_feature_flags(value: Any) -> list:
    """Validate the flag list: unique snake_case keys, rollout 0-100, 2-5
    distinct variant keys (or none), platforms from ios/android (none = all),
    an optional minimum app version, account types (none = everyone, signed
    out included) and specific accounts ({id, label}) the flag is always on for."""
    if not isinstance(value, list):
        raise SettingsValidationError("feature_flags.flags must be a list")
    flags, seen = [], set()
    for index, item in enumerate(value):
        field = f"feature_flags.flags.{index}"
        if not isinstance(item, dict):
            raise SettingsValidationError(f"{field} must be an object")
        key = str(item.get("key") or "").strip()
        if not _FLAG_KEY.match(key):
            raise SettingsValidationError(f"{field}.key must be lowercase letters, digits and _ (e.g. new_booking_flow)")
        if key not in FEATURES_BY_KEY:
            raise SettingsValidationError(f"{field}.key {key} isn't a feature the app knows")
        if key in seen:
            raise SettingsValidationError(f"{field}.key {key} is used twice")
        seen.add(key)
        rollout = _parse_number(item.get("rollout", 100), f"{field}.rollout")
        if not 0 <= rollout <= 100:
            raise SettingsValidationError(f"{field}.rollout must be between 0 and 100")
        variants = [str(v).strip() for v in item.get("variants") or [] if str(v).strip()]
        if variants and (not 2 <= len(variants) <= 5 or len(set(variants)) != len(variants) or not all(_FLAG_KEY.match(v) for v in variants)):
            raise SettingsValidationError(f"{field}.variants must be 2-5 different keys, e.g. control, new_layout")
        platforms = [p for p in item.get("platforms") or [] if p in _FLAG_PLATFORMS]
        min_version = str(item.get("min_app_version") or "").strip()
        if min_version and not _VERSION.match(min_version):
            raise SettingsValidationError(f"{field}.min_app_version must look like 1.2.0")
        account_types = [t for t in item.get("account_types") or [] if t in FLAG_ACCOUNT_TYPES]
        accounts = []
        for entry in item.get("accounts") or []:
            account_id = str((entry or {}).get("id") or "").strip().lower() if isinstance(entry, dict) else ""
            if not _UUID.match(account_id):
                raise SettingsValidationError(f"{field}.accounts has an invalid account")
            if account_id not in {a["id"] for a in accounts}:
                accounts.append({"id": account_id, "label": str(entry.get("label") or "").strip()[:120]})
        if len(accounts) > _MAX_FLAG_ACCOUNTS:
            raise SettingsValidationError(f"{field}.accounts can list at most {_MAX_FLAG_ACCOUNTS} players")
        flags.append({
            "key": key,
            "description": str(item.get("description") or "").strip()[:200],
            "enabled": parse_bool_strict(item.get("enabled", False), f"{field}.enabled"),
            "rollout": int(rollout),
            "variants": variants,
            "platforms": platforms,
            "min_app_version": min_version,
            "account_types": account_types,
            "accounts": accounts,
        })
    return flags


def _coerce_section(section: str, values: Dict[str, Any]) -> Dict[str, Any]:
    """
    Type-check a submitted section against DEFAULT_SETTINGS: booleans parsed
    strictly, numbers must be numbers (prices >= 0). Keys without a typed
    default (nested dicts, lists, unknown keys) pass through for deep_merge.
    """
    if section == "support":
        return _coerce_support(values)
    if section == "feature_flags":
        return {"flags": _coerce_feature_flags(values.get("flags"))}
    defaults = DEFAULT_SETTINGS.get(section, {})
    coerced: Dict[str, Any] = {}
    for key, value in values.items():
        field = f"{section}.{key}"
        default = defaults.get(key) if isinstance(defaults, dict) else None
        if section == "tee_time_pricing":
            coerced[key] = _coerce_day_pricing(key, value)
        elif isinstance(default, bool):
            coerced[key] = parse_bool_strict(value, field)
        elif isinstance(default, (int, float)):
            number = (
                _parse_price(value, field)
                if (section, key) in _PRICE_KEYS
                else _parse_number(value, field)
            )
            coerced[key] = int(number) if isinstance(default, int) and number.is_integer() else number
        else:
            coerced[key] = value
    return coerced


def _coerce_day_pricing(day_key: str, value: Any) -> Dict[str, Any]:
    if day_key not in WEEKDAY_SETTINGS_KEYS:
        raise SettingsValidationError(f"tee_time_pricing.{day_key} is not a weekday")
    if not isinstance(value, dict):
        raise SettingsValidationError(f"tee_time_pricing.{day_key} must be an object")
    coerced: Dict[str, Any] = {}
    for key, item in value.items():
        field = f"tee_time_pricing.{day_key}.{key}"
        if key == "is_open":
            coerced[key] = parse_bool_strict(item, field)
        elif key in ("member_price", "non_member_price"):
            coerced[key] = _parse_price(item, field)
        elif key == "closed_reason":
            coerced[key] = str(item or "").strip()
        elif key == "bands":
            coerced[key] = _coerce_bands(f"tee_time_pricing.{day_key}.bands", item)
        elif key == "booking_closes_at":
            # Daily cut-off for golfers' bookings ("" = none).
            coerced[key] = _parse_hhmm(item, field) if str(item or "").strip() else ""
        else:
            coerced[key] = item
    return coerced


BAND_LABEL_MAX_LENGTH = 60
_BAND_KEYS = ("start", "end", "member_price", "non_member_price", "label", "women_only", "last_of_month")


def _parse_hhmm(value: Any, field: str) -> str:
    text = str(value or "").strip() if isinstance(value, str) else ""
    try:
        parsed = datetime.strptime(text, "%H:%M")
    except ValueError:
        raise SettingsValidationError(f"{field} must be a time HH:MM between 00:00 and 23:59")
    return parsed.strftime("%H:%M")


def _coerce_bands(field: str, value: Any) -> list:
    """Validate a weekday's price bands: HH:MM start < end, prices >= 0,
    label <= 60 chars, strict women_only, and no two bands overlapping
    (ends are inclusive, so a band may not start on another's end)."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise SettingsValidationError(f"{field} must be a list")
    bands = []
    for index, band in enumerate(value):
        band_field = f"{field}[{index}]"
        if not isinstance(band, dict):
            raise SettingsValidationError(f"{band_field} must be an object")
        start = _parse_hhmm(band.get("start"), f"{band_field}.start")
        end = _parse_hhmm(band.get("end"), f"{band_field}.end")
        if start >= end:
            raise SettingsValidationError(f"{band_field}.start must be before {band_field}.end")
        label = band.get("label")
        if label is not None and not isinstance(label, str):
            raise SettingsValidationError(f"{band_field}.label must be text")
        label = (label or "").strip()
        if len(label) > BAND_LABEL_MAX_LENGTH:
            raise SettingsValidationError(
                f"{band_field}.label must be {BAND_LABEL_MAX_LENGTH} characters or fewer"
            )
        bands.append(
            {
                "start": start,
                "end": end,
                "member_price": _parse_price(band.get("member_price"), f"{band_field}.member_price"),
                "non_member_price": _parse_price(
                    band.get("non_member_price"), f"{band_field}.non_member_price"
                ),
                "label": label,
                "women_only": parse_bool_strict(band.get("women_only", False), f"{band_field}.women_only"),
                # Only on the last <weekday> of the month (e.g. last Thursday);
                # it may overlap the weekly bands, which it then overrides.
                "last_of_month": parse_bool_strict(band.get("last_of_month", False), f"{band_field}.last_of_month"),
            }
        )
    for group in (False, True):
        ordered = sorted(
            (i for i in range(len(bands)) if bands[i]["last_of_month"] is group),
            key=lambda i: bands[i]["start"],
        )
        for prev, nxt in zip(ordered, ordered[1:]):
            if bands[nxt]["start"] <= bands[prev]["end"]:
                raise SettingsValidationError(
                    f"{field}[{nxt}] overlaps {field}[{prev}]: bands must not overlap"
                )
    return bands


def _normalize_stored_bands(value: Any, default: list) -> list:
    """Bands as stored, leniently: an absent/invalid list falls back to the
    weekday default, and unreadable bands are dropped."""
    if not isinstance(value, list):
        return copy.deepcopy(default)
    try:
        return _coerce_bands("bands", value)
    except SettingsValidationError:
        bands = []
        for band in value:
            try:
                bands.extend(_coerce_bands("bands", [band]))
            except SettingsValidationError:
                continue
        return bands


def is_last_weekday_of_month(day: Any) -> bool:
    """True for the last occurrence of its weekday in the month (a week later is next month)."""
    if isinstance(day, datetime):
        day = day.date()
    if not isinstance(day, date):
        return False
    return (day + timedelta(days=7)).month != day.month


def match_price_band(bands: Any, tee_time_value: Any, tee_date: Any = None) -> Optional[Dict[str, Any]]:
    """The first band with start <= tee time <= end (minute precision), else
    None. On the last <weekday> of the month (tee_date given) a last_of_month
    band wins; on other dates those bands are skipped."""
    if not bands:
        return None
    last_week = is_last_weekday_of_month(tee_date)
    ordered = [b for b in bands if isinstance(b, dict) and b.get("last_of_month")] if last_week else []
    bands = ordered + [b for b in bands if isinstance(b, dict) and not b.get("last_of_month")]
    if isinstance(tee_time_value, datetime):
        tee_time_value = tee_time_value.time()
    if hasattr(tee_time_value, "strftime"):
        hhmm = tee_time_value.strftime("%H:%M")
    else:
        hhmm = str(tee_time_value or "")[:5]
    for band in bands:
        if isinstance(band, dict) and str(band.get("start")) <= hhmm <= str(band.get("end")):
            return band
    return None


_EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}")
_TIME_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def _validate_merged(settings: Dict[str, Any]) -> None:
    """Cross-field rules checked on the full merged bundle before saving."""
    handicap = settings.get("handicap") or {}
    try:
        min_handicap = float(handicap.get("min_handicap"))
        max_handicap = float(handicap.get("max_handicap"))
    except (TypeError, ValueError):
        min_handicap = max_handicap = None
    if min_handicap is not None and min_handicap > max_handicap:
        raise SettingsValidationError(
            "handicap.min_handicap must not be greater than handicap.max_handicap"
        )
    booking = settings.get("booking") or {}
    players = booking.get("max_players_per_tee_time")
    if isinstance(players, (int, float)) and not isinstance(players, bool) and players < 1:
        raise SettingsValidationError("booking.max_players_per_tee_time must be at least 1")
    window = booking.get("booking_window_days")
    if isinstance(window, (int, float)) and not isinstance(window, bool) and window < 0:
        raise SettingsValidationError("booking.booking_window_days must be 0 or more")
    nudge = settings.get("booking_nudge") or {}
    lookahead = nudge.get("lookahead_days")
    if isinstance(lookahead, (int, float)) and not isinstance(lookahead, bool) and not (
        1 <= lookahead <= 60
    ):
        raise SettingsValidationError("booking_nudge.lookahead_days must be between 1 and 60")
    reports = settings.get("reports") or {}
    for key in ("financial", "app_stats"):
        recipients = reports.get(f"{key}_recipients") or []
        if not isinstance(recipients, list):
            raise SettingsValidationError(f"reports.{key}_recipients must be a list of email addresses")
        bad = [r for r in recipients if not _EMAIL_RE.fullmatch(str(r).strip())]
        if bad:
            raise SettingsValidationError(f"Not a valid email address: {', '.join(map(str, bad))}")
        if parse_bool(reports.get(f"{key}_enabled"), False) and not recipients:
            raise SettingsValidationError("Add at least one email address before turning a daily report on")
        if not _TIME_RE.fullmatch(str(reports.get(f"{key}_time") or "07:00")):
            raise SettingsValidationError(f"reports.{key}_time must be HH:MM")
    discount = (settings.get("tee_time_generation") or {}).get("discount_percentage")
    if isinstance(discount, (int, float)) and not isinstance(discount, bool) and not (
        0 <= discount <= 100
    ):
        raise SettingsValidationError(
            "tee_time_generation.discount_percentage must be between 0 and 100"
        )


def _version_of(updated_at: Any) -> Optional[str]:
    if updated_at is None:
        return None
    if isinstance(updated_at, datetime):
        return updated_at.isoformat()
    return str(updated_at)


class SettingsService:

    """
    Service for accessing system-wide settings from the database.
    Settings are cached in Redis for performance.
    """



    def __init__(self, db: Database = database):

        self.db = db

        self.manager = BaseManager(db)

    @staticmethod
    def _normalize_json_object(value: Any) -> Dict[str, Any]:
        normalized = value
        for _ in range(2):
            if not isinstance(normalized, str):
                break
            try:
                normalized = json.loads(normalized)
            except (TypeError, ValueError):
                return {}
        return normalized if isinstance(normalized, dict) else {}



    async def get_system_settings(self, force_refresh: bool = False) -> Dict[str, Any]:

        """
        Get all system settings. Uses Redis cache unless force_refresh is True.
        Falls back to DEFAULT_SETTINGS if database is unavailable.
        """

                         

        if not force_refresh:

            cached = await cache.get(SETTINGS_CACHE_KEY)

            if cached:

                logger.debug("System settings loaded from cache")

                cached_settings = self._normalize_json_object(cached)
                if cached_settings:
                    return cached_settings



                             

        try:
            rows = await self.db.select(
                """
                SELECT setting_value
                FROM settings
                WHERE entity_type = 'system'
                  AND setting_key = 'system_settings'
                  AND entity_id IS NULL
                ORDER BY updated_at DESC, created_at DESC
                LIMIT 1
                """,
                (),
            )

            if rows and rows[0].get("setting_value"):

                settings = self._normalize_json_object(
                    rows[0].get("setting_value", {})
                )

                                                              

                merged = self._merge_with_defaults(settings)

                await cache.set(SETTINGS_CACHE_KEY, merged, expire=SETTINGS_CACHE_TTL)

                logger.debug("System settings loaded from database and cached")

                return merged



        except Exception as e:

            logger.warning(f"Failed to load settings from database: {e}")



                         

        logger.warning("Using default system settings")

        return copy.deepcopy(DEFAULT_SETTINGS)



    def _merge_with_defaults(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge stored settings over defaults so every default key exists.
        Returns a fresh copy (callers mutate the result before saving it, so
        sharing nested dicts with DEFAULT_SETTINGS would corrupt the
        defaults), and keeps stored sections the defaults don't know about,
        so a save never silently drops them.
        """
        merged: Dict[str, Any] = {}
        for category, defaults in DEFAULT_SETTINGS.items():
            if category in settings:
                if isinstance(defaults, dict) and isinstance(settings[category], dict):
                    merged[category] = {**defaults, **settings[category]}
                else:
                    merged[category] = settings[category]
            else:
                merged[category] = defaults
        for category, value in settings.items():
            if category not in merged:
                merged[category] = value
        pricing = merged.get("tee_time_pricing")
        if isinstance(pricing, dict):
            # Days saved before bands existed show (and keep) the default bands.
            pricing = dict(pricing)
            for day_key in WEEKDAY_SETTINGS_KEYS:
                day_value = pricing.get(day_key)
                if isinstance(day_value, dict) and "bands" not in day_value:
                    pricing[day_key] = {
                        **day_value,
                        "bands": DEFAULT_SETTINGS["tee_time_pricing"][day_key]["bands"],
                    }
            merged["tee_time_pricing"] = pricing
        return copy.deepcopy(merged)

    async def _load_stored_settings(self) -> Tuple[Dict[str, Any], Any]:
        """
        Read the stored settings bundle fresh from the database (no cache)
        for a write. Returns (settings merged with defaults, raw updated_at
        or None when no row exists yet). Raises SettingsUnavailableError
        when the read fails -- never falls back to defaults, which would
        then be written over the real settings.
        """
        try:
            rows = await self.db.select(
                """
                SELECT setting_value, updated_at
                FROM settings
                WHERE entity_type = 'system'
                  AND setting_key = 'system_settings'
                  AND entity_id IS NULL
                ORDER BY updated_at DESC, created_at DESC
                LIMIT 1
                """,
                (),
            )
        except Exception as exc:
            raise SettingsUnavailableError(
                f"Unable to read system settings: {exc}"
            ) from exc
        if rows is False or rows is None:
            raise SettingsUnavailableError("Unable to read system settings: no database connection")
        if not rows:
            return copy.deepcopy(DEFAULT_SETTINGS), None
        raw_value = rows[0].get("setting_value")
        stored = self._normalize_json_object(raw_value)
        if not stored and not self._is_empty_json_object(raw_value):
            raise SettingsUnavailableError("Stored system settings are not a JSON object")
        return self._merge_with_defaults(stored), rows[0].get("updated_at")

    @staticmethod
    def _is_empty_json_object(value: Any) -> bool:
        """True for a missing/empty stored value ({} / "{}" / null), as
        opposed to one that exists but isn't a JSON object at all."""
        for _ in range(3):
            if value is None or value == {}:
                return True
            if not isinstance(value, str):
                return False
            if not value.strip():
                return True
            try:
                value = json.loads(value)
            except (TypeError, ValueError):
                return False
        return False

    async def get_system_settings_for_edit(self) -> Dict[str, Any]:
        """Fresh settings plus a `version` token for optimistic concurrency."""
        settings, updated_at = await self._load_stored_settings()
        return {"settings": settings, "version": _version_of(updated_at)}

    async def patch_system_settings(
        self,
        sections: Dict[str, Any],
        expected_version: Any = None,
        check_version: bool = False,
    ) -> Dict[str, Any]:
        """
        Deep-merge `sections` into the stored settings and save. Only the
        submitted keys change -- sections/keys the caller didn't send (per
        golfer fee overrides, cronjobs, deeplinks, ...) are kept as stored.

        When `check_version` is set, `expected_version` must equal the
        stored version (None = "no row yet"), else SettingsConflictError.
        """
        if not isinstance(sections, dict) or not sections:
            raise SettingsValidationError("No settings sections submitted")
        coerced: Dict[str, Any] = {}
        for section, values in sections.items():
            if section not in DEFAULT_SETTINGS:
                raise SettingsValidationError(f"Unknown settings section: {section}")
            if not isinstance(values, dict):
                raise SettingsValidationError(f"{section} must be an object")
            coerced[section] = _coerce_section(section, values)

        current, updated_at = await self._load_stored_settings()
        if check_version and _version_of(updated_at) != (
            str(expected_version) if expected_version is not None else None
        ):
            raise SettingsConflictError(
                "System settings were changed by someone else. Reload and try again."
            )

        merged = deep_merge(current, coerced)
        _validate_merged(merged)
        new_updated_at = await self._upsert_system_settings(
            merged,
            expected_updated_at=updated_at,
            check_version=check_version,
        )
        return {"settings": merged, "version": _version_of(new_updated_at)}

    async def invalidate_cache(self) -> bool:

        """
        Invalidate the settings cache.
        """

        return await cache.delete(SETTINGS_CACHE_KEY)

    async def _upsert_system_settings(
        self,
        settings: Dict[str, Any],
        expected_updated_at: Any = None,
        check_version: bool = False,
    ) -> Any:
        """
        Write the full settings bundle and invalidate the cache. With
        `check_version`, the UPDATE only applies while the row still has
        `expected_updated_at` (compare-and-swap), and a row appearing since
        the caller saw none is also a conflict. Returns the new updated_at
        when the database reports it.
        """
        existing = await self.db.select(
            """
            SELECT id
            FROM settings
            WHERE entity_type = 'system'
              AND entity_id IS NULL
              AND setting_key = 'system_settings'
            LIMIT 1
            """,
            (),
        )
        payload = json.dumps(settings)
        result: Any = None
        if existing:
            if check_version and expected_updated_at is None:
                raise SettingsConflictError(
                    "System settings were created by someone else. Reload and try again."
                )
            if check_version:
                result = await self.db.commit(
                    """
                    UPDATE settings
                    SET setting_value = $1::jsonb,
                        category = 'general',
                        description = 'System-wide settings bundle',
                        is_public = true,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE entity_type = 'system'
                      AND entity_id IS NULL
                      AND setting_key = 'system_settings'
                      AND updated_at = $2
                    RETURNING updated_at
                    """,
                    (payload, expected_updated_at),
                )
                if not result:
                    raise SettingsConflictError(
                        "System settings were changed by someone else. Reload and try again."
                    )
            else:
                await self.db.commit(
                    """
                    UPDATE settings
                    SET setting_value = $1::jsonb,
                        category = 'general',
                        description = 'System-wide settings bundle',
                        is_public = true,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE entity_type = 'system'
                      AND entity_id IS NULL
                      AND setting_key = 'system_settings'
                    """,
                    (payload,),
                )
        else:
            if check_version and expected_updated_at is not None:
                raise SettingsConflictError(
                    "System settings were removed by someone else. Reload and try again."
                )
            result = await self.db.commit(
                """
                INSERT INTO settings (
                    entity_type,
                    entity_id,
                    category,
                    setting_key,
                    setting_value,
                    description,
                    is_public
                )
                VALUES (
                    'system',
                    NULL,
                    'general',
                    'system_settings',
                    $1::jsonb,
                    'System-wide settings bundle',
                    true
                )
                RETURNING updated_at
                """,
                (payload,),
            )
        await self.invalidate_cache()
        if isinstance(result, list):
            result = result[0] if result else None
        return result.get("updated_at") if isinstance(result, dict) else None

    async def set_payment_green_fee_override(
        self, account_id: str, amount: Optional[float]
    ) -> Dict[str, Any]:
        if not account_id:
            raise ValueError("account_id is required")

        settings, _ = await self._load_stored_settings()
        payment_settings = settings.get("payment", {})
        if not isinstance(payment_settings, dict):
            payment_settings = {}

        overrides = payment_settings.get("green_fee_account_overrides", {})
        if not isinstance(overrides, dict):
            overrides = {}

        if amount is None:
            overrides.pop(str(account_id), None)
        else:
            amount_value = float(amount)
            if amount_value <= 0:
                overrides.pop(str(account_id), None)
            else:
                overrides[str(account_id)] = amount_value

        payment_settings["green_fee_account_overrides"] = overrides
        settings["payment"] = payment_settings
        await self._upsert_system_settings(settings)
        return payment_settings

    async def get_payment_green_fee_override(
        self, account_id: str
    ) -> Optional[float]:
        if not account_id:
            return None

        payment_settings = await self.get_payment_settings()
        overrides = payment_settings.get("green_fee_account_overrides", {})
        if not isinstance(overrides, dict):
            return None

        value = overrides.get(str(account_id))
        if value is None:
            return None
        try:
            amount = float(value)
        except (TypeError, ValueError):
            return None
        return amount if amount > 0 else None

    async def set_payment_tee_time_override(
        self, account_id: str, amount: Optional[float]
    ) -> Dict[str, Any]:
        if not account_id:
            raise ValueError("account_id is required")

        settings, _ = await self._load_stored_settings()
        payment_settings = settings.get("payment", {})
        if not isinstance(payment_settings, dict):
            payment_settings = {}

        overrides = payment_settings.get("tee_time_account_overrides", {})
        if not isinstance(overrides, dict):
            overrides = {}

        if amount is None:
            overrides.pop(str(account_id), None)
        else:
            amount_value = float(amount)
            if amount_value <= 0:
                overrides.pop(str(account_id), None)
            else:
                overrides[str(account_id)] = amount_value

        payment_settings["tee_time_account_overrides"] = overrides
        settings["payment"] = payment_settings
        await self._upsert_system_settings(settings)
        return payment_settings

    async def get_payment_tee_time_override(
        self, account_id: str
    ) -> Optional[float]:
        if not account_id:
            return None

        payment_settings = await self.get_payment_settings()
        overrides = payment_settings.get("tee_time_account_overrides", {})
        if not isinstance(overrides, dict):
            return None

        value = overrides.get(str(account_id))
        if value is None:
            return None
        try:
            amount = float(value)
        except (TypeError, ValueError):
            return None
        return amount if amount > 0 else None

    async def set_system_logo_url_if_empty(self, logo_url: str) -> None:
        """
        Set system app_logo_url when currently empty or still set to an internal/local URL.
        """
        if not logo_url:
            return
        settings, _ = await self._load_stored_settings()
        general = settings.get("general", {})
        if not isinstance(general, dict):
            general = {}

        current_logo_url = str(general.get("app_logo_url") or "").strip()
        if current_logo_url and not any(
            marker in current_logo_url.lower()
            for marker in ("localhost", "127.0.0.1", "://minio", "://s3")
        ):
            return

        general["app_logo_url"] = logo_url
        settings["general"] = general
        await self._upsert_system_settings(settings)

    async def set_system_website_link_if_empty(self, website_link: str) -> None:
        """
        Set system website_link only when currently empty.
        """
        if not website_link:
            return
        settings, _ = await self._load_stored_settings()
        general = settings.get("general", {})
        if not isinstance(general, dict):
            general = {}

        current_website_link = str(general.get("website_link") or "").strip()
        if current_website_link:
            return

        general["website_link"] = website_link
        settings["general"] = general
        await self._upsert_system_settings(settings)



                                               



    async def get_general_settings(self) -> Dict[str, Any]:

        """Get general settings."""

        settings = await self.get_system_settings()

        return settings.get("general", DEFAULT_SETTINGS["general"])



    async def get_booking_settings(self) -> Dict[str, Any]:

        """Get booking settings."""

        settings = await self.get_system_settings()

        return settings.get("booking", DEFAULT_SETTINGS["booking"])

    async def set_booking_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Persist updates to the booking settings bundle and invalidate the cache."""
        settings, _ = await self._load_stored_settings()
        booking_settings = settings.get("booking", {})
        if not isinstance(booking_settings, dict):
            booking_settings = {}
        booking_settings.update(updates)
        settings["booking"] = booking_settings
        await self._upsert_system_settings(settings)
        return booking_settings



    async def get_handicap_settings(self) -> Dict[str, Any]:

        """Get handicap settings."""

        settings = await self.get_system_settings()

        return settings.get("handicap", DEFAULT_SETTINGS["handicap"])



    async def get_payment_settings(self) -> Dict[str, Any]:

        """Get payment settings."""

        settings = await self.get_system_settings()

        return settings.get("payment", DEFAULT_SETTINGS["payment"])



    async def get_notification_settings(self) -> Dict[str, Any]:

        """Get notification settings."""

        settings = await self.get_system_settings()

        return settings.get("notification", DEFAULT_SETTINGS["notification"])



    async def get_payment_notification_emails(self) -> list:

        """Get list of admin emails to notify on payment confirmations."""

        notification = await self.get_notification_settings()

        emails = notification.get("payment_notification_emails", [])

        if isinstance(emails, str):

            # Handle comma-separated string input

            emails = [e.strip() for e in emails.split(",") if e.strip()]

        if not isinstance(emails, list):

            emails = []

        return emails



    async def get_user_notification_settings(self, user_id: str) -> Dict[str, Any]:

        """
        Get notification settings for a specific user.
        Falls back to system-wide settings if user-specific ones don't exist.
        """

        try:

            record = await self.manager.get_data(

                "settings",

                filters={

                    "entity_type": "user",

                    "entity_id": user_id,

                    "setting_key": "notification_settings",

                },

            )



            if record and record.get("setting_value"):

                user_settings = self._normalize_json_object(
                    record.get("setting_value", {})
                )

                system_settings = await self.get_notification_settings()

                return {**system_settings, **user_settings}



        except Exception as e:

            logger.warning(f"Failed to load settings for user {user_id}: {e}")



        return await self.get_notification_settings()



    async def get_upload_settings(self) -> Dict[str, Any]:

        """Get upload settings."""

        settings = await self.get_system_settings()

        return settings.get("uploads", DEFAULT_SETTINGS["uploads"])



    async def get_security_settings(self) -> Dict[str, Any]:

        """Get security settings."""

        settings = await self.get_system_settings()

        return settings.get("security", DEFAULT_SETTINGS["security"])



    async def get_tee_time_generation_settings(self) -> Dict[str, Any]:

        """Get tee time generation settings."""

        settings = await self.get_system_settings()

        return settings.get("tee_time_generation", DEFAULT_SETTINGS["tee_time_generation"])

    async def get_cronjob_settings(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Get cronjob feature-toggle settings."""
        settings = await self.get_system_settings(force_refresh=force_refresh)
        return settings.get("cronjobs", DEFAULT_SETTINGS["cronjobs"])

    async def is_cronjob_enabled(self, key: str, default: bool = True, force_refresh: bool = False) -> bool:
        """Check if a cronjob toggle key is enabled."""
        cronjobs = await self.get_cronjob_settings(force_refresh=force_refresh)
        value = cronjobs.get(key, default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "on"}
        return bool(value)

    async def get_reports_settings(self) -> Dict[str, Any]:
        """Daily report emails, defaults filled in, recipients cleaned."""
        settings = await self.get_system_settings()
        stored = settings.get("reports")
        stored = stored if isinstance(stored, dict) else {}
        defaults = DEFAULT_SETTINGS["reports"]
        out: Dict[str, Any] = {}
        for key in ("financial", "app_stats"):
            recipients = stored.get(f"{key}_recipients") or []
            time_value = str(stored.get(f"{key}_time") or defaults[f"{key}_time"]).strip()[:5]
            out[f"{key}_enabled"] = parse_bool(stored.get(f"{key}_enabled"), defaults[f"{key}_enabled"])
            out[f"{key}_recipients"] = [
                str(r).strip().lower() for r in (recipients if isinstance(recipients, list) else [])
                if _EMAIL_RE.fullmatch(str(r).strip())
            ]
            out[f"{key}_time"] = time_value if _TIME_RE.fullmatch(time_value) else defaults[f"{key}_time"]
        return out

    async def get_booking_nudge_settings(self) -> Dict[str, Any]:
        """Club-wide booking nudge policy, defaults filled in."""
        settings = await self.get_system_settings()
        stored = settings.get("booking_nudge")
        stored = stored if isinstance(stored, dict) else {}
        defaults = DEFAULT_SETTINGS["booking_nudge"]
        default_time = str(stored.get("default_time") or defaults["default_time"]).strip()[:5]
        try:
            hours, minutes = (int(x) for x in default_time.split(":"))
            if not (0 <= hours < 24 and 0 <= minutes < 60):
                raise ValueError
            default_time = f"{hours:02d}:{minutes:02d}"
        except ValueError:
            default_time = defaults["default_time"]
        try:
            lookahead = int(stored.get("lookahead_days") or defaults["lookahead_days"])
        except (TypeError, ValueError):
            lookahead = defaults["lookahead_days"]
        enabled = stored.get("enabled_globally")
        return {
            "enabled_globally": parse_bool(enabled, defaults["enabled_globally"]),
            "default_time": default_time,
            "lookahead_days": max(1, min(lookahead, 60)),
        }

    async def get_app_update_settings(self) -> Dict[str, Any]:
        """Mobile app update policy, with defaults filled in for unset keys."""
        settings = await self.get_system_settings()
        stored = settings.get("app_update")
        defaults = DEFAULT_SETTINGS["app_update"]
        stored = stored if isinstance(stored, dict) else {}
        merged = {}
        for key, default in defaults.items():
            value = stored.get(key)
            if isinstance(default, bool):
                merged[key] = parse_bool(value, default)
            else:
                merged[key] = str(value).strip() if value else default
        return merged

    async def get_tee_time_day_pricing(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Get the per-weekday tee time open/closed status and pricing."""
        settings = await self.get_system_settings(force_refresh=force_refresh)
        return self._day_pricing_from(settings)

    @staticmethod
    def _day_pricing_from(settings: Dict[str, Any]) -> Dict[str, Any]:
        stored = settings.get("tee_time_pricing", {})
        defaults = DEFAULT_SETTINGS["tee_time_pricing"]
        merged = {}
        for day_key in WEEKDAY_SETTINGS_KEYS:
            day_default = defaults[day_key]
            day_value = stored.get(day_key) if isinstance(stored, dict) else None
            if not isinstance(day_value, dict):
                merged[day_key] = dict(day_default)
                continue
            merged[day_key] = {
                "is_open": parse_bool(day_value.get("is_open"), day_default["is_open"]),
                "member_price": float(day_value.get("member_price", day_default["member_price"])),
                "non_member_price": float(
                    day_value.get("non_member_price", day_default["non_member_price"])
                ),
                "closed_reason": str(
                    day_value.get("closed_reason") or day_default["closed_reason"]
                ).strip(),
                "bands": _normalize_stored_bands(day_value.get("bands"), day_default["bands"]),
                "booking_closes_at": str(day_value.get("booking_closes_at") or "").strip()[:5],
            }
        return merged

    async def get_tee_time_closure(self, day: Any) -> Optional[str]:
        """
        The closed reason (e.g. "Course maintenance") if `day` (a date) falls
        on a weekday the course is closed, else None.
        """
        day_pricing = await self.get_tee_time_day_pricing()
        day_settings = day_pricing[WEEKDAY_SETTINGS_KEYS[day.weekday()]]
        if day_settings["is_open"]:
            return None
        return day_settings["closed_reason"] or DEFAULT_CLOSED_REASON

    async def set_tee_time_day_pricing(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Persist the per-weekday tee time open/closed status and pricing."""
        # Validate everything before reading/writing: strict booleans
        # ("false" is False) and non-negative prices.
        validated = {
            day_key: _coerce_day_pricing(day_key, updates[day_key])
            for day_key in WEEKDAY_SETTINGS_KEYS
            if isinstance(updates.get(day_key), dict)
        }
        settings, _ = await self._load_stored_settings()
        current = self._day_pricing_from(settings)
        for day_key, incoming in validated.items():
            current[day_key] = {
                "is_open": incoming.get("is_open", current[day_key]["is_open"]),
                "member_price": incoming.get("member_price", current[day_key]["member_price"]),
                "non_member_price": incoming.get(
                    "non_member_price", current[day_key]["non_member_price"]
                ),
                "closed_reason": (
                    incoming.get("closed_reason") or current[day_key]["closed_reason"]
                ),
                "bands": incoming.get("bands", current[day_key]["bands"]),
            }
        settings["tee_time_pricing"] = current
        await self._upsert_system_settings(settings)
        return current



                                              



    async def is_registration_enabled(self) -> bool:

        """Check if user registration is enabled."""

        general = await self.get_general_settings()

        return parse_bool(general.get("registration_enabled"), True)



    async def get_app_name(self) -> str:

        """Get the application name."""

        general = await self.get_general_settings()

        return general.get("app_name", "TYB Golf")



    async def get_support_email(self) -> str:

        """Get the support email address."""

        return (await self.get_support_contacts())["email"]

    async def get_feature_flags(self) -> list:
        """Every configured feature flag (evaluated server-side; never sent
        to clients as is, since they name the players a flag targets)."""
        settings = await self.get_system_settings()
        section = settings.get("feature_flags")
        flags = section.get("flags") if isinstance(section, dict) else None
        return [flag for flag in flags or [] if isinstance(flag, dict) and flag.get("key")]

    async def get_support_contacts(self) -> Dict[str, str]:
        """Club contact details for golfers: {email, phone, whatsapp}, each
        "" when unset. Email falls back to the older general.support_email."""
        settings = await self.get_system_settings()
        support = settings.get("support") if isinstance(settings.get("support"), dict) else {}
        general = settings.get("general") if isinstance(settings.get("general"), dict) else {}

        def text(value: Any) -> str:
            return value.strip() if isinstance(value, str) else ""

        return {
            "email": text(support.get("email")) or text(general.get("support_email")),
            "phone": text(support.get("phone")),
            "whatsapp": text(support.get("whatsapp")),
        }



    async def get_google_play_link(self) -> str:

        """Get the Google Play Store link."""

        general = await self.get_general_settings()

        return general.get("google_play_link", "https://play.google.com/store/apps/details?id=com.tyb.igcc&hl=en")



    async def get_website_link(self) -> str:

        """Get the website link."""

        general = await self.get_general_settings()

        return general.get("website_link", "https://api.tybigrcc.ng")

    async def get_app_logo_url(self) -> str:

        """Get the app logo URL."""

        general = await self.get_general_settings()

        return general.get("app_logo_url", "")



    async def get_password_min_length(self) -> int:

        """Get the minimum password length."""

        security = await self.get_security_settings()

        return security.get("password_min_length", 8)



    async def get_max_upload_size_mb(self) -> int:

        """Get the maximum file upload size in MB."""

        uploads = await self.get_upload_settings()

        return uploads.get("max_file_upload_size_mb", 10)



    async def get_allowed_file_types(self) -> list:

        """Get the list of allowed file types for uploads."""

        uploads = await self.get_upload_settings()

        return uploads.get("allowed_file_types", ["jpg", "jpeg", "png", "pdf"])





                    

settings_service = SettingsService()
