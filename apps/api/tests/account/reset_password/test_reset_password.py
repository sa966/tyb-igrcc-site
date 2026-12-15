"""
Integration tests for POST /accounts/{account_id}/reset-password/.
"""
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

OLD_PASSWORD = "Test@1234"
UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"
SENDER = "src.services.email.sender.send_admin_password_reset_email"


async def _signed_in_golfer(client: AsyncClient) -> dict:
    uid = uuid.uuid4().hex[:10]
    email = f"reset_{uid}@example.com"
    reg = await client.post("/auth/register/", json={
        "email": email,
        "password": OLD_PASSWORD,
        "username": f"reset_{uid}",
        "firstName": "Reset",
        "lastName": "Target",
        "accepted_terms": True,
    }, headers={"X-Test-Setup": "true"})
    assert reg.status_code in [200, 201]
    login = await client.post(
        "/auth/login/", json={"email": email, "password": OLD_PASSWORD}, headers={"X-Test-Setup": "true"}
    )
    assert login.status_code == 200
    data = login.json()["data"]
    return {
        "email": email,
        "id": data["account"]["id"],
        "refresh_token": data.get("refreshToken") or data.get("refresh_token"),
    }


async def test_reset_password_unauthorized(client: AsyncClient):
    response = await client.post(f"/accounts/{UNKNOWN_ID}/reset-password/", json={"mode": "manual"})
    assert response.status_code in [401, 403]


async def test_reset_password_denied_for_golfer(client: AsyncClient, golfer_headers: dict):
    target = await _signed_in_golfer(client)
    response = await client.post(
        f"/accounts/{target['id']}/reset-password/", json={"mode": "manual"}, headers=golfer_headers
    )
    assert response.status_code == 403
    login = await client.post(
        "/auth/login/", json={"email": target["email"], "password": OLD_PASSWORD}, headers={"X-Test-Setup": "true"}
    )
    assert login.status_code == 200


async def test_reset_password_invalid_mode(client: AsyncClient, admin_headers: dict):
    target = await _signed_in_golfer(client)
    response = await client.post(
        f"/accounts/{target['id']}/reset-password/", json={"mode": "sms"}, headers=admin_headers
    )
    assert response.status_code == 400


async def test_reset_password_unknown_account(client: AsyncClient, admin_headers: dict):
    response = await client.post(
        f"/accounts/{UNKNOWN_ID}/reset-password/", json={"mode": "manual"}, headers=admin_headers
    )
    assert response.status_code == 404


async def test_reset_password_not_for_self(client: AsyncClient, admin_headers: dict):
    me = await client.get("/accounts/profile/", headers=admin_headers)
    if me.status_code != 200:
        pytest.skip("Could not read the admin's own account")
    admin_id = me.json()["data"].get("id")
    response = await client.post(
        f"/accounts/{admin_id}/reset-password/", json={"mode": "manual"}, headers=admin_headers
    )
    assert response.status_code == 403


async def test_reset_password_manual_returns_password_once(client: AsyncClient, admin_headers: dict):
    target = await _signed_in_golfer(client)
    response = await client.post(
        f"/accounts/{target['id']}/reset-password/", json={"mode": "manual"}, headers=admin_headers
    )
    assert response.status_code == 200
    password = response.json()["data"]["temporary_password"]
    assert len(password) >= 12
    assert any(c.isupper() for c in password)
    assert any(c.islower() for c in password)
    assert any(c.isdigit() for c in password)
    assert any(not c.isalnum() for c in password)

    old = await client.post(
        "/auth/login/", json={"email": target["email"], "password": OLD_PASSWORD}, headers={"X-Test-Setup": "true"}
    )
    assert old.status_code in [400, 401]
    new = await client.post(
        "/auth/login/", json={"email": target["email"], "password": password}, headers={"X-Test-Setup": "true"}
    )
    assert new.status_code == 200


async def test_reset_password_revokes_sessions(client: AsyncClient, admin_headers: dict):
    target = await _signed_in_golfer(client)
    response = await client.post(
        f"/accounts/{target['id']}/reset-password/", json={"mode": "manual"}, headers=admin_headers
    )
    assert response.status_code == 200
    refreshed = await client.post("/auth/refresh/", json={"refresh_token": target["refresh_token"]})
    assert refreshed.status_code in [400, 401]


async def test_reset_password_email_mode_sends_and_hides_password(client: AsyncClient, admin_headers: dict):
    target = await _signed_in_golfer(client)
    with patch(SENDER, new=AsyncMock(return_value=True)) as send:
        response = await client.post(
            f"/accounts/{target['id']}/reset-password/", json={"mode": "email"}, headers=admin_headers
        )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data == {"email_sent": True}
    send.assert_awaited_once()
    kwargs = send.await_args.kwargs
    assert kwargs["recipient_email"] == target["email"]
    emailed = kwargs["template_variables"]["temporary_password"]

    login = await client.post(
        "/auth/login/", json={"email": target["email"], "password": emailed}, headers={"X-Test-Setup": "true"}
    )
    assert login.status_code == 200


async def test_reset_password_email_mode_reports_failure(client: AsyncClient, admin_headers: dict):
    target = await _signed_in_golfer(client)
    with patch(SENDER, new=AsyncMock(return_value=False)):
        response = await client.post(
            f"/accounts/{target['id']}/reset-password/", json={"mode": "email"}, headers=admin_headers
        )
    assert response.status_code == 200
    assert response.json()["data"] == {"email_sent": False}
