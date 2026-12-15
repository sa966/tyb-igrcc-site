"""
Tests for dashboard module (manager and router-level smoke where applicable).
"""
import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock, Mock, patch

from src.modules.dashboard.manager import DashboardManager


pytestmark = pytest.mark.asyncio


async def test_get_dashboard_data_all_sections(mock_db):
    manager = DashboardManager(mock_db)
    mock_db.select = AsyncMock(return_value=[{"total": 100}])
    result = await manager.get_dashboard_data()
    assert isinstance(result, dict)
    # Should include overview by default
    assert "overview" in result


async def test_get_dashboard_data_with_filters(mock_db):
    manager = DashboardManager(mock_db)
    mock_db.select = AsyncMock(return_value=[{"total": 50}])
    options = {"filter": "payments,rounds"}
    result = await manager.get_dashboard_data(options)
    assert isinstance(result, dict)
    # Only requested sections should be present
    assert "payments" in result
    assert "rounds" in result
    assert "overview" not in result


async def test_app_usage_counts_only_app_activity(mock_db):
    manager = DashboardManager(mock_db)
    mock_db.select = AsyncMock(
        side_effect=[
            [{"app_users": 3, "active_7d": 2, "active_30d": 3, "members": 10, "members_on_app": 1, "push_reachable": 2}],
            [{"platform": "android", "users": 2}],
            [{"version": "1.1.3", "users": 3}],
            [{"day": "2026-10-19", "signups": 1, "activations": 0}],
        ]
    )
    result = await manager.get_app_usage({"days": "3"})
    assert result["days"] == 3 and result["totals"]["app_users"] == 3
    activity_sql = mock_db.select.await_args_list[0].args[0]
    assert "okhttp" in activity_sql and "Mozilla" not in activity_sql
    assert "device_tokens" in activity_sql and "is_guest" in activity_sql


