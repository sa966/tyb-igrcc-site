"""Integration tests for round settings endpoint."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRoundSettings:
    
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
            "name": f"Round for Settings {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-07-01",
            "start_time": "08:00:00",
            "round_settings": {
                "score_entry_mode": "anyone",
                "handicaps": True,
                "handicap_allowance": 100,
                "net_scoring": False
            }
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None

    async def test_get_round_settings_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting round settings."""
        round_id = await self._create_test_round(client, admin_headers)
        assert round_id is not None, "Failed to create round"
        
        response = await client.get(
            f"/rounds/{round_id}/settings/",
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        # Settings should include score_entry_mode
        settings = data["data"]
        assert "scoreEntryMode" in settings or "score_entry_mode" in settings

    async def test_get_round_settings_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test getting settings for non-existent round."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(
            f"/rounds/{fake_id}/settings/",
            headers=admin_headers
        )
        
        # Should return empty settings or 404
        assert response.status_code in [200, 404]

    async def test_get_round_settings_unauthorized(self, client: AsyncClient):
        """Test getting round settings without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/rounds/{fake_id}/settings/")
        
        assert response.status_code == 401
