"""
Integration tests for Deleting Membership History.
Endpoint: DELETE /memberships/account-memberships/{membership_id}/
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestDeleteMembershipHistory:

    async def create_test_member_with_history(self, client: AsyncClient, admin_headers: dict):
        """Helper to create a member with 2022, 2023 (expired) and 2024 (active) memberships."""
        # Create plan
        plan_data = {
            "plan_name": f"Hist Del Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert plan_res.status_code in [200, 201]
        plan_id = plan_res.json()["data"]["id"]

        # Create member with history
        unique_id = str(uuid.uuid4())[:8]
        email = f"hist_{unique_id}@example.com"
        
        member_data = {
            "first_name": "History",
            "last_name": "Delete",
            "email": email,
            "membership_plan_id": plan_id,
            "memberships": [
                {
                    "start_date": "2022-01-01", 
                    "end_date": "2022-12-31", 
                    "status": "expired",
                    "plan_id": plan_id
                },
                {
                    "start_date": "2023-01-01", 
                    "end_date": "2023-12-31", 
                    "status": "expired",
                    "plan_id": plan_id
                },
                {
                    "start_date": "2024-01-01",
                    "end_date": "2024-12-31",
                    "status": "active",
                    "plan_id": plan_id
                }
            ]
        }
        
        # We need to skip this helper if creation fails (e.g. if the bulk creation logic isn't working as expected)
        member_res = await client.post("/memberships/manual/", json=member_data, headers=admin_headers)
        assert member_res.status_code in [200, 201], f"Creation failed: {member_res.text}"
        
        data = member_res.json()["data"]
        # data["id"] should be the account_membership ID of the 'latest' one (active)
        membership_id = data["id"]
        account_id = data["account"]["id"]
        return membership_id, account_id

    async def test_delete_history_single_year(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a single year of history."""
        membership_id, account_id = await self.create_test_member_with_history(client, admin_headers)
        
        # Delete 2022
        response = await client.delete(
            f"/memberships/account-memberships/{membership_id}/?years=2022", 
            headers=admin_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "2022" in data["message"]
        assert 2022 in data["data"]["deletedYears"]

        # Verify it's gone from account details
        get_res = await client.get(f"/memberships/accounts/{account_id}/", headers=admin_headers)
        history = get_res.json()["data"]["membershipStatus"]
        # 2022 should typically be missing or "Unpaid" if GAP filling puts it back as Unpaid, 
        # but definitely not "expired" or whatever we set.
        # Actually checking if it's "Unpaid" is safer if gaps are filled.
        # But if it was "expired" before, now it should be gone or "Unpaid".
        val_2022 = history.get("2022")
        assert val_2022 != "expired"

    async def test_delete_history_multiple_years(self, client: AsyncClient, admin_headers: dict):
        """Test deleting multiple years."""
        membership_id, _ = await self.create_test_member_with_history(client, admin_headers)
        
        # Delete 2022 and 2023
        response = await client.delete(
            f"/memberships/account-memberships/{membership_id}/?years=2022,2023", 
            headers=admin_headers
        )
        assert response.status_code == 200
        data = response.json()
        deleted = data["data"]["deletedYears"]
        assert 2022 in deleted
        assert 2023 in deleted

    async def test_delete_history_no_match(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a year that doesn't exist."""
        membership_id, _ = await self.create_test_member_with_history(client, admin_headers)
        
        response = await client.delete(
            f"/memberships/account-memberships/{membership_id}/?years=1990", 
            headers=admin_headers
        )
        assert response.status_code == 200
        assert "No membership history records found" in response.json()["message"]
