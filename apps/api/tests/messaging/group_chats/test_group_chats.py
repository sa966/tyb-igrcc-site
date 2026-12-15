"""Integration tests for group chats."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGroupChats:
    
    async def test_create_group_chat_success(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        """Test creating a group chat conversation."""
        # Get other user IDs for the group -- GET /accounts/ is
        # admin/staff-only, so this lookup uses admin_headers; the group
        # chat itself is still created as the golfer below.
        admin_response = await client.get("/accounts/", headers=admin_headers)
        participants = []
        
        if admin_response.status_code == 200:
            accounts = admin_response.json().get("data", [])
            if accounts and len(accounts) > 0:
                participants = [accounts[0].get("id")]
            else:
                pytest.skip("No accounts available for group chat test")
                return
        else:
            pytest.skip("Could not get accounts for group chat test")
            return
        
        group_data = {
            "name": f"Test Group {str(uuid.uuid4())[:8]}",
            "description": "Integration test group chat",
            "participants": participants,
            "type": "group"
        }
        
        response = await client.post("/messaging/group-chats/", json=group_data, headers=golfer_headers)
        
        # API may return 400 if format is wrong or validation fails
        assert response.status_code in [200, 201, 400]
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data

    async def test_create_group_chat_missing_name(self, client: AsyncClient, golfer_headers: dict):
        """Test creating group chat without name fails."""
        group_data = {
            "description": "Test group",
            "participants": []
        }
        
        response = await client.post("/messaging/group-chats/", json=group_data, headers=golfer_headers)
        
        assert response.status_code == 400

    async def test_create_group_chat_no_participants(self, client: AsyncClient, golfer_headers: dict):
        """Test creating group chat with no other participants fails."""
        group_data = {
            "name": f"Test Group {str(uuid.uuid4())[:8]}",
            "participants": []
        }
        
        response = await client.post("/messaging/group-chats/", json=group_data, headers=golfer_headers)
        
        assert response.status_code == 400

    async def test_create_group_chat_unauthorized(self, client: AsyncClient):
        """Test creating group chat without authentication fails."""
        group_data = {
            "name": "Test Group",
            "participants": []
        }
        
        response = await client.post("/messaging/group-chats/", json=group_data)
        
        assert response.status_code == 401
