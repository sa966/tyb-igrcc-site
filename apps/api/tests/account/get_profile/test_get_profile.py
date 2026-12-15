"""
Integration tests for get_profile endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_profile_success(client: AsyncClient, golfer_headers: dict):
        """Test get own profile."""
        response = await client.get("/accounts/profile/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

async def test_get_profile_with_account_id(client: AsyncClient, admin_headers: dict):
        """Test get specific account profile (admin)."""
        response = await client.get(
            "/accounts/profile/?account_id=00000000-0000-0000-0000-000000000000", headers=admin_headers
        )
        assert response.status_code in [200, 404]


async def test_get_profile_unauthorized(client: AsyncClient):
        """Test get profile without auth fails."""
        response = await client.get("/accounts/profile/")
        assert response.status_code in [401, 403]


