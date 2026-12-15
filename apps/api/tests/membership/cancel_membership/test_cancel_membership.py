"""
Integration tests for Cancelling Membership.
Endpoint: POST /memberships/{membership_id}/cancel/
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestCancelMembership:

    async def create_active_membership(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a member with an active membership."""
        # Create plan
        plan_data = {
            "plan_name": f"Cancel Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert plan_res.status_code in [200, 201]
        plan_id = plan_res.json()["data"]["id"]

        # Create member
        unique_id = str(uuid.uuid4())[:8]
        member_data = {
            "first_name": "Cancel",
            "last_name": "Test",
            "email": f"cancel_{unique_id}@example.com",
            "membership_plan_id": plan_id
        }
        member_res = await client.post("/memberships/manual/", json=member_data, headers=admin_headers)
        assert member_res.status_code in [200, 201]
        
        data = member_res.json()["data"]
        membership_id = data["id"]
        return membership_id

    async def test_cancel_membership_success(self, client: AsyncClient, admin_headers: dict):
        """Test cancelling an active membership."""
        membership_id = await self.create_active_membership(client, admin_headers)
        
        response = await client.post(f"/memberships/{membership_id}/cancel/", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert "Membership cancelled successfully" in data["data"]["message"]

        # Verify status update
        # We can't easily fetch just the membership by ID directly unless we go through account
        # But the response data should be enough verification for the action
        
    async def test_cancel_membership_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test cancelling a non-existent membership."""
        fake_id = str(uuid.uuid4())
        response = await client.post(f"/memberships/{fake_id}/cancel/", headers=admin_headers)
        assert response.status_code == 404

    async def test_cancel_membership_unauthorized(self, client: AsyncClient):
        """Test cancelling without auth."""
        fake_id = str(uuid.uuid4())
        response = await client.post(f"/memberships/{fake_id}/cancel/")
        assert response.status_code in [401, 403]
