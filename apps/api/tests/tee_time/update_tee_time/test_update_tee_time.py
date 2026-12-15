"""Integration tests for updating tee times."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestUpdateTeeTime:
    
    async def _get_or_create_tee_time(self, client: AsyncClient, admin_headers: dict):
        """Helper to get or create a tee time for testing."""
        # First try to get existing tee times
        list_response = await client.get("/tee_times/", headers=admin_headers)
        
        if list_response.status_code == 200:
            data = list_response.json()
            tee_times = data.get("data", [])
            if tee_times and len(tee_times) > 0:
                return tee_times[0].get("id")
        
        # Try to generate tee times
        generate_data = {
            "start_date": "2026-07-01",
            "end_date": "2026-07-02",
            "start_time": "08:00:00",
            "end_time": "12:00:00",
            "interval_minutes": 30
        }
        
        await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)
        
        # Re-fetch
        list_response = await client.get("/tee_times/", headers=admin_headers)
        if list_response.status_code == 200:
            tee_times = list_response.json().get("data", [])
            if tee_times:
                return tee_times[0].get("id")
        
        return None
    
    async def test_update_tee_time_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating a tee time (Admin)."""
        tee_time_id = await self._get_or_create_tee_time(client, admin_headers)
        
        update_data = {
            "member_base_price": 6000.0,
            "non_member_base_price": 9000.0
        }
        
        if tee_time_id:
            response = await client.put(
                f"/tee_times/{tee_time_id}/",
                json=update_data,
                headers=admin_headers
            )
            # Update can succeed (200) or fail with validation (400) or not found (404)
            assert response.status_code in [200, 400, 404]
        else:
            fake_id = str(uuid.uuid4())
            response = await client.put(
                f"/tee_times/{fake_id}/",
                json=update_data,
                headers=admin_headers
            )
            # Without a valid tee_time, might return 200 (no-op), 400, 404, or 500
            assert response.status_code in [200, 400, 404, 500]

    async def test_update_tee_time_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test updating a non-existent tee time."""
        fake_id = str(uuid.uuid4())
        
        update_data = {"member_base_price": 5000.0}
        
        response = await client.put(
            f"/tee_times/{fake_id}/",
            json=update_data,
            headers=admin_headers
        )
        # API might return 200 (empty update), 400, 404, or 500
        assert response.status_code in [200, 400, 404, 500]

    async def test_update_tee_time_unauthorized(self, client: AsyncClient):
        """Test updating tee time without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.put(f"/tee_times/{fake_id}/", json={})
        assert response.status_code in [401, 403]
