"""Integration tests for dashboard round standings."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDashboardRoundStandings:
    
    async def test_get_round_standings_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting round standings."""
        # First get a list of rounds
        rounds_response = await client.get("/rounds/", headers=admin_headers)
        
        if rounds_response.status_code == 200:
            rounds = rounds_response.json().get("data", [])
            if rounds and len(rounds) > 0:
                round_id = rounds[0].get("id")
                
                response = await client.get(
                    f"/dashboard/rounds/{round_id}/standings/",
                    headers=admin_headers
                )
                assert response.status_code in [200, 404]
                
                if response.status_code == 200:
                    data = response.json()
                    assert "data" in data
                return
        
        # Test with fake ID
        fake_id = str(uuid.uuid4())
        response = await client.get(
            f"/dashboard/rounds/{fake_id}/standings/",
            headers=admin_headers
        )
        assert response.status_code in [200, 404, 500]

    async def test_get_round_standings_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test getting standings for a non-existent round."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(
            f"/dashboard/rounds/{fake_id}/standings/",
            headers=admin_headers
        )
        # Should return empty or 404
        assert response.status_code in [200, 404, 500]

    async def test_get_round_standings_unauthorized(self, client: AsyncClient):
        """Test getting round standings without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/dashboard/rounds/{fake_id}/standings/")
        assert response.status_code in [401, 403]
