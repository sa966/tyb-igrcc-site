"""
Integration tests for invite_guest endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_invite_guest_invalid_email(client: AsyncClient, golfer_headers: dict):
        """Test invite with invalid email."""
        data = {"email": ""}
        response = await client.post("/accounts/invite-guest/", json=data, headers=golfer_headers)
        assert response.status_code in [400, 422]


async def test_invite_guest_success(client: AsyncClient, golfer_headers: dict):
        """Test invite guest by email."""
        data = {"email": "guest@example.com"}
        response = await client.post("/accounts/invite-guest/", json=data, headers=golfer_headers)
        assert response.status_code in [200, 201]


async def test_invite_guest_unauthorized(client: AsyncClient):
        """Test invite without auth fails."""
        response = await client.post("/accounts/invite-guest/", json={})
        assert response.status_code in [401, 403]


