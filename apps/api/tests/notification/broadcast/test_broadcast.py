"""Integration tests for the club-news broadcast system: targeted sends,
accurate audience preview, and send history."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestBroadcastAudience:

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.get("/notifications/broadcast/audience/")
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        response = await client.get("/notifications/broadcast/audience/", headers=golfer_headers)
        assert response.status_code == 403

    async def test_counts_everyone_by_default(self, client: AsyncClient, admin_headers: dict):
        response = await client.get("/notifications/broadcast/audience/", headers=admin_headers)
        assert response.status_code == 200
        assert response.json()["data"]["recipients"] >= 1

    async def test_narrows_by_account_type(self, client: AsyncClient, admin_headers: dict):
        all_response = await client.get(
            "/notifications/broadcast/audience/", headers=admin_headers
        )
        golfer_response = await client.get(
            "/notifications/broadcast/audience/?account_types=golfer", headers=admin_headers
        )
        bogus_response = await client.get(
            "/notifications/broadcast/audience/?account_types=not-a-real-type",
            headers=admin_headers,
        )
        assert golfer_response.status_code == 200
        assert bogus_response.status_code == 200
        assert bogus_response.json()["data"]["recipients"] == 0
        assert golfer_response.json()["data"]["recipients"] <= all_response.json()["data"]["recipients"]


class TestSendBroadcast:

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.post(
            "/notifications/broadcast/", json={"title": "x", "message": "y"}
        )
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        response = await client.post(
            "/notifications/broadcast/",
            json={"title": "x", "message": "y"},
            headers=golfer_headers,
        )
        assert response.status_code == 403

    async def test_requires_title_and_message(self, client: AsyncClient, admin_headers: dict):
        response = await client.post(
            "/notifications/broadcast/", json={"title": "x"}, headers=admin_headers
        )
        assert response.status_code == 400

    async def test_send_targeted_broadcast_matches_audience_preview(
        self, client: AsyncClient, admin_headers: dict
    ):
        preview = await client.get(
            "/notifications/broadcast/audience/?account_types=golfer", headers=admin_headers
        )
        expected_recipients = preview.json()["data"]["recipients"]

        unique_title = f"Test broadcast {uuid.uuid4()}"
        response = await client.post(
            "/notifications/broadcast/",
            json={
                "title": unique_title,
                "message": "Integration test message",
                "account_types": ["golfer"],
                "action_url": "/tournaments",
            },
            headers=admin_headers,
        )
        assert response.status_code == 200
        body = response.json()["data"]
        assert body["recipients"] == expected_recipients
        assert body["broadcast"]["title"] == unique_title
        assert body["broadcast"]["recipient_count"] == expected_recipients

        history = await client.get("/notifications/broadcast/", headers=admin_headers)
        assert history.status_code == 200
        titles = [row.get("title") for row in history.json().get("data", [])]
        assert unique_title in titles


class TestBroadcastHistory:

    async def test_unauthorized(self, client: AsyncClient):
        response = await client.get("/notifications/broadcast/")
        assert response.status_code == 401

    async def test_forbidden_for_golfer(self, client: AsyncClient, golfer_headers: dict):
        response = await client.get("/notifications/broadcast/", headers=golfer_headers)
        assert response.status_code == 403

    async def test_lists_history_for_admin(self, client: AsyncClient, admin_headers: dict):
        response = await client.get("/notifications/broadcast/", headers=admin_headers)
        assert response.status_code == 200
        assert isinstance(response.json().get("data"), list)
