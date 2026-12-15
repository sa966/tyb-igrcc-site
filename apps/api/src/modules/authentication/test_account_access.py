from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

from src.modules.authentication.service import AuthenticationService


async def test_new_account_gets_24h_set_password_link():
    repo = Mock()
    repo.invalidate_otps = AsyncMock()
    repo.create_otp = AsyncMock()
    service = AuthenticationService(repo)
    send = AsyncMock()
    with patch("src.modules.authentication.service.sender.send_set_password_email", send), \
         patch("src.modules.legal.service.public_web_base_url", AsyncMock(return_value="https://club.example/")):
        ok = await service.send_set_password_link({"id": "a1", "email": "ada@x.com", "first_name": "Ada", "username": "ada"})
    assert ok
    otp = repo.create_otp.await_args.args[0]
    assert otp["token_type"] == "password_reset"
    expires = datetime.fromisoformat(otp["expires_at"])
    assert timedelta(hours=23) < expires - datetime.now(timezone.utc) <= timedelta(hours=24)
    link = send.await_args.kwargs["template_variables"]["link"]
    assert link == f"https://club.example/reset-password?email=ada%40x.com&code={otp['otp']}"


async def test_no_email_no_link():
    service = AuthenticationService(Mock())
    assert await service.send_set_password_link({"id": "a1", "email": None}) is False


def test_web_session_idle_after_60_minutes():
    from src.modules.authentication.service import web_session_idle
    now = datetime(2026, 10, 17, 12, 0, tzinfo=timezone.utc)
    assert not web_session_idle(now - timedelta(minutes=59), now)
    assert web_session_idle(now - timedelta(minutes=61), now)
    assert web_session_idle("2026-10-17T10:00:00Z", now)
    assert not web_session_idle(None, now)


async def test_web_refresh_does_not_extend_the_session():
    from src.modules.authentication.service import WEB_PLATFORM
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=3)
    repo = Mock()
    repo.get_session = AsyncMock(return_value={
        "account_id": "a1", "status": "active", "expires_at": expires,
        "refresh_token_hash": "h", "last_seen_at": now - timedelta(minutes=5),
    })
    repo.get_account_by_id = AsyncMock(return_value={"id": "a1", "is_active": True})
    repo.update_session = AsyncMock()
    service = AuthenticationService(repo)
    service.auth = Mock()
    service.auth.decode_token = Mock(return_value={"token_type": "refresh", "sub": "a1", "session_id": "s1", "platform": WEB_PLATFORM})
    service.auth.hash_token = Mock(return_value="h")
    service.auth.generate_token_pair = Mock(return_value={"access_token": "x", "refresh_token": "y"})
    await service.refresh_token("tok")
    assert repo.update_session.await_args.args[1]["expires_at"] == expires.isoformat()
    assert service.auth.generate_token_pair.call_args.args[0]["platform"] == WEB_PLATFORM


async def test_idle_web_session_cannot_refresh():
    from fastapi import HTTPException
    import pytest
    now = datetime.now(timezone.utc)
    repo = Mock()
    repo.get_session = AsyncMock(return_value={
        "account_id": "a1", "status": "active", "expires_at": now + timedelta(hours=3),
        "refresh_token_hash": "h", "last_seen_at": now - timedelta(minutes=90),
    })
    repo.get_account_by_id = AsyncMock(return_value={"id": "a1", "is_active": True})
    repo.update_session = AsyncMock()
    service = AuthenticationService(repo)
    service.auth = Mock()
    service.auth.decode_token = Mock(return_value={"token_type": "refresh", "sub": "a1", "session_id": "s1", "platform": "web"})
    service.auth.hash_token = Mock(return_value="h")
    with pytest.raises(HTTPException):
        await service.refresh_token("tok")
    assert repo.update_session.await_args.args[1]["status"] == "expired"


async def test_any_account_may_sign_in_on_any_device():
    repo = Mock()
    repo.get_active_device_sessions = AsyncMock()
    repo.update_session = AsyncMock()
    service = AuthenticationService(repo)
    fields = await service._device_fields("bo", {"device_id": "phone-1", "app_version": "1.1.3", "platform_type": "mobile"})
    assert fields == {"device_id": "phone-1", "device_name": None, "app_version": "1.1.3", "platform": "mobile"}
    repo.get_active_device_sessions.assert_not_awaited()
    repo.update_session.assert_not_awaited()


async def test_email_lookup_ignores_case():
    from src.modules.authentication.repository import AuthenticationRepository
    db = Mock()
    db.select = AsyncMock(return_value=[{"id": "a1", "email": "chris@x.com"}])
    repo = AuthenticationRepository(db)
    assert (await repo.get_account_by_email("CHRIS@X.COM"))["id"] == "a1"
    sql, params = db.select.call_args[0]
    assert "lower(email) = lower($1)" in sql and params == ("CHRIS@X.COM",)


async def test_activation_accepts_email_or_phone():
    from src.modules.authentication.activation import ActivationService
    auth_service = Mock()
    auth_service._find_login_account = AsyncMock(return_value={"id": "a1", "password_hash": None, "is_active": True})
    service = ActivationService(Mock(), auth_service)
    found = await service._resolve_activatable("CHRISXCOM", "CHRIS@X.COM")
    assert found["id"] == "a1"
    auth_service._find_login_account.assert_awaited_once_with("CHRIS@X.COM")
    auth_service._find_login_account = AsyncMock(return_value={"id": "a1", "password_hash": "h", "is_active": True})
    assert await service._resolve_activatable("CHRISXCOM", "CHRIS@X.COM") is None  # already activated
