"""
Tournament entry payments: a second payment for an entry already held is
refunded to the wallet (staff told); members-only eligibility and member
pricing both use membership on the tournament start date.
"""
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.tournament.manager import TournamentManager

pytestmark = pytest.mark.asyncio

T_ID = "123e4567-e89b-12d3-a456-426614174000"
ACC = "123e4567-e89b-12d3-a456-426614174002"
PAY = {"id": "pay-2", "reference": "ref2", "status": "completed",
       "metadata": {"tournament_id": T_ID, "account_id": ACC}}


@pytest.fixture
def mock_db(mock_db):
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    return mock_db


def _manager(mock_db, existing, verify_status="completed"):
    manager = TournamentManager(mock_db)
    svc = manager.service
    svc.repository.get_data = AsyncMock(return_value={"data": [PAY]})
    svc.repository.get_existing_registration = AsyncMock(return_value=existing)
    svc.payment_service.verify_payment = AsyncMock(return_value={"status": verify_status})
    svc.payment_service.refund_payment_to_wallet = AsyncMock(return_value={
        "refund_amount": 20000.0, "wallet_balance": 20000.0, "already_refunded": False,
    })
    svc.payment_service._notify_staff = AsyncMock()
    svc.notification_service.publish_user_notification = AsyncMock()
    return manager


async def test_second_payment_for_held_entry_is_refunded_to_wallet(mock_db):
    existing = {"id": "reg-1", "status": "confirmed", "payment_id": "pay-1"}
    manager = _manager(mock_db, existing)
    result = await manager.service.confirm_tournament_payment("ref2")
    assert result["status"] == "refunded" and result["reason"] == "duplicate_tournament_payment"
    refund = manager.service.payment_service.refund_payment_to_wallet.await_args
    assert refund.args == ("pay-2", ACC)
    assert refund.kwargs["context"]["refund_trigger"] == "duplicate_tournament_payment"
    staff = manager.service.payment_service._notify_staff.await_args.kwargs
    assert staff["notification_type"] == "tournament_duplicate_payment_refunded"
    golfer = manager.service.notification_service.publish_user_notification.await_args.kwargs
    assert golfer["user_id"] == ACC and "refunded to your wallet" in golfer["message"]


async def test_same_payment_confirmed_twice_is_idempotent_not_refunded(mock_db):
    existing = {"id": "reg-1", "status": "pending", "payment_id": "pay-2"}
    manager = _manager(mock_db, existing)
    result = await manager.service.confirm_tournament_payment("ref2")
    assert result.get("idempotent") is True
    manager.service.payment_service.refund_payment_to_wallet.assert_not_awaited()


async def test_unsettled_second_payment_is_not_refunded(mock_db):
    existing = {"id": "reg-1", "status": "confirmed", "payment_id": "pay-1"}
    manager = _manager(mock_db, existing, verify_status="pending")
    result = await manager.service.confirm_tournament_payment("ref2")
    assert result["message"] == "You are already registered for this tournament"
    manager.service.payment_service.refund_payment_to_wallet.assert_not_awaited()


async def test_duplicate_refund_failure_alerts_staff(mock_db):
    existing = {"id": "reg-1", "status": "confirmed", "payment_id": "pay-1"}
    manager = _manager(mock_db, existing)
    manager.service.payment_service.refund_payment_to_wallet = AsyncMock(
        side_effect=RuntimeError("wallet down")
    )
    result = await manager.service.confirm_tournament_payment("ref2")
    assert result["status"] == "refund_pending"
    staff = manager.service.payment_service._notify_staff.await_args.kwargs
    assert staff["notification_type"] == "tournament_duplicate_refund_failed"


async def test_race_lost_under_lock_is_refunded(mock_db):
    # Free at the fast path; another confirmation registered meanwhile.
    manager = _manager(mock_db, None)
    svc = manager.service
    svc.repository.get_existing_registration = AsyncMock(side_effect=[
        None, {"id": "reg-1", "status": "pending", "payment_id": "pay-1"},
    ])
    svc.repository.get_tournament_details = AsyncMock(return_value={"id": T_ID, "name": "Cup"})
    svc._locked_capacity_state = AsyncMock(return_value=(None, 0))
    svc._validate_handicap = AsyncMock(return_value=None)
    svc._freeze_handicap = AsyncMock(return_value={})
    result = await svc.confirm_tournament_payment("ref2")
    assert result["status"] == "refunded"
    svc.payment_service.refund_payment_to_wallet.assert_awaited_once()


async def test_members_only_eligibility_uses_tournament_start_date(mock_db):
    manager = TournamentManager(mock_db)
    svc = manager.service
    tournament = {"id": T_ID, "status": "open_registration", "is_active": True,
                  "participation_type": "members_only", "start_date": date(2027, 1, 20),
                  "entry_fee": 0}
    svc.repository.get_data = AsyncMock(return_value={"data": [tournament]})
    # Member today (2026) but not on 20 Jan 2027 -> refused.
    svc.repository.account_has_active_membership = AsyncMock(
        side_effect=lambda account_id, on_date=None: on_date is None
    )
    with pytest.raises(HTTPException) as exc:
        await svc.register_for_tournament(T_ID, ACC, {})
    assert exc.value.status_code == 403
    assert svc.repository.account_has_active_membership.await_args.kwargs["on_date"] == date(2027, 1, 20)


async def test_member_on_start_date_is_eligible_and_gets_member_price(mock_db):
    manager = TournamentManager(mock_db)
    svc = manager.service
    tournament = {"id": T_ID, "status": "open_registration", "is_active": True,
                  "participation_type": "members_only", "start_date": date(2027, 1, 20),
                  "entry_fee_member": 10000, "entry_fee_non_member": 25000, "entry_fee": 25000}

    async def get_data(table, filters=None, **_):
        if table == "accounts":
            return {"data": [{"id": ACC, "email": "g@x.com", "email_verified": True}]}
        return {"data": [tournament]}

    svc.repository.get_data = AsyncMock(side_effect=get_data)
    svc.repository.get_existing_registration = AsyncMock(return_value=None)
    calls = []

    async def has_membership(account_id, on_date=None):
        calls.append(on_date)
        return on_date == date(2027, 1, 20)  # renewed for 2027 only

    svc.repository.account_has_active_membership = AsyncMock(side_effect=has_membership)
    svc._initiate_tournament_payment = AsyncMock(return_value={"payment_id": "p"})
    with patch("src.utils.email_gate.require_verified_email", return_value="g@x.com"):
        await svc.register_for_tournament(T_ID, ACC, {})
    assert calls and all(d == date(2027, 1, 20) for d in calls)
    amount = svc._initiate_tournament_payment.await_args.args[2]
    assert amount == 10000.0
    assert svc._initiate_tournament_payment.await_args.args[5]["fee_tier"] == "member"
