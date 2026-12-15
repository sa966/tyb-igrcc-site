"""
Integration tests for list_gallery endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_list_gallery_success(client: AsyncClient, golfer_headers: dict):
        """Test successful gallery listing."""
        response = await client.get("/accounts/gallery/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_list_gallery_unauthorized(client: AsyncClient):
        """Test list without auth fails."""
        response = await client.get("/accounts/gallery/")
        assert response.status_code in [401, 403]


