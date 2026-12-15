"""Integration tests for websocket broadcast endpoints."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestWebSocketBroadcast:
    
    async def test_broadcast_message_success(self, ws_client: AsyncClient, admin_headers: dict):
        """Test broadcasting a message to all connected users."""
        message_data = {
            "type": "notification",
            "message": "Test broadcast message",
            "data": {"test": "data"}
        }
        
        # The websocket companion HTTP routes are mounted without the /api/v1 prefix.
        response = await ws_client.post("/broadcast", json=message_data, headers=admin_headers)
        assert response.status_code == 200

    async def test_broadcast_to_channel_success(self, ws_client: AsyncClient, admin_headers: dict):
        """Test broadcasting a message to a specific channel."""
        message_data = {
            "type": "notification",
            "message": "Test channel broadcast",
            "data": {"test": "data"}
        }
        
        response = await ws_client.post(
            "/channel/test-channel/broadcast",
            json=message_data,
            headers=admin_headers
        )
        assert response.status_code == 200

    async def test_send_to_user_success(self, client: AsyncClient, ws_client: AsyncClient, admin_headers: dict):
        """Test sending a message to a specific user."""
        # Get a user ID
        accounts_response = await client.get("/accounts/", headers=admin_headers)
        user_id = None
        
        if accounts_response.status_code == 200:
            accounts = accounts_response.json().get("data", [])
            if accounts and len(accounts) > 0:
                user_id = accounts[0].get("id")
        
        if not user_id:
            pytest.skip("No user ID available for send test")
        
        message_data = {
            "type": "notification",
            "message": "Test personal message",
            "data": {"test": "data"}
        }
        
        response = await ws_client.post(
            f"/user/{user_id}/send",
            json=message_data,
            headers=admin_headers
        )
        assert response.status_code == 200

    async def test_broadcast_unauthorized(self, ws_client: AsyncClient, test_db):
        """Test broadcasting without authentication."""
        message_data = {
            "type": "notification",
            "message": "Unauthorized broadcast"
        }
        
        response = await ws_client.post("/broadcast", json=message_data)
        assert response.status_code in [401, 403]
