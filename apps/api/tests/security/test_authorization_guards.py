import uuid

import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestAuthorizationGuards:
    async def test_cleanup_expired_requires_auth(self, client: AsyncClient):
        response = await client.post("/tee_times/cleanup-expired/")
        assert response.status_code in [401, 403]

    async def test_delete_membership_plan_requires_auth(self, client: AsyncClient):
        plan_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/plans/{plan_id}/")
        assert response.status_code in [401, 403]

    async def test_delete_member_requires_auth(self, client: AsyncClient):
        account_id = str(uuid.uuid4())
        response = await client.delete(f"/memberships/accounts/{account_id}/")
        assert response.status_code in [401, 403]

    async def test_confirm_membership_payment_requires_auth(
        self, client: AsyncClient
    ):
        membership_id = str(uuid.uuid4())
        response = await client.post(f"/memberships/{membership_id}/confirm-payment/")
        assert response.status_code in [401, 403]

    async def test_subscribe_blocks_account_id_override_for_non_admin(
        self, client: AsyncClient, golfer_headers: dict
    ):
        response = await client.post(
            "/memberships/subscribe/",
            json={
                "membership_plan_id": str(uuid.uuid4()),
                "account_id": str(uuid.uuid4()),
            },
            headers=golfer_headers,
        )
        assert response.status_code == 403

    async def test_book_tee_time_blocks_account_id_override_for_non_admin(
        self, client: AsyncClient, golfer_headers: dict
    ):
        response = await client.post(
            f"/tee_times/{uuid.uuid4()}/book/",
            json={
                "player_count": 1,
                "account_id": str(uuid.uuid4()),
            },
            headers=golfer_headers,
        )
        assert response.status_code == 403
