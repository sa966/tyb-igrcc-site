"""
Integration tests for get_connections endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_connections_success(client: AsyncClient, golfer_headers: dict):
        """Test get connections list."""
        response = await client.get("/accounts/connections/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_get_connections_unauthorized(client: AsyncClient):
        """Test get connections without auth fails."""
        response = await client.get("/accounts/connections/")
        assert response.status_code in [401, 403]


