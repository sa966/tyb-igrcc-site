"""
Integration tests for add_connection endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_add_connection_success(
    client: AsyncClient, golfer_headers: dict, admin_headers: dict
):
        """Test send connection request."""
        # 1. Find Admin Account -- GET /accounts/ is admin/staff-only, so
        # this lookup uses admin_headers; the connection itself is still
        # created as the golfer below.
        resp = await client.get("/accounts/", headers=admin_headers)
        assert resp.status_code == 200
        accounts = resp.json()["data"]
        # Find account with email containing 'admin' or just pick first non-me
        # Get my ID first
        me = (await client.get("/accounts/profile/", headers=golfer_headers)).json()["data"]
        
        target = next((a for a in accounts if a["id"] != me["id"]), None)
        if not target:
            pytest.skip("No other account found")
            
        # 2. Ensure no existing connection (Delete it)
        await client.delete(f"/accounts/connections/{target['id']}/", headers=golfer_headers)
        
        # 3. Add Connection
        data = {"friend_id": target["id"]}
        response = await client.post(
            "/accounts/connections/", json=data, headers=golfer_headers
        )
        assert response.status_code in [200, 201]


async def test_add_connection_unauthorized(client: AsyncClient):
        """Test add connection without auth fails."""
        response = await client.post("/accounts/connections/", json={})
        assert response.status_code in [401, 403]


