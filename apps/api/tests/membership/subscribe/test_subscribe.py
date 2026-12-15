"""
Integration tests for Membership Subscription (POST /memberships/subscribe/).
"""
import pytest
from httpx import AsyncClient
import uuid

# Membership plans register a Paystack plan on creation; fake that HTTP layer.
pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.usefixtures("stub_paystack")]

class TestSubscribe:
    
    async def test_subscribe_success(self, client: AsyncClient, verified_golfer_headers: dict, admin_headers: dict):
        """Test subscribing to a membership plan."""
        golfer_headers = verified_golfer_headers
        # Create a plan first
        plan_data = {
            "plan_name": f"Sub Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
            "is_active": True,
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert plan_res.status_code in [200, 201], plan_res.text
        plan_id = plan_res.json()["data"]["id"]
        
        # Subscribe to the plan
        subscribe_data = {
            "membership_plan_id": plan_id,
            "auto_renewal": False
        }
        response = await client.post("/memberships/subscribe/", json=subscribe_data, headers=golfer_headers)
        assert response.status_code in [200, 201], response.text
        data = response.json()
        assert "data" in data
        # Should have payment details
        assert data["data"].get("payment_reference") or data["data"].get("reference")
        assert data["data"]["authorization_url"].startswith("https://checkout.paystack.test/")
        assert data["data"]["plan_name"] == plan_data["plan_name"]

    async def test_subscribe_requires_verified_email(self, client: AsyncClient, golfer_headers: dict, admin_headers: dict):
        """Paying needs a verified email: an unverified golfer gets EMAIL_REQUIRED."""
        plan_data = {
            "plan_name": f"Sub Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0,
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        assert plan_res.status_code in [200, 201], plan_res.text
        response = await client.post(
            "/memberships/subscribe/",
            json={"membership_plan_id": plan_res.json()["data"]["id"], "auto_renewal": False},
            headers=golfer_headers,
        )
        assert response.status_code == 400
        assert response.json().get("code") == "EMAIL_REQUIRED"

    async def test_subscribe_missing_plan_id(self, client: AsyncClient, golfer_headers: dict):
        """Test subscribing without plan ID."""
        response = await client.post("/memberships/subscribe/", json={}, headers=golfer_headers)
        assert response.status_code == 400
    
    async def test_subscribe_invalid_plan(self, client: AsyncClient, golfer_headers: dict):
        """Test subscribing to non-existent plan."""
        subscribe_data = {
            "membership_plan_id": str(uuid.uuid4())
        }
        response = await client.post("/memberships/subscribe/", json=subscribe_data, headers=golfer_headers)
        assert response.status_code in [400, 404]
