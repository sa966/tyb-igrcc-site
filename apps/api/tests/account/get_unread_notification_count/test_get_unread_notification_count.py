"""
Integration tests for get_unread_notification_count endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_unread_count_success(client: AsyncClient, golfer_headers: dict):
        """Test get unread count."""
        response = await client.get("/notifications/unread-count/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data


async def test_get_unread_count_unauthorized(client: AsyncClient):
        """Test get unread count without auth fails."""
        response = await client.get("/notifications/unread-count/")
        assert response.status_code in [401, 403]


