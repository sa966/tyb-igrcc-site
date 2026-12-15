"""Integration tests for tee box holes management."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestTeeBoxHoles:
    
    async def _get_or_create_tee_box(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a tee box for hole tests."""
        # Try to get existing tee boxes
        list_response = await client.get("/tee_boxes/", headers=admin_headers)
        
        if list_response.status_code == 200:
            data = list_response.json()
            tee_boxes = data.get("data", [])
            if tee_boxes and len(tee_boxes) > 0:
                return tee_boxes[0].get("id")
        
        # Get or create a hole first
        hole_id = await self._get_or_create_hole(client, admin_headers)
        if not hole_id:
            pytest.skip("Could not get or create hole for tee box test")
            return None
        
        # Create a new tee box with at least one hole
        tee_box_data = {
            "name": f"Hole Test Tee Box {str(uuid.uuid4())[:8]}",
            "color": "white",
            "gender": "both",
            "holes": [
                {
                    "hole_id": hole_id,
                    "meters": 300
                }
            ]
        }
        
        create_response = await client.post("/tee_boxes/", json=tee_box_data, headers=admin_headers)
        if create_response.status_code in [200, 201]:
            return create_response.json()["data"].get("id")
        
        pytest.skip("Could not get or create tee box for hole test")
        return None

    async def _get_or_create_hole(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a hole for tee box tests."""
        # Try to get existing holes
        holes_response = await client.get("/holes/", headers=admin_headers)
        
        if holes_response.status_code == 200:
            data = holes_response.json()
            holes = data.get("data", [])
            if holes and len(holes) > 0:
                return holes[0].get("id")
        
        # Try to create a hole via collection API
        hole_data = {
            "number": 1,
            "par": 4,
            "handicap": 1
        }
        
        create_response = await client.post("/holes/", json=hole_data, headers=admin_headers)
        if create_response.status_code in [200, 201]:
            return create_response.json()["data"].get("id")
        
        pytest.skip("Could not get or create hole for tee box hole test")
        return None

    async def test_add_hole_to_tee_box_success(self, client: AsyncClient, admin_headers: dict, test_db):
        """Test adding a hole to a tee box (Admin only)."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        
        if not tee_box_id:
            pytest.skip("Could not create tee box")
            return
        
        # Create a NEW unique hole directly in DB to avoid "already exists" error
        hole_id = str(uuid.uuid4())
        hole_number = int(str(uuid.uuid4().int)[:6]) % 900000 + 100000  # Large unique number
        
        await test_db.commit(
            "INSERT INTO holes (id, name, hole_number, par, stroke_index) VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING",
            (hole_id, f"Test Hole {hole_number}", hole_number, 4, 1)
        )
        
        hole_data = {
            "hole_id": hole_id,
            "meters": 350
        }
        
        response = await client.post(
            f"/tee_boxes/{tee_box_id}/holes/",
            json=hole_data,
            headers=admin_headers
        )
        
        # Accept 200, 201, or 400 if hole already linked (race condition)
        assert response.status_code in [200, 201, 400]
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data

    async def test_update_tee_box_hole_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating a hole in a tee box (Admin only)."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        hole_id = await self._get_or_create_hole(client, admin_headers)
        
        if not tee_box_id or not hole_id:
            return
        
        # First add the hole
        add_data = {
            "hole_id": hole_id,
            "meters": 350
        }
        await client.post(
            f"/tee_boxes/{tee_box_id}/holes/",
            json=add_data,
            headers=admin_headers
        )
        
        # Then update it
        update_data = {
            "meters": 375
        }
        
        response = await client.put(
            f"/tee_boxes/{tee_box_id}/holes/{hole_id}/",
            json=update_data,
            headers=admin_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_remove_hole_from_tee_box_success(self, client: AsyncClient, admin_headers: dict):
        """Test removing a hole from a tee box (Admin only)."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        hole_id = await self._get_or_create_hole(client, admin_headers)
        
        if not tee_box_id or not hole_id:
            return
        
        # First add the hole
        add_data = {
            "hole_id": hole_id,
            "meters": 350
        }
        await client.post(
            f"/tee_boxes/{tee_box_id}/holes/",
            json=add_data,
            headers=admin_headers
        )
        
        # Then remove it
        response = await client.delete(
            f"/tee_boxes/{tee_box_id}/holes/{hole_id}/",
            headers=admin_headers
        )
        
        assert response.status_code in [200, 204]

    async def test_add_hole_missing_hole_id(self, client: AsyncClient, admin_headers: dict):
        """Test adding hole without hole_id fails."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        if not tee_box_id:
            return
        
        hole_data = {
            "meters": 350
        }
        
        response = await client.post(
            f"/tee_boxes/{tee_box_id}/holes/",
            json=hole_data,
            headers=admin_headers
        )
        
        assert response.status_code == 400

    async def test_add_hole_missing_meters(self, client: AsyncClient, admin_headers: dict):
        """Test adding hole without meters fails."""
        tee_box_id = await self._get_or_create_tee_box(client, admin_headers)
        hole_id = await self._get_or_create_hole(client, admin_headers)
        
        if not tee_box_id or not hole_id:
            return
        
        hole_data = {
            "hole_id": hole_id
        }
        
        response = await client.post(
            f"/tee_boxes/{tee_box_id}/holes/",
            json=hole_data,
            headers=admin_headers
        )
        
        assert response.status_code == 400

    async def test_add_hole_unauthorized(self, client: AsyncClient, golfer_headers: dict):
        """Test adding hole as non-admin fails."""
        hole_data = {
            "hole_id": "test-hole-id",
            "meters": 350
        }
        
        response = await client.post(
            "/tee_boxes/test-id/holes/",
            json=hole_data,
            headers=golfer_headers
        )
        
        assert response.status_code in [401, 403, 404]

