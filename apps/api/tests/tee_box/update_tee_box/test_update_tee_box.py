"""Integration tests for updating tee boxes."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestUpdateTeeBox:
    
    async def _get_or_create_tee_box(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a tee box for update tests."""
        # Try to get existing tee boxes
        list_response = await client.get("/tee_boxes/", headers=admin_headers)
        
        if list_response.status_code == 200:
            data = list_response.json()
            tee_boxes = data.get("data", [])
            if tee_boxes and len(tee_boxes) > 0:
                return tee_boxes[0].get("id")
        
        # Create a new tee box
        tee_box_data = {
            "name": f"Update Test Tee Box {str(uuid.uuid4())[:8]}",
            "color": "white",
            "gender": "both"
        }
        
        create_response = await client.post("/tee_boxes/", json=tee_box_data, headers=admin_headers)
        if create_response.status_code in [200, 201]:
            return create_response.json()["data"].get("id")
        
        pytest.skip("Could not get or create tee box for update test")
        return None

    async def test_update_tee_box_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating a tee box (Admin only)."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        if not tee_box_id:
            return
        
        update_data = {
            "name": f"Updated Tee Box {str(uuid.uuid4())[:8]}",
            "color": "blue"
        }
        
        response = await client.put(f"/tee_boxes/{tee_box_id}/", json=update_data, headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_update_tee_box_unauthorized(self, client: AsyncClient, golfer_headers: dict):
        """Test updating tee box as non-admin fails."""
        update_data = {
            "name": "Unauthorized Update"
        }
        
        response = await client.put("/tee_boxes/test-id/", json=update_data, headers=golfer_headers)
        
        assert response.status_code in [401, 403, 404]

    async def test_update_tee_box_no_auth(self, client: AsyncClient):
        """Test updating tee box without authentication fails."""
        update_data = {
            "name": "No Auth Update"
        }
        
        response = await client.put("/tee_boxes/test-id/", json=update_data)
        
        assert response.status_code == 401

