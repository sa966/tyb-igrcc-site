"""
Membership periods and the permanent membership number.

Club rules (client-approved):

* A membership covers one calendar year: 1 January - 31 December. Someone
  joining mid-year is covered from the day the payment is confirmed until
  31 December of that year.
* Paying for a year always creates a NEW `account_memberships` row; earlier
  rows are history and are never rewritten.
* Renewal for next year opens on 1 November. A renewal row starts on
  1 January of the next year.
* Joining from 1 November: a new member (no active row covering this year's
  remaining days) whose payment is confirmed on/after 1 Nov is covered for the
  rest of this year AND all of next year. Stored as two linked rows (same
  payment_id): [activation date - 31 Dec] and [1 Jan - 31 Dec next year], so
  the one-row-per-calendar-year invariant still holds.
* A confirmed payment for a year that is already covered (e.g. a double
  checkout) is never moved to another year: activation raises
  MembershipYearAlreadyCovered and the caller refunds it to the payer's wallet.
* Apple in-app subscriptions are no longer sold. Legacy ones still renew:
  Apple's expiry is kept only in apple_expires_at, and each renewal extends
  cover to the next calendar year not yet covered (see apple_renewal_period).
* A person can never hold two active rows whose periods overlap, whatever the
  plan.
* The period is fixed when the payment is confirmed (activation), not when the
  subscription is started.
* Each person has one membership number for life, stored on
  `accounts.membership_number`. `account_memberships.membership_number` is a
  copy of it, kept for older readers (a DB trigger also enforces this on
  insert; see migrations/20261011120000.sql).
"""
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from oguild.response import Error

from src import logger
from src.core.database import current_connection

from .active import ACTIVE_STATUSES, ACTIVE_STATUSES_SQL, _as_date, club_today

RENEWAL_OPENS_MONTH = 11
RENEWAL_OPENS_DAY = 1
# How far ahead a legacy Apple renewal may push cover (see apple_renewal_period).
APPLE_RENEWAL_HORIZON_YEARS = 5

class MembershipYearAlreadyCovered(Exception):
    """A confirmed payment would cover a year the person already holds an
    active membership for. The payment must be refunded, not re-targeted."""

    def __init__(self, year: int, covering_ids: Optional[List[str]] = None):
        self.year = year
        self.covering_ids = covering_ids or []
        super().__init__(f"An active membership already covers {year}")


# Statuses whose rows still count as "this person held that year" when the
# year is over. Other statuses (paid/new/unpaid/cancelled...) are imported
# register markers and are shown as-is.
_LAPSING_STATUSES = {"active", "expired"}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def renewal_opens_on(year: int) -> date:
    """The day renewal for `year + 1` opens."""
    return date(year, RENEWAL_OPENS_MONTH, RENEWAL_OPENS_DAY)


