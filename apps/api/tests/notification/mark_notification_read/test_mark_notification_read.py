"""Integration tests for POST /notifications/{notification_id}/read/."""
import uuid

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_mark_notification_read_not_found(client: AsyncClient, golfer_headers: dict):
    """A nonexistent (or another user's) notification id must 404, not 500."""
    fake_id = str(uuid.uuid4())
    response = await client.post(f"/notifications/{fake_id}/read/", headers=golfer_headers)
    assert response.status_code == 404


async def test_mark_notification_read_unauthorized(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.post(f"/notifications/{fake_id}/read/")
    assert response.status_code in (401, 403)


async def test_mark_notification_read_success(client: AsyncClient, golfer_headers: dict):
    """End-to-end: list the golfer's notifications and, if any exist, mark
    the first one read and confirm it flips to is_read=true."""
    list_response = await client.get("/notifications/", headers=golfer_headers)
    assert list_response.status_code == 200
    notifications = list_response.json().get("data", [])
    if not notifications:
        pytest.skip("No notifications exist for this fresh golfer to mark read")

    notification_id = notifications[0]["id"]
    response = await client.post(f"/notifications/{notification_id}/read/", headers=golfer_headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data.get("is_read") is True
