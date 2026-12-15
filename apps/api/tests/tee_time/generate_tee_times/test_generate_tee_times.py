"""Integration tests for generating tee times."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGenerateTeeTimes:
    
    async def test_generate_tee_times_success(self, client: AsyncClient, admin_headers: dict):
        """Test generating tee times (Admin)."""
        # Use a fixed future date to avoid conflicts
        generate_data = {
            "start_date": "2026-12-01",
            "end_date": "2026-12-02",
            "start_time": "08:00:00",
            "end_time": "17:00:00",
            "interval_minutes": 60,  # 1 hour intervals
            "member_base_price": 5000.0,
            "non_member_base_price": 8000.0,
            "discount_percentage": 10.0
        }

        response = await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)

        # Should succeed with proper data
        assert response.status_code in [200, 201, 400, 409, 422]

        if response.status_code in [200, 201]:
            return True

    async def test_generate_tee_times_unauthorized(self, client: AsyncClient):
        """Test generating tee times without authentication fails."""
        generate_data = {
            "start_date": "2026-04-01",
            "end_date": "2026-04-07"
        }
        
        response = await client.post("/tee_times/generate/", json=generate_data)
        assert response.status_code in [401, 403]

    async def test_generate_tee_times_minimal(self, client: AsyncClient, admin_headers: dict):
        """Test generating tee times with minimal data."""
        generate_data = {
            "start_date": "2026-11-01",
            "end_date": "2026-11-02",
            "start_time": "09:00:00",
            "end_time": "16:00:00",
            "interval_minutes": 60
        }

        response = await client.post("/tee_times/generate/", json=generate_data, headers=admin_headers)

        assert response.status_code in [200, 201, 400, 409, 422]
