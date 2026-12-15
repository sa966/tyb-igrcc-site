"""Integration tests for creating tee boxes."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestCreateTeeBox:
    
    async def test_create_tee_box_success(self, client: AsyncClient, admin_headers: dict):
        """Test creating a tee box (Admin only)."""
        # First get or create a hole
        holes_response = await client.get("/holes/", headers=admin_headers)
        hole_id = None
        
        if holes_response.status_code == 200:
            holes = holes_response.json().get("data", [])
            if holes and len(holes) > 0:
                hole_id = holes[0].get("id")
        
        if not hole_id:
            # Try to create a hole via collection API
            hole_data = {
                "number": 1,
                "par": 4,
                "handicap": 1
            }
            create_hole_response = await client.post("/holes/", json=hole_data, headers=admin_headers)
            if create_hole_response.status_code in [200, 201]:
                hole_id = create_hole_response.json()["data"].get("id")
        
        if not hole_id:
            pytest.skip("Could not get or create a hole for tee box test")
        
        tee_box_data = {
            "name": f"Test Tee Box {str(uuid.uuid4())[:8]}",
            "color": "white",
            "gender": "both",
            "holes": [
                {
                    "hole_id": hole_id,
                    "meters": 350
                }
            ]
        }
        
        response = await client.post("/tee_boxes/", json=tee_box_data, headers=admin_headers)
        
        assert response.status_code in [200, 201]
        data = response.json()
        assert "data" in data
        return data["data"].get("id")

    async def test_create_tee_box_unauthorized(self, client: AsyncClient, golfer_headers: dict):
        """Test creating tee box as non-admin fails."""
        tee_box_data = {
            "name": f"Unauthorized Tee Box {str(uuid.uuid4())[:8]}",
            "color": "white"
        }
        
        response = await client.post("/tee_boxes/", json=tee_box_data, headers=golfer_headers)
        
        assert response.status_code in [401, 403]

    async def test_create_tee_box_no_auth(self, client: AsyncClient):
        """Test creating tee box without authentication fails."""
        tee_box_data = {
            "name": "No Auth Tee Box",
            "color": "white"
        }
        
        response = await client.post("/tee_boxes/", json=tee_box_data)
        
        assert response.status_code == 401

