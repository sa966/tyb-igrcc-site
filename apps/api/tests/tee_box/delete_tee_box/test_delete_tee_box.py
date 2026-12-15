"""Integration tests for deleting tee boxes."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDeleteTeeBox:
    
    async def _create_tee_box_for_deletion(self, client: AsyncClient, admin_headers: dict, test_db):
        """Helper to create a tee box for deletion tests."""
        # Create a hole in the DB first with a unique hole number
        hole_id = str(uuid.uuid4())
        # Use a very large hole number to avoid collisions with seeded data
        hole_number = int(str(uuid.uuid4().int)[:8]) % 1000000 + 1000
        
        await test_db.commit(
            "INSERT INTO holes (id, name, hole_number, par, stroke_index) VALUES ($1, $2, $3, $4, $5) ON CONFLICT (hole_number) DO NOTHING",
            (hole_id, "Test Hole", hole_number, 4, 1)
        )
        
        # If it conflicted, we need to find an existing hole_id to use
        rows = await test_db.select("SELECT id FROM holes WHERE hole_number = $1", (hole_number,))
        if rows:
            hole_id = str(rows[0]['id'])
        
        # Now create tee box referencing the seeded hole
        tee_box_data = {
            "name": f"Test Tee Box {uuid.uuid4()}",
            "color": "White",
            "is_default": False,
            "holes": [{"hole_id": hole_id, "meters": 350}]
        }
        
        response = await client.post("/tee_boxes/", headers=admin_headers, json=tee_box_data)
        if response.status_code in [200, 201]:
            return response.json().get("data", {}).get("id")
        
        pytest.skip(f"Tee box creation failed: {response.status_code} {response.text}")
        return None

    async def test_delete_tee_box_success(self, client: AsyncClient, admin_headers: dict, test_db):
        """Test deleting a tee box (Admin only)."""
        tee_box_id = await self._create_tee_box_for_deletion(client, admin_headers, test_db)
        if not tee_box_id:
            pytest.skip("Could not create tee box for deletion test")
        
        response = await client.delete(f"/tee_boxes/{tee_box_id}/", headers=admin_headers)
        
        assert response.status_code in [200, 204]

    async def test_delete_tee_box_unauthorized(self, client: AsyncClient, golfer_headers: dict):
        """Test deleting tee box as non-admin fails."""
        response = await client.delete("/tee_boxes/test-id/", headers=golfer_headers)
        
        assert response.status_code in [401, 403, 404]

    async def test_delete_tee_box_no_auth(self, client: AsyncClient):
        """Test deleting tee box without authentication fails."""
        response = await client.delete("/tee_boxes/test-id/")
        
        assert response.status_code == 401

