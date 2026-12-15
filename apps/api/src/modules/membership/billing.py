"""
Membership billing changes (client decisions, Oct 2026).

* Recurring billing is OFF. Each year's membership is a one-off payment made
  in the app; renewal for next year opens on 1 November (period.py).
* Paystack: no new subscriptions are created. Existing ones are disabled once
  (`cancel_paystack_recurring`), auto_renewal is switched off, and each
  affected member is told once. A charge that still arrives from a legacy
  subscription is handled in Payment._apply_recurring_membership_charge.
* Apple: new in-app subscriptions are no longer sold. Legacy subscriptions
  keep renewing (see period.apple_renewal_period); each legacy Apple member
  gets a one-time notice explaining renewals now happen in the app from
  1 November (`send_legacy_apple_notices`).
* Renewal reminders: on 1 Nov, 1 Dec and 15 Dec (caught up if the worker was
  down that day), every member active today without a row for next year is
  reminded once per stage (`send_renewal_reminders`).

Every unit of work is claimed in scheduled_job_runs, so the pass is safe to
run from every uvicorn worker and from the staff endpoint at the same time.
"""
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src import logger

from .active import _as_date, claim_once, club_today, membership_row_is_active
from .period import renewal_opens_on, renewal_window_open

PAYSTACK_CANCEL_JOB = "paystack_recurring_cancel"
PAYSTACK_CANCEL_NOTICE_JOB = "paystack_recurring_off_notice"
LEGACY_APPLE_NOTICE_JOB = "legacy_apple_renewal_notice"
RENEWAL_REMINDER_JOB = "membership_renewal_reminder"
MEMBERSHIP_SCREEN_URL = "/player/membership"


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def joining_fee(plan: Dict[str, Any]) -> float:
    """One-time membership fee, charged once when someone first joins."""
    if plan.get("final_price") is not None:
        return float(plan["final_price"])
    return float(plan.get("base_price") or 0)


def annual_fee(plan: Dict[str, Any]) -> Optional[float]:
    """Yearly subscription (the plan's `recurring_fee`). None when the plan has
    no annual subscription: it never falls back to the one-time fee, so a
    member can't be charged the joining fee by mistake."""
    fee = plan.get("recurring_fee")
    if fee in (None, ""):
        return None
    return float(fee) if float(fee) > 0 else None


