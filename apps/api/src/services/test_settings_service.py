"""
Tests for settings_service booking settings persistence.
"""
import json
from unittest.mock import AsyncMock

import pytest

from src.services.settings_service import (
    DEFAULT_SETTINGS,
    SETTINGS_CACHE_KEY,
    SettingsService,
)


pytestmark = pytest.mark.asyncio


async def _mock_settings_db(existing: dict):
    mock_db = AsyncMock()
    if existing:
        mock_db.select = AsyncMock(
            return_value=[{"setting_value": json.dumps(existing)}]
        )
    else:
        mock_db.select = AsyncMock(return_value=[])
    mock_db.commit = AsyncMock(return_value=True)
    return mock_db


async def test_default_booking_settings_include_daily_limit():
    assert (
        DEFAULT_SETTINGS["booking"]["max_bookings_per_account_per_day"] == 4
    )


async def test_get_booking_settings_includes_daily_limit():
    mock_db = await _mock_settings_db(
        {
            "booking": {
                "booking_window_days": 14,
                "max_players_per_tee_time": 2,
            }
        }
    )
    service = SettingsService(db=mock_db)
    with pytest.MonkeyPatch.context() as mp:
        from src.services import settings_service as settings_module

        mp.setattr(
            settings_module.cache,
            "get",
            AsyncMock(return_value=None),
        )
        booking = await service.get_booking_settings()

    assert booking["max_bookings_per_account_per_day"] == 4
    assert booking["booking_window_days"] == 14
    assert booking["max_players_per_tee_time"] == 2


async def test_set_booking_settings_persists_and_invalidates_cache():
    mock_db = await _mock_settings_db({"booking": {"max_players_per_tee_time": 4}})
    service = SettingsService(db=mock_db)
    invalidate_mock = AsyncMock(return_value=True)
    with pytest.MonkeyPatch.context() as mp:
        from src.services import settings_service as settings_module

        mp.setattr(
            settings_module.cache,
            "get",
            AsyncMock(return_value=None),
        )
        mp.setattr(settings_module.cache, "delete", invalidate_mock)
        result = await service.set_booking_settings(
            {"max_bookings_per_account_per_day": 6}
        )

    assert result["max_bookings_per_account_per_day"] == 6
    assert result["max_players_per_tee_time"] == 4
    invalidate_mock.assert_awaited_once_with(SETTINGS_CACHE_KEY)
    assert mock_db.commit.await_count == 1
