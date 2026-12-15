"""Integration tests for round scores."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestRoundScores:
    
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
            "name": f"Round for Scores {str(uuid.uuid4())[:8]}",
            "type": "regular",
            "game_format": "Stroke Play",
            "hole_type": "full_18",
            "hole_count": 18,
            "start_date": "2026-07-01",
            "start_time": "08:00:00"
        }
        
        if game_format_id:
            round_data["game_format_id"] = game_format_id
        
        response = await client.post("/rounds/", json=round_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None

    async def test_get_round_scorecard_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting round scorecard."""
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round for scorecard test"
        
        response = await client.get(f"/rounds/{round_id}/scorecard/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_round_with_scores_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting round with all participant scores."""
        round_id = await self._create_test_round(client, admin_headers)
        
        assert round_id is not None, "Failed to create round for scores test"
        
        response = await client.get(f"/rounds/{round_id}/scores/", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_participant_scores_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test getting scores for a non-existent participant returns 404."""
        round_id = await self._create_test_round(client, admin_headers)
        fake_account_id = str(uuid.uuid4())
        
        assert round_id is not None, "Failed to create round"
        
        response = await client.get(
            f"/rounds/{round_id}/scores/{fake_account_id}/",
            headers=admin_headers
        )
        
        assert response.status_code == 404

    async def test_add_score_unauthorized(self, client: AsyncClient):
        """Test adding scores without authentication fails."""
        fake_id = str(uuid.uuid4())
        score_data = {"scores": [{"hole_number": 1, "strokes": 4}]}
        
        response = await client.post(f"/rounds/{fake_id}/scores/", json=score_data)
        
        assert response.status_code == 401
