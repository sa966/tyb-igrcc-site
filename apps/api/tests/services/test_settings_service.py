"""
Unit tests for SettingsService.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.settings_service import (
    SettingsService,
    DEFAULT_SETTINGS,
    SETTINGS_CACHE_KEY,
)


@pytest.fixture
def settings_service():
    """Create a SettingsService instance with mocked dependencies."""
    with patch("src.services.settings_service.database"):
        service = SettingsService()
        service.db = MagicMock()
        service.manager = MagicMock()
        return service


class TestSettingsServiceGetSystemSettings:
    """Tests for get_system_settings method."""

    @pytest.mark.asyncio
    async def test_returns_cached_settings_when_available(self, settings_service):
        """Should return cached settings without hitting the database."""
        cached_settings = {"general": {"app_name": "Cached App"}}
        
        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=cached_settings)
            
            result = await settings_service.get_system_settings()
            
            assert result == cached_settings
            mock_cache.get.assert_called_once_with(SETTINGS_CACHE_KEY)

    @pytest.mark.asyncio
    async def test_fetches_from_database_when_cache_empty(self, settings_service):
        """Should fetch from database when cache is empty."""
        db_settings = {
            "setting_value": {
                "general": {"app_name": "DB App", "registration_enabled": True}
            }
        }
        
        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()
            settings_service.db.select = AsyncMock(return_value=[db_settings])
            
            result = await settings_service.get_system_settings()
            
            assert result["general"]["app_name"] == "DB App"
            settings_service.db.select.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_decodes_double_encoded_database_settings(self, settings_service):
        db_settings = {
            "setting_value": (
                '"{\\"general\\": {\\"app_name\\": \\"String DB App\\", '
                '\\"registration_enabled\\": true}}"'
            )
        }

        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()
            settings_service.db.select = AsyncMock(return_value=[db_settings])

            result = await settings_service.get_system_settings()

            assert result["general"]["app_name"] == "String DB App"
            assert result["general"]["registration_enabled"] is True

    @pytest.mark.asyncio
    async def test_returns_defaults_when_database_fails(self, settings_service):
        """Should return default settings when database is unavailable."""
        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            settings_service.db.select = AsyncMock(side_effect=Exception("DB Error"))
            
            result = await settings_service.get_system_settings()
            
            assert result == DEFAULT_SETTINGS

    @pytest.mark.asyncio
    async def test_force_refresh_bypasses_cache(self, settings_service):
        """Should bypass cache when force_refresh is True."""
        cached_settings = {"general": {"app_name": "Cached App"}}
        db_settings = {
            "setting_value": {
                "general": {"app_name": "Fresh App", "registration_enabled": True}
            }
        }
        
        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=cached_settings)
            mock_cache.set = AsyncMock()
            settings_service.db.select = AsyncMock(return_value=[db_settings])
            
            result = await settings_service.get_system_settings(force_refresh=True)
            
            assert result["general"]["app_name"] == "Fresh App"
            mock_cache.get.assert_not_called()


class TestSettingsServiceHelperMethods:
    """Tests for helper methods."""

    @pytest.mark.asyncio
    async def test_is_registration_enabled_returns_true(self, settings_service):
        """Should return True when registration is enabled."""
        with patch.object(
            settings_service, "get_general_settings",
            return_value={"registration_enabled": True}
        ):
            result = await settings_service.is_registration_enabled()
            assert result is True

    @pytest.mark.asyncio
    async def test_is_registration_enabled_returns_false(self, settings_service):
        """Should return False when registration is disabled."""
        with patch.object(
            settings_service, "get_general_settings",
            return_value={"registration_enabled": False}
        ):
            result = await settings_service.is_registration_enabled()
            assert result is False

    @pytest.mark.asyncio
    async def test_get_app_name_returns_configured_value(self, settings_service):
        """Should return the configured app name."""
        with patch.object(
            settings_service, "get_general_settings",
            return_value={"app_name": "Custom Golf App"}
        ):
            result = await settings_service.get_app_name()
            assert result == "Custom Golf App"

    @pytest.mark.asyncio
    async def test_get_password_min_length_returns_configured_value(self, settings_service):
        """Should return the configured minimum password length."""
        with patch.object(
            settings_service, "get_security_settings",
            return_value={"password_min_length": 12}
        ):
            result = await settings_service.get_password_min_length()
            assert result == 12

    @pytest.mark.asyncio
    async def test_get_allowed_file_types_returns_list(self, settings_service):
        """Should return list of allowed file types."""
        with patch.object(
            settings_service, "get_upload_settings",
            return_value={"allowed_file_types": ["jpg", "png", "gif"]}
        ):
            result = await settings_service.get_allowed_file_types()
            assert result == ["jpg", "png", "gif"]


class TestSettingsServiceMergeWithDefaults:
    """Tests for _merge_with_defaults method."""

    @pytest.mark.asyncio
    async def test_merges_partial_settings_with_defaults(self, settings_service):
        """Should merge partial settings with defaults."""
        partial_settings = {
            "general": {"app_name": "Custom App"}
        }
        
        result = settings_service._merge_with_defaults(partial_settings)
        
        # Custom value preserved
        assert result["general"]["app_name"] == "Custom App"
        # Default values filled in
        assert result["general"]["registration_enabled"] == DEFAULT_SETTINGS["general"]["registration_enabled"]
        # Other categories use defaults
        assert result["booking"] == DEFAULT_SETTINGS["booking"]

    @pytest.mark.asyncio
    async def test_preserves_all_custom_settings(self, settings_service):
        """Should preserve all custom settings."""
        custom_settings = {
            "general": {
                "app_name": "My Golf App",
                "maintenance_mode": True,
                "registration_enabled": False,
            }
        }
        
        result = settings_service._merge_with_defaults(custom_settings)
        
        assert result["general"]["app_name"] == "My Golf App"
        assert result["general"]["maintenance_mode"] is True
        assert result["general"]["registration_enabled"] is False
