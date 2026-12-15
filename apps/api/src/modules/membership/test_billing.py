"""
Billing changes: no new Apple/Paystack recurring subscriptions, one-time
Paystack cancellation + notices, legacy Apple notice, renewal reminders,
renewal status for the app, late recurring charges.
"""
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.membership import billing
from src.modules.membership.billing import (
    cancel_paystack_recurring,
    renewal_status,
    send_legacy_apple_notices,
    send_renewal_reminders,
)

pytestmark = pytest.mark.asyncio


class _ClaimDB:
    """Routes SQL by content; claims behave like the unique index."""

    def __init__(self, rows_by_marker=None):
        self.rows_by_marker = rows_by_marker or {}
        self.claims = set()
        self.calls = []

    async def select(self, sql, params=()):
        self.calls.append((sql, params))
        if "INSERT INTO scheduled_job_runs" in sql:
            key = tuple(params)
            if key in self.claims:
                return []
            self.claims.add(key)
            return [{"job_name": params[0]}]
        for marker, rows in self.rows_by_marker.items():
            if marker in sql:
                return rows
        return []


def _notifier():
    n = Mock()
    n.publish_user_notification = AsyncMock()
    return n


# --- 1. Apple: no new subscriptions --------------------------------------


async def test_subscribe_rejects_apple_iap(mock_db):
    from src.modules.membership.service import MembershipService

    service = MembershipService(mock_db)
    with pytest.raises(HTTPException) as exc:
        await service.subscribe_to_membership(
            {"membership_plan_id": "pl", "account_id": "a1", "provider": "apple_iap"}
        )
    assert exc.value.status_code == 400
    assert "Apple" in str(exc.value.detail)
    mock_db.select.assert_not_awaited()


async def test_legacy_apple_notice_sent_once_per_member():
    db = _ClaimDB({"apple_original_transaction_id IS NOT NULL": [
        {"account_id": "a1", "end_date": date(2026, 12, 31)},
        {"account_id": "a2", "end_date": date(2027, 12, 31)},
    ]})
    notifier = _notifier()
    first = await send_legacy_apple_notices(db, notifier=notifier, today=date(2026, 10, 12))
    second = await send_legacy_apple_notices(db, notifier=notifier, today=date(2026, 10, 12))
    assert first["sent"] == 2 and second["sent"] == 0
    assert notifier.publish_user_notification.await_count == 2
    kwargs = notifier.publish_user_notification.await_args_list[0].kwargs
    assert "1 November" in kwargs["message"] and kwargs["action_url"] == "/player/membership"
    assert ("legacy_apple_renewal_notice", "a1") in db.claims


# --- 2. Paystack recurring billing off -----------------------------------


async def test_activation_never_creates_a_paystack_subscription(mock_db):
    from src.modules.membership.service import MembershipService

    service = MembershipService(mock_db)
    m_row = {"id": "m1", "account_id": "a1", "membership_plan_id": "pl",
             "payment_id": "p1", "status": "pending", "auto_renewal": True}

    async def get_data(table, filters=None, **_):
        if table == "account_memberships":
            return m_row
        if table == "payments":
            return {"id": "p1", "reference": "ref", "amount": 100, "status": "completed"}
        return {"id": "pl", "plan_name": "Full", "paystack_plan_code": "PLN_1", "email": "a@x"}

    service.get_data = AsyncMock(side_effect=get_data)
    service.payment_manager.verify_payment = AsyncMock(return_value={
        "status": "completed",
        "gateway_response": {"authorization": {"authorization_code": "AUTH"}},
    })
    service.paystack.create_subscription = AsyncMock()
    service.notification_service.publish_user_notification = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    with patch(
        "src.modules.membership.service.activate_membership_row",
        new=AsyncMock(return_value={"status": "active", "end_date": date(2026, 12, 31)}),
    ) as activate:
        result = await service.confirm_payment_and_activate("m1")
    assert result["status"] == "success"
    service.paystack.create_subscription.assert_not_awaited()
    extra = activate.await_args.args[3]
    assert "paystack_subscription_code" not in extra


async def test_disable_subscription_reads_unwrapped_paystack_data():
    from src.services.payment import PaystackService

    svc = PaystackService.__new__(PaystackService)
    # make_request already strips Paystack's {"data": ...} envelope.
    svc.get_subscription = AsyncMock(return_value={"status": "active", "email_token": "tok"})
    svc.make_request = AsyncMock(return_value={})
    await svc.disable_subscription("SUB_1")
    assert svc.make_request.await_args.kwargs["payload"] == {"code": "SUB_1", "token": "tok"}

    svc.get_subscription = AsyncMock(return_value={"status": "cancelled"})
    svc.make_request = AsyncMock()
    result = await svc.disable_subscription("SUB_2")
    assert result["already_inactive"] is True
    svc.make_request.assert_not_awaited()


