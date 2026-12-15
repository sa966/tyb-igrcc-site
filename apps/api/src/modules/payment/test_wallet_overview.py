"""
Admin wallet overview: top-up classification, club-month boundary, totals
over the filtered set, sort whitelist, and staff/admin-only access.
"""
import json
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from src.modules.payment.wallet_overview import (
    SORTS,
    WalletOverview,
    classify_topup,
    club_month_start,
)

pytestmark = pytest.mark.asyncio


async def test_classify_topup():
    assert classify_topup("paystack", False, "card") == "paystack"
    assert classify_topup("Paystack", None, None) == "paystack"
    assert classify_topup(" PAYSTACK ", False, "bank_transfer") == "paystack"
    assert classify_topup("paystack", True, "card") == "manual"
    assert classify_topup("paystack", False, "manual") == "manual"
    assert classify_topup("manual", False, "cash") == "manual"
    assert classify_topup("wallet", False, "manual") == "manual"  # admin credit
    assert classify_topup(None, None, None) == "manual"  # no linked payment


async def test_club_month_start_uses_lagos_time():
    # 23:30 UTC on Sep 30 is already Oct 1 in Lagos (UTC+1).
    start = club_month_start(datetime(2026, 9, 30, 23, 30, tzinfo=timezone.utc))
    assert (start.year, start.month, start.day, start.hour) == (2026, 10, 1, 0)
    assert start.utcoffset().total_seconds() == 3600


async def test_summary_splits_paystack_and_manual(mock_db):
    mock_db.select = AsyncMock(
        side_effect=[
            [{"total_balance": Decimal("150000.00"), "total_wallets": 5,
              "funded_wallets": 3, "average_balance": Decimal("50000.000000")}],
            [
                {"type": "topup", "gateway_name": "Paystack", "is_manual": False,
                 "method": "card", "this_month": True, "amount": Decimal("20000")},
                {"type": "topup", "gateway_name": "paystack", "is_manual": False,
                 "method": "card", "this_month": False, "amount": Decimal("30000")},
                {"type": "topup", "gateway_name": "wallet", "is_manual": True,
                 "method": "manual", "this_month": True, "amount": Decimal("5000")},
                {"type": "topup", "gateway_name": None, "is_manual": None,
                 "method": None, "this_month": False, "amount": Decimal("1000")},
                {"type": "topup", "gateway_name": "paystack", "is_manual": True,
                 "method": "manual", "this_month": True, "amount": Decimal("700")},
                {"type": "debit", "gateway_name": "wallet", "is_manual": True,
                 "method": "wallet", "this_month": True, "amount": Decimal("4000")},
                {"type": "debit", "gateway_name": None, "is_manual": None,
                 "method": None, "this_month": False, "amount": Decimal("6000")},
            ],
            [{"account_id": "a1", "balance": Decimal("90000"), "first_name": "Ada",
              "last_name": "Obi", "email": "ada@x.com", "tybid": "TYB1",
              "membership_number": "M1"}],
        ]
    )
    out = await WalletOverview(mock_db).summary()

    assert out["total_balance"] == 150000.0
    assert out["funded_wallets"] == 3 and out["total_wallets"] == 5
    assert out["average_balance"] == 50000.0
    assert out["topups_this_month"] == {"paystack": 20000.0, "manual": 5700.0, "total": 25700.0}
    assert out["topups_all_time"] == {"paystack": 50000.0, "manual": 6700.0, "total": 56700.0}
    assert out["spend_this_month"] == 4000.0
    assert out["spend_all_time"] == 10000.0
    assert out["top_holders"] == [{
        "account_id": "a1", "name": "Ada Obi", "email": "ada@x.com",
        "tybid": "TYB1", "membership_number": "M1", "balance": 90000.0,
    }]
    # The month boundary is passed as a bound parameter.
    flow_call = mock_db.select.await_args_list[1]
    assert isinstance(flow_call.args[1][0], datetime)


async def test_summary_empty_db(mock_db):
    mock_db.select = AsyncMock(side_effect=[
        [{"total_balance": 0, "total_wallets": 0, "funded_wallets": 0, "average_balance": 0}],
        [],
        [],
    ])
    out = await WalletOverview(mock_db).summary()
    assert out["total_balance"] == 0.0
    assert out["topups_this_month"]["total"] == 0.0
    assert out["top_holders"] == []


def _row(account_id, balance):
    return {
        "account_id": account_id, "balance": Decimal(balance), "first_name": "A",
        "last_name": account_id, "email": None, "phone_number": None, "tybid": None,
        "membership_number": None, "topups_total": Decimal(balance),
        "spend_total": Decimal(0), "last_activity_at": None,
    }


