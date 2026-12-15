"""
A Paystack subscription charge for a reference we never created (recurring
billing is off): applied as next year's renewal when renewal is open,
otherwise refunded to the wallet with staff told.
"""
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.services.payment import Payment, _recurring_charge_keys

pytestmark = pytest.mark.asyncio

CHARGE = {
    "reference": "SUBCHG_1",
    "amount": 15000000,  # kobo
    "currency": "NGN",
    "paid_at": "2026-11-03T09:00:00Z",
    "customer": {"email": "Golfer@Example.com"},
    "plan": {"plan_code": "PLN_FULL"},
    "subscription_code": "SUB_1",
}


class _DB:
    def __init__(self, active_rows=None, payment_exists=False):
        self.active_rows = active_rows or []
        self.payment_exists = payment_exists
        self.calls = []
        tx = AsyncMock()
        tx.__aenter__ = AsyncMock(return_value=None)
        tx.__aexit__ = AsyncMock(return_value=None)
        self.transaction = Mock(return_value=tx)
        self.commit = AsyncMock()

    async def select(self, sql, params=()):
        self.calls.append((sql, params))
        if "FROM payment_gateways" in sql:
            return [{"id": "gw-paystack"}]
        if "FROM payment_types" in sql:
            return [{"id": "pt-membership"}]
        if "INSERT INTO payments" in sql:
            return [] if self.payment_exists else [{"id": "pay-new"}]
        if "end_date >= $2::date" in sql and "FROM account_memberships" in sql:
            return self.active_rows
        return [{"id": "x"}]


def _payment(db):
    payment = Payment(db)
    payment._find_recurring_charge_membership = AsyncMock(return_value={
        "id": "m-2026", "account_id": "a1", "membership_plan_id": "pl",
        "paystack_subscription_code": "SUB_1",
    })
    payment._notify_staff = AsyncMock()
    payment._push_dashboard_refresh = AsyncMock()
    payment.refund_payment_to_wallet = AsyncMock(return_value={
        "refund_amount": 150000.0, "wallet_balance": 150000.0,
    })
    return payment


async def test_recurring_charge_keys():
    assert _recurring_charge_keys({"reference": "r", "amount": 1}) == {}
    keys = _recurring_charge_keys(CHARGE)
    assert keys["subscription_code"] == "SUB_1" and keys["plan_code"] == "PLN_FULL"
    assert _recurring_charge_keys({"subscription": {"subscription_code": "S"}})["subscription_code"] == "S"


async def test_unknown_reference_without_subscription_is_ignored():
    db = _DB()
    db.select = AsyncMock(return_value=[])
    payment = Payment(db)
    payment._apply_recurring_membership_charge = AsyncMock()
    assert await payment.process_webhook("charge.success", {"reference": "nope"}) is False
    payment._apply_recurring_membership_charge.assert_not_awaited()


async def test_unknown_reference_with_subscription_goes_to_recurring_handler():
    db = _DB()
    db.select = AsyncMock(return_value=[])
    payment = Payment(db)
    payment._apply_recurring_membership_charge = AsyncMock(return_value=True)
    assert await payment.process_webhook("charge.success", dict(CHARGE)) is True
    payment._apply_recurring_membership_charge.assert_awaited_once()


