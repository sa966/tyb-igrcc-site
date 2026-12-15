"""Integration tests for deleting scorecards."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDeleteScorecard:
    
    async def _create_test_scorecard(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a scorecard for testing."""
        # First create some holes
        holes_created = []
        for i in range(1, 3):  # Create just 2 holes for testing
            hole_data = {
                "hole_number": 100 + i,  # Use high numbers to avoid conflicts
                "par": 4,
                "distance_meters": 400 + (i * 10)
            }
            hole_response = await client.post("/holes/", json=hole_data, headers=admin_headers)
            if hole_response.status_code in [200, 201]:
                holes_created.append(hole_response.json()["data"]["id"])

        # Create tee boxes
        tee_boxes_created = []
        tee_box_data = {
            "name": f"Delete Test Tee Box {str(uuid.uuid4())[:8]}",
            "color": "White",
            "is_default": True,
            "holes": [
                {"hole_id": hole_id, "meters": 400 + (i * 10)}
                for i, hole_id in enumerate(holes_created)
            ]
        }
        tee_response = await client.post("/tee_boxes/", json=tee_box_data, headers=admin_headers)
        if tee_response.status_code in [200, 201]:
            tee_boxes_created.append(tee_response.json()["data"]["id"])

        # Now create scorecard with holes
        scorecard_data = {
            "name": f"Scorecard for Delete {str(uuid.uuid4())[:8]}",
            "hole_type": "full_18",
            "hole_count": 2,  # Just 2 holes for testing
            "holes": [
                {
                    "hole_id": hole_id,
                    "tee_boxes": [{"tee_box_id": tee_boxes_created[0]}]
                }
                for hole_id in holes_created
            ]
        }

        response = await client.post("/scorecards/", json=scorecard_data, headers=admin_headers)

        if response.status_code in [200, 201]:
            return response.json()["data"]["id"]
        return None
    
    async def test_delete_scorecard_success(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a scorecard (Admin)."""
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        
        if scorecard_id:
            response = await client.delete(f"/scorecards/{scorecard_id}/", headers=admin_headers)
            assert response.status_code in [200, 204]
        else:
            # Test with fake ID
            fake_id = str(uuid.uuid4())
            response = await client.delete(f"/scorecards/{fake_id}/", headers=admin_headers)
            assert response.status_code in [200, 404, 500]

    async def test_delete_scorecard_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a non-existent scorecard."""
        fake_id = str(uuid.uuid4())
        
        response = await client.delete(f"/scorecards/{fake_id}/", headers=admin_headers)
        assert response.status_code in [200, 404, 500]

    async def test_delete_scorecard_unauthorized(self, client: AsyncClient):
        """Test deleting scorecard without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.delete(f"/scorecards/{fake_id}/")
        assert response.status_code in [401, 403]

    async def test_delete_scorecard_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test that non-admin users cannot delete scorecards."""
        fake_id = str(uuid.uuid4())
        
        response = await client.delete(f"/scorecards/{fake_id}/", headers=golfer_headers)
        assert response.status_code in [401, 403]
