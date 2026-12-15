"""
Integration tests for get_membership_history endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_history_success(client: AsyncClient, golfer_headers: dict):
        """Test get own membership history."""
        response = await client.get("/accounts/memberships/", headers=golfer_headers)
        assert response.status_code == 200


async def test_get_history_unauthorized(client: AsyncClient):
        """Test get history without auth fails."""
        response = await client.get("/accounts/membership-history/")
        assert response.status_code in [401, 403]


