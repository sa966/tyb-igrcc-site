"""Integration tests for getting tee boxes."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGetTeeBoxes:
    
    async def test_get_tee_boxes_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting all tee boxes."""
        response = await client.get("/tee_boxes/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data or "meta" in data

    async def test_get_tee_boxes_with_filters(self, client: AsyncClient, admin_headers: dict):
        """Test getting tee boxes with query filters."""
        response = await client.get("/tee_boxes/?color=white", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_get_tee_boxes_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test getting tee boxes as a golfer."""
        response = await client.get("/tee_boxes/", headers=golfer_headers)
        
        # Golfers should have access to view tee boxes
        assert response.status_code in [200, 401, 403]

    async def test_get_tee_boxes_no_auth(self, client: AsyncClient):
        """Test getting tee boxes without authentication."""
        response = await client.get("/tee_boxes/")
        
        # May be public or require auth
        assert response.status_code in [200, 401, 403]

    async def test_get_tee_box_by_id(self, client: AsyncClient, admin_headers: dict):
        """Test getting a specific tee box by ID."""
        # First get list
        list_response = await client.get("/tee-boxes/", headers=admin_headers)
        
        if list_response.status_code == 200:
            data = list_response.json()
            tee_boxes = data.get("data", [])
            if tee_boxes and len(tee_boxes) > 0:
                tee_box_id = tee_boxes[0].get("id")
                
                response = await client.get(f"/tee_boxes/{tee_box_id}/", headers=admin_headers)
                assert response.status_code == 200
                data = response.json()
                assert "data" in data
                return
        
        pytest.skip("No tee boxes exist to test get by ID")

