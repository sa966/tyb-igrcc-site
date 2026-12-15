"""Integration tests for Membership Report (GET /memberships/report/)."""
import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestMembershipReport:
    
    async def test_get_report_success(self, client: AsyncClient, admin_headers: dict, make_member):
        """Test getting membership report as admin."""
        await make_member(first_name="Report", last_name="Member")
        response = await client.get("/memberships/report/", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert "file_url" in data
        assert "file_name" in data
        assert data["format"] == "pdf"
        assert data["content_type"] == "application/pdf"
        assert data["file_size_bytes"] > 0

    async def test_get_report_with_format(self, client: AsyncClient, admin_headers: dict, make_member):
        """Test getting report with specific format (Excel)."""
        await make_member(first_name="Report", last_name="Member")
        response = await client.get("/memberships/report/?format=excel", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert "file_url" in data
        assert data["format"] == "excel"  # Format in response should match requested logically
        assert data["file_name"].endswith(".xlsx")
        assert data["content_type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    async def test_get_report_without_na(self, client: AsyncClient, admin_headers: dict, make_member):
        """Test getting report with useNa=false."""
        await make_member(first_name="Report", last_name="Member")
        response = await client.get("/memberships/report/?useNa=false", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["format"] == "pdf"
        # We can't easily check PDF content here without deep inspection, 
        # but passing with 200 and verifying it's processed is Step 1.

    async def test_get_report_unauthorized(self, client: AsyncClient):
        """Test getting report without auth."""
        response = await client.get("/memberships/report/")
        assert response.status_code in [401, 403]