def renewal_status(
    memberships: Iterable[Dict[str, Any]],
    today: Optional[date] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """What the membership screen shows about paying the annual subscription.

    status:
      * "renewed"      - an active row already covers the year due
      * "pending"      - a checkout for the year due is awaiting confirmation
      * "available"    - the member can pay now (from 1 November, or in January
                         while last year's members still hold member prices)
      * "not_open"     - a current member, before 1 November
      * "not_member"   - no membership in force today (join instead)
      * "unavailable"  - payment is open but the current plan is not sold or
                         has no annual subscription

    With `settings` (the admin's deadline), a member whose last year ran out on
    31 December still gets "available" until the deadline, and the payload
    carries the deadline and its message.
    """
    from .renewal_settings import deadline_of, long_date, render_message

    today = today or club_today()
    rows = list(memberships or [])
    deadline = deadline_of(settings) if settings else None
    window_open = renewal_window_open(today)
    current = next((m for m in rows if membership_row_is_active(m, today)), None)
    year_due = today.year + 1

    def _status(row: Dict[str, Any]) -> str:
        return str(row.get("status") or "").strip().lower()

    def _end_year(row: Dict[str, Any]) -> Optional[int]:
        end = _as_date(row.get("end_date"))
        return end.year if end else None

    def _covers(row: Dict[str, Any], year: int) -> bool:
        # Same rule as checkout (period.resolve_coverage_year): any overlap
        # with the year means it can't be bought again.
        start = _as_date(row.get("start_date"))
        end = _as_date(row.get("end_date"))
        return (
            start is not None and end is not None
            and start <= date(year, 12, 31) and end >= date(year, 1, 1)
        )

    # Last year's member who hasn't paid yet, while the deadline is open: still
    # shown the pay card (and still on member prices; see tee_time.repository).
    lapsed_grace = False
    if current is None and deadline is not None and today <= deadline:
        due = deadline.year
        lapsed = next(
            (m for m in rows if _status(m) in {"active", "new", "paid", "expired"} and _end_year(m) == due - 1),
            None,
        )
        if lapsed is not None and not any(_status(m) == "active" and _covers(m, due) for m in rows):
            current, lapsed_grace, year_due, window_open = lapsed, True, due, True

    def _starts_in(row: Dict[str, Any], year: int) -> bool:
        start = _as_date(row.get("start_date"))
        return start is not None and start.year == year

    renewed = next(
        (m for m in rows if _status(m) == "active" and _covers(m, year_due)), None
    )
    pending = next(
        (
            m for m in rows
            if _status(m) == "pending" and _starts_in(m, year_due) and m.get("payment_id")
        ),
        None,
    )
    plan = (current or {}).get("plan") or {}
    plan_id = plan.get("id") or (current or {}).get("membership_plan_id")
    plan_on_sale = plan.get("is_active", True) is not False

    if renewed:
        status = "renewed"
    elif not current:
        status = "not_member"
    elif not window_open:
        status = "not_open"
    elif pending:
        status = "pending"
    elif not plan_id or not plan_on_sale or annual_fee(plan) is None:
        status = "unavailable"
    else:
        status = "available"

    payload = {
        "year": year_due,
        "window_open": window_open,
        "opens_on": renewal_opens_on(today.year if not lapsed_grace else year_due - 1).isoformat(),
        "status": status,
        "can_renew": status in {"available", "pending"},
        "plan_id": str(plan_id) if plan_id else None,
        "plan_name": plan.get("plan_name"),
        "amount": annual_fee(plan) if plan else None,
        "renewed_membership_id": str(renewed["id"]) if renewed else None,
        # Older (pre calendar-year) rows can overlap next year only partly.
        "renewed_until": (
            _as_date(renewed.get("end_date")).isoformat()
            if renewed and _as_date(renewed.get("end_date"))
            else None
        ),
        "pending_membership_id": str(pending["id"]) if pending else None,
        "legacy_apple": bool(
            current and (current.get("apple_original_transaction_id") or current.get("apple_product_id"))
        ),
        "payments_enabled": settings is None or bool(settings.get("payments_enabled", True)),
        "deadline": None,
        "deadline_label": None,
        "days_left": None,
        "deadline_passed": None,
        "message": None,
    }
    # Annual payments switched off by the club: hide the pay card for everyone who
    # hasn't paid ("not_member" is the state every app version already hides).
    if settings is not None and not settings.get("payments_enabled", True) and status != "renewed":
        payload.update(status="not_member", can_renew=False, plan_id=None, amount=None, pending_membership_id=None)
        return payload
    # The deadline notice is for people who still have to pay (not for
    # someone already renewed, or not a member).
    if deadline is not None and status in {"available", "pending"}:
        payload.update(
            deadline=deadline.isoformat(),
            deadline_label=long_date(deadline),
            days_left=max((deadline - today).days, 0),
            deadline_passed=today > deadline,
            message=render_message(settings, today, year_due),
        )
    return payload


# ---------------------------------------------------------------------------
# Paystack recurring billing: one-time cancellation
# ---------------------------------------------------------------------------


async def _subscription_codes_to_cancel(db) -> List[Dict[str, Any]]:
    rows = await db.select(
        f"""
        SELECT DISTINCT ON (am.paystack_subscription_code)
               am.paystack_subscription_code AS code, am.account_id
        FROM account_memberships am
        WHERE am.paystack_subscription_code IS NOT NULL
          AND am.paystack_subscription_code <> ''
          AND NOT EXISTS (
              SELECT 1 FROM scheduled_job_runs r
              WHERE r.job_name = '{PAYSTACK_CANCEL_JOB}'
                AND r.run_key = am.paystack_subscription_code
          )
        ORDER BY am.paystack_subscription_code, am.end_date DESC
        """,
        (),
    )
    return [dict(r) for r in rows or []]


def _is_terminal_paystack_error(exc: Exception) -> bool:
    """A 4xx from Paystack (e.g. subscription not found) won't succeed on a
    retry; network/5xx errors might."""
    status = getattr(exc, "status_code", None) or getattr(exc, "http_status_code", None)
    try:
        return 400 <= int(status) < 500
    except (TypeError, ValueError):
        return False


async def cancel_paystack_recurring(
    db, paystack=None, notifier=None, today: Optional[date] = None
) -> Dict[str, Any]:
    """Disable every Paystack membership subscription once, switch
    auto_renewal off, and tell each affected member once. Idempotent:
    a code is claimed only after Paystack confirmed (or it was already
    inactive / permanently unknown there), so transient failures are
    retried by the next pass."""
    if paystack is None:
        from src.services.payment import PaystackService

        paystack = PaystackService()
    if notifier is None:
        from src.services.notification import NotificationService

        notifier = NotificationService()
    today = today or club_today()

    disabled: List[str] = []
    already_inactive: List[str] = []
    failed: List[Dict[str, str]] = []
    gave_up: List[Dict[str, str]] = []
    affected_accounts: Dict[str, None] = {}

    for row in await _subscription_codes_to_cancel(db):
        code = str(row["code"])
        try:
            result = await paystack.disable_subscription(code)
        except Exception as exc:
            if _is_terminal_paystack_error(exc):
                # e.g. "Subscription not found": nothing left to stop.
                if await claim_once(db, PAYSTACK_CANCEL_JOB, code):
                    gave_up.append({"code": code, "error": str(exc)})
            else:
                failed.append({"code": code, "error": str(exc)})
                logger.error(f"Paystack recurring cancel: {code} failed, will retry: {exc}")
            continue
        if not await claim_once(db, PAYSTACK_CANCEL_JOB, code):
            continue  # another worker finished it meanwhile
        if isinstance(result, dict) and result.get("already_inactive"):
            already_inactive.append(code)
        else:
            disabled.append(code)
            affected_accounts[str(row["account_id"])] = None

    # Recurring billing is off for every non-Apple membership (legacy Apple
    # rows keep mirroring Apple's own auto-renew status).
    switched = await db.select(
        """
        UPDATE account_memberships
        SET auto_renewal = false, renewal_date = NULL, updated_at = CURRENT_TIMESTAMP
        WHERE auto_renewal = true
          AND apple_original_transaction_id IS NULL
        RETURNING account_id, status, end_date
        """,
        (),
    )
    for row in switched or []:
        end = _as_date(row.get("end_date"))
        if str(row.get("status") or "").lower() == "active" and end and end >= today:
            affected_accounts[str(row["account_id"])] = None

    notified = 0
    for account_id in affected_accounts:
        try:
            if not await claim_once(db, PAYSTACK_CANCEL_NOTICE_JOB, account_id):
                continue
        except Exception as exc:
            logger.error(f"Recurring-off notice claim failed for {account_id}: {exc}")
            continue
        try:
            await notifier.publish_user_notification(
                user_id=account_id,
                notification_type="membership_auto_renewal_off",
                title="Automatic charging turned off",
                message=(
                    "We've stopped automatic charging, so your card won't be charged "
                    "automatically any more. Your current membership is unchanged. "
                    "Each year you pay your annual subscription in the TYB app from "
                    "1 November - we'll remind you."
                ),
                data={"renewal_opens": "1 November"},
                action_url=MEMBERSHIP_SCREEN_URL,
                send_email=True,
                idempotency_key=f"{PAYSTACK_CANCEL_NOTICE_JOB}:{account_id}",
            )
            notified += 1
        except Exception as exc:
            logger.error(f"Recurring-off notice to {account_id} failed: {exc}")

    if gave_up or failed:
        try:
            from src.services.payment import Payment

            await Payment(db)._notify_staff(
                notification_type="paystack_recurring_cancel_issues",
                title="Some Paystack subscriptions need attention",
                message=(
                    f"Turning off Paystack recurring billing: {len(failed)} subscription(s) "
                    f"could not be reached (will retry) and {len(gave_up)} were rejected by "
                    "Paystack. Please check them in the Paystack dashboard."
                ),
                data={"failed": failed, "rejected": gave_up},
                idempotency_key=(
                    f"paystack_recurring_cancel_issues:{today.isoformat()}:"
                    f"{len(failed)}:{len(gave_up)}"
                ),
            )
        except Exception as exc:
            logger.error(f"Failed to notify staff about Paystack cancel issues: {exc}")

    return {
        "disabled": disabled,
        "already_inactive": already_inactive,
        "rejected": gave_up,
        "failed": failed,
        "auto_renewal_switched_off": len(switched or []),
        "members_notified": notified,
    }


# ---------------------------------------------------------------------------
# Legacy Apple subscriptions: one-time notice
# ---------------------------------------------------------------------------


async def send_legacy_apple_notices(db, notifier=None, today: Optional[date] = None) -> Dict[str, Any]:
    """Tell each member who still has an App Store subscription linked (once,
    DB-claimed) that renewals now happen in the app from 1 November."""
    if notifier is None:
        from src.services.notification import NotificationService

        notifier = NotificationService()
    today = today or club_today()
    rows = await db.select(
        f"""
        SELECT am.account_id, MAX(am.end_date) AS end_date
        FROM account_memberships am
        JOIN accounts a ON a.id = am.account_id
        WHERE am.apple_original_transaction_id IS NOT NULL
          AND LOWER(COALESCE(am.status, '')) = 'active'
          AND am.end_date >= $1::date
          AND COALESCE(a.is_active, true) = true
          AND a.anonymized_at IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM scheduled_job_runs r
              WHERE r.job_name = '{LEGACY_APPLE_NOTICE_JOB}'
                AND r.run_key = am.account_id::text
          )
        GROUP BY am.account_id
        """,
        (today,),
    )
    sent = 0
    for row in rows or []:
        account_id = str(row["account_id"])
        try:
            if not await claim_once(db, LEGACY_APPLE_NOTICE_JOB, account_id):
                continue
        except Exception as exc:
            logger.error(f"Legacy Apple notice claim failed for {account_id}: {exc}")
            continue
        end = _as_date(row.get("end_date"))
        covered = f"Your membership runs to 31 December {end.year}. " if end else ""
        try:
            await notifier.publish_user_notification(
                user_id=account_id,
                notification_type="membership_apple_renewal_notice",
                title="Annual subscriptions are now paid in the app",
                message=(
                    f"{covered}Memberships are no longer sold as Apple subscriptions. "
                    "From now on you pay your annual subscription in the TYB app, from 1 November. "
                    "Your Apple subscription keeps working until you cancel it (iPhone "
                    "Settings > your name > Subscriptions); any Apple renewal that still "
                    "goes through is added as your next membership year."
                ),
                data={"renewal_opens": "1 November", "end_date": end.isoformat() if end else None},
                action_url=MEMBERSHIP_SCREEN_URL,
                send_email=True,
                idempotency_key=f"{LEGACY_APPLE_NOTICE_JOB}:{account_id}",
            )
            sent += 1
        except Exception as exc:
            logger.error(f"Legacy Apple notice to {account_id} failed: {exc}")
    return {"sent": sent, "candidates": len(rows or [])}


# ---------------------------------------------------------------------------
# Renewal reminders (1 Nov, 1 Dec, 15 Dec)
# ---------------------------------------------------------------------------


async def send_renewal_reminders(db, notifier=None, today: Optional[date] = None) -> Dict[str, Any]:
    """Remind everyone who was a member last year and hasn't paid this year's
    annual subscription, every `reminder_interval_days` from 1 November until
    the admin's deadline, plus a closer reminder in the last 3 days and on the
    last day. One reminder per person per interval (claimed in the DB)."""
    from .renewal_settings import deadline_of, get_renewal_settings, long_date, render_message

    today = today or club_today()
    settings = await get_renewal_settings(db, today)
    if not settings["reminders_enabled"] or not settings.get("payments_enabled", True):
        return {"stage": None, "sent": 0}
    deadline = deadline_of(settings)
    year = deadline.year
    start = renewal_opens_on(year - 1)
    if not (start <= today <= deadline):
        return {"stage": None, "sent": 0}
    if notifier is None:
        from src.services.notification import NotificationService

        notifier = NotificationService()

    interval = int(settings["reminder_interval_days"])
    days_left = (deadline - today).days
    stage_keys = [f"{year}:i{(today - start).days // interval}"]
    if days_left <= 3:
        stage_keys.append(f"{year}:final3")
    if days_left == 0:
        stage_keys.append(f"{year}:last")

    rows = await db.select(
        """
        SELECT DISTINCT am.account_id
        FROM account_memberships am
        JOIN accounts a ON a.id = am.account_id
        WHERE LOWER(COALESCE(am.status, '')) IN ('active', 'new', 'paid', 'expired')
          AND EXTRACT(YEAR FROM am.end_date)::int = $1
          AND COALESCE(a.is_active, true) = true
          AND a.anonymized_at IS NULL
          AND NOT EXISTS (
              -- already paid for the year: nothing to remind about
              SELECT 1 FROM account_memberships nxt
              WHERE nxt.account_id = am.account_id
                AND LOWER(COALESCE(nxt.status, '')) = 'active'
                AND nxt.start_date <= $3::date AND nxt.end_date >= $2::date
          )
        """,
        (year - 1, date(year, 1, 1), date(year, 12, 31)),
    )
    body = render_message(settings, today, year)
    tail = " Today is the last day." if days_left == 0 else f" {days_left} day{'s' if days_left != 1 else ''} left."
    sent = 0
    for row in rows or []:
        account_id = str(row["account_id"])
        fresh = False
        for key in stage_keys:
            try:
                if await claim_once(db, RENEWAL_REMINDER_JOB, f"{key}:{account_id}"):
                    fresh = True
            except Exception as exc:
                logger.error(f"Renewal reminder claim failed for {account_id}: {exc}")
        if not fresh:
            continue
        try:
            await notifier.publish_user_notification(
                user_id=account_id,
                notification_type="membership_renewal_reminder",
                title=f"Pay your {year} annual subscription",
                message=body + tail,
                data={"year": year, "stage": stage_keys[0], "deadline": deadline.isoformat()},
                action_url=MEMBERSHIP_SCREEN_URL,
                send_email=True,
                idempotency_key=f"{RENEWAL_REMINDER_JOB}:{stage_keys[-1]}:{account_id}",
            )
            sent += 1
        except Exception as exc:
            logger.error(f"Renewal reminder to {account_id} failed: {exc}")
    return {
        "stage": stage_keys[0], "year": year, "sent": sent, "candidates": len(rows or []),
        "deadline": deadline.isoformat(),
    }


# ---------------------------------------------------------------------------
# Worker pass
# ---------------------------------------------------------------------------


async def run_billing_pass(db, today: Optional[date] = None) -> Dict[str, Any]:
    """Everything above, each step isolated so one failure doesn't stop the
    others. Safe to call from every worker on every tick."""
    today = today or club_today()
    out: Dict[str, Any] = {}
    for name, step in (
        ("paystack_recurring", lambda: cancel_paystack_recurring(db, today=today)),
        ("legacy_apple_notices", lambda: send_legacy_apple_notices(db, today=today)),
        ("renewal_reminders", lambda: send_renewal_reminders(db, today=today)),
    ):
        try:
            out[name] = await step()
        except Exception as exc:
            logger.error(f"membership billing pass step {name} failed: {exc}")
            out[name] = {"error": str(exc)}
    return out
