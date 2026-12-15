"""Integration tests for creating rounds."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestCreateRound:
    
    async def _get_game_format_id(self, client: AsyncClient, admin_headers: dict):
        """Helper to get a game format ID for round creation."""
        response = await client.get("/game_formats/", headers=admin_headers)
        if response.status_code == 200:
            data = response.json()
            formats = data.get("data", [])
            if formats and len(formats) > 0:
                return formats[0].get("id")
        return None
    
    async def test_create_round_success(self, client: AsyncClient, admin_headers: dict):
        """Test creating a round (Admin)."""
        game_format_id = await self._get_game_format_id(client, admin_headers)
        
        round_data = {
            "name": f"Test Round {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-03-01",
            "start_time": "08:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert data["data"]["name"] == round_data["name"]

    async def test_create_round_with_participants(self, client: AsyncClient, admin_headers: dict):
        """Test creating a round with participants."""
        game_format_id = await self._get_game_format_id(client, admin_headers)
        
        round_data = {
            "name": f"Round with Participants {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-03-15",
            "start_time": "10:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        assert response.status_code == 200

    async def test_create_round_unauthorized(self, client: AsyncClient):
        """Test creating round without authentication fails."""
        round_data = {
            "name": "Unauthorized Round",
            "type": "regular"
        }
        
        response = await client.post("/rounds/", json=round_data)
        
        assert response.status_code == 401

    async def test_create_round_invalid_hole_type(self, client: AsyncClient, admin_headers: dict):
        """Test creating round with invalid hole type returns 400."""
        round_data = {
            "name": f"Invalid Round {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "invalid_type"
        }
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        assert response.status_code == 400
