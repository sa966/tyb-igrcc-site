"""
Integration tests for get_user_notifications endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_notifications_success(client: AsyncClient, golfer_headers: dict):
        """Test get notifications."""
        response = await client.get("/notifications/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

async def test_get_notifications_with_filters(client: AsyncClient, golfer_headers: dict):
        """Test get notifications with filters."""
        response = await client.get(
            "/notifications/?page=1&page_size=10&is_read=false", headers=golfer_headers
        )
        assert response.status_code == 200


async def test_get_notifications_unauthorized(client: AsyncClient):
        """Test get notifications without auth fails."""
        response = await client.get("/notifications/")
        assert response.status_code in [401, 403]


