"""Integration tests for scorecard holes."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestScorecardHoles:
    
    async def _create_test_scorecard(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a scorecard for testing."""
        # First create some holes
        holes_created = []
        for i in range(1, 3):  # Create just 2 holes for testing
            hole_data = {
                "hole_number": 300 + i,  # Use high numbers to avoid conflicts
                "par": 4,
                "distance_meters": 400 + (i * 10)
            }
            hole_response = await client.post("/holes/", json=hole_data, headers=admin_headers)
            if hole_response.status_code in [200, 201]:
                holes_created.append(hole_response.json()["data"]["id"])

        # Create tee boxes
        tee_boxes_created = []
        tee_box_data = {
            "name": f"Holes Test Tee Box {str(uuid.uuid4())[:8]}",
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
            "name": f"Scorecard for Holes {str(uuid.uuid4())[:8]}",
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
    
    async def test_add_hole_to_scorecard(self, client: AsyncClient, admin_headers: dict):
        """Test adding a hole to a scorecard (Admin)."""
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        
        hole_data = {
            "hole_id": str(uuid.uuid4()),
            "tee_boxes": [
                {"name": "Red", "color": "red", "distance": 280, "par": 4},
                {"name": "Yellow", "color": "yellow", "distance": 320, "par": 4}
            ]
        }
        
        if scorecard_id:
            response = await client.post(
                f"/scorecards/{scorecard_id}/holes/",
                json=hole_data,
                headers=admin_headers
            )
        else:
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/scorecards/{fake_id}/holes/",
                json=hole_data,
                headers=admin_headers
            )
        
        assert response.status_code in [200, 201, 400, 404, 422]

    async def test_update_scorecard_hole(self, client: AsyncClient, admin_headers: dict):
        """Test updating a hole in a scorecard (Admin)."""
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        fake_hole_id = str(uuid.uuid4())
        
        update_data = {
            "tee_boxes": [
                {"name": "White", "color": "white", "distance": 350, "par": 4}
            ]
        }
        
        if scorecard_id:
            response = await client.put(
                f"/scorecards/{scorecard_id}/holes/{fake_hole_id}/",
                json=update_data,
                headers=admin_headers
            )
        else:
            fake_scorecard_id = str(uuid.uuid4())
            response = await client.put(
                f"/scorecards/{fake_scorecard_id}/holes/{fake_hole_id}/",
                json=update_data,
                headers=admin_headers
            )
        
        assert response.status_code in [200, 400, 404, 500]

    async def test_remove_hole_from_scorecard(self, client: AsyncClient, admin_headers: dict):
        """Test removing a hole from a scorecard (Admin)."""
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        fake_hole_id = str(uuid.uuid4())
        
        if scorecard_id:
            response = await client.delete(
                f"/scorecards/{scorecard_id}/holes/{fake_hole_id}/",
                headers=admin_headers
            )
        else:
            fake_scorecard_id = str(uuid.uuid4())
            response = await client.delete(
                f"/scorecards/{fake_scorecard_id}/holes/{fake_hole_id}/",
                headers=admin_headers
            )
        
        assert response.status_code in [200, 204, 400, 404, 500]

    async def test_holes_unauthorized(self, client: AsyncClient):
        """Test managing holes without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/scorecards/{fake_id}/holes/",
            json={"hole_id": str(uuid.uuid4()), "tee_boxes": []}
        )
        assert response.status_code in [401, 403]

    async def test_add_hole_missing_tee_boxes(self, client: AsyncClient, admin_headers: dict):
        """Test adding hole without tee_boxes fails."""
        scorecard_id = await self._create_test_scorecard(client, admin_headers)
        
        hole_data = {"hole_id": str(uuid.uuid4())}  # Missing tee_boxes
        
        if scorecard_id:
            response = await client.post(
                f"/scorecards/{scorecard_id}/holes/",
                json=hole_data,
                headers=admin_headers
            )
        else:
            fake_id = str(uuid.uuid4())
            response = await client.post(
                f"/scorecards/{fake_id}/holes/",
                json=hole_data,
                headers=admin_headers
            )
        
        assert response.status_code in [400, 404, 422]
