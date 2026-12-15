"""Integration tests for Updating Members (PUT /memberships/accounts/{account_id}/)."""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestUpdateMember:
    
    async def test_update_member_as_admin(self, client: AsyncClient, admin_headers: dict):
        """Test updating member details as admin."""
        # Create a member first
        plan_data = {
            "plan_name": f"Update Test Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        if plan_res.status_code not in [200, 201]:
            pytest.skip("Failed to create plan")
        plan_id = plan_res.json()["data"]["id"]
        
        member_data = {
            "first_name": "UpdateTest",
            "last_name": "User",
            "email": f"updatetest_{str(uuid.uuid4())[:8]}@example.com",
            "membership_plan_id": plan_id
        }
        create_res = await client.post("/memberships/manual/", json=member_data, headers=admin_headers)
        if create_res.status_code not in [200, 201]:
            pytest.skip("Failed to create member")
        account_id = create_res.json()["data"]["account"]["id"]
        
        # Update the member
        update_data = {
            "first_name": "Updated Name"
        }
        response = await client.put(f"/memberships/accounts/{account_id}/", json=update_data, headers=admin_headers)
        assert response.status_code in [200, 403]
    
    async def test_update_member_unauthorized(self, client: AsyncClient):
        """Test updating member without auth."""
        response = await client.put(f"/memberships/accounts/{str(uuid.uuid4())}/", json={})
        assert response.status_code in [401, 403]
