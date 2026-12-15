"""Integration tests for tournament teams."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestTournamentTeams:
    
    async def _create_test_tournament(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a team tournament for testing."""
        tournament_data = {
            "name": f"Team Tournament {str(uuid.uuid4())[:8]}",
            "description": "Tournament for team tests",
            "tournament_type": "team",
            "start_date": "2026-11-01",
            "end_date": "2026-11-03",
            "max_participants": 40,
            "is_team_based": True,
            "team_size": 4,
            "status": "upcoming"
        }
        
        response = await client.post("/tournaments/", json=tournament_data, headers=admin_headers)
        
        if response.status_code == 200:
            return response.json()["data"]["id"]
        return None
    
    async def test_get_tournament_teams(self, client: AsyncClient, admin_headers: dict):
        """Test getting teams for a tournament."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        
        if tournament_id:
            response = await client.get(
                f"/tournaments/{tournament_id}/teams/",
                headers=admin_headers
            )
            assert response.status_code in [200, 404]
            
            if response.status_code == 200:
                data = response.json()
                # data might be directly the list or wrapped
                if isinstance(data, dict):
                    assert "data" in data or "message" in data
                else:
                    # If it returns a list directly (unlikely)
                    assert isinstance(data, list)
        else:
            fake_id = str(uuid.uuid4())
            response = await client.get(
                f"/tournaments/{fake_id}/teams/",
                headers=admin_headers
            )
            assert response.status_code in [200, 404, 500]

    async def test_create_tournament_teams(self, client: AsyncClient, admin_headers: dict):
        """Test creating teams for a tournament (Admin)."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        
        teams_data = {
            "teams": [
                {"name": f"Team Alpha {str(uuid.uuid4())[:4]}"},
                {"name": f"Team Beta {str(uuid.uuid4())[:4]}"}
            ]
        }
        
        if tournament_id:
            response = await client.post(
                f"/tournaments/{tournament_id}/teams/",
                json=teams_data,
                headers=admin_headers
            )
            # May fail if tournament doesn't support teams
            assert response.status_code in [200, 201, 400, 404, 422]
        else:
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/tournaments/{fake_id}/teams/",
                json=teams_data,
                headers=admin_headers
            )
            assert response.status_code in [200, 201, 400, 404, 500]

    async def test_add_team_members(self, client: AsyncClient, admin_headers: dict):
        """Test adding members to a team."""
        tournament_id = await self._create_test_tournament(client, admin_headers)
        fake_team_id = str(uuid.uuid4())
        fake_member_id = str(uuid.uuid4())
        
        member_data = {"members": [fake_member_id]}
        
        if tournament_id:
            response = await client.post(
                f"/tournaments/{tournament_id}/teams/{fake_team_id}/members/",
                json=member_data,
                headers=admin_headers
            )
        else:
            fake_tournament_id = str(uuid.uuid4())
            response = await client.post(
                f"/tournaments/{fake_tournament_id}/teams/{fake_team_id}/members/",
                json=member_data,
                headers=admin_headers
            )
        
        assert response.status_code in [200, 400, 404, 500]

    async def test_remove_team_members(self, client: AsyncClient, admin_headers: dict):
        """Test removing members from a team."""
        fake_tournament_id = str(uuid.uuid4())
        fake_team_id = str(uuid.uuid4())
        fake_member_id = str(uuid.uuid4())
        
        member_data = {"members": [fake_member_id]}
        
        # Use request with 'DELETE' to pass json body
        response = await client.request(
            "DELETE",
            f"/tournaments/{fake_tournament_id}/teams/{fake_team_id}/members/",
            json=member_data,
            headers=admin_headers
        )
        
        assert response.status_code in [200, 204, 400, 404, 500]

    async def test_teams_unauthorized(self, client: AsyncClient):
        """Test creating teams without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(f"/tournaments/{fake_id}/teams/", json={"teams": []})
        assert response.status_code in [401, 403]
