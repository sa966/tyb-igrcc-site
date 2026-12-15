"""
Integration tests for accept_connection_request endpoint.
"""
from httpx import AsyncClient
import pytest

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_accept_connection_success(client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test accept connection request."""
        # Get IDs
        golfer = (await client.get("/accounts/profile/", headers=golfer_headers)).json()["data"]
        admin = (await client.get("/accounts/profile/", headers=admin_headers)).json()["data"]
        
        # 1. Cleaner: Admin removes connection to Golfer
        await client.delete(f"/accounts/connections/{golfer['id']}/", headers=admin_headers)
        
        # 2. Admin sends request to Golfer
        resp = await client.post("/accounts/connections/", json={"friend_id": golfer["id"]}, headers=admin_headers)
        assert resp.status_code in [200, 201]
        
        # 3. Golfer lists requests
        resp = await client.get("/accounts/connection-requests/", headers=golfer_headers)
        requests = resp.json()
        if "data" in requests: requests = requests["data"]
        
        target_req = next((r for r in requests if r.get("account_id") == admin["id"]), None)
        if not target_req:
             pytest.fail(f"Connection request from Admin not found in: {requests}")
             
        req_id = target_req["id"]
        
        # 4. Accept
        response = await client.post(
            f"/accounts/connection-requests/{req_id}/accept/", headers=golfer_headers
        )
        assert response.status_code == 200


async def test_accept_connection_unauthorized(client: AsyncClient):
        """Test accept without auth fails."""
        response = await client.post("/accounts/connections/test-id/accept/")
        assert response.status_code in [401, 403]


