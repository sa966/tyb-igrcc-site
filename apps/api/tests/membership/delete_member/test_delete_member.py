"""
Integration tests for Deleting Members (DELETE /memberships/accounts/{account_id}/).
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestDeleteMember:

    async def create_test_member(self, client: AsyncClient, admin_headers: dict) -> dict:
        """Helper to create a member for testing deletion."""
        # Create plan
        plan_data = {
            "plan_name": f"Del Test Plan {str(uuid.uuid4())[:8]}",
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
            "first_name": "Delete",
            "last_name": "Test",
            "email": f"del_{unique_id}@example.com",
            "phone_number": f"+234{unique_id}77",
            "gender": "male",
            "membership_plan_id": plan_id
        }
        member_res = await client.post("/memberships/manual/", json=member_data, headers=admin_headers)
        assert member_res.status_code in [200, 201]
        return member_res.json()["data"]

    async def test_soft_delete_member_success(self, client: AsyncClient, admin_headers: dict):
        """Test soft deleting a member (deactivation)."""
        data = await self.create_test_member(client, admin_headers)
        account_id = data["account"]["id"]

        # Delete without params (defaults to soft delete)
        response = await client.delete(f"/memberships/accounts/{account_id}/", headers=admin_headers)
        assert response.status_code == 200
        res_data = response.json()
        assert res_data["data"]["hardDeleted"] is False
        assert "Member deactivated successfully" in res_data["message"]

        # Verify account still exists but is inactive (if we had an endpoint to check generic account status, 
        # but usually get_member would return it or 404 depending on implementation. 
        # The router says 'get_members_list' filters, let's see...)
        
        # Check if we can still fetch it, maybe it shows as inactive?
        # Using the admin get details endpoint
        get_res = await client.get(f"/memberships/accounts/{account_id}/", headers=admin_headers)
        # It should probably still be retrievable by admin, but marked inactive
        assert get_res.status_code == 200
        assert get_res.json()["data"]["account"]["is_active"] is False


    async def test_hard_delete_member_success(self, client: AsyncClient, admin_headers: dict):
        """Test hard deleting a member (complete removal)."""
        data = await self.create_test_member(client, admin_headers)
        account_id = data["account"]["id"]

        # Delete with hardDelete=true
        response = await client.delete(
            f"/memberships/accounts/{account_id}/?hardDelete=true", 
            headers=admin_headers
        )
        assert response.status_code == 200
        res_data = response.json()
        assert res_data["data"]["hardDeleted"] is True
        assert "Member deleted successfully" in res_data["message"]

        # Verify account is gone
        get_res = await client.get(f"/memberships/accounts/{account_id}/", headers=admin_headers)
        assert get_res.status_code == 404

    async def test_delete_member_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a non-existent member."""
        fake_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/accounts/{fake_id}/", headers=admin_headers)
        assert response.status_code == 404

    async def test_delete_member_unauthorized(self, client: AsyncClient):
        """Test deleting without auth."""
        fake_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/accounts/{fake_id}/")
        assert response.status_code in [401, 403]
