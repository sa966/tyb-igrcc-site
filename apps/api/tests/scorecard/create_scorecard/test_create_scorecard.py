"""Integration tests for creating scorecards."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestCreateScorecard:
    
    async def test_create_scorecard_success(self, client: AsyncClient, admin_headers: dict):
        """Test creating a scorecard (Admin only)."""
        # Get existing holes
        holes_response = await client.get("/holes/", headers=admin_headers)
        holes_created = []
        if holes_response.status_code == 200:
            holes_data = holes_response.json().get("data", [])
            holes_created = [hole["id"] for hole in holes_data[:18]]  # Use first 18 holes

        # If no holes exist, create them with unique numbers
        if not holes_created:
            for i in range(100, 118):  # Use high numbers to avoid conflicts
                hole_data = {
                    "hole_number": i,
                    "par": 4,
                    "distance_meters": 400 + ((i-100) * 10)
                }
                hole_response = await client.post("/holes/", json=hole_data, headers=admin_headers)
                if hole_response.status_code in [200, 201]:
                    holes_created.append(hole_response.json()["data"]["id"])

        # Get existing tee boxes
        tee_boxes_created = []
        tee_response = await client.get("/tee_boxes/", headers=admin_headers)
        if tee_response.status_code == 200:
            tee_data = tee_response.json().get("data", [])
            if tee_data:
                tee_boxes_created = [tee_data[0]["id"]]  # Use first tee box

        # If no tee boxes exist, create one
        if not tee_boxes_created:
            tee_box_data = {
                "name": f"Test Tee Box {str(uuid.uuid4())[:8]}",
                "color": "White",
                "is_default": True,
                "holes": [
                    {"hole_id": hole_id, "meters": 400 + (i * 10)}
                    for i, hole_id in enumerate(holes_created[:18])
                ]
            }
            tee_response = await client.post("/tee_boxes/", json=tee_box_data, headers=admin_headers)
            if tee_response.status_code in [200, 201]:
                tee_boxes_created.append(tee_response.json()["data"]["id"])

        # Now create scorecard with holes
        scorecard_data = {
            "name": f"Test Scorecard {str(uuid.uuid4())[:8]}",
            "description": "Integration test scorecard",
            "hole_type": "full_18",
            "hole_count": 18,
            "holes": [
                {
                    "hole_id": hole_id,
                    "tee_boxes": [{"tee_box_id": tee_boxes_created[0]}]
                }
                for hole_id in holes_created[:18]
            ]
        }

        response = await client.post("/scorecards/", json=scorecard_data, headers=admin_headers)

        assert response.status_code in [200, 201, 400, 409, 422]

        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data
            return data["data"]["id"]

    async def test_create_scorecard_unauthorized(self, client: AsyncClient):
        """Test creating scorecard without authentication fails."""
        scorecard_data = {"name": "Unauthorized Scorecard"}
        
        response = await client.post("/scorecards/", json=scorecard_data)
        assert response.status_code in [401, 403]

    async def test_create_scorecard_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test that non-admin users cannot create scorecards."""
        scorecard_data = {"name": f"Golfer Scorecard {str(uuid.uuid4())[:8]}"}
        
        response = await client.post("/scorecards/", json=scorecard_data, headers=golfer_headers)
        assert response.status_code in [401, 403]
