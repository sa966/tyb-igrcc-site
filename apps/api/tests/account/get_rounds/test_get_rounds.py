"""
Integration tests for get_rounds endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_rounds_success(client: AsyncClient, golfer_headers: dict):
        """Test get user's rounds."""
        response = await client.get("/accounts/rounds/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_get_rounds_unauthorized(client: AsyncClient):
        """Test get rounds without auth fails."""
        response = await client.get("/accounts/rounds/")
        assert response.status_code in [401, 403]


