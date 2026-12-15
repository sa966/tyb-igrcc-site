"""
Integration tests for get_my_bookings endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_bookings_success(client: AsyncClient, golfer_headers: dict):
        """Test get booking history."""
        response = await client.get("/accounts/bookings/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_get_bookings_unauthorized(client: AsyncClient):
        """Test get bookings without auth fails."""
        response = await client.get("/accounts/bookings/")
        assert response.status_code in [401, 403]