async def test_list_accounts_totals_cover_filtered_set(mock_db):
    mock_db.select = AsyncMock(side_effect=[
        [_row("a1", "500"), _row("a2", "300")],
        [{"count": 7, "balance": Decimal("1234.50")}],
    ])
    out = await WalletOverview(mock_db).list_accounts(
        q="ada", funded_only=True, page=1, page_size=2
    )
    assert len(out["data"]) == 2
    assert out["totals"] == {"balance": 1234.5, "count": 7}
    assert out["meta"] == {"page": 1, "page_size": 2, "total": 7, "total_pages": 4}

    page_sql, page_params = mock_db.select.await_args_list[0].args
    totals_sql, totals_params = mock_db.select.await_args_list[1].args
    # Same filter on both queries; the totals query is not paginated.
    for sql in (page_sql, totals_sql):
        assert "ILIKE $1" in sql and "w.balance > 0" in sql
    assert "LIMIT" not in totals_sql
    assert page_params == ("%ada%", 2, 0)
    assert totals_params == ("%ada%",)


async def test_list_accounts_search_is_parameterised(mock_db):
    mock_db.select = AsyncMock(side_effect=[[], [{"count": 0, "balance": 0}]])
    evil = "x'; DROP TABLE wallets; --"
    out = await WalletOverview(mock_db).list_accounts(q=evil)
    sql, params = mock_db.select.await_args_list[0].args
    assert evil not in sql
    assert params[0] == f"%{evil}%"
    assert out["data"] == [] and out["meta"]["total_pages"] == 0


@pytest.mark.parametrize("sort", sorted(SORTS))
async def test_list_accounts_whitelisted_sorts(mock_db, sort):
    mock_db.select = AsyncMock(side_effect=[[], [{"count": 0, "balance": 0}]])
    await WalletOverview(mock_db).list_accounts(sort=sort, page=3, page_size=10)
    sql, params = mock_db.select.await_args_list[0].args
    assert f"ORDER BY {SORTS[sort]}" in sql
    assert params == (10, 20)


async def test_list_accounts_default_sort_is_balance_desc(mock_db):
    mock_db.select = AsyncMock(side_effect=[[], [{"count": 0, "balance": 0}]])
    await WalletOverview(mock_db).list_accounts()
    sql = mock_db.select.await_args_list[0].args[0]
    assert f"ORDER BY {SORTS['balance_desc']}" in sql
    assert "w.balance > 0" not in sql  # funded_only defaults to false


@pytest.mark.parametrize("sort", ["w.balance; DROP TABLE wallets", "balance", "id DESC"])
async def test_list_accounts_rejects_unknown_sort(mock_db, sort):
    mock_db.select = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await WalletOverview(mock_db).list_accounts(sort=sort)
    assert exc.value.status_code == 400
    mock_db.select.assert_not_awaited()


async def test_summary_endpoint_requires_admin_or_staff(mock_db):
    from src.modules.payment.router import get_admin_wallet_summary

    with pytest.raises(HTTPException) as exc:
        await get_admin_wallet_summary(mock_db, {"sub": "u", "account_type": "golfer"})
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await get_admin_wallet_summary(mock_db, {"sub": "u", "account_type": "starter"})
    assert exc.value.status_code == 403


async def test_accounts_endpoint_requires_admin_or_staff(mock_db):
    from src.modules.payment.router import list_admin_wallet_accounts

    with pytest.raises(HTTPException) as exc:
        await list_admin_wallet_accounts(
            None, "balance_desc", False, 1, 20, mock_db, {"sub": "u", "account_type": "golfer"}
        )
    assert exc.value.status_code == 403


async def test_accounts_endpoint_returns_oklist_with_totals(mock_db):
    from src.modules.payment.router import list_admin_wallet_accounts

    mock_db.select = AsyncMock(side_effect=[[], [{"count": 0, "balance": 0}]])
    resp = await list_admin_wallet_accounts(
        None, "balance_desc", False, 1, 20, mock_db, {"sub": "u", "account_type": "admin"}
    )
    body = json.loads(resp.body)
    assert body["data"] == []
    assert body["totals"] == {"balance": 0.0, "count": 0}
    assert body["meta"]["total"] == 0


async def test_summary_endpoint_staff_ok(mock_db):
    from src.modules.payment.router import get_admin_wallet_summary

    mock_db.select = AsyncMock(side_effect=[
        [{"total_balance": 0, "total_wallets": 0, "funded_wallets": 0, "average_balance": 0}],
        [],
        [],
    ])
    resp = await get_admin_wallet_summary(mock_db, {"sub": "u", "account_type": "admin"})
    assert resp is not None
