"""
Integration tests for get_connection_requests endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_requests_success(client: AsyncClient, golfer_headers: dict):
        """Test get pending connection requests."""
        response = await client.get("/accounts/connection-requests/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_get_requests_unauthorized(client: AsyncClient):
        """Test get requests without auth fails."""
        response = await client.get("/accounts/connection-requests/")
        assert response.status_code in [401, 403]


