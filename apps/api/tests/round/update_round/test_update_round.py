"""Integration tests for updating rounds."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestUpdateRound:
    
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
            "name": f"Test Round for Update {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-04-01",
            "start_time": "09:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None

    async def test_update_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating a round (Admin)."""
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round for update test"
        
        update_data = {
            "name": f"Updated Round Name {str(uuid.uuid4())[:8]}",
            "start_time": "10:00:00"
        }
        
        response = await client.put(f"/rounds/{round_id}/", json=update_data, headers=admin_headers)
        
        assert response.status_code == 200

    async def test_update_round_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test updating a non-existent round returns 404."""
        fake_id = str(uuid.uuid4())
        update_data = {"name": "Updated Name"}
        
        response = await client.put(f"/rounds/{fake_id}/", json=update_data, headers=admin_headers)
        
        assert response.status_code == 404

    async def test_update_round_unauthorized(self, client: AsyncClient):
        """Test updating round without authentication fails."""
        fake_id = str(uuid.uuid4())
        update_data = {"name": "Updated"}
        
        response = await client.put(f"/rounds/{fake_id}/", json=update_data)
        
        assert response.status_code == 401
