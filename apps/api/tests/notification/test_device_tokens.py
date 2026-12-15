"""
Integration tests for notification device token registration endpoints.
"""
import pytest
from httpx import AsyncClient


pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_register_device_token_success(client: AsyncClient, golfer_headers: dict):
    payload = {
        "installationId": "android-installation-test-001",
        "pushToken": "ExponentPushToken[test-token]",
        "platform": "android",
        "tokenType": "push",
        "appVersion": "1.0.0",
        "buildVersion": "100",
        "deviceName": "Pixel 8 Pro",
        "deviceModel": "Pixel 8 Pro",
        "osName": "Android",
        "osVersion": "15",
        "manufacturer": "Google",
        "isPhysicalDevice": True,
    }
    response = await client.post(
        "/notifications/device-tokens/register/",
        json=payload,
        headers=golfer_headers,
    )
    assert response.status_code == 200
    assert "data" in response.json()


async def test_unregister_device_token_success(client: AsyncClient, golfer_headers: dict):
    payload = {
        "installationId": "android-installation-test-001",
        "pushToken": "ExponentPushToken[test-token]",
        "platform": "android",
        "tokenType": "push",
    }
    register_response = await client.post(
        "/notifications/device-tokens/register/",
        json=payload,
        headers=golfer_headers,
    )
    assert register_response.status_code == 200

    response = await client.post(
        "/notifications/device-tokens/unregister/",
        json={"installationId": "android-installation-test-001", "tokenType": "push"},
        headers=golfer_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "data" in data


async def test_register_device_token_unauthorized(client: AsyncClient):
    response = await client.post(
        "/notifications/device-tokens/register/",
        json={
            "installationId": "android-installation-test-001",
            "pushToken": "ExponentPushToken[test-token]",
            "platform": "android",
        },
    )
    assert response.status_code in [401, 403]
