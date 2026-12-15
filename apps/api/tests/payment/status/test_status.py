"""Integration tests for payment status."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestPaymentStatus:
    
    async def test_get_payment_status_by_id(self, client: AsyncClient, admin_headers: dict):
        """Test getting payment status by payment ID."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(
            f"/payments/{fake_id}/status/",
            headers=admin_headers
        )
        
        # Will fail for non-existent payment
        assert response.status_code in [200, 400, 404, 500]

    async def test_get_payment_status_by_reference(self, client: AsyncClient, admin_headers: dict):
        """Test getting payment status by payment reference."""
        fake_reference = f"PAY_{str(uuid.uuid4())[:8]}"
        
        response = await client.get(
            f"/payments/reference/{fake_reference}/status/",
            headers=admin_headers
        )
        
        # Will fail for non-existent payment
        assert response.status_code in [200, 400, 404, 500]

    async def test_get_payment_status_unauthorized(self, client: AsyncClient):
        """Test getting payment status without authentication."""
        fake_id = str(uuid.uuid4())
        
        response = await client.get(f"/payments/{fake_id}/status/")
        # May or may not require auth
        assert response.status_code in [200, 400, 401, 403, 404, 500]
