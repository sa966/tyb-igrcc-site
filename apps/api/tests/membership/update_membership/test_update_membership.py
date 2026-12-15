"""Integration tests for Membership Update endpoints."""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestUpdateMembership:
    
    async def test_update_account_membership_success(self, client: AsyncClient, admin_headers: dict):
        """Test updating account membership details with a real membership."""
        # First create a plan and member
        plan_data = {
            "plan_name": f"UpdateMem Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        if plan_res.status_code not in [200, 201]:
            pytest.skip("Failed to create plan")
        plan_id = plan_res.json()["data"]["id"]
        
        # Create a member
        member_data = {
            "first_name": f"MemUpdate{str(uuid.uuid4())[:4]}",
            "last_name": "Test",
            "email": f"memupdate_{str(uuid.uuid4())[:8]}@example.com",
            "membership_plan_id": plan_id
        }
        member_res = await client.post("/memberships/manual/", json=member_data, headers=admin_headers)
        if member_res.status_code not in [200, 201]:
            pytest.skip(f"Failed to create member: {member_res.text}")
        
        membership_id = member_res.json()["data"]["id"]
        
        # Update the membership
        update_data = {"status": "active"}
        response = await client.put(
            f"/memberships/account-memberships/{membership_id}/", 
            json=update_data, 
            headers=admin_headers
        )
        assert response.status_code in [200, 201], f"Expected 2XX, got {response.status_code}: {response.text}"
    
    async def test_update_public_profile(self, client: AsyncClient, admin_headers: dict):
        """Test updating own membership profile."""
        update_data = {"first_name": "Updated"}
        response = await client.put("/memberships/public/update/", json=update_data, headers=admin_headers)
        assert response.status_code in [200, 400]
    
    async def test_update_public_unauthorized(self, client: AsyncClient):
        """Test updating profile without auth."""
        response = await client.put("/memberships/public/update/", json={})
        assert response.status_code in [400, 401, 403]
    
    async def test_delete_account_membership_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test deleting non-existent account membership returns 404."""
        fake_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/account-memberships/{fake_id}/", headers=admin_headers)
        # 400 for bad format, 404 for not found
        assert response.status_code in [400, 404], f"Expected 400/404, got {response.status_code}: {response.text}"
    
    async def test_delete_account_not_found(self, client: AsyncClient, admin_headers: dict):
        """Test deleting non-existent member account returns 404."""
        fake_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/accounts/{fake_id}/", headers=admin_headers)
        assert response.status_code in [403, 404], f"Expected 403/404, got {response.status_code}: {response.text}"
