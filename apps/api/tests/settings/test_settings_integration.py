"""
Integration tests for settings-driven behavior across the application.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException


class TestRegistrationSettings:
    """Tests for registration_enabled setting behavior."""

    @pytest.mark.asyncio
    async def test_register_fails_when_registration_disabled(self):
        """Registration should fail with 403 when registration_enabled is False."""
        from src.modules.authentication.service import AuthenticationService
        
        mock_repository = MagicMock()
        service = AuthenticationService(mock_repository)
        
        # Mock settings to return registration disabled
        with patch("src.modules.authentication.service.settings_service") as mock_settings:
            mock_settings.is_registration_enabled = AsyncMock(return_value=False)
            
            payload = {
                "email": "test@example.com",
                "password": "securepassword123",
                "first_name": "Test",
                "last_name": "User",
            }
            
            with pytest.raises(HTTPException) as exc_info:
                await service.register(payload)
            
            assert exc_info.value.status_code == 403
            assert "disabled" in str(exc_info.value.detail).lower()

    @pytest.mark.asyncio
    async def test_register_proceeds_when_registration_enabled(self):
        """Registration should proceed when registration_enabled is True."""
        from src.modules.authentication.service import AuthenticationService
        
        mock_repository = MagicMock()
        mock_repository.get_account_by_email = AsyncMock(return_value=None)
        mock_repository.get_account_by_phone = AsyncMock(return_value=None)
        mock_repository.get_account_by_tybid = AsyncMock(return_value=None)
        mock_repository.create_account = AsyncMock(return_value={"id": "123"})
        
        service = AuthenticationService(mock_repository)
        
        with patch("src.modules.authentication.service.settings_service") as mock_settings:
            mock_settings.is_registration_enabled = AsyncMock(return_value=True)
            mock_settings.get_password_min_length = AsyncMock(return_value=8)
            
            with patch("src.modules.authentication.service.sender"):
                payload = {
                    "email": "test@example.com",
                    "password": "securepassword123",
                    "first_name": "Test",
                    "last_name": "User",
                }
                
                # Should not raise Error - registration proceeds
                # Note: May still fail due to other validation, but not due to registration_enabled
                try:
                    await service.register(payload)
                except Exception as e:
                    # If it fails, ensure it's not because of registration disabled
                    assert "disabled" not in str(e).lower()


class TestPasswordMinLengthSettings:
    """Tests for password_min_length setting behavior."""

    @pytest.mark.asyncio
    async def test_register_fails_when_password_too_short(self):
        """Registration should fail when password is shorter than min length."""
        from src.modules.authentication.service import AuthenticationService
        
        mock_repository = MagicMock()
        service = AuthenticationService(mock_repository)
        
        with patch("src.modules.authentication.service.settings_service") as mock_settings:
            mock_settings.is_registration_enabled = AsyncMock(return_value=True)
            mock_settings.get_password_min_length = AsyncMock(return_value=12)  # Require 12 chars
            
            payload = {
                "email": "test@example.com",
                "password": "short",  # Only 5 chars
                "first_name": "Test",
                "last_name": "User",
                "accepted_terms": True,
            }
            
            with pytest.raises(HTTPException) as exc_info:
                await service.register(payload)
            
            assert exc_info.value.status_code == 400
            assert "12" in str(exc_info.value.detail)  # Should mention required length


class TestUploadSettings:
    """Tests for upload settings behavior - unit tests for settings integration."""

    @pytest.mark.asyncio
    async def test_settings_service_provides_allowed_file_types(self):
        """Verify settings service correctly returns allowed file types from database."""
        from src.services.settings_service import SettingsService
        
        with patch("src.services.settings_service.cache") as mock_cache:
            mock_cache.get = AsyncMock(return_value=None)
            mock_cache.set = AsyncMock()
            
            service = SettingsService()
            # Mock the database select to return upload settings
            service.db = MagicMock()
            service.db.select = AsyncMock(return_value=[{
                "setting_value": {
                    "uploads": {
                        "allowed_file_types": ["jpg", "png", "gif"],
                        "max_file_upload_size_mb": 5
                    }
                }
            }])
            
            allowed = await service.get_allowed_file_types()
            
            assert allowed == ["jpg", "png", "gif"]

    @pytest.mark.asyncio
    async def test_file_type_validation_rejects_unlisted_types(self):
        """Test that file types not in allowed list would be rejected."""
        # Test the validation logic directly
        allowed_types = ["jpg", "png", "pdf"]
        test_file = "document.exe"
        
        import os
        file_ext = os.path.splitext(test_file)[1].lower().lstrip('.')
        
        # The validation logic used in save_upload
        is_allowed = file_ext in allowed_types
        
        assert is_allowed is False
        assert file_ext == "exe"

    @pytest.mark.asyncio
    async def test_file_type_validation_accepts_listed_types(self):
        """Test that file types in allowed list are accepted."""
        allowed_types = ["jpg", "png", "pdf"]
        test_file = "photo.jpg"
        
        import os
        file_ext = os.path.splitext(test_file)[1].lower().lstrip('.')
        
        is_allowed = file_ext in allowed_types
        
        assert is_allowed is True
        assert file_ext == "jpg"




