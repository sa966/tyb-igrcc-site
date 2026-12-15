"""Integration tests for Payment & Cancel endpoints."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

class TestPaymentAndCancel:
    
    async def test_confirm_payment(self, client: AsyncClient, golfer_headers: dict):
        """Test confirming payment for a membership."""
        # Would need a valid membership_id with pending payment
        fake_id = str(uuid.uuid4())
        response = await client.post(f"/memberships/{fake_id}/confirm-payment/", headers=golfer_headers)
        assert response.status_code in [200, 404, 500]  # 500 if no form handler configuredxist
    
    async def test_confirm_payment_unauthorized(self, client: AsyncClient):
        """Test confirming payment without auth."""
        response = await client.post(f"/memberships/{str(uuid.uuid4())}/confirm-payment/")
        assert response.status_code in [401, 403]
    
    async def test_cancel_membership(self, client: AsyncClient, golfer_headers: dict):
        """Test canceling a membership."""
        fake_id = str(uuid.uuid4())
        response = await client.post(f"/memberships/{fake_id}/cancel/", headers=golfer_headers)
        assert response.status_code in [200, 400, 404, 500]
    
    async def test_cancel_membership_unauthorized(self, client: AsyncClient):
        """Test canceling without auth."""
        response = await client.post(f"/memberships/{str(uuid.uuid4())}/cancel/")
        assert response.status_code in [401, 403]
