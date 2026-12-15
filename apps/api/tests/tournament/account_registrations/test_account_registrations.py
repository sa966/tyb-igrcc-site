"""Integration tests for GET /tournaments/account/{account_id}/registrations/
-- the admin-facing counterpart to GET /tournaments/my-registrations/, used
by the account-detail view's tournaments section."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestAccountTournamentRegistrations:

    async def _get_golfer_account_id(self, client: AsyncClient, golfer_headers: dict) -> str:
        response = await client.get("/accounts/me/", headers=golfer_headers)
        assert response.status_code == 200
        return response.json()["data"]["id"]

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.get(f"/tournaments/account/{uuid.uuid4()}/registrations/")
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        account_id = await self._get_golfer_account_id(client, golfer_headers)
        response = await client.get(
            f"/tournaments/account/{account_id}/registrations/", headers=golfer_headers
        )
        assert response.status_code == 403

    async def test_empty_for_account_with_no_registrations(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        account_id = await self._get_golfer_account_id(client, golfer_headers)
        response = await client.get(
            f"/tournaments/account/{account_id}/registrations/", headers=admin_headers
        )
        assert response.status_code == 200
        assert response.json().get("data") == []

    async def test_matches_my_registrations_for_the_same_account(
        self, client: AsyncClient, golfer_headers: dict, admin_headers: dict
    ):
        """Sanity check that the admin route and the self-service route agree
        -- they call the same service method with the same account_id."""
        account_id = await self._get_golfer_account_id(client, golfer_headers)

        mine_response = await client.get("/tournaments/my-registrations/", headers=golfer_headers)
        assert mine_response.status_code == 200

        admin_response = await client.get(
            f"/tournaments/account/{account_id}/registrations/", headers=admin_headers
        )
        assert admin_response.status_code == 200
        assert admin_response.json().get("data") == mine_response.json().get("data")
