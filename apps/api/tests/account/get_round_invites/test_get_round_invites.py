"""
Integration tests for get_round_invites endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_get_invites_success(client: AsyncClient, golfer_headers: dict):
        """Test get round invitations."""
        response = await client.get("/accounts/round-invites/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        if "data" in data:
            assert isinstance(data["data"], list)


async def test_get_invites_unauthorized(client: AsyncClient):
        """Test get invites without auth fails."""
        response = await client.get("/accounts/round-invites/")
        assert response.status_code in [401, 403]


