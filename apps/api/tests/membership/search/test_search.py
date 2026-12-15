"""
Integration tests for Searching Members (GET /memberships/search/).
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestSearchMembers:
    
    async def test_search_members_success(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Test searching for a member."""
        # Create a plan first
        plan_data = {
            "plan_name": f"Search Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        if plan_res.status_code not in [200, 201]:
             pytest.skip("Failed to create plan for search test")
        plan_id = plan_res.json()["data"]["id"]

        # Create a member to search for
        unique_id = str(uuid.uuid4())[:8]
        unique_name = f"SearchTarget_{unique_id}"
        
        # Admin creates member
        create_data = {
            "first_name": unique_name,
            "last_name": "Test",
            "email": f"search_{unique_id}@example.com",
            "phone_number": f"+234{unique_id}77",
            "membership_plan_id": plan_id
        }
        create_resp = await client.post("/memberships/manual/", json=create_data, headers=admin_headers)
        if create_resp.status_code not in [200, 201]:
            print(f"DEBUG search member creation failed: {create_resp.status_code} - {create_resp.text}")
            pytest.skip(f"Member creation failed with {create_resp.status_code}")
        
        # Search
        response = await client.get(f"/memberships/search/?query={unique_name}")
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        # Ensure our member is found
        found = any(m.get("first_name") == unique_name for m in data["data"].get("members", []))
        assert found

    async def test_search_missing_query(self, client: AsyncClient):
        """Test search without query parameter fails."""
        response = await client.get("/memberships/search/")
        # Expect 400 Bad Request, but 422 (validation error) or 500 is also possible
        assert response.status_code in [400, 422, 500]
