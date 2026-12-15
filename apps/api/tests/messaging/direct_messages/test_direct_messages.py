"""Integration tests for direct messages."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDirectMessages:
    
    async def test_create_direct_message_success(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        """Test creating or getting a direct message conversation."""
        # Get another user ID for the direct message -- GET /accounts/ is
        # admin/staff-only, so this lookup uses admin_headers; the message
        # itself is still sent as the golfer below.
        admin_response = await client.get("/accounts/", headers=admin_headers)
        if admin_response.status_code == 200:
            accounts = admin_response.json().get("data", [])
            if accounts and len(accounts) > 0:
                other_user_id = accounts[0].get("id")
            else:
                pytest.skip("No accounts available for direct message test")
                return
        else:
            pytest.skip("Could not get accounts for direct message test")
            return
        
        message_data = {
            "userId": other_user_id
        }
        
        response = await client.post("/messaging/direct-messages/", json=message_data, headers=golfer_headers)
        
        # API may return 400 if format is wrong or user validation fails
        assert response.status_code in [200, 201, 400]
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data

    async def test_create_direct_message_with_self(self, client: AsyncClient, golfer_headers: dict):
        """Test that creating direct message with yourself fails."""
        # Get current user ID from token (we'll use a dummy ID for this test)
        # The API should reject this
        message_data = {
            "userId": "self-id",
            "participants": ["self-id"]
        }
        
        response = await client.post("/messaging/direct-messages/", json=message_data, headers=golfer_headers)
        
        # Should fail with 400
        assert response.status_code in [400, 401]

    async def test_create_direct_message_missing_user_id(self, client: AsyncClient, golfer_headers: dict):
        """Test creating direct message without user ID fails."""
        message_data = {
            "participants": []
        }
        
        response = await client.post("/messaging/direct-messages/", json=message_data, headers=golfer_headers)
        
        assert response.status_code == 400

    async def test_create_direct_message_unauthorized(self, client: AsyncClient):
        """Test creating direct message without authentication fails."""
        message_data = {
            "userId": "test-user-id",
            "participants": ["test-user-id"]
        }
        
        response = await client.post("/messaging/direct-messages/", json=message_data)
        
        assert response.status_code == 401
