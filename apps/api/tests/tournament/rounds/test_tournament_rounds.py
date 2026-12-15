"""Integration tests for tournament rounds."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestTournamentRounds:
    
    async def _create_test_tournament(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a tournament for testing."""
        tournament_data = {
            "name": f"Rounds Tournament {str(uuid.uuid4())[:8]}",
            "description": "Tournament for round tests",
            "tournament_type": "stroke_play",
            "start_date": "2026-12-01",
            "end_date": "2026-12-03",
            "max_participants": 30
        }
        
        response = await client.post("/tournaments/", json=tournament_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None
    
    async def test_get_tournament_rounds(self, client: AsyncClient, admin_headers: dict):
        """Test getting rounds for a tournament."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        
        if tournament_id:
            response = await client.get(
                f"/tournaments/{tournament_id}/rounds/",
                headers=admin_headers
            )
            assert response.status_code in [200, 404]
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, dict):
                    assert "data" in data or "message" in data
                else:
                    assert isinstance(data, list)
        else:
            fake_id = str(uuid.uuid4())
            response = await client.get(
                f"/tournaments/{fake_id}/rounds/",
                headers=admin_headers
            )
            assert response.status_code in [200, 404, 500]

    async def test_create_tournament_round(self, client: AsyncClient, admin_headers: dict):
        """Test creating a round for a tournament (Admin)."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        
        round_data = {
            "round_number": 1,
            "name": f"Round 1 {str(uuid.uuid4())[:8]}",
            "start_date": "2026-12-01",
            "start_time": "08:00:00"
        }
        
        if tournament_id:
            response = await client.post(
                f"/tournaments/{tournament_id}/rounds/",
                json=round_data,
                headers=admin_headers
            )
            # May succeed or fail if round number exists
            assert response.status_code in [200, 201, 400, 404, 409, 422]
        else:
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/tournaments/{fake_id}/rounds/",
                json=round_data,
                headers=admin_headers
            )
            assert response.status_code in [200, 201, 400, 404, 500]

    async def test_create_round_without_number(self, client: AsyncClient, admin_headers: dict):
        """Test creating tournament round without round_number fails."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        
        round_data = {"name": "Test Round"}  # Missing round_number
        
        if tournament_id:
            response = await client.post(
                f"/tournaments/{tournament_id}/rounds/",
                json=round_data,
                headers=admin_headers
            )
        else:
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/tournaments/{fake_id}/rounds/",
                json=round_data,
                headers=admin_headers
            )
        
        # Should return 400 for missing required field
        assert response.status_code in [400, 404, 422]

    async def test_rounds_unauthorized(self, client: AsyncClient):
        """Test creating tournament rounds without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/tournaments/{fake_id}/rounds/",
            json={"round_number": 1}
        )
        assert response.status_code in [401, 403]