async def test_cancel_recurring_disables_switches_off_and_notifies_once():
    db = _ClaimDB({
        "DISTINCT ON (am.paystack_subscription_code)": [
            {"code": "SUB_1", "account_id": "a1"},
            {"code": "SUB_2", "account_id": "a2"},
            {"code": "SUB_3", "account_id": "a3"},
        ],
        "SET auto_renewal = false": [
            {"account_id": "a1", "status": "active", "end_date": date(2026, 12, 31)},
            {"account_id": "a4", "status": "active", "end_date": date(2026, 12, 31)},
            {"account_id": "a5", "status": "expired", "end_date": date(2025, 12, 31)},
        ],
    })
    paystack = Mock()

    async def disable(code):
        if code == "SUB_2":
            raise HTTPException(status_code=500, detail="network")
        return {}

    paystack.disable_subscription = AsyncMock(side_effect=disable)
    notifier = _notifier()
    with patch("src.services.payment.Payment._notify_staff", new=AsyncMock()) as staff:
        result = await cancel_paystack_recurring(
            db, paystack=paystack, notifier=notifier, today=date(2026, 10, 12)
        )
    assert result["disabled"] == ["SUB_1", "SUB_3"]
    assert [f["code"] for f in result["failed"]] == ["SUB_2"]  # retried next pass
    assert ("paystack_recurring_cancel", "SUB_2") not in db.claims
    notified = {c.kwargs["user_id"] for c in notifier.publish_user_notification.await_args_list}
    assert notified == {"a1", "a3", "a4"}  # not a2 (failed) nor a5 (lapsed)
    switch_sql = next(sql for sql, _ in db.calls if "SET auto_renewal = false" in sql)
    assert "apple_original_transaction_id IS NULL" in switch_sql
    staff.assert_awaited()

    # Second pass: nothing is notified twice.
    notifier2 = _notifier()
    with patch("src.services.payment.Payment._notify_staff", new=AsyncMock()):
        await cancel_paystack_recurring(db, paystack=paystack, notifier=notifier2, today=date(2026, 10, 12))
    again = {c.kwargs["user_id"] for c in notifier2.publish_user_notification.await_args_list}
    assert again.isdisjoint({"a1", "a3", "a4"})


async def test_cancel_recurring_gives_up_on_paystack_4xx():
    db = _ClaimDB({"DISTINCT ON (am.paystack_subscription_code)": [{"code": "SUB_X", "account_id": "a1"}]})
    paystack = Mock()
    paystack.disable_subscription = AsyncMock(
        side_effect=HTTPException(status_code=400, detail="Subscription not found")
    )
    with patch("src.services.payment.Payment._notify_staff", new=AsyncMock()):
        result = await cancel_paystack_recurring(db, paystack=paystack, notifier=_notifier())
    assert [g["code"] for g in result["rejected"]] == ["SUB_X"]
    assert ("paystack_recurring_cancel", "SUB_X") in db.claims


async def test_cancel_recurring_endpoint_is_staff_only(mock_db):
    from src.modules.membership.router import cancel_recurring_billing

    with pytest.raises(HTTPException) as exc:
        await cancel_recurring_billing(mock_db, {"sub": "g", "account_type": "golfer"})
    assert exc.value.status_code == 403
    with patch(
        "src.modules.membership.billing.cancel_paystack_recurring",
        new=AsyncMock(return_value={"disabled": ["S"], "failed": []}),
    ):
        res = await cancel_recurring_billing(mock_db, {"sub": "s", "account_type": "staff"})
    assert res is not None


# --- 3. Renewal reminders and status -------------------------------------


async def test_renewal_reminders_once_per_member_per_stage():
    db = _ClaimDB({"FROM account_memberships am": [{"account_id": "a1"}, {"account_id": "a2"}]})
    notifier = _notifier()
    assert (await send_renewal_reminders(db, notifier=notifier, today=date(2026, 10, 20)))["sent"] == 0
    first = await send_renewal_reminders(db, notifier=notifier, today=date(2026, 11, 1))
    again = await send_renewal_reminders(db, notifier=notifier, today=date(2026, 11, 2))
    dec = await send_renewal_reminders(db, notifier=notifier, today=date(2026, 12, 1))
    assert (first["sent"], again["sent"], dec["sent"]) == (2, 0, 2)
    kwargs = notifier.publish_user_notification.await_args_list[0].kwargs
    assert kwargs["action_url"] == "/player/membership"
    assert kwargs["title"] == "Pay your 2027 annual subscription"
    sql, params = next(c for c in db.calls if "FROM account_memberships am" in c[0])
    assert "nxt.end_date >= $2::date" in sql  # skips members already covering next year
    assert params[1:3] == (date(2027, 1, 1), date(2027, 12, 31))


