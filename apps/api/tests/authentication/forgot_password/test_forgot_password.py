"""
Integration tests for POST /auth/forgot-password endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestForgotPassword:
    """Test forgot password endpoint."""

    async def test_forgot_password_success(self, client: AsyncClient):
        """Test forgot password with valid email."""
        data = {"email": "testgolfer@test.com"}
        response = await client.post("/auth/forgot-password/", json=data)
        assert response.status_code in [200, 404]

    async def test_forgot_password_invalid_email(self, client: AsyncClient):
        """Test forgot password with invalid email."""
        data = {"email": "invalid-email"}
        response = await client.post("/auth/forgot-password/", json=data)
        assert response.status_code in [200, 400, 422]

    async def test_forgot_password_nonexistent(self, client: AsyncClient):
        """Test forgot password with nonexistent email."""
        data = {"email": "nonexistent@example.com"}
        response = await client.post("/auth/forgot-password/", json=data)
        # Should return 200 success message to prevent user enumeration
        assert response.status_code == 200
