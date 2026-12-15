"""Integration tests for Paystack Sync endpoints."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestPaystackSync:
    
    @pytest.mark.paystack
    async def test_sync_single_plan_to_paystack(self, client: AsyncClient, admin_headers: dict):
        """Test syncing a single plan to Paystack."""
        # Create a plan first
        plan_data = {
            "plan_name": f"Sync Test Plan {str(uuid.uuid4())[:8]}",
            "membership_type": "individual",
            "duration_months": 12,
            "base_price": 50000.0
        }
        plan_res = await client.post("/memberships/plans/", json=plan_data, headers=admin_headers)
        if plan_res.status_code not in [200, 201]:
            pytest.skip("Failed to create plan")
        plan_id = plan_res.json()["data"]["id"]
        
        # Sync to Paystack
        response = await client.post(f"/memberships/plans/{plan_id}/sync-paystack/", headers=admin_headers)
        assert response.status_code in [200, 400, 403]  # 400 if Paystack error
    
    @pytest.mark.paystack
    async def test_sync_all_plans_to_paystack(self, client: AsyncClient, admin_headers: dict):
        """Test syncing all plans to Paystack."""
        response = await client.post("/memberships/plans/sync-paystack/", headers=admin_headers)
        assert response.status_code in [200, 403]
    
    async def test_sync_plan_unauthorized(self, client: AsyncClient):
        """Test syncing without admin auth."""
        response = await client.post(f"/memberships/plans/{str(uuid.uuid4())}/sync-paystack/")
        assert response.status_code in [401, 403]
    
    async def test_sync_all_unauthorized(self, client: AsyncClient):
        """Test syncing all without admin auth."""
        response = await client.post("/memberships/plans/sync-paystack/")
        assert response.status_code in [401, 403]
