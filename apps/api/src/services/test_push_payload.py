"""Push payloads always carry the recipient's account_id."""
from unittest.mock import AsyncMock

import pytest

from src.services.push import push_service

pytestmark = pytest.mark.asyncio


async def test_push_payload_includes_recipient_account_id(monkeypatch):
    sent = []

    async def fake_send(token, title, message, data):
        sent.append(dict(data))
        return {"status": "sent"}

    monkeypatch.setattr(
        push_service, "_get_active_device_tokens",
        AsyncMock(return_value=[{"id": "t1", "push_token": "x"}]),
    )
    monkeypatch.setattr(push_service, "_send_to_device", fake_send)
    monkeypatch.setattr(push_service, "_record_delivery", AsyncMock())

    # A caller-supplied account_id can't spoof the recipient.
    await push_service.send_user_push(
        user_id="acc-123", title="t", message="m",
        data={"type": "club_news", "account_id": "someone-else"},
        action_url="/player/news/1",
    )
    assert sent == [
        {"type": "club_news", "account_id": "acc-123", "action_url": "/player/news/1"}
    ]


async def test_push_payload_account_id_is_string(monkeypatch):
    import uuid

    captured = {}

    async def fake_send(token, title, message, data):
        captured.update(data)
        return {"status": "sent"}

    uid = uuid.uuid4()
    monkeypatch.setattr(
        push_service, "_get_active_device_tokens", AsyncMock(return_value=[{"id": "t1"}])
    )
    monkeypatch.setattr(push_service, "_send_to_device", fake_send)
    monkeypatch.setattr(push_service, "_record_delivery", AsyncMock())
    await push_service.send_user_push(user_id=uid, title="t", message="m")
    assert captured["account_id"] == str(uid)
