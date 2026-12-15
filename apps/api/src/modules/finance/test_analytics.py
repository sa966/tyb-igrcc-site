from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from .analytics import _sales_summary
from .router import finance_analytics


def test_annual_revenue_includes_one_off_dues_and_credits_beneficiary():
    payments = [
        {"type_code": "membership", "fee_kind": "annual", "amount": 70000,
         "member_account_id": "member", "account_id": "payer"},
        {"type_code": "annual_subscription", "amount": 70000, "account_id": "member"},
        {"type_code": "membership", "fee_kind": "joining", "amount": 20000},
    ]
    refunds = [{"type_code": "membership", "fee_kind": "annual", "amount": 10000}]
    result = _sales_summary(payments, refunds)

    assert result["annual_members"] == 1
    assert result["annual"]["transactions"] == 2
    assert result["annual"]["net"] == Decimal("130000")
    assert result["net_revenue"] == Decimal("150000")


@pytest.mark.asyncio
async def test_finance_access_does_not_expose_named_flights(mock_db):
    request = SimpleNamespace(query_params={"start": "2026-01-01", "end": "2026-01-31"})
    user = {"sub": "operator", "account_type": "staff", "permissions": {"payments": "view"}}
    with patch("src.modules.finance.router.OperationsAnalytics") as analytics:
        analytics.return_value.operations = AsyncMock(return_value={})
        await finance_analytics(request, mock_db, user)
        analytics.return_value.operations.assert_awaited_once_with(request.query_params, include_flights=False)


@pytest.mark.asyncio
async def test_analytics_requires_finance_access(mock_db):
    request = SimpleNamespace(query_params={})
    user = {"sub": "operator", "account_type": "staff", "permissions": {"starter": "manage"}}
    with patch("src.modules.finance.router.OperationsAnalytics") as analytics, pytest.raises(HTTPException) as error:
        await finance_analytics(request, mock_db, user)
    assert error.value.status_code == 403
    analytics.assert_not_called()


def test_analytics_downloads_embed_charts_and_keep_names_as_text():
    from datetime import date
    from io import BytesIO

    from openpyxl import load_workbook

    from .analytics_export import analytics_download

    first_day = date(2026, 11, 1)
    amount = _sales_summary(
        [{"type_code": "annual_subscription", "amount": 70000, "account_id": "member"}], [],
    )
    report = {
        "period": {"start": first_day, "end": first_day},
        "previous": None,
        "sales": amount,
        "trend": {"cadence": "day", "points": [{"date": first_day, "revenue": 70000, "annual": 70000, "tee_times": 0}]},
        "capacity": {"capacity": 4, "reserved": 2, "confirmed": 1, "awaiting_payment": 0,
                     "expired_payment": 0, "cancelled": 0, "past_confirmed": 1, "past_checked_in": 1},
        "bands": [],
        "play": {"bookers": 1, "repeat_bookers": 0, "club_rounds": 1, "completed_rounds": 1,
                 "booking_linked_rounds": 1, "tournaments": 0, "confirmed_tournament_entries": 0},
        "flights": [{"first_name": "=This is a golfer name", "second_name": "Golfer Beta",
                     "shared_flights": 2, "shared_days": 2, "last_play_date": first_day}],
    }
    workbook = load_workbook(BytesIO(analytics_download(report, "xlsx")))
    assert all(len(workbook[sheet]._charts) == 1 for sheet in ("Revenue trend", "Revenue mix", "Booking outcomes"))
    assert workbook["Revenue mix"]["E2"].value == 70000
    assert workbook["Repeat flights"]["A2"].data_type == "s"
    assert analytics_download(report, "pdf").startswith(b"%PDF")


@pytest.mark.asyncio
async def test_analytics_export_uses_the_same_permissions_and_period(mock_db):
    from datetime import date

    from .router import finance_analytics_export

    request = SimpleNamespace(query_params={"start": "2026-11-01", "end": "2026-11-30", "format": "xlsx"})
    user = {"sub": "operator", "account_type": "staff", "permissions": {"payments": "view"}}
    report = {"period": {"start": date(2026, 11, 1), "end": date(2026, 11, 30)}, "flights": None}
    with patch("src.modules.finance.router.OperationsAnalytics") as analytics, \
         patch("src.modules.finance.router.analytics_download", return_value=b"PK file") as export:
        analytics.return_value.operations = AsyncMock(return_value=report)
        response = await finance_analytics_export(request, "xlsx", mock_db, user)

    analytics.return_value.operations.assert_awaited_once_with(request.query_params, include_flights=False)
    export.assert_called_once_with(report, "xlsx")
    assert "golf-operations-2026-11-01_2026-11-30.xlsx" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "private, no-store"
