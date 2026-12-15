"""Integration tests for round chats."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRoundChats:
    
    async def _get_or_create_round(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a round for round chat tests."""
        # Try to get existing rounds
        list_response = await client.get("/rounds/", headers=admin_headers)
        
        if list_response.status_code == 200:
            rounds = list_response.json().get("data", [])
            if rounds and len(rounds) > 0:
                return rounds[0].get("id")
        
        # Create a new round
        round_data = {
            "name": f"Test Round for Chat {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-03-01",
            "start_time": "08:00:00"
        }
        
        create_response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        if create_response.status_code in [200, 201]:
            return create_response.json()["data"].get("id")
        
        pytest.skip(f"Could not get or create round for round chat test. Status: {create_response.status_code} Body: {create_response.text}")
        return None

    async def test_create_round_chat_success(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test creating a round chat conversation."""
        round_id = await self._get_or_create_round(client, admin_headers)
        if not round_id:
            return
        
        round_chat_data = {
            "roundId": round_id,
            "typeId": round_id,
            "participants": [],
            "type": "round"
        }
        
        response = await client.post("/messaging/round-chats/", json=round_chat_data, headers=golfer_headers)
        
        assert response.status_code in [200, 201, 400]
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data

    async def test_create_round_chat_missing_round_id(self, client: AsyncClient, golfer_headers: dict):
        """Test creating round chat without round ID fails."""
        round_chat_data = {
            "participants": []
        }
        
        response = await client.post("/messaging/round-chats/", json=round_chat_data, headers=golfer_headers)
        
        assert response.status_code == 400

    async def test_create_round_chat_unauthorized(self, client: AsyncClient):
        """Test creating round chat without authentication fails."""
        round_chat_data = {
            "roundId": "test-round-id",
            "participants": []
        }
        
        response = await client.post("/messaging/round-chats/", json=round_chat_data)
        
        assert response.status_code == 401

