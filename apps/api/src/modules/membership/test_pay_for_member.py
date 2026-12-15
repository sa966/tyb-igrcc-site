"""Pay for another member: outstanding-year computation and that a year already
covered (or out of range) can't be paid for."""
from contextlib import asynccontextmanager
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest

from fastapi import HTTPException

from src.modules.membership.service import MembershipService

pytestmark = pytest.mark.asyncio


@asynccontextmanager
async def transaction():
    yield


BENE = "11111111-1111-4111-8111-111111111111"
PLAN = {"id": "plan-1", "plan_name": "Full", "recurring_fee": 70000}
ACCT = {"id": BENE, "first_name": "Ada", "middle_name": None, "last_name": "Obi",
        "email": "ada@example.com", "membership_number": "TYB/0123", "tybid": "0123"}


def _service(mock_db, membership_rows):
    service = MembershipService(mock_db)

    async def select(query, params=None):
        if "FROM accounts WHERE id" in query:
            return [ACCT]
        if "FROM account_memberships" in query:
            return membership_rows
        return []

    service.db.select = AsyncMock(side_effect=select)
    # get_data() with an id filter returns the record dict directly (see
    # core.manager.get_data), not a {"data": [...]} envelope.
    service.get_data = AsyncMock(return_value=PLAN)
    return service


def _year_rows(years):
    return [{"membership_plan_id": "plan-1", "status": "active",
             "start_date": date(y, 1, 1), "end_date": date(y, 12, 31)} for y in years]


async def test_outstanding_lists_unpaid_years_default_current(mock_db):
    # Covered 2023 + 2024; current year 2026 (June, so renewal not open) → 2025 & 2026 payable.
    service = _service(mock_db, _year_rows([2023, 2024]))
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 6, 15)):
        out = await service.get_member_outstanding(BENE)
    assert out["payable_years"] == [2025, 2026]
    assert out["outstanding_years"] == [2025]      # past unpaid
    assert out["default_year"] == 2026             # current year by default
    assert out["annual_fee"] == 70000
    assert out["can_pay"] is True
    assert out["beneficiary"]["name"] == "Ada Obi"


async def test_fully_paid_member_defaults_to_current_year_only(mock_db):
    service = _service(mock_db, _year_rows([2025, 2026]))
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 6, 15)):
        out = await service.get_member_outstanding(BENE)
    assert out["payable_years"] == []
    assert out["can_pay"] is False
    assert out["reason"] == "This member is fully paid up."


async def test_pay_for_member_rejects_covered_year(mock_db):
    service = _service(mock_db, _year_rows([2023, 2024]))
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 6, 15)):
        with pytest.raises(HTTPException) as ei:
            await service.pay_for_member(
                {"payer_account_id": "payer", "beneficiary_account_id": BENE, "years": [2024]}
            )
    assert "can't be paid" in str(ei.value).lower()


async def test_switch_off_blocks_pay_for_member(mock_db):
    service = _service(mock_db, _year_rows([2023, 2024]))
    off = AsyncMock(return_value={"payments_enabled": False})
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 6, 15)), \
         patch("src.modules.membership.renewal_settings.get_renewal_settings", off):
        out = await service.get_member_outstanding(BENE)
        assert out["can_pay"] is False
        assert "isn't open" in out["reason"]
        with pytest.raises(HTTPException):
            await service.pay_for_member(
                {"payer_account_id": "payer", "beneficiary_account_id": BENE, "years": [2025]}
            )


async def test_staff_checkout_uses_member_email_and_server_price(mock_db):
    mock_db.transaction = transaction
    service = _service(mock_db, _year_rows([2025]))
    service._payment_type_id_for_fee = AsyncMock(return_value="annual-dues")
    service.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "payment-id", "authorization_url": "https://checkout.paystack.com/test",
        "payment_reference": "PAY_TEST", "amount": 70000,
    })
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 6, 15)), \
         patch("src.modules.membership.service.create_pending_membership", new=AsyncMock(return_value="membership-id")):
        checkout = await service.pay_for_member(
            {"payer_account_id": "staff-id", "beneficiary_account_id": BENE, "years": [2026]},
            staff_checkout_key="request-id",
        )
    assert checkout["total_amount"] == 70000
    provider_args = service.payment_manager.initialize_payment.await_args.kwargs
    assert provider_args["email"] == "ada@example.com"
    assert provider_args["payment_type_id"] == "annual-dues"
    assert provider_args["metadata"]["account_id"] == BENE
    assert provider_args["metadata"]["payer_account_id"] == "staff-id"


async def test_staff_checkout_reuses_same_request(mock_db):
    from types import SimpleNamespace
    from uuid import UUID

    from src.modules.membership.router import start_staff_subscription_checkout

    request = SimpleNamespace(json=AsyncMock(return_value={"checkout_key": BENE, "years": [2026]}))
    mock_db.transaction = transaction
    mock_db.select.side_effect = [
        [{"id": UUID(BENE)}],
        [{"payment_reference": "PAY_SAME", "authorization_url": "https://checkout.paystack.com/test",
          "total_amount": 70000, "years": [2026]}],
    ]
    with patch("src.modules.membership.router.MembershipManager") as manager:
        response = await start_staff_subscription_checkout(
            UUID(BENE), request, mock_db, {"sub": "clerk-id", "account_type": "admin"},
        )
    manager.assert_not_called()
    assert b"PAY_SAME" in response.body


async def test_staff_checkout_requires_membership_management(mock_db):
    from types import SimpleNamespace
    from uuid import UUID

    from src.modules.membership.router import start_staff_subscription_checkout

    request = SimpleNamespace(json=AsyncMock())
    with pytest.raises(HTTPException) as error:
        await start_staff_subscription_checkout(
            UUID(BENE), request, mock_db, {"sub": "golfer-id", "account_type": "golfer"},
        )
    assert error.value.status_code == 403
    request.json.assert_not_awaited()


async def test_staff_verify_is_scoped_to_member_and_checkout(mock_db):
    from types import SimpleNamespace
    from uuid import UUID

    from src.modules.membership.router import verify_staff_subscription_checkout

    request = SimpleNamespace(json=AsyncMock(return_value={"payment_reference": "PAY_OTHER"}))
    mock_db.select.return_value = []
    with patch("src.modules.membership.router.Payment") as payment, pytest.raises(HTTPException) as error:
        await verify_staff_subscription_checkout(
            UUID(BENE), request, mock_db, {"sub": "clerk-id", "account_type": "admin"},
        )
    assert error.value.status_code == 404
    assert mock_db.select.await_args.args[1] == ("PAY_OTHER", BENE)
    payment.assert_not_called()
