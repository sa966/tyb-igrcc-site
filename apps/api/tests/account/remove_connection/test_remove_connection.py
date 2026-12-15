"""
Integration tests for remove_connection endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_remove_connection_success(client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test remove connection."""
        # Setup: Establish connection
        golfer = (await client.get("/accounts/profile/", headers=golfer_headers)).json()["data"]
        admin = (await client.get("/accounts/profile/", headers=admin_headers)).json()["data"]
        
        # 1. Cleaner
        await client.delete(f"/accounts/connections/{golfer['id']}/", headers=admin_headers)
        
        # 2. Establishment
        await client.post("/accounts/connections/", json={"friend_id": golfer["id"]}, headers=admin_headers)
        
        # 3. Accept (Golfer must accept)
        resp = await client.get("/accounts/connection-requests/", headers=golfer_headers)
        requests = resp.json() 
        if "data" in requests: requests = requests["data"]
        req = next((r for r in requests if r.get("account_id") == admin["id"]), None)
        if req:
             await client.post(f"/accounts/connection-requests/{req['id']}/accept/", headers=golfer_headers)
             
        # 4. Remove (Golfer removes Admin)
        response = await client.delete(
            f"/accounts/connections/{admin['id']}/", headers=golfer_headers
        )
        assert response.status_code == 200


async def test_remove_connection_unauthorized(client: AsyncClient):
        """Test remove without auth fails."""
        response = await client.delete("/accounts/connections/test-id/")
        assert response.status_code in [401, 403]


