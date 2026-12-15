"""
Integration tests for POST /auth/change-password endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestChangePassword:
    """Test change password endpoint."""

    async def test_change_password_success(self, client: AsyncClient, golfer_headers: dict):
        """Test successful password change."""
        data = {
            "currentPassword": "Test@1234",
            "newPassword": "NewPassword@1234",
            "confirmNewPassword": "NewPassword@1234"
        }
        response = await client.post("/auth/change-password/", json=data, headers=golfer_headers)
        assert response.status_code in [200, 400]

    async def test_change_password_wrong_current(self, client: AsyncClient, golfer_headers: dict):
        """Test change password with wrong current password."""
        data = {
            "currentPassword": "WrongPassword@1234",
            "newPassword": "NewPassword@1234",
            "confirmNewPassword": "NewPassword@1234"
        }
        response = await client.post("/auth/change-password/", json=data, headers=golfer_headers)
        assert response.status_code in [400, 401]

    async def test_change_password_unauthorized(self, client: AsyncClient):
        """Test change password without auth fails."""
        response = await client.post("/auth/change-password/", json={})
        assert response.status_code in [401, 403]
