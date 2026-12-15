"""
The one definition of "is this account a member on this date".

A membership row counts when ALL of these hold:
    status in ACTIVE_STATUSES  AND  start_date <= D  AND  end_date >= D
where D is the club's local date (Africa/Lagos by default) or the event's own
date when the check is about an event (a round, tee time, tournament day).

Everything that needs to know whether someone is a member should go through
`is_active_member` / `get_active_membership` (or embed
`active_membership_sql`) instead of writing its own status/end_date check, so
pricing, tee-time access, login flags and reminders all agree.
"""
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional, Union
from zoneinfo import ZoneInfo

from decouple import config

from src import logger

# 'new' and 'paid' are the club register's marks for a paid-up year (joined /
# renewed); imported rows keep them so the members list still prints them.
ACTIVE_STATUSES = ("active", "new", "paid")
ACTIVE_STATUSES_SQL = "('active', 'new', 'paid')"

CLUB_TIMEZONE = config("CLUB_TIMEZONE", default="Africa/Lagos")
EXPIRY_SWEEP_JOB = "membership_expiry_sweep"


def club_today(now: Optional[datetime] = None) -> date:
    """Today's date at the club (Lagos), regardless of server TZ."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        return now.astimezone(ZoneInfo(CLUB_TIMEZONE)).date()
    except Exception:
        return now.astimezone(timezone.utc).date()


def _as_date(value: Union[date, datetime, str, None]) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            try:
                return value.astimezone(ZoneInfo(CLUB_TIMEZONE)).date()
            except Exception:
                return value.date()
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def active_membership_sql(alias: str = "am", date_param: str = "$2") -> str:
    """SQL predicate for an active-on-date membership row.

    `date_param` is the placeholder (or SQL expression) holding the date D.
    """
    return (
        f"LOWER(COALESCE({alias}.status, '')) IN {ACTIVE_STATUSES_SQL} "
        f"AND {alias}.start_date <= {date_param}::date "
        f"AND {alias}.end_date >= {date_param}::date"
    )


def membership_row_is_active(
    row: Optional[Dict[str, Any]], on_date: Union[date, datetime, str, None] = None
) -> bool:
    """Pure-python version of the predicate, for rows already loaded."""
    if not row:
        return False
    if str(row.get("status") or "").strip().lower() not in ACTIVE_STATUSES:
        return False
    d = _as_date(on_date) or club_today()
    start = _as_date(row.get("start_date"))
    end = _as_date(row.get("end_date"))
    if start is None or end is None:
        return False
    return start <= d <= end


async def get_active_membership(
    db, account_id: str, on_date: Union[date, datetime, str, None] = None
) -> Optional[Dict[str, Any]]:
    """The account's membership row that is active on `on_date` (latest
    ending first), or None."""
    if not account_id:
        return None
    d = _as_date(on_date) or club_today()
    rows = await db.select(
        f"""
        SELECT am.*
        FROM account_memberships am
        WHERE am.account_id = $1
          AND {active_membership_sql('am', '$2')}
        ORDER BY am.end_date DESC, am.created_at DESC
        LIMIT 1
        """,
        (str(account_id), d),
    )
    return dict(rows[0]) if rows else None


async def is_active_member(
    db, account_id: str, on_date: Union[date, datetime, str, None] = None
) -> bool:
    return bool(await get_active_membership(db, account_id, on_date))


async def claim_daily_job(db, job_name: str, run_date: Optional[date] = None) -> bool:
    """Claim `job_name` for `run_date` in the DB. Exactly one caller (across
    all uvicorn workers / hosts) gets True per job per day."""
    run_date = run_date or club_today()
    rows = await db.select(
        """
        INSERT INTO scheduled_job_runs (job_name, run_date)
        VALUES ($1, $2)
        ON CONFLICT (job_name, run_date) DO NOTHING
        RETURNING job_name
        """,
        (job_name, run_date),
    )
    return bool(rows)


async def claim_once(db, job_name: str, run_key: str) -> bool:
    """Claim an arbitrary one-off unit of work (e.g. one reminder)."""
    rows = await db.select(
        """
        INSERT INTO scheduled_job_runs (job_name, run_key)
        VALUES ($1, $2)
        ON CONFLICT (job_name, run_key) DO NOTHING
        RETURNING job_name
        """,
        (job_name, run_key),
    )
    return bool(rows)


async def expire_lapsed_memberships(db, today: Optional[date] = None) -> int:
    """Flip active rows whose end_date has passed to 'expired'. Idempotent."""
    today = today or club_today()
    rows = await db.select(
        """
        UPDATE account_memberships
        SET status = 'expired', updated_at = CURRENT_TIMESTAMP
        WHERE LOWER(COALESCE(status, '')) = 'active'
          AND end_date < $1::date
        RETURNING id
        """,
        (today,),
    )
    return len(rows) if rows else 0


async def run_daily_expiry_sweep(db, today: Optional[date] = None) -> Dict[str, Any]:
    """Once-per-day (DB-claimed) expiry sweep; safe to call from every worker."""
    today = today or club_today()
    if not await claim_daily_job(db, EXPIRY_SWEEP_JOB, today):
        return {"claimed": False, "expired": 0, "date": str(today)}
    expired = await expire_lapsed_memberships(db, today)
    abandoned = await remove_abandoned_checkouts(db, today)
    logger.info(f"membership expiry sweep {today}: expired {expired}, removed {abandoned} abandoned checkouts")
    return {"claimed": True, "expired": expired, "abandoned": abandoned, "date": str(today)}


async def remove_abandoned_checkouts(db, today: Optional[date] = None) -> int:
    """Delete pending (unpaid) checkout rows older than a week whose payment
    never completed. They were never memberships; leaving them makes people
    look like members in lists."""
    from src.modules.membership.period import ABANDONED_CHECKOUT_DAYS
    from src.services.payment import PAYMENT_SUCCESS_STATUSES

    today = today or club_today()
    rows = await db.select(
        """
        DELETE FROM account_memberships m
        WHERE LOWER(COALESCE(m.status, '')) = 'pending'
          AND m.created_at < ($1::date - make_interval(days => $2))
          AND NOT EXISTS (
              SELECT 1 FROM payments p
              WHERE p.id = m.payment_id AND LOWER(COALESCE(p.status, '')) = ANY($3::text[])
          )
        RETURNING m.id
        """,
        (today, ABANDONED_CHECKOUT_DAYS, sorted(PAYMENT_SUCCESS_STATUSES)),
    )
    return len(rows) if rows else 0
