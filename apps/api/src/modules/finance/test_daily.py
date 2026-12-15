"""Daily report emails go out once per club day, after their time, for yesterday."""
from datetime import date, datetime
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest

from src.modules.finance import daily

pytestmark = pytest.mark.asyncio
LAGOS = ZoneInfo("Africa/Lagos")
SETTINGS = {
    "financial_enabled": True, "financial_recipients": ["cfo@example.com"], "financial_time": "07:00",
    "app_stats_enabled": False, "app_stats_recipients": ["ops@example.com"], "app_stats_time": "07:00",
}


async def _run(now, claimed=True, settings=SETTINGS, sender=None):
    db = AsyncMock()
    sender = sender or AsyncMock(return_value=1)
    with patch.object(daily.settings_service, "get_reports_settings", AsyncMock(return_value=settings)), \
         patch.object(daily, "claim_daily_job", AsyncMock(return_value=claimed)) as claim, \
         patch.dict(daily.SENDERS, {"financial": sender, "app_stats": sender}):
        result = await daily.run_daily_reports(db, now)
    return result, sender, claim, db


async def test_nothing_is_sent_before_the_time():
    result, sender, claim, _ = await _run(datetime(2026, 10, 22, 6, 59, tzinfo=LAGOS))
    assert result == {} and not sender.await_count and not claim.await_count


async def test_enabled_report_is_sent_for_yesterday_and_disabled_one_is_not():
    result, sender, claim, _ = await _run(datetime(2026, 10, 22, 7, 5, tzinfo=LAGOS))
    assert result == {"financial": 1}
    sender.assert_awaited_once()
    assert sender.await_args.args[1:] == (date(2026, 10, 21), ["cfo@example.com"])
    assert claim.await_args.args[1:] == ("daily_financial_report", date(2026, 10, 22))


async def test_already_sent_today_is_not_sent_again():
    result, sender, _, _ = await _run(datetime(2026, 10, 22, 9, 0, tzinfo=LAGOS), claimed=False)
    assert result == {} and not sender.await_count


async def test_a_failed_send_gives_the_day_back_for_a_retry():
    result, _, _, db = await _run(datetime(2026, 10, 22, 9, 0, tzinfo=LAGOS), sender=AsyncMock(side_effect=RuntimeError("smtp down")))
    assert result == {}
    sql, params = db.commit.await_args.args
    assert "DELETE FROM scheduled_job_runs" in sql and params == ("daily_financial_report", date(2026, 10, 22))


async def test_summary_reads_as_plain_figures():
    from src.modules.finance.test import _report

    text = daily.financial_summary(_report())
    assert "Total received: NGN 180,000.00" in text and "Total revenue: NGN 170,000.00" in text
    assert "AIQ: share after fees NGN 1,700.00, paid out NGN 2,000.00" in text
