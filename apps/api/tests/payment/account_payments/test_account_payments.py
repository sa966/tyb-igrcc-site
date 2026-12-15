"""Integration tests for GET /payments/account/{account_id}/ -- the admin
account-detail view's payment history section."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestAccountPayments:

    async def _get_golfer_account_id(self, client: AsyncClient, golfer_headers: dict) -> str:
        response = await client.get("/accounts/me/", headers=golfer_headers)
        assert response.status_code == 200
        return response.json()["data"]["id"]

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.get(f"/payments/account/{uuid.uuid4()}/")
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        account_id = await self._get_golfer_account_id(client, golfer_headers)
        response = await client.get(f"/payments/account/{account_id}/", headers=golfer_headers)
        assert response.status_code == 403

    async def test_lists_admin_credit_as_a_payment(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        account_id = await self._get_golfer_account_id(client, golfer_headers)

        credit_response = await client.post(
            "/payments/wallet/admin/credit/",
            json={"account_id": account_id, "amount": 1500, "caption": "Account payments test"},
            headers=admin_headers,
        )
        assert credit_response.status_code == 200

        response = await client.get(f"/payments/account/{account_id}/", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        rows = body.get("data", [])
        assert any(float(row.get("amount", 0)) == 1500 for row in rows)
        assert body.get("meta", {}).get("total", 0) >= 1

    async def test_empty_for_account_with_no_payments(
        self, client: AsyncClient, admin_headers: dict
    ):
        response = await client.get(f"/payments/account/{uuid.uuid4()}/", headers=admin_headers)
        assert response.status_code == 200
        assert response.json().get("data") == []
