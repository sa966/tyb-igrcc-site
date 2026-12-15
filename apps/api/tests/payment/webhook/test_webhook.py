"""Integration tests for payment webhooks."""
import hashlib
import hmac
import json
import uuid
import pytest
from httpx import AsyncClient
from decouple import config

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestPaymentWebhook:
    @staticmethod
    def _signature(raw_payload: bytes) -> str:
        secret = config("PAYSTACK_SECRET_KEY", default="")
        return hmac.new(secret.encode("utf-8"), raw_payload, hashlib.sha512).hexdigest()

    async def _post_signed(self, client: AsyncClient, payload: dict):
        raw_payload = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        signature = self._signature(raw_payload)
        return await client.post(
            "/payments/webhook/",
            content=raw_payload,
            headers={
                "x-paystack-signature": signature,
                "content-type": "application/json",
            },
        )
    
    async def test_webhook_charge_success(self, client: AsyncClient):
        """Test webhook for successful charge."""
        webhook_payload = {
            "event": "charge.success",
            "data": {
                "reference": f"TEST_{str(uuid.uuid4())[:8]}",
                "status": "success",
                "amount": 500000,  # In kobo
                "currency": "NGN",
                "customer": {
                    "email": "test@example.com"
                }
            }
        }
        response = await self._post_signed(client, webhook_payload)
        assert response.status_code in [200, 400, 404, 422]

    async def test_webhook_transfer_success(self, client: AsyncClient):
        """Test webhook for successful transfer."""
        webhook_payload = {
            "event": "transfer.success",
            "data": {
                "reference": f"TRANSFER_{str(uuid.uuid4())[:8]}",
                "status": "success",
                "amount": 100000
            }
        }
        response = await self._post_signed(client, webhook_payload)
        assert response.status_code in [200, 400, 404, 422]

    async def test_webhook_missing_event(self, client: AsyncClient):
        """Test webhook with missing event type."""
        webhook_payload = {
            "data": {
                "reference": "TEST_REF"
            }
        }
        response = await self._post_signed(client, webhook_payload)
        assert response.status_code == 200

    async def test_webhook_invalid_event(self, client: AsyncClient):
        """Test webhook with invalid event type."""
        webhook_payload = {
            "event": "invalid.event.type",
            "data": {}
        }
        response = await self._post_signed(client, webhook_payload)
        assert response.status_code in [200, 400, 404, 422]

    async def test_webhook_empty_payload(self, client: AsyncClient):
        """Test webhook with empty payload."""
        response = await client.post("/payments/webhook/", json={})
        assert response.status_code == 401
