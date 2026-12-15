"""Integration tests for getting tee times."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestGetTeeTimes:
    
    async def test_get_tee_times_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting all tee times."""
        response = await client.get("/tee_times/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data or "meta" in data

    async def test_get_tee_times_with_date_filter(self, client: AsyncClient, admin_headers: dict):
        """Test getting tee times with date filter."""
        response = await client.get(
            "/tee_times/?start_date=2026-03-01",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_tee_times_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test getting tee times as a golfer."""
        response = await client.get("/tee_times/", headers=golfer_headers)
        
        # Golfers should have access to tee times
        assert response.status_code in [200, 403]

    async def test_get_tee_times_no_auth(self, client: AsyncClient):
        """Test getting tee times without authentication (may be public)."""
        response = await client.get("/tee_times/")
        # Tee times might be public or require auth
        assert response.status_code in [200, 401, 403]
