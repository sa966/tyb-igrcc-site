"""Tests for the mobile app update policy setting."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from src.services.settings_service import SettingsService


pytestmark = pytest.mark.asyncio


async def test_app_update_settings_fill_defaults_for_unset_keys():
    service = SettingsService.__new__(SettingsService)
    service.get_system_settings = AsyncMock(
        return_value={"app_update": {"min_android_version": " 1.2.0 ", "force_ota_updates": False}}
    )
    result = await service.get_app_update_settings()
    assert result["min_android_version"] == "1.2.0"
    assert result["min_ios_version"] == ""
    assert result["force_ota_updates"] is False
    assert result["android_store_url"].endswith("id=com.tyb.igcc")


async def test_public_config_includes_app_update():
    from src.modules.config.router import get_public_config

    policy = {"min_android_version": "1.2.0", "force_ota_updates": True}
    with patch(
        "src.modules.config.router.settings_service.get_app_update_settings",
        new_callable=AsyncMock,
        return_value=policy,
    ):
        response = await get_public_config()
    assert json.loads(response.body)["data"]["app_update"] == policy


async def test_public_config_survives_settings_failure():
    from src.modules.config.router import get_public_config

    with patch(
        "src.modules.config.router.settings_service.get_app_update_settings",
        new_callable=AsyncMock,
        side_effect=RuntimeError("db down"),
    ):
        response = await get_public_config()
    data = json.loads(response.body)["data"]
    assert data["app_update"] is None
    assert "paystack_public_key" in data