async def test_charge_applied_as_next_year_renewal_when_open():
    db = _DB(active_rows=[{"id": "m-2026", "status": "active",
                           "start_date": date(2026, 1, 1), "end_date": date(2026, 12, 31)}])
    payment = _payment(db)
    with patch("src.modules.membership.active.club_today", return_value=date(2026, 11, 3)), patch(
        "src.modules.membership.period.insert_active_membership_row",
        new=AsyncMock(return_value="m-2027"),
    ) as insert, patch("src.services.notification.NotificationService") as notif, patch(
        "src.services.payment._disable_paystack_subscription_quietly", new=AsyncMock()
    ) as disable:
        notif.return_value.publish_user_notification = AsyncMock()
        assert await payment._apply_recurring_membership_charge("SUBCHG_1", "charge.success", CHARGE)
    kwargs = insert.await_args.kwargs
    assert (kwargs["start"], kwargs["end"]) == (date(2027, 1, 1), date(2027, 12, 31))
    assert kwargs["payment_id"] == "pay-new" and kwargs["auto_renewal"] is False
    payment.refund_payment_to_wallet.assert_not_awaited()
    insert_sql, params = next(c for c in db.calls if "INSERT INTO payments" in c[0])
    assert params[0] == "SUBCHG_1" and str(params[2]) == "150000.00"
    assert params[8]["coverage_year"] == 2027 and params[8]["source"] == "paystack_recurring_charge"
    disable.assert_awaited_once_with("SUB_1")
    assert any("SET auto_renewal = false" in sql for sql, _ in db.calls)
    assert payment._notify_staff.await_args.kwargs["notification_type"] == "recurring_charge_applied"


async def test_charge_refunded_when_renewal_not_open():
    db = _DB()
    payment = _payment(db)
    with patch("src.modules.membership.active.club_today", return_value=date(2026, 7, 3)), patch(
        "src.modules.membership.period.insert_active_membership_row", new=AsyncMock()
    ) as insert, patch("src.services.notification.NotificationService") as notif, patch(
        "src.services.payment._disable_paystack_subscription_quietly", new=AsyncMock()
    ):
        notif.return_value.publish_user_notification = AsyncMock()
        assert await payment._apply_recurring_membership_charge("SUBCHG_1", "charge.success", CHARGE)
    insert.assert_not_awaited()
    refund = payment.refund_payment_to_wallet.await_args
    assert refund.args[:2] == ("pay-new", "a1")
    assert payment._notify_staff.await_args.kwargs["notification_type"] == "recurring_charge_refunded"
    msg = notif.return_value.publish_user_notification.await_args.kwargs
    assert msg["user_id"] == "a1" and "refunded" in msg["message"]


async def test_charge_refunded_when_next_year_already_covered():
    db = _DB(active_rows=[{"id": "m-2027", "status": "active",
                           "start_date": date(2027, 1, 1), "end_date": date(2027, 12, 31)}])
    payment = _payment(db)
    with patch("src.modules.membership.active.club_today", return_value=date(2026, 11, 20)), patch(
        "src.modules.membership.period.insert_active_membership_row", new=AsyncMock()
    ) as insert, patch("src.services.notification.NotificationService") as notif, patch(
        "src.services.payment._disable_paystack_subscription_quietly", new=AsyncMock()
    ):
        notif.return_value.publish_user_notification = AsyncMock()
        await payment._apply_recurring_membership_charge("SUBCHG_1", "charge.success", CHARGE)
    insert.assert_not_awaited()
    payment.refund_payment_to_wallet.assert_awaited_once()
    assert "already covered" in payment.refund_payment_to_wallet.await_args.kwargs["reason"]


async def test_redelivered_charge_is_not_applied_twice():
    db = _DB(payment_exists=True)
    payment = _payment(db)
    with patch("src.modules.membership.active.club_today", return_value=date(2026, 11, 3)), patch(
        "src.modules.membership.period.insert_active_membership_row", new=AsyncMock()
    ) as insert:
        assert await payment._apply_recurring_membership_charge("SUBCHG_1", "charge.success", CHARGE)
    insert.assert_not_awaited()
    payment.refund_payment_to_wallet.assert_not_awaited()


async def test_unmatched_recurring_charge_alerts_staff():
    payment = Payment(_DB())
    payment._find_recurring_charge_membership = AsyncMock(return_value=None)
    payment._notify_staff = AsyncMock()
    assert await payment._apply_recurring_membership_charge("SUBCHG_9", "charge.success", CHARGE) is False
    assert payment._notify_staff.await_args.kwargs["notification_type"] == "recurring_charge_unmatched"
