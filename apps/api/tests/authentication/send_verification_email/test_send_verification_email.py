"""
Integration tests for POST /auth/send-verification-email endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestSendVerificationEmail:
    """Test send verification email endpoint."""

    async def test_send_verification_email_success(self, client: AsyncClient):
        """Test send verification email."""
        data = {"email": "testgolfer@test.com"}
        response = await client.post("/auth/send-verification-email/", json=data)
        assert response.status_code == 200

    async def test_send_verification_email_invalid(self, client: AsyncClient):
        """Test send verification with invalid email."""
        data = {"email": "invalid-email"}
        response = await client.post("/auth/send-verification-email/", json=data)
        assert response.status_code in [200, 400, 422]
