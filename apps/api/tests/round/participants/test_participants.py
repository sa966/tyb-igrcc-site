"""Integration tests for round participants."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRoundParticipants:
    
    async def _get_game_format_id(self, client: AsyncClient, admin_headers: dict):
        """Helper to get a game format ID."""
        response = await client.get("/game_formats/", headers=admin_headers)
        if response.status_code == 200:
            formats = response.json().get("data", [])
            if formats:
                return formats[0].get("id")
        return None
    
    async def _create_test_round(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a round for testing."""
        game_format_id = await self._get_game_format_id(client, admin_headers)
        
        round_data = {
            "name": f"Round for Participants {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-05-01",
            "start_time": "08:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None
    
    async def _create_test_golfer(self, client: AsyncClient):
        """Helper to create a golfer for testing."""
        unique_id = str(uuid.uuid4())[:8]
        email = f"participant_{unique_id}@example.com"
        password = "Test@1234"
        
        register_data = {
            "email": email,
            "password": password,
            "username": f"participant_{unique_id}",
            "firstName": "Test",
            "lastName": "Participant"
        }
        
        await client.post("/auth/register/", json={**register_data, "accepted_terms": True})
        
        login_response = await client.post("/auth/login/", json={"email": email, "password": password})
        
        if login_response.status_code == 200:
            token_data = login_response.json().get("data", {})
            token = token_data.get("accessToken") or token_data.get("access_token")
            
            if token:
                headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
                profile = await client.get("/accounts/profile/", headers=headers)
                
                if profile.status_code == 200:
                    return profile.json().get("data", {}).get("id")
        
        return None

    async def test_get_round_participants_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting participants for a round."""
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round for participants test"
        
        response = await client.get(f"/rounds/{round_id}/participants/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_add_participant_to_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test adding a participant to a round."""
        golfer_id = await self._create_test_golfer(client)
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round"
        assert golfer_id is not None, "Failed to create golfer"
        
        participant_data = {"participants": [golfer_id]}
        
        response = await client.post(
            f"/rounds/{round_id}/participants/",
            json=participant_data,
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_remove_participant_from_round(self, client: AsyncClient, admin_headers: dict):
        """Test removing a participant from a round."""
        golfer_id = await self._create_test_golfer(client)
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round"
        assert golfer_id is not None, "Failed to create golfer"
        
        # Add participant first
        await client.post(
            f"/rounds/{round_id}/participants/",
            json={"participants": [golfer_id]},
            headers=admin_headers
        )
        
        # Now remove
        response = await client.delete(
            f"/rounds/{round_id}/participants/{golfer_id}/",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_update_participant_settings_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating participant settings."""
        golfer_id = await self._create_test_golfer(client)
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round"
        assert golfer_id is not None, "Failed to create golfer"
        
        # Add participant first
        await client.post(
            f"/rounds/{round_id}/participants/",
            json={"participants": [golfer_id]},
            headers=admin_headers
        )
        
        # Update settings
        response = await client.put(
            f"/rounds/{round_id}/participants/{golfer_id}/settings/",
            json={"starting_hole": 1},
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_participants_unauthorized(self, client: AsyncClient):
        """Test accessing participants without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/rounds/{fake_id}/participants/")
        
        assert response.status_code == 401