def _m(start, end, status="active", rid="m1", plan_active=True, **extra):
    return {"id": rid, "status": status, "start_date": start, "end_date": end,
            "plan": {"id": "pl", "plan_name": "Full", "final_price": 1000000, "recurring_fee": 150000,
                     "is_active": plan_active},
            **extra}


async def test_renewal_status_states():
    cur = _m(date(2026, 1, 1), date(2026, 12, 31))
    assert renewal_status([cur], date(2026, 10, 20))["status"] == "not_open"
    open_ = renewal_status([cur], date(2026, 11, 1))
    assert open_["status"] == "available" and open_["can_renew"] and open_["year"] == 2027
    assert open_["plan_id"] == "pl" and open_["amount"] == 150000
    pending = _m(date(2027, 1, 1), date(2027, 12, 31), status="pending", rid="m2", payment_id="p")
    assert renewal_status([pending, cur], date(2026, 11, 2))["status"] == "pending"
    renewed = _m(date(2027, 1, 1), date(2027, 12, 31), rid="m3")
    done = renewal_status([renewed, cur], date(2026, 11, 2))
    assert done["status"] == "renewed" and done["renewed_membership_id"] == "m3" and not done["can_renew"]
    legacy = _m(date(2026, 3, 5), date(2027, 12, 31), rid="m4")  # migrated Apple row
    assert renewal_status([legacy], date(2026, 11, 2))["status"] == "renewed"
    assert done["renewed_until"] == "2027-12-31"
    # pre calendar-year row reaching only part of next year: say how long it runs
    partial = _m(date(2026, 4, 21), date(2027, 4, 16), rid="m5")
    part = renewal_status([partial], date(2026, 10, 11))
    assert part["status"] == "renewed" and part["renewed_until"] == "2027-04-16"
    assert renewal_status([cur], date(2026, 11, 2))["renewed_until"] is None
    assert renewal_status([], date(2026, 11, 2))["status"] == "not_member"
    retired = _m(date(2026, 1, 1), date(2026, 12, 31), plan_active=False)
    assert renewal_status([retired], date(2026, 11, 2))["status"] == "unavailable"
    apple = _m(date(2026, 1, 1), date(2026, 12, 31), apple_original_transaction_id="otx")
    assert renewal_status([apple], date(2026, 11, 2))["legacy_apple"] is True


async def test_billing_pass_isolates_failing_steps():
    with patch.object(billing, "cancel_paystack_recurring", new=AsyncMock(side_effect=RuntimeError("x"))), \
         patch.object(billing, "send_legacy_apple_notices", new=AsyncMock(return_value={"sent": 1})), \
         patch.object(billing, "send_renewal_reminders", new=AsyncMock(return_value={"sent": 0})):
        out = await billing.run_billing_pass(Mock(), today=date(2026, 11, 1))
    assert out["paystack_recurring"] == {"error": "x"}
    assert out["legacy_apple_notices"] == {"sent": 1}


def test_annual_fee_is_none_when_the_plan_has_no_annual_subscription():
    from src.modules.membership.billing import annual_fee

    assert annual_fee({"base_price": 1000000, "recurring_fee": None}) is None
    assert annual_fee({"base_price": 1000000, "recurring_fee": 0}) is None
    assert annual_fee({"base_price": 1000000, "recurring_fee": 70000}) == 70000.0


def test_renewal_unavailable_when_plan_has_no_annual_fee():
    cur = _m(date(2026, 1, 1), date(2026, 12, 31))
    cur["plan"]["recurring_fee"] = None
    result = renewal_status([cur], date(2026, 11, 2))
    assert result["status"] == "unavailable" and not result["can_renew"]
    assert result["amount"] is None


# --- 4. Admin deadline: reminders, status, message -----------------------

SETTINGS = {
    "deadline": "2027-01-31", "reminder_interval_days": 7, "reminders_enabled": True,
    "message": "Pay your {year} annual subscription before {deadline} to keep member tee-time prices.",
    "message_after_deadline": "The {deadline} deadline has passed.",
}


