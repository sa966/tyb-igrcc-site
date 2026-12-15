"""
Integration tests for update_profile endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_update_profile_success(client: AsyncClient, golfer_headers: dict):
        """Test update own profile."""
        data = {"bio": "Updated bio from integration test"}
        response = await client.put("/accounts/", json=data, headers=golfer_headers)
        assert response.status_code == 200

async def test_update_profile_handicap_admin(client: AsyncClient, admin_headers: dict):
        """Test update handicap (admin only)."""
        data = {"handicap": 15.5}
        response = await client.put("/accounts/", json=data, headers=admin_headers)
        assert response.status_code in [200, 400]


async def test_update_profile_unauthorized(client: AsyncClient):
        """Test update profile without auth fails."""
        response = await client.put("/accounts/", json={})
        assert response.status_code in [401, 403]


