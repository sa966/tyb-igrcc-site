"""Integration tests for GET /payments/ -- the admin Payments page.

This used to have no dedicated route at all: the frontend's bare
`GET /payments/` fell through to the generic /{collection}/ admin
endpoint, which requires the "admin" role specifically. Staff accounts
can see "Payments" in the admin sidebar but would get a 403 trying to
actually load it. These confirm the dedicated route fixes that."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestListPayments:

    async def _create_staff_headers(self, client: AsyncClient, admin_headers: dict) -> dict:
        unique_id = str(uuid.uuid4())
        email = f"staff_{unique_id}@example.com"
        password = "Test@1234"
        create_response = await client.post(
            "/accounts/create/",
            json={
                "firstName": "Test",
                "lastName": "Staff",
                "email": email,
                "accountType": "staff",
                "password": password,
            },
            headers=admin_headers,
        )
        assert create_response.status_code in (200, 201), create_response.text

        login_response = await client.post(
            "/auth/login/",
            json={"email": email, "password": password},
            headers={"X-Test-Setup": "true"},
        )
        assert login_response.status_code == 200, login_response.text
        data = login_response.json()
        token = data.get("data", {}).get("accessToken") or data.get("data", {}).get(
            "access_token"
        )
        assert token
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.get("/payments/")
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        response = await client.get("/payments/", headers=golfer_headers)
        assert response.status_code == 403

    async def test_allowed_for_admin(self, client: AsyncClient, admin_headers: dict):
        response = await client.get("/payments/", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert "data" in body
        assert "meta" in body

    async def test_allowed_for_staff(self, client: AsyncClient, admin_headers: dict):
        """The actual bug: staff can see Payments in the sidebar but the
        old generic-collection fallback was admin-only."""
        staff_headers = await self._create_staff_headers(client, admin_headers)
        response = await client.get("/payments/", headers=staff_headers)
        assert response.status_code == 200
        assert "data" in response.json()

    async def test_status_filter(self, client: AsyncClient, admin_headers: dict):
        response = await client.get("/payments/?status=completed", headers=admin_headers)
        assert response.status_code == 200
        for row in response.json().get("data", []):
            assert row.get("status") == "completed"

    async def test_pagination(self, client: AsyncClient, admin_headers: dict):
        response = await client.get("/payments/?page=1&page_size=2", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert len(body.get("data", [])) <= 2
        assert body["meta"]["page"] == 1
        assert body["meta"]["page_size"] == 2
