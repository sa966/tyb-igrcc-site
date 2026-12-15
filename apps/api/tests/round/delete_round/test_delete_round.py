"""Integration tests for deleting rounds."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDeleteRound:
    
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
            "name": f"Round for Delete {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-06-01",
            "start_time": "08:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None

    async def test_delete_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test successfully deleting a round (Admin)."""
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round for delete test"
        
        response = await client.delete(f"/rounds/{round_id}/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_delete_round_not_found_graceful(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a non-existent round returns graceful 200 response."""
        fake_id = str(uuid.uuid4())
        
        response = await client.delete(f"/rounds/{fake_id}/", headers=admin_headers)
        
        # API returns 200 with graceful "not found" message
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["status"] == "not_found"

    async def test_delete_round_unauthorized(self, client: AsyncClient):
        """Test deleting round without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.delete(f"/rounds/{fake_id}/")
        
        assert response.status_code == 401