def _long_date(d: date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def renewal_window_open(today: date) -> bool:
    return today >= renewal_opens_on(today.year)


def calendar_period(year: int, joined_on: Optional[date] = None) -> Tuple[date, date]:
    """(start, end) of the membership that covers `year`.

    Starts 1 Jan, or on `joined_on` when that falls inside the year (joining
    mid-year). Always ends 31 Dec.
    """
    start = date(year, 1, 1)
    end = date(year, 12, 31)
    if joined_on is not None and start < joined_on <= end:
        start = joined_on
    return start, end


def periods_overlap(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return a_start <= b_end and b_start <= a_end


def _is_active_row(row: Dict[str, Any]) -> bool:
    return str(row.get("status") or "").strip().lower() in ACTIVE_STATUSES


def overlapping_active_rows(
    rows: Iterable[Dict[str, Any]],
    start: date,
    end: date,
    exclude_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    out = []
    for row in rows or []:
        if exclude_id is not None and str(row.get("id")) == str(exclude_id):
            continue
        if not _is_active_row(row):
            continue
        r_start = _as_date(row.get("start_date"))
        r_end = _as_date(row.get("end_date"))
        if r_start is None or r_end is None:
            continue
        if periods_overlap(start, end, r_start, r_end):
            out.append(row)
    return out


def resolve_coverage_year(
    today: date,
    active_rows: Iterable[Dict[str, Any]],
    requested_year: Optional[int] = None,
) -> int:
    """Which calendar year a new subscription pays for.

    Default: this year, unless the person is already covered for it, in which
    case next year - but only once renewal has opened (1 Nov). An explicit
    `requested_year` may be this year, or next year from 1 Nov.
    """
    rows = list(active_rows or [])
    this_year = today.year
    next_year = this_year + 1
    window_open = renewal_window_open(today)

    def _free(year: int) -> bool:
        start, end = calendar_period(year, today)
        return not overlapping_active_rows(rows, start, end)

    if requested_year is not None:
        try:
            requested_year = int(requested_year)
        except (TypeError, ValueError):
            raise Error("year must be a calendar year, e.g. 2027", 400)
        if requested_year == this_year:
            pass
        elif requested_year == next_year:
            if not window_open:
                raise Error(
                    f"Renewal for {next_year} opens on "
                    f"{_long_date(renewal_opens_on(this_year))}.",
                    400,
                )
        else:
            raise Error(
                f"Membership can only be bought for {this_year}"
                + (f" or {next_year}" if window_open else ""),
                400,
            )
        if not _free(requested_year):
            raise Error(
                f"An active membership already covers {requested_year}.", 400
            )
        return requested_year

    if _free(this_year):
        return this_year
    if not window_open:
        raise Error(
            "Active membership exists. Renewal for "
            f"{next_year} opens on "
            f"{_long_date(renewal_opens_on(this_year))}.",
            400,
        )
    if _free(next_year):
        return next_year
    raise Error(
        f"Your membership is already renewed for {next_year}.", 400
    )


def _booked_in_advance(pending_row: Dict[str, Any], activation_date: date) -> bool:
    booked_start = _as_date(pending_row.get("start_date")) or activation_date
    return booked_start == date(booked_start.year, 1, 1) and (
        booked_start.year >= activation_date.year
    )


def activation_period(
    pending_row: Dict[str, Any],
    activation_date: date,
    other_active_rows: Iterable[Dict[str, Any]],
) -> Tuple[date, date]:
    """The real period for a row whose payment has just been confirmed.

    The covered year is the year the pending row was booked for (never in the
    past). A year booked in advance (a renewal, booked as starting 1 Jan)
    starts on 1 Jan; otherwise the member is covered from the activation date.

    If another active row already covers that year (e.g. two checkouts both
    paid), raises MembershipYearAlreadyCovered: the duplicate payment is
    refunded by the caller, never silently moved to a later year.
    """
    rows = list(other_active_rows or [])
    booked_start = _as_date(pending_row.get("start_date")) or activation_date
    year = max(booked_start.year, activation_date.year)
    if year == activation_date.year and not _booked_in_advance(pending_row, activation_date):
        start, end = calendar_period(year, activation_date)
    else:
        start, end = calendar_period(year)
    clashes = overlapping_active_rows(rows, start, end, exclude_id=pending_row.get("id"))
    if clashes:
        raise MembershipYearAlreadyCovered(
            year, [str(r.get("id")) for r in clashes if r.get("id") is not None]
        )
    return start, end


def join_bonus_period(
    pending_row: Dict[str, Any],
    activation_date: date,
    other_active_rows: Iterable[Dict[str, Any]],
) -> Optional[Tuple[date, date]]:
    """Next year's period granted to a NEW member whose payment is confirmed
    on/after 1 November (they pay once and are covered for the rest of this
    year plus all of next year). None for renewals (booked for 1 Jan), for
    activations before 1 Nov, or when next year is already covered."""
    if _booked_in_advance(pending_row, activation_date):
        return None
    booked_start = _as_date(pending_row.get("start_date")) or activation_date
    if max(booked_start.year, activation_date.year) != activation_date.year:
        return None
    if not renewal_window_open(activation_date):
        return None
    rows = list(other_active_rows or [])
    this_start, this_end = calendar_period(activation_date.year, activation_date)
    if overlapping_active_rows(rows, this_start, this_end, exclude_id=pending_row.get("id")):
        return None  # already a member this year: not a new joiner
    start, end = calendar_period(activation_date.year + 1)
    if overlapping_active_rows(rows, start, end, exclude_id=pending_row.get("id")):
        return None
    return start, end


def apple_renewal_period(
    renewal_date: date, active_rows: Iterable[Dict[str, Any]]
) -> Optional[Tuple[date, date]]:
    """Calendar-year period a legacy Apple auto-renewal on `renewal_date`
    pays for.

    Apple subscriptions are no longer sold; the ones already running keep
    renewing on Apple's own anniversary, which rarely lines up with 1 Jan.
    Every renewal Apple charges extends cover to the NEXT calendar year the
    member is not yet covered for (the renewal's own year if it is free,
    otherwise the following one, and so on) -- regardless of whether the
    1-November renewal window is open, because the member has already paid.
    The row starts on 1 Jan (a continuing member). None only when no free
    year is found within a sane horizon."""
    rows = list(active_rows or [])
    year = renewal_date.year
    for candidate in range(year, year + APPLE_RENEWAL_HORIZON_YEARS + 1):
        start, end = calendar_period(candidate)
        if not overlapping_active_rows(rows, start, end):
            return start, end
    return None


def membership_display_status(
    row: Optional[Dict[str, Any]], today: Optional[date] = None
) -> str:
    """Label for one membership row as staff/members should read it.

    * active today            -> "Active"
    * active, starts later    -> "Upcoming (2027)"
    * active/expired, ended   -> "Expired (2025)"  (lapsed, from history)
    * anything else           -> the stored status, title-cased
    """
    if not row:
        return ""
    today = today or club_today()
    status = str(row.get("status") or "").strip().lower()
    start = _as_date(row.get("start_date"))
    end = _as_date(row.get("end_date"))
    if status in _LAPSING_STATUSES and end is not None and end < today:
        return f"Expired ({end.year})"
    if status == "active" and start is not None and start > today:
        return f"Upcoming ({start.year})"
    if status in ACTIVE_STATUSES and (start is None or start <= today) and (end is None or end >= today):
        return "Active"
    return status.title() if status else ""


def history_status_sql(alias: str, today: date) -> str:
    """SQL expression mirroring `membership_display_status` for the
    year -> status history maps. Only lapsed active/expired rows are relabelled;
    imported register markers (paid/new/unpaid...) keep their stored value."""
    d = f"'{today.isoformat()}'::date"
    return (
        f"CASE WHEN LOWER(COALESCE({alias}.status, '')) IN ('active', 'expired') "
        f"AND {alias}.end_date < {d} "
        f"THEN 'Expired (' || EXTRACT(YEAR FROM {alias}.end_date)::int::text || ')' "
        f"ELSE {alias}.status END"
    )


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------


async def lock_account_memberships(db, account_id: str) -> None:
    """Serialise membership writes for one person until the surrounding
    transaction ends (two payments confirmed at the same moment must not both
    activate overlapping rows). Must be called inside a transaction."""
    await db.select(
        "SELECT pg_advisory_xact_lock(hashtext('membership:' || $1))",
        (str(account_id),),
    )


@asynccontextmanager
async def _savepoint():
    """A SAVEPOINT when running inside a transaction on the shared
    connection (Database.transaction() does not create one when nested), so a
    failed statement doesn't abort the caller's whole transaction."""
    conn = current_connection.get(None)
    if conn is None or not getattr(conn, "is_in_transaction", lambda: False)():
        yield
        return
    async with conn.transaction():
        yield


async def get_active_rows(db, account_id: str, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Active rows that end this year or later (the only ones that can
    overlap a period being bought now)."""
    today = today or club_today()
    rows = await db.select(
        f"""
        SELECT id, status, start_date, end_date, membership_plan_id
        FROM account_memberships
        WHERE account_id = $1
          AND LOWER(COALESCE(status, '')) IN {ACTIVE_STATUSES_SQL}
          AND end_date >= $2::date
        ORDER BY start_date
        """,
        (str(account_id), date(today.year, 1, 1)),
    )
    return [dict(r) for r in rows or []]


async def ensure_account_membership_number(db, account_id: str) -> str:
    """The person's permanent membership number: "TYB/" + their TYBID
    (TYB/E118). A person without a TYBID is given one first; the accounts
    trigger then sets the number. Falls back to the old generated number
    only if no TYBID can be issued."""
    from src.utils.identifiers import generate_membership_number_batch, generate_tybid_batch

    rows = await db.select(
        "SELECT membership_number, tybid, first_name, middle_name, last_name FROM accounts WHERE id = $1",
        (str(account_id),),
    )
    if not rows:
        raise Error("Account not found", 404)
    existing = (rows[0].get("membership_number") or "").strip()
    tybid = (rows[0].get("tybid") or "").strip()
    if tybid:
        return f"TYB/{tybid}"
    if existing:
        return existing

    for _ in range(5):
        candidate = (await generate_tybid_batch(db, [dict(rows[0])]))[0]
        # Skips (rather than fails on) a TYBID someone else already holds,
        # so a clash never aborts the caller's transaction.
        claimed = await db.select(
            """
            UPDATE accounts SET tybid = $1, updated_at = CURRENT_TIMESTAMP
            WHERE id = $2 AND tybid IS NULL
              AND NOT EXISTS (SELECT 1 FROM accounts other WHERE other.tybid = $1)
            RETURNING tybid
            """,
            (candidate, str(account_id)),
        )
        if claimed:
            return f"TYB/{claimed[0]['tybid']}"
        rows = await db.select(
            "SELECT membership_number, tybid FROM accounts WHERE id = $1", (str(account_id),)
        )
        if rows and (rows[0].get("tybid") or "").strip():
            return f"TYB/{rows[0]['tybid'].strip()}"

    for _ in range(10):
        candidate = (await generate_membership_number_batch(db, 1))[0]
        claimed = await db.select(
            """
            UPDATE accounts
            SET membership_number = $1, updated_at = CURRENT_TIMESTAMP
            WHERE id = $2
              AND membership_number IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM accounts other WHERE other.membership_number = $1
              )
            RETURNING membership_number
            """,
            (candidate, str(account_id)),
        )
        if claimed:
            return claimed[0]["membership_number"]
        # Someone else set this account's number concurrently, or the
        # candidate was taken: re-read and retry.
        rows = await db.select(
            "SELECT membership_number FROM accounts WHERE id = $1",
            (str(account_id),),
        )
        current = (rows[0].get("membership_number") or "").strip() if rows else ""
        if current:
            return current
    raise Error("Could not allocate a membership number", 500)


PENDING_MEMBERSHIP_NUMBER = "PENDING"

# Unpaid checkouts older than this are abandoned and removed by the daily sweep.
ABANDONED_CHECKOUT_DAYS = 7


async def create_pending_membership(
    db,
    *,
    account_id: str,
    membership_plan_id: str,
    year: int,
    today: date,
    auto_renewal: bool = False,
    payment_id: Optional[str] = None,
    form_url: Optional[str] = None,
) -> str:
    """Book a NEW pending row for `year`. Existing rows are never rewritten,
    except an unpaid pending checkout for the same plan and year, which is
    reused (it is not history, just an abandoned attempt)."""
    start, end = calendar_period(year, today)
    # Starting a checkout doesn't make anyone a member: no TYBID / number is
    # issued until the payment succeeds (_activate_locked assigns it).
    existing = await db.select(
        "SELECT membership_number, tybid FROM accounts WHERE id = $1", (str(account_id),)
    )
    row = existing[0] if existing else {}
    membership_number = (
        f"TYB/{row['tybid'].strip()}" if (row.get("tybid") or "").strip()
        else (row.get("membership_number") or "").strip() or PENDING_MEMBERSHIP_NUMBER
    )

    # Only a pending row with NO payment yet (or this very payment) may be
    # reused. A pending row already linked to another payment keeps it: that
    # payment can still succeed later (an "abandoned" checkout the member
    # actually completes), and its webhook must find its row. Re-pointing it
    # would orphan the first payment.
    reusable = await db.select(
        """
        SELECT id
        FROM account_memberships
        WHERE account_id = $1
          AND membership_plan_id = $2
          AND LOWER(COALESCE(status, '')) = 'pending'
          AND EXTRACT(YEAR FROM start_date)::int = $3
          AND (payment_id IS NULL OR payment_id::text = $4)
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (str(account_id), str(membership_plan_id), int(year),
         str(payment_id) if payment_id else None),
    )
    if reusable:
        membership_id = str(reusable[0]["id"])
        # The guard is repeated so two concurrent checkouts can't both claim
        # the same unpaid row.
        claimed = await db.select(
            """
            UPDATE account_memberships
            SET start_date = $2, end_date = $3, renewal_date = $4,
                auto_renewal = $5, payment_id = $6,
                form_url = COALESCE($7, form_url),
                membership_number = $8,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
              AND LOWER(COALESCE(status, '')) = 'pending'
              AND (payment_id IS NULL OR payment_id = $6)
            RETURNING id
            """,
            (
                membership_id,
                start,
                end,
                end if auto_renewal else None,
                bool(auto_renewal),
                payment_id,
                form_url,
                membership_number,
            ),
        )
        if claimed:
            return membership_id

    created = await db.select(
        """
        INSERT INTO account_memberships (
            account_id, membership_plan_id, membership_number, status,
            start_date, end_date, renewal_date, auto_renewal, payment_id, form_url
        )
        VALUES ($1, $2, $3, 'pending', $4, $5, $6, $7, $8, $9)
        RETURNING id
        """,
        (
            str(account_id),
            str(membership_plan_id),
            membership_number,
            start,
            end,
            end if auto_renewal else None,
            bool(auto_renewal),
            payment_id,
            form_url,
        ),
    )
    return str(created[0]["id"])


async def insert_active_membership_row(
    db,
    *,
    account_id: str,
    membership_plan_id: str,
    start: date,
    end: date,
    auto_renewal: bool = False,
    payment_id: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Insert an already-paid (active) row for one calendar-year period.
    Returns the new id, or None when an identical row already exists
    (idempotent re-delivery). The copy is rejected with ON CONFLICT DO
    NOTHING rather than a caught unique violation, so a caller's surrounding
    transaction is not aborted."""
    return await _insert_active_row(
        db,
        account_id=account_id,
        membership_plan_id=membership_plan_id,
        start=start,
        end=end,
        auto_renewal=auto_renewal,
        payment_id=payment_id,
        extra=extra,
    )


async def _insert_active_row(
    db,
    *,
    account_id: str,
    membership_plan_id: str,
    start: date,
    end: date,
    auto_renewal: bool = False,
    payment_id: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    membership_number = await ensure_account_membership_number(db, account_id)
    fields: Dict[str, Any] = {
        "account_id": str(account_id),
        "membership_plan_id": str(membership_plan_id),
        "membership_number": membership_number,
        "status": "active",
        "start_date": start,
        "end_date": end,
        "renewal_date": end if auto_renewal else None,
        "auto_renewal": bool(auto_renewal),
        "payment_id": str(payment_id) if payment_id else None,
    }
    for key, value in (extra or {}).items():
        if key not in fields and value is not None:
            fields[key] = value
    columns = list(fields.keys())
    placeholders = ", ".join(f"${i + 1}" for i in range(len(columns)))
    created = await db.select(
        f"""
        INSERT INTO account_memberships ({", ".join(columns)})
        VALUES ({placeholders})
        ON CONFLICT DO NOTHING
        RETURNING id
        """,
        tuple(fields[c] for c in columns),
    )
    if not created:
        logger.warning(
            "membership row %s-%s for %s already exists; not duplicated",
            start, end, account_id,
        )
        return None
    return str(created[0]["id"])


async def activate_membership_row(
    db,
    membership: Dict[str, Any],
    activation_date: Optional[date] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Mark a paid row active with its calendar-year period computed now.

    Returns the fields written (status, start_date, end_date, ...) plus
    `coverage_end_date` (and `linked_membership_id` when a 1-November joiner
    also gets next year's row). An already active row is left alone
    (idempotent re-delivery of a payment event).

    Raises MembershipYearAlreadyCovered when the paid year is already covered
    by another active row; the caller refunds the payment.
    """
    activation_date = activation_date or club_today()
    if _is_active_row(membership):
        return {}
    account_id = str(membership.get("account_id"))
    # Read -> activate under a per-person lock, so two payments confirmed at
    # the same moment (even for different plans) can't both see "year free"
    # and activate overlapping rows; the second one sees the first's row and
    # raises MembershipYearAlreadyCovered (the caller refunds it).
    async with db.transaction():
        await lock_account_memberships(db, account_id)
        current = await db.select(
            "SELECT status FROM account_memberships WHERE id = $1",
            (str(membership.get("id")),),
        )
        if current and _is_active_row(current[0]):
            return {}  # activated meanwhile by another delivery
        return await _activate_locked(
            db, membership, account_id, activation_date, extra
        )


async def _activate_locked(
    db,
    membership: Dict[str, Any],
    account_id: str,
    activation_date: date,
    extra: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    others = await get_active_rows(db, account_id, activation_date)
    start, end = activation_period(membership, activation_date, others)
    bonus = join_bonus_period(membership, activation_date, others)
    update: Dict[str, Any] = {
        "status": "active",
        "start_date": start,
        "end_date": end,
    }
    if membership.get("auto_renewal"):
        update["renewal_date"] = end
    membership_number = await ensure_account_membership_number(db, account_id)
    update["membership_number"] = membership_number
    for key, value in (extra or {}).items():
        if key not in update and value is not None:
            update[key] = value

    columns = list(update.keys())
    assignments = ", ".join(f"{col} = ${i + 2}" for i, col in enumerate(columns))
    period_taken = False
    try:
        # Savepoint: a unique violation here must not abort the caller's
        # (outer) transaction.
        async with _savepoint():
            updated = await db.select(
                f"""
                UPDATE account_memberships
                SET {assignments}, updated_at = CURRENT_TIMESTAMP
                WHERE id = $1 AND LOWER(COALESCE(status, '')) <> 'active'
                RETURNING id
                """,
                (str(membership.get("id")), *[update[c] for c in columns]),
            )
    except Exception as exc:
        if "unique" not in str(exc).lower() and "duplicate" not in str(exc).lower():
            raise
        period_taken = True
    if period_taken:
        # Raised outside the except block: oguild's Error built while an
        # exception is being handled turns into a 500.
        raise Error(
            f"Another membership record already covers {start.isoformat()} - "
            f"{end.isoformat()} on this plan; staff must review this payment.",
            409,
        )

    result = dict(update)
    result["coverage_end_date"] = end
    if bonus and updated:
        # Joined on/after 1 Nov: the same payment also covers all of next
        # year, as its own calendar-year row linked by payment_id. App Store
        # identifiers stay on the paid row (they are unique per row).
        linked_id = await _insert_active_row(
            db,
            account_id=account_id,
            membership_plan_id=str(membership.get("membership_plan_id")),
            start=bonus[0],
            end=bonus[1],
            auto_renewal=bool(membership.get("auto_renewal")),
            payment_id=membership.get("payment_id"),
        )
        result["coverage_end_date"] = bonus[1]
        if linked_id:
            result["linked_membership_id"] = linked_id
    return result
