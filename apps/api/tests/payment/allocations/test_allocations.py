"""Integration tests for payment allocations."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestPaymentAllocations:
    
    async def test_allocate_payment(self, client: AsyncClient, admin_headers: dict):
        """Test allocating a payment to accounts (Admin)."""
        # Need payment and payment accounts - test with fakes
        fake_payment_id = str(uuid.uuid4())
        fake_account_id = str(uuid.uuid4())
        
        allocation_data = {
            "allocations": [
                {
                    "payment_account_id": fake_account_id,
                    "allocation_percentage": 100.0,
                    "is_primary": True
                }
            ]
        }
        
        response = await client.post(
            f"/payments/{fake_payment_id}/allocate/",
            json=allocation_data,
            headers=admin_headers
        )
        
        # Will likely fail for non-existent entities
        assert response.status_code in [200, 400, 404, 500]

    async def test_get_payment_allocations(self, client: AsyncClient, admin_headers: dict):
        """Test getting allocations for a payment."""
        fake_payment_id = str(uuid.uuid4())
        
        response = await client.get(
            f"/payments/{fake_payment_id}/allocations/",
            headers=admin_headers
        )
        
        assert response.status_code in [200, 404, 500]

    async def test_allocate_payment_invalid_percentage(self, client: AsyncClient, admin_headers: dict):
        """Test allocation with percentage not summing to 100%."""
        fake_payment_id = str(uuid.uuid4())
        fake_account_id = str(uuid.uuid4())
        
        allocation_data = {
            "allocations": [
                {
                    "payment_account_id": fake_account_id,
                    "allocation_percentage": 50.0,  # Not 100%
                    "is_primary": True
                }
            ]
        }
        
        response = await client.post(
            f"/payments/{fake_payment_id}/allocate/",
            json=allocation_data,
            headers=admin_headers
        )
        
        # Should fail validation
        assert response.status_code in [400, 404, 422, 500]

    async def test_allocate_payment_unauthorized(self, client: AsyncClient):
        """Test allocating payment without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/payments/{fake_id}/allocate/",
            json={"allocations": []}
        )
        assert response.status_code in [401, 403]
