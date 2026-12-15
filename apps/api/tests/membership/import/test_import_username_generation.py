"""Integration tests for username generation during membership import."""

import uuid
import pytest
from httpx import AsyncClient

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestImportUsernameGeneration:

    async def test_import_generates_username_if_missing(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Test that importing a member without a username generates one."""
        # First create a plan to use
        plan_data = {
            "plan_name": f"Username Generation Test Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
        }
        plan_res = await client.post(
            "/memberships/plans/", json=plan_data, headers=admin_headers
        )
        assert plan_res.status_code in [200, 201]
        plan_id = plan_res.json()["data"]["id"]

        # Import member with NO username
        first_name = f"GenUser{str(uuid.uuid4())[:4]}"
        last_name = "Lastname"
        middle_name = "Middle"
        email = f"gen_{str(uuid.uuid4())[:8]}@example.com"
        
        import_data = {
            "members": [
                {
                    "first_name": first_name,
                    "last_name": last_name,
                    "middle_name": middle_name,
                    "email": email,
                    "membership_plan_id": plan_id,
                }
            ]
        }

        response = await client.post(
            "/memberships/import/?format=json",
            json=import_data,
            headers=admin_headers,
        )
        assert response.status_code in [200, 201]
        
        # Verify the account created has a username
        # We need to find the account by email
        accounts_res = await client.get(f"/accounts/?email={email}", headers=admin_headers)
        assert accounts_res.status_code == 200
        accounts_data = accounts_res.json()["data"]
        assert len(accounts_data) > 0
        
        account = accounts_data[0]
        assert "username" in account
        assert account["username"] is not None
        assert account["username"] != ""
        # Should follow the first_last pattern if possible
        expected_base = f"{first_name.lower()}_{last_name.lower()}"
        assert account["username"].startswith(expected_base[:15])
