"""Integration tests for the dashboard overview endpoint."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestDashboardOverview:
    
    async def test_get_dashboard_overview_success(self, client: AsyncClient, admin_headers: dict):
        """Test getting dashboard overview (Admin)."""
        response = await client.get("/dashboard/overview/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_get_dashboard_overview_with_filters(self, client: AsyncClient, admin_headers: dict):
        """Test getting dashboard overview with filter parameters."""
        response = await client.get(
            "/dashboard/overview/?filter=payments,rounds",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_dashboard_overview_payment_params(self, client: AsyncClient, admin_headers: dict):
        """Test dashboard with payment parameters."""
        response = await client.get(
            "/dashboard/overview/?paymentDays=30&paymentLimit=10",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_dashboard_overview_leaderboard_params(self, client: AsyncClient, admin_headers: dict):
        """Test dashboard with leaderboard parameters."""
        response = await client.get(
            "/dashboard/overview/?leaderboardTop=10&leaderboardLimit=5",
            headers=admin_headers
        )
        
        assert response.status_code == 200

    async def test_get_dashboard_overview_unauthorized(self, client: AsyncClient):
        """Test getting dashboard overview without authentication fails."""
        response = await client.get("/dashboard/overview/")
        assert response.status_code in [401, 403]

    async def test_get_dashboard_overview_golfer(self, client: AsyncClient, golfer_headers: dict):
        """Test getting dashboard overview as a golfer (may or may not be allowed)."""
        response = await client.get("/dashboard/overview/", headers=golfer_headers)
        
        # May be allowed for some data or restricted
        assert response.status_code in [200, 403]
