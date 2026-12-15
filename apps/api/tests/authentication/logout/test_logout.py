"""
Integration tests for POST /auth/logout endpoint.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestLogout:
    """Test logout endpoint."""

    async def test_logout_success(self, client: AsyncClient, golfer_headers: dict):
        """Test successful logout."""
        response = await client.post("/auth/logout", headers=golfer_headers)
        assert response.status_code in [200, 204]

    async def test_logout_unauthorized(self, client: AsyncClient):
        """Test logout without auth."""
        response = await client.post("/auth/logout")
        assert response.status_code in [200, 401, 403]
