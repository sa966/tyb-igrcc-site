"""
Integration tests for Membership Plans.
"""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestMembershipPlans:
    
    @pytest.mark.paystack
    async def test_create_plan_success(self, client: AsyncClient, admin_headers: dict):
        """Test creating a membership plan (Admin) against the real Paystack API."""
        plan_data = {
            "plan_name": f"Test Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
            "discount_percentage": 0,
            "description": "Test annual membership plan",
            "benefits": ["Access to course", "Tournament participation"],
            "restrictions": []
        }
        
        response = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        if response.status_code != 200:
            print(f"DEBUG plans failure: {response.text}")
        assert response.status_code in [200, 201]

        data = response.json()
        assert data["data"]["plan_name"] == plan_data["plan_name"]

    async def test_create_plan_stubbed_paystack(
        self, client: AsyncClient, admin_headers: dict, stub_paystack
    ):
        """Plan creation registers the Paystack plan first and stores its code."""
        plan_data = {
            "plan_name": f"Stub Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
        }
        response = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert response.status_code in [200, 201]
        data = response.json()["data"]
        assert data["plan_name"] == plan_data["plan_name"]
        assert data["paystack_plan_code"].startswith("PLN_test_")
        assert ("POST", "/plan", stub_paystack[0][2]) == stub_paystack[0]
        assert stub_paystack[0][2]["amount"] == 5_000_000  # N50,000 in kobo, converted once

    async def test_create_plan_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        plan_data = {
            "plan_name": "Golfer Plan",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 1.0,
        }
        response = await client.post("/memberships/plans/", json=plan_data, headers=golfer_headers)
        assert response.status_code == 403

    async def test_create_plan_unauthorized(self, client: AsyncClient):
        """Test creating plan without auth fails."""
        plan_data = {"plan_name": "Test"}
        response = await client.post("/memberships/plans/", json=plan_data)
        assert response.status_code in [401, 403]

    async def test_update_plan(self, client: AsyncClient, admin_headers: dict, stub_paystack):
        """Test updating a membership plan."""
        # Create first
        plan_data = {
            "plan_name": f"Update Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 6,
            "base_price": 25000.0
        }
        create_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert create_res.status_code in [200, 201], create_res.text
        
        plan_id = create_res.json()["data"]["id"]
        
        update_data = {"plan_name": f"Updated Name {str(uuid.uuid4())[:8]}"}
        response = await client.put(f"/memberships/plans/{plan_id}/", json=update_data, headers=admin_headers)
        
        assert response.status_code == 200
        # Update endpoint may return different structure
        resp_data = response.json()
        assert "message" in resp_data or "data" in resp_data

    async def test_delete_plan(self, client: AsyncClient, admin_headers: dict, stub_paystack):
        """Test deleting a membership plan."""
        # Create
        plan_data = {
            "plan_name": f"Delete Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "family",
            "duration_months": 12,
            "base_price": 100000.0
        }
        create_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert create_res.status_code in [200, 201], create_res.text
        plan_id = create_res.json()["data"]["id"]
        
        # Delete
        response = await client.delete(f"/memberships/plans/{plan_id}/", headers=admin_headers)
        assert response.status_code == 200
        assert "successfully" in response.json()["message"]
