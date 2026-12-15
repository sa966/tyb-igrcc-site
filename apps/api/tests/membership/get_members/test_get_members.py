"""
Integration tests for Getting Members (GET /memberships/accounts/).
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestGetMembers:
    
    async def test_get_all_members_success(self, client: AsyncClient):
        """The member roster requires authentication."""
        response = await client.get("/memberships/accounts/")
        assert response.status_code == 401
        
    async def test_get_members_authorized(self, client: AsyncClient, golfer_headers: dict):
        """Test getting members list with valid auth."""
        response = await client.get("/memberships/accounts/", headers=golfer_headers)
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert isinstance(data["data"], list)

    async def test_get_member_details(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test getting details of a specific member."""
        # Create plan
        plan_data = {
            "plan_name": f"Detail Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert plan_res.status_code in [200, 201], plan_res.text
        plan_id = plan_res.json()["data"]["id"]

        # Create a member using Admin
        unique_id = str(uuid.uuid4())[:8]
        create_data = {
            "first_name": "Detail",
            "last_name": "Test",
            "email": f"detail_{unique_id}@example.com",
            "phone_number": f"+234{unique_id}66",
            "membership_plan_id": plan_id
        }
        create_res = await client.post("/memberships/manual/", json=create_data, headers=admin_headers)
        assert create_res.status_code in [200, 201], create_res.text
             
        # Extract Account ID
        # Response structure: data -> account -> id
        account_id = create_res.json()["data"]["account"]["id"]
        
        # Membership details are self-or-staff: staff can read them ...
        response = await client.get(f"/memberships/accounts/{account_id}/", headers=admin_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["account"]["id"] == account_id

        # ... another golfer cannot.
        response = await client.get(f"/memberships/accounts/{account_id}/", headers=golfer_headers)
        assert response.status_code == 403
