"""
Integration tests for get_statistics endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_statistics_success(client: AsyncClient, golfer_headers: dict):
        """Test get own statistics."""
        response = await client.get("/accounts/statistics/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data


async def test_get_statistics_unauthorized(client: AsyncClient):
        """Test get statistics without auth fails."""
        response = await client.get("/accounts/statistics/")
        assert response.status_code in [401, 403]