# Obsolete tests for private methods that have moved to Service/Repository
# async def test_fetch_overview(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"total_members": 100, "total_revenue": 50000}])
#     result = await manager._fetch_overview()
#     assert isinstance(result, dict)
# 
# 
# async def test_fetch_membership_summary(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"plan_name": "Basic", "total_members": 50}])
#     result = await manager._fetch_membership_summary({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_membership_summary_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"plan_name": "Basic", "total_members": 50},
#         {"plan_name": "Premium", "total_members": 30}
#     ])
#     options = {"membership_limit": 1}
#     result = await manager._fetch_membership_summary(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_payment_summary(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"payment_date": "2024-01-01", "total_amount": 1000}])
#     result = await manager._fetch_payment_summary({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_payment_summary_with_days(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"payment_date": "2024-01-01", "total_amount": 1000},
#         {"payment_date": "2024-01-02", "total_amount": 2000}
#     ])
#     options = {"payment_days": 7, "payment_limit": 1}
#     result = await manager._fetch_payment_summary(options)
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_active_tournaments(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"tournament_name": "Test", "status_category": "upcoming"}])
#     result = await manager._fetch_active_tournaments({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_active_tournaments_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"tournament_name": "Test 1", "status_category": "upcoming"}
#     ])
#     options = {"tournament_limit": 1}
#     result = await manager._fetch_active_tournaments(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_active_tournaments_excludes_status_when_requested(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(
#         return_value=[{"tournament_name": "Test", "status_category": "upcoming"}]
#     )
#     options = {"include_status": False}
#     result = await manager._fetch_active_tournaments(options)
#     assert "status_category" not in result[0]
# 
# 
# async def test_fetch_active_rounds(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"round_name": "Test", "status_category": "upcoming"}])
#     result = await manager._fetch_active_rounds({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_active_rounds_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"round_name": "Test 1", "status_category": "upcoming"}
#     ])
#     options = {"round_limit": 1}
#     result = await manager._fetch_active_rounds(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_active_rounds_excludes_status_when_requested(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(
#         return_value=[{"round_name": "Test", "status_category": "upcoming"}]
#     )
#     options = {"include_status": False}
#     result = await manager._fetch_active_rounds(options)
#     assert "status_category" not in result[0]
# 
# 
# async def test_fetch_round_leaderboards(mock_db, sample_round_id):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{
#         "account_id": "acc1",
#         "total_score": 72,
#         "position": 1
#     }])
#     options = {"leaderboard_round_id": sample_round_id}
#     result = await manager._fetch_round_leaderboards(options)
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_round_scores_with_round_id(mock_db, sample_round_id):
#     manager = DashboardManager(mock_db)
#     with patch("src.modules.round.manager.RoundManager") as mock_round_mgr:
#         mock_manager_instance = AsyncMock()
#         mock_manager_instance.get_round_with_scores = AsyncMock(return_value={
#             "id": sample_round_id,
#             "name": "Test Round",
#             "scores": []
#         })
#         mock_round_mgr.return_value = mock_manager_instance
#         options = {"round_scores_round_id": sample_round_id}
#         result = await manager._fetch_round_scores(options)
#         assert result is not None
# 
# 
# async def test_fetch_round_scores_no_round_id(mock_db):
#     manager = DashboardManager(mock_db)
#     result = await manager._fetch_round_scores({})
#     assert result is None
# 
# 
# async def test_get_round_scores(mock_db, sample_round_id):
#     manager = DashboardManager(mock_db)
#     with patch("src.modules.round.manager.RoundManager") as mock_round_mgr:
#         mock_manager_instance = AsyncMock()
#         mock_manager_instance.get_round_with_scores = AsyncMock(return_value={
#             "id": sample_round_id,
#             "name": "Test Round",
#             "scores": []
#         })
#         mock_round_mgr.return_value = mock_manager_instance
#         result = await manager.get_round_scores(sample_round_id)
#         assert isinstance(result, dict)
# 
# 
# async def test_get_round_scores_not_found(mock_db, sample_round_id):
#     manager = DashboardManager(mock_db)
#     with patch("src.modules.round.manager.RoundManager") as mock_round_mgr:
#         mock_manager_instance = AsyncMock()
#         mock_manager_instance.get_round_with_scores = AsyncMock(return_value=None)
#         mock_round_mgr.return_value = mock_manager_instance
#         result = await manager.get_round_scores(sample_round_id)
#         assert result == {}
# 
# 
# async def test_fetch_revenue_analytics(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"revenue_month": "2024-01", "total_revenue": 10000}])
#     result = await manager._fetch_revenue_analytics({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_revenue_analytics_with_months(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"revenue_month": "2024-01", "total_revenue": 10000},
#         {"revenue_month": "2024-02", "total_revenue": 15000}
#     ])
#     options = {"revenue_months": 1}
#     result = await manager._fetch_revenue_analytics(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_tee_time_utilization(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"tee_date": "2024-01-01", "utilization_rate": 0.8}])
#     result = await manager._fetch_tee_time_utilization({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_tee_time_utilization_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"tee_date": "2024-01-01", "utilization_rate": 0.8},
#         {"tee_date": "2024-01-02", "utilization_rate": 0.9}
#     ])
#     options = {"tee_time_limit": 1}
#     result = await manager._fetch_tee_time_utilization(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_player_performance(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"account_id": "acc1", "total_rounds": 10}])
#     result = await manager._fetch_player_performance({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_player_performance_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"account_id": "acc1", "total_rounds": 10}
#     ])
#     options = {"performance_limit": 1}
#     result = await manager._fetch_player_performance(options)
#     assert len(result) == 1
# 
# 
# async def test_fetch_handicap_progression(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[{"account_id": "acc1", "handicap": 15.0}])
#     result = await manager._fetch_handicap_progression({})
#     assert isinstance(result, list)
# 
# 
# async def test_fetch_handicap_progression_with_limit(mock_db):
#     manager = DashboardManager(mock_db)
#     mock_db.select = AsyncMock(return_value=[
#         {"account_id": "acc1", "handicap": 15.0}
#     ])
#     options = {"handicap_limit": 1}
#     result = await manager._fetch_handicap_progression(options)
#     assert len(result) == 1
# 
# 
# async def test_parse_filters_none(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_filters(None)
#     assert len(result) > 0
# 
# 
# async def test_parse_filters_string(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_filters("payments,rounds")
#     assert "payments" in result
#     assert "rounds" in result
# 
# 
# async def test_parse_filters_list(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_filters(["payments", "rounds"])
#     assert "payments" in result
#     assert "rounds" in result
# 
# 
# async def test_parse_positive_int_none(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int(None)
#     assert result is None
# 
# 
# async def test_parse_positive_int_valid(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int("10")
#     assert result == 10
# 
# 
# async def test_parse_positive_int_invalid(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int("invalid")
#     assert result is None
# 
# 
# async def test_parse_positive_int_with_default(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int(None, default=5)
#     assert result == 5
# 
# 
# async def test_parse_positive_int_with_minimum(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int("-5", minimum=0)
#     assert result == 0
# 
# 
# async def test_parse_positive_int_with_maximum(mock_db):
#     manager = DashboardManager(mock_db)
#     result = manager._parse_positive_int("100", maximum=50)
#     assert result == 50


