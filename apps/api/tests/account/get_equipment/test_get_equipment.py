"""
Integration tests for get_equipment endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_equipment_success(client: AsyncClient, golfer_headers: dict):
        """Test get user's equipment."""
        response = await client.get("/accounts/equipments/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
             assert isinstance(data["data"], list)


async def test_get_equipment_unauthorized(client: AsyncClient):
        """Test get equipment without auth fails."""
        response = await client.get("/accounts/equipment/")
        assert response.status_code in [401, 403]


