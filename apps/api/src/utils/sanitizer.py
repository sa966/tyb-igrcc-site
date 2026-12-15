import os
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from oguild.log import Logger

logger = Logger("sanitizer").get_logger()


def get_local_datetime() -> datetime:
    """
    Get current datetime in local timezone using TZ environment variable.
    Falls back to UTC if TZ is not set or invalid.
    """
    tz_name = os.getenv("TZ", "UTC")
    try:
        local_tz = ZoneInfo(tz_name)
        return datetime.now(timezone.utc).astimezone(local_tz)
    except Exception:
        return datetime.now(timezone.utc)


def parse_datetime(dt_str: str):
    """
    Parse datetime string and return appropriate object (datetime, date, or time).
    """
    try:
        # Handle time-only strings (HH:MM:SS or HH:MM)
        if ":" in dt_str and "T" not in dt_str and "-" not in dt_str:
            if len(dt_str.split(":")) == 3:
                return datetime.strptime(dt_str, "%H:%M:%S").time()
            elif len(dt_str.split(":")) == 2:
                return datetime.strptime(dt_str, "%H:%M").time()
            else:
                # Try AM/PM format
                return datetime.strptime(dt_str, "%I:%M %p").time()

        # Handle date-only strings (YYYY-MM-DD)
        elif "-" in dt_str and "T" not in dt_str and ":" not in dt_str:
            return datetime.strptime(dt_str, "%Y-%m-%d").date()

        # Handle datetime strings with timezone
        elif "T" in dt_str and (
            "+" in dt_str or "Z" in dt_str or "-" in dt_str[-6:]
        ):
            return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))

        # Handle naive datetime strings
        elif "T" in dt_str:
            return datetime.fromisoformat(dt_str)

        else:
            return datetime.strptime(dt_str, "%Y-%m-%d").date()

    except ValueError:
        try:
            return datetime.fromisoformat(f"2000-01-01T{dt_str}")
        except ValueError:
            raise ValueError(f"Unable to parse datetime string: {dt_str}")


def normalize_booleans(data):
    """
    Recursively convert string 'true'/'false' to boolean True/False.
    Works on nested dicts and lists.
    """

    try:
        if isinstance(data, dict):
            return {k: normalize_booleans(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [normalize_booleans(item) for item in data]
        elif isinstance(data, str):
            lowered = data.lower()
            if lowered == "true":
                return True
            elif lowered == "false":
                return False
            else:
                return data
        else:
            return data
    except Exception as e:
        return data


def clean_metadata(meta: dict) -> dict:
    clean = {}
    for k, v in (meta or {}).items():
        if v is None:
            continue
        v_str = str(v)
        if v_str.lower() in ["none", "", "null", "[]"]:
            continue
        clean[k] = v_str
    return clean


def parse_csv_string(
    csv_str: str, lower: bool = False, unique: bool = True
) -> list:
    """
    Parse a comma-separated string into a list of cleaned-up strings.
    """
    if not csv_str or not isinstance(csv_str, str):
        return []

    items = [
        item.strip().lower() if lower else item.strip()
        for item in csv_str.split(",")
        if item.strip()
    ]

    if unique:
        # Maintain order while keeping unique items
        return list(dict.fromkeys(items))

    return items