async def _reminders(today, settings=SETTINGS, rows=None):
    db = _ClaimDB({"FROM account_memberships am": rows if rows is not None else [{"account_id": "a1"}]})
    notifier = _notifier()
    with patch("src.modules.membership.renewal_settings.get_renewal_settings", AsyncMock(return_value=settings)):
        result = await send_renewal_reminders(db, notifier=notifier, today=today)
    return result, notifier, db


async def test_reminders_repeat_every_interval_until_the_deadline():
    db = _ClaimDB({"FROM account_memberships am": [{"account_id": "a1"}]})
    notifier = _notifier()
    sent = []
    with patch("src.modules.membership.renewal_settings.get_renewal_settings", AsyncMock(return_value=SETTINGS)):
        for day in (date(2026, 11, 1), date(2026, 11, 5), date(2026, 11, 8), date(2026, 11, 9),
                    date(2027, 1, 20), date(2027, 1, 27), date(2027, 1, 28), date(2027, 1, 31), date(2027, 2, 1)):
            sent.append((await send_renewal_reminders(db, notifier=notifier, today=day))["sent"])
    # Each new 7-day interval (1 Nov, 8 Nov, 20 Jan, 27 Jan), once more when 3 days are
    # left (28 Jan) and on the last day (31 Jan); nothing once the deadline has passed.
    assert sent == [1, 0, 1, 0, 1, 1, 1, 1, 0]
    last = notifier.publish_user_notification.await_args_list[-1].kwargs
    assert "31 January 2027" in last["message"] and "last day" in last["message"]


async def test_reminders_can_be_switched_off_and_skip_the_paid():
    result, notifier, _ = await _reminders(date(2026, 11, 3), {**SETTINGS, "reminders_enabled": False})
    assert result["sent"] == 0
    result, _, db = await _reminders(date(2026, 11, 3))
    sql, params = next(c for c in db.calls if "FROM account_memberships am" in c[0])
    assert "nxt.end_date >= $2::date" in sql and params == (2026, date(2027, 1, 1), date(2027, 12, 31))


async def test_status_keeps_last_years_member_on_the_pay_card_until_the_deadline():
    lapsed = _m(date(2026, 1, 1), date(2026, 12, 31), status="expired")
    jan = renewal_status([lapsed], date(2027, 1, 15), SETTINGS)
    assert jan["status"] == "available" and jan["year"] == 2027 and jan["can_renew"]
    assert jan["deadline"] == "2027-01-31" and jan["days_left"] == 16 and jan["deadline_passed"] is False
    assert "31 January 2027" in jan["message"] and "member tee-time prices" in jan["message"]
    after = renewal_status([lapsed], date(2027, 2, 2), SETTINGS)
    assert after["status"] == "not_member" and after["message"] is None
    paid = _m(date(2027, 1, 10), date(2027, 12, 31), rid="m9")
    assert renewal_status([paid, lapsed], date(2027, 1, 15), SETTINGS)["message"] is None


def test_renewal_settings_defaults_and_validation():
    from src.modules.membership.renewal_settings import (
        default_deadline, render_message, validate_renewal_settings)

    assert default_deadline(date(2026, 11, 17)) == date(2027, 3, 31)
    assert default_deadline(date(2027, 1, 5)) == date(2027, 3, 31)
    assert default_deadline(date(2027, 4, 1)) == date(2028, 3, 31)
    assert validate_renewal_settings({"deadline": "2027-02-28", "reminder_interval_days": "5"}) == {
        "deadline": "2027-02-28", "reminder_interval_days": 5}
    for bad in ({"deadline": "soon"}, {"reminder_interval_days": 0}, {"message": "x" * 301}):
        with pytest.raises(Exception):
            validate_renewal_settings(bad)
    assert render_message(SETTINGS, date(2027, 2, 1), 2027) == "The 31 January 2027 deadline has passed."


async def test_switching_annual_payments_off_hides_the_card_pauses_reminders_keeps_the_paid():
    off = {**SETTINGS, "payments_enabled": False}
    cur = _m(date(2026, 1, 1), date(2026, 12, 31))
    hidden = renewal_status([cur], date(2026, 11, 20), off)
    assert hidden["status"] == "not_member" and not hidden["can_renew"] and hidden["message"] is None
    paid = _m(date(2027, 1, 1), date(2027, 12, 31), rid="m7")
    assert renewal_status([paid, cur], date(2026, 11, 20), off)["status"] == "renewed"
    result, notifier, _ = await _reminders(date(2026, 11, 20), off)
    assert result["sent"] == 0 and not notifier.publish_user_notification.await_count