async def test_get_dashboard_overview_endpoint_smoke(mock_db, mock_request):
    from src.modules.dashboard.router import get_dashboard_overview
    mock_request.state.current_user = {"sub": "admin1", "account_type": "admin"}
    with patch("src.modules.dashboard.router.DashboardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_dashboard_data = AsyncMock(return_value={"overview": {}})
        mock_mgr.return_value = mock_manager_instance
        result = await get_dashboard_overview(mock_request, mock_db)
        assert result is not None


async def test_app_usage_endpoint_rejects_golfer(mock_db, mock_request):
    from src.modules.dashboard.router import get_app_usage

    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    with pytest.raises(HTTPException):
        await get_app_usage(mock_request, mock_db)


async def test_get_round_standings_endpoint_smoke(mock_db, sample_round_id):
    from src.modules.dashboard.router import get_round_standings
    with patch("src.modules.dashboard.router.DashboardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_round_scores = AsyncMock(return_value={"scores": []})
        mock_mgr.return_value = mock_manager_instance
        request = Mock()
        request.state.current_user = {"sub": "staff1", "account_type": "staff"}
        result = await get_round_standings(sample_round_id, request, "player", None, mock_db)
        assert result is not None


async def test_get_dashboard_overview_rejects_golfer(mock_db, mock_request):
    from src.modules.dashboard.router import get_dashboard_overview
    mock_request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await get_dashboard_overview(mock_request, mock_db)
    assert exc_info.value.status_code == 403


async def test_get_round_standings_allows_round_participant(mock_db, sample_round_id):
    from src.modules.dashboard.router import get_round_standings
    mock_db.select = AsyncMock(return_value=[{"?column?": 1}])
    request = Mock()
    request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    with patch("src.modules.dashboard.router.DashboardManager") as mock_mgr:
        mock_mgr.return_value.get_round_scores = AsyncMock(return_value={"scores": []})
        result = await get_round_standings(sample_round_id, request, "player", None, mock_db)
    assert result is not None
    assert mock_db.select.await_args.args[1] == (sample_round_id, "golfer1")


async def test_get_round_standings_rejects_non_participant(mock_db, sample_round_id):
    from src.modules.dashboard.router import get_round_standings
    mock_db.select = AsyncMock(return_value=[])
    request = Mock()
    request.state.current_user = {"sub": "golfer1", "account_type": "golfer"}
    with pytest.raises(HTTPException) as exc_info:
        await get_round_standings(sample_round_id, request, "player", None, mock_db)
    assert exc_info.value.status_code == 403


async def test_app_usage_takes_a_day_or_a_range(mock_db):
    from datetime import date
    from src.modules.dashboard.service import DashboardService

    service = DashboardService(mock_db)
    service.repository.fetch_app_usage = AsyncMock(return_value={})
    await service.get_app_usage({"start": "2026-10-10", "end": "2026-10-10"})
    assert service.repository.fetch_app_usage.await_args.args == (date(2026, 10, 10), date(2026, 10, 10))
    await service.get_app_usage({"start": "2026-10-12", "end": "2026-10-01"})
    assert service.repository.fetch_app_usage.await_args.args == (date(2026, 10, 1), date(2026, 10, 12))
    await service.get_app_usage({"start": "2024-01-01", "end": "2026-01-01"})
    start, end = service.repository.fetch_app_usage.await_args.args
    assert (end - start).days == 365


async def test_app_usage_exports_excel_and_pdf(mock_db):
    import io
    from openpyxl import load_workbook
    from src.modules.dashboard.service import DashboardService

    service = DashboardService(mock_db)
    usage = {
        "days": 7,
        "start": "2026-10-12",
        "end": "2026-10-18",
        "totals": {"app_users": 10, "active_7d": 4, "active_30d": 8, "members": 20, "members_on_app": 5, "push_reachable": 6},
        "platforms": [{"platform": "android", "users": 6}],
        "versions": [{"version": "1.1.3", "users": 8}],
        "daily": [{"day": "2026-10-18", "signups": 2, "activations": 1, "new_app_users": 3}],
    }
    service.repository.fetch_app_usage = AsyncMock(return_value=usage)

    xlsx = await service.export_app_usage({"days": "7", "format": "xlsx"})
    wb = load_workbook(io.BytesIO(xlsx["content"]))
    assert wb.sheetnames[:2] == ["Overview", "Daily"]
    assert [c.value for c in wb["Daily"][2]] == ["Sun 18 Oct 2026", 3, 2, 1]
    overview = [r[0] for r in wb["Overview"].iter_rows(values_only=True) if r and r[0]]
    assert "Highlights" in overview and "Growth" in overview and "Members not on the app yet" in overview
    assert xlsx["filename"].endswith(".xlsx")

    weekly = load_workbook(io.BytesIO((await service.export_app_usage({"days": "7", "format": "xlsx", "group": "week"}))["content"]))
    assert weekly.sheetnames[1] == "Weekly" and weekly["Weekly"]["A2"].value == "Week of 12 Oct 2026"
    assert wb["Overview"]._images, "logo on the overview sheet"

    pdf = await service.export_app_usage({"days": "7", "format": "pdf"})
    assert pdf["content"].startswith(b"%PDF") and pdf["content_type"] == "application/pdf"

    with pytest.raises(Exception):
        await service.export_app_usage({"format": "csv"})
