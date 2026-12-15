"""Integration tests for messaging conversations."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestConversations:
    
    async def test_create_conversation_success(self, client: AsyncClient, golfer_headers: dict, golfer_token: str):
        """Test creating a new conversation."""
        # Create another user for the conversation
        unique_id = str(uuid.uuid4())
        email = f"participant_{unique_id}@example.com"
        password = "Test@1234"

        # Register another user first
        register_data = {
            "email": email,
            "password": password,
            "username": f"participant_{unique_id}",
            "firstName": "Test",
            "lastName": "Participant"
        }
        reg_response = await client.post("/auth/register/", json={**register_data, "accepted_terms": True}, headers={"X-Test-Setup": "true"})
        if reg_response.status_code not in [200, 201]:
            pytest.skip("Could not register participant for conversation test")

        # Extract account ID directly from registration response
        # In mode=live, decode_token might fail due to key mismatch between 
        # local test environment and live server.
        reg_data = reg_response.json().get("data", {})
        participant_id = reg_data.get("account", {}).get("id") or reg_data.get("id")
        
        if not participant_id:
            pytest.skip(f"Could not get participant ID from registration. Response: {reg_data}")

        conversation_data = {
            "type": "direct",
            "participants": [participant_id]
        }

        response = await client.post("/messaging/conversations/", json=conversation_data, headers=golfer_headers)

        assert response.status_code in [200, 201]
        data = response.json()
        assert "data" in data
        return data["data"].get("id")

    async def test_get_conversations(self, client: AsyncClient, golfer_headers: dict):
        """Test getting all conversations for the current user."""
        response = await client.get("/messaging/conversations/", headers=golfer_headers)

        assert response.status_code == 200
        data = response.json()
        # Check for either format
        assert "data" in data or "message" in data

    async def test_get_conversation_by_id(self, client: AsyncClient, golfer_headers: dict):
        """Test getting a specific conversation."""
        # First get conversations
        list_response = await client.get("/messaging/conversations/", headers=golfer_headers)
        
        if list_response.status_code == 200:
            conversations = list_response.json().get("data", [])
            if not conversations:
                # Create a conversation if none exist
                participant_response = await client.post(
                    "/auth/register/",
                    json={
                        "accepted_terms": True,
                        "email": f"other_{uuid.uuid4()}@example.com",
                        "password": "Password123!",
                        "first_name": "Other",
                        "last_name": "User"
                    },
                    headers={"X-Test-Setup": "true"}
                )
                p_data = participant_response.json().get("data", {})
                other_id = p_data.get("account", {}).get("id") or p_data.get("id")
                
                if other_id:
                    create_response = await client.post(
                        "/messaging/conversations/",
                        headers=golfer_headers,
                        json={
                            "type": "direct",
                            "participants": [other_id]
                        }
                    )
                    if create_response.status_code in [200, 201]:
                        conversations = [create_response.json().get("data")]
                    else:
                        pytest.skip(f"Failed to create conversation: {create_response.status_code} {create_response.text}")
            
            if conversations and conversations[0]:
                conversation_id = conversations[0].get("id")
                
                response = await client.get(f"/messaging/conversations/{conversation_id}/", headers=golfer_headers)
                assert response.status_code == 200
                data = response.json()
                assert "data" in data
                return
        
        pytest.skip("Could not create or find conversation to test get by ID")

    async def test_create_conversation_unauthorized(self, client: AsyncClient):
        """Test creating conversation without authentication fails."""
        conversation_data = {
            "type": "direct",
            "participants": []
        }
        
        response = await client.post("/messaging/conversations/", json=conversation_data)
        
        assert response.status_code == 401

    async def test_get_conversations_unauthorized(self, client: AsyncClient):
        """Test getting conversations without authentication fails."""
        response = await client.get("/messaging/conversations/")
        
        assert response.status_code == 401

