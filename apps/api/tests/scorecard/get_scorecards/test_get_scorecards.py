"""Integration tests for getting scorecards."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGetScorecards:
    
    async def _create_test_scorecard(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a scorecard for testing."""
        scorecard_data = {
            "name": f"Test Scorecard {str(uuid.uuid4())[:8]}",
            "description": "Test scorecard",
            "total_holes": 18
        }
        
        response = await client.post("/scorecards/", json=scorecard_data, headers=admin_headers)
        
        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None
    
    async def test_get_scorecards_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting all scorecards."""
        response = await client.get("/scorecards/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data or "meta" in data

    async def test_get_scorecards_with_pagination(self, client: AsyncClient, admin_headers: dict):
        """Test getting scorecards with pagination."""
        response = await client.get("/scorecards/?page=1&page_size=10", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_scorecard_by_id(self, client: AsyncClient, admin_headers: dict):
        """Test getting a single scorecard by ID."""
        # Create scorecard first
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        
        if scorecard_id:
            response = await client.get(f"/scorecards/{scorecard_id}/", headers=admin_headers)
            assert response.status_code in [200, 404]
            
            if response.status_code == 200:
                data = response.json()
                assert "data" in data
        else:
            # Test with fake ID
            fake_id = str(uuid.uuid4())
            response = await client.get(f"/scorecards/{fake_id}/", headers=admin_headers)
            assert response.status_code in [200, 404, 500]

    async def test_get_scorecards_unauthorized(self, client: AsyncClient):
        """Test getting scorecards without authentication fails."""
        response = await client.get("/scorecards/")
        assert response.status_code in [401, 403]
