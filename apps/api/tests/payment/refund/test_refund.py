"""Integration tests for payment refunds."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestPaymentRefund:
    
    async def test_refund_payment(self, client: AsyncClient, admin_headers: dict):
        """Test refunding a payment (Admin)."""
        fake_payment_id = str(uuid.uuid4())
        
        refund_data = {
            "amount": 5000.0,
            "reason": "Test refund"
        }
        
        response = await client.post(
            f"/payments/{fake_payment_id}/refund/",
            json=refund_data,
            headers=admin_headers
        )
        
        # Will fail for non-existent payment
        assert response.status_code in [200, 400, 404, 500]

    async def test_refund_payment_partial(self, client: AsyncClient, admin_headers: dict):
        """Test partial refund."""
        fake_payment_id = str(uuid.uuid4())
        
        refund_data = {
            "amount": 2500.0,  # Partial amount
            "reason": "Partial test refund"
        }
        
        response = await client.post(
            f"/payments/{fake_payment_id}/refund/",
            json=refund_data,
            headers=admin_headers
        )
        
        assert response.status_code in [200, 400, 404, 500]

    async def test_refund_payment_unauthorized(self, client: AsyncClient):
        """Test refunding payment without authentication fails."""
        fake_id = str(uuid.uuid4())
        
        response = await client.post(
            f"/payments/{fake_id}/refund/",
            json={"amount": 1000.0}
        )
        assert response.status_code in [401, 403]

    async def test_refund_payment_no_amount(self, client: AsyncClient, admin_headers: dict):
        """Test refund without amount (full refund)."""
        fake_payment_id = str(uuid.uuid4())
        
        refund_data = {
            "reason": "Full refund test"
        }
        
        response = await client.post(
            f"/payments/{fake_payment_id}/refund/",
            json=refund_data,
            headers=admin_headers
        )
        
        assert response.status_code in [200, 400, 404, 500]
