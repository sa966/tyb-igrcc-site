"""
Tests for authentication module.
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error
from datetime import datetime, timedelta, timezone
import sys

# Mock src.services.sso to prevent credential errors
mock_sso = Mock()
mock_sso.google_auth_manager = Mock()
mock_sso.firebase_auth_manager = Mock()
sys.modules["src.services.sso"] = mock_sso

from src.modules.authentication.manager import AuthenticationManager
from src.modules.authentication.service import AuthenticationService

pytestmark = pytest.mark.asyncio


async def test_generate_otp():
    otp = AuthenticationService.generate_otp(6)
    assert len(otp) == 6 and otp.isdigit()


async def test_generate_otp_different_lengths():
    otp4 = AuthenticationService.generate_otp(4)
    assert len(otp4) == 4 and otp4.isdigit()
    
    otp8 = AuthenticationService.generate_otp(8)
    assert len(otp8) == 8 and otp8.isdigit()


async def test_login_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {
        "id": sample_account_id,
        "email": "ada.obi@golfmail.ng",
        "password_hash": "$2b$12$hashed",
        "is_active": True,
        "is_verified": True,
        "account_type": "golfer",
        "first_name": "John",
        "last_name": "Doe",
        "username": "johndoe",
        "profile_image_url": None
    }
    
    # Mock repository
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.create_session = AsyncMock(return_value={"id": "session1"})
    # Mock membership info default
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])

    # Mock auth service internals
    manager.service.auth.verify_password = Mock(return_value=True)
    manager.service.auth.generate_token_pair = Mock(return_value={
        "access_token": "token1",
        "refresh_token": "refresh1"
    })
    manager.service.auth.hash_token = Mock(return_value="hashed_refresh")

    result = await manager.login({
        "email": "ada.obi@golfmail.ng",
        "password": "password123"
    })
    assert "access_token" in result
    assert "account" in result
    assert result["account"]["id"] == sample_account_id


async def test_login_invalid_credentials(mock_db):
    manager = AuthenticationManager(mock_db)
    from fastapi import HTTPException
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.login({"email": "x@y.com", "password": "bad"})
    assert exc_info.value.status_code == 401


async def test_login_wrong_password(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    from fastapi import HTTPException
    account_data = {
        "id": sample_account_id,
        "email": "ada.obi@golfmail.ng",
        "password_hash": "$2b$12$hashed",
        "is_active": True
    }
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.auth.verify_password = Mock(return_value=False)
    
    with pytest.raises(HTTPException) as exc_info:
        await manager.login({"email": "ada.obi@golfmail.ng", "password": "wrong"})
    assert exc_info.value.status_code == 401


async def test_login_inactive_account(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    from fastapi import HTTPException
    account_data = {
        "id": sample_account_id,
        "email": "ada.obi@golfmail.ng",
        "password_hash": "$2b$12$hashed",
        "is_active": False
    }
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.auth.verify_password = Mock(return_value=True)

    with pytest.raises(HTTPException) as exc_info:
        await manager.login({"email": "ada.obi@golfmail.ng", "password": "password"})
    assert exc_info.value.status_code == 403


async def test_login_missing_credentials(mock_db):
    manager = AuthenticationManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.login({"email": "ada.obi@golfmail.ng"})
    assert exc_info.value.status_code == 400


async def test_login_with_phone_identifier_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {
        "id": sample_account_id,
        "email": None,
        "phone_number": "+1234567890",
        "password_hash": "$2b$12$hashed",
        "is_active": True,
        "is_verified": True,
        "account_type": "guest",
        "first_name": "John",
        "last_name": "Doe",
    }
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=account_data)
    manager.service.repository.create_session = AsyncMock(return_value={"id": "session1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    manager.service.auth.verify_password = Mock(return_value=True)
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "token1", "refresh_token": "refresh1"}
    )
    manager.service.auth.hash_token = Mock(return_value="hashed_refresh")

    result = await manager.login({"email": "+1234567890", "password": "password123"})
    assert result["account"]["id"] == sample_account_id


async def test_login_with_google_success(mock_db, monkeypatch):
    monkeypatch.setattr("src.modules.authentication.service.google_auth_manager", mock_sso.google_auth_manager)
    manager = AuthenticationManager(mock_db)
    decoded_token = {
        "email": "ada.obi@golfmail.ng",
        "email_verified": True,
        "name": "John Doe",
        "picture": "http://test.com/pic.jpg"
    }
    
    mock_sso.google_auth_manager.decode_token.return_value = decoded_token
    mock_sso.google_auth_manager.extract_user_info.return_value = {"profile_image": "http://test.com/pic.jpg"}
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_usernames_by_prefix = AsyncMock(return_value=[])
    manager.service.repository.record_exists = AsyncMock(return_value=False)
    manager.service.repository.create_account = AsyncMock(return_value={"id": "acc1"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golf1"})
    manager.service.repository.get_account_by_id = AsyncMock(return_value={
        "id": "acc1", "email": "ada.obi@golfmail.ng", "first_name": "John", "last_name": "Doe",
        "username": "john_doe", "account_type": "golfer", "is_active": True, 
        "is_verified": True, "profile_image_url": "http://test.com/pic.jpg"
    })
    manager.service.repository.create_session = AsyncMock(return_value={"id": "session1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    
    manager.service.auth.generate_token_pair = Mock(return_value={
        "access_token": "token1", "refresh_token": "refresh1"
    })
    manager.service.auth.hash_token = Mock(return_value="hashed_refresh")
    
    # Mock transaction context
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)
    
    result = await manager.login_with_google({"id_token": "token123"})
    assert "access_token" in result


async def test_register_success(mock_db):
    manager = AuthenticationManager(mock_db)
    payload = {
        "email": "new@golfmail.ng",
        "password": "password123",
        "first_name": "John",
        "last_name": "Doe",
        "accepted_terms": True,
    }
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    manager.service.repository.get_guest_account_by_name = AsyncMock(return_value=None)
    manager.service.repository.get_usernames_by_prefix = AsyncMock(return_value=[])
    manager.service.repository.record_exists = AsyncMock(return_value=False)
    
    manager.service.repository.create_account = AsyncMock(return_value={"id": "acc1"})
    manager.service.repository.create_golfer = AsyncMock(return_value={"id": "golf1"})
    manager.service.repository.create_session = AsyncMock(return_value={"id": "session1"})
    manager.service.repository.get_active_membership_details = AsyncMock(return_value=[])
    manager.service.repository.get_account_by_id = AsyncMock(return_value={
        "id": "acc1",
        "email": "new@golfmail.ng",
        "first_name": "John",
        "last_name": "Doe",
        "is_active": True,
        "is_verified": False,
        "account_type": "golfer",
        "profile_image_url": None
    })
    
    manager.service.auth.generate_token_pair = Mock(return_value={
        "access_token": "token1", "refresh_token": "refresh1"
    })
    manager.service.auth.hash_token = Mock(return_value="hashed_refresh")

    # Mock transaction
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    manager.service.repository.db.transaction = Mock(return_value=mock_transaction)

    # Mock sender
    with patch("src.modules.authentication.service.sender") as mock_sender:
        mock_sender.send_welcome_email = AsyncMock()
        result = await manager.register(payload)
        assert "access_token" in result


async def test_refresh_token_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    token_data = {
        "sub": sample_account_id,
        "session_id": "session1",
        "token_type": "refresh",
    }
    session_data = {
        "id": "session1",
        "refresh_token_hash": "hashed",
        "status": "active"
    }
    account_data = {
        "id": sample_account_id,
        "is_active": True,
        "is_verified": True,
        "account_type": "golfer"
    }

    manager.service.auth.decode_token = Mock(return_value=token_data)
    manager.service.repository.get_session = AsyncMock(return_value=session_data)
    manager.service.repository.get_account_by_id = AsyncMock(return_value=account_data)
    manager.service.auth.hash_token = Mock(return_value="hashed") # Matches stored hash
    
    manager.service.auth.generate_token_pair = Mock(return_value={
        "access_token": "new_token", "refresh_token": "new_ref"
    })
    manager.service.repository.update_session = AsyncMock(return_value=True)
    
    result = await manager.refresh_token("refresh_token")
    assert "access_token" in result


async def test_refresh_token_invalid_session(mock_db):
    manager = AuthenticationManager(mock_db)
    token_data = {"sub": "acc1", "session_id": "session1", "token_type": "refresh"}
    manager.service.auth.decode_token = Mock(return_value=token_data)
    manager.service.repository.get_session = AsyncMock(return_value=None)
    
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.refresh_token("refresh_token")
    assert exc_info.value.status_code == 401


async def test_logout_success(mock_db):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.update_session = AsyncMock(return_value=True)
    result = await manager.logout("session1")
    assert result is True


async def test_logout_all_sessions(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.revoke_all_active_sessions = AsyncMock(return_value=None)
    result = await manager.logout_all_sessions(sample_account_id)
    assert result is True


async def test_change_password_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {
        "id": sample_account_id,
        "password_hash": "$2b$12$hashed",
        "email": "ada.obi@golfmail.ng",
        "first_name": "John", "last_name": "Doe", "username": "johndoe"
    }
    
    manager.service.repository.get_account_by_id = AsyncMock(return_value=account_data)
    manager.service.auth.verify_password = Mock(return_value=True)
    manager.service.auth.hash_password = Mock(return_value="new_hash")
    manager.service.repository.update_account = AsyncMock(return_value=True)
    manager.service.repository.revoke_all_active_sessions = AsyncMock(return_value=None)
    
    with patch("src.modules.authentication.service.sender") as mock_sender:
        mock_sender.send_password_change_notification = AsyncMock()
        result = await manager.change_password(sample_account_id, "old", "new", "new")
        assert result is True


async def test_reset_password_request_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {"id": sample_account_id, "email": "ada.obi@golfmail.ng", "is_active": True}
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.invalidate_otps = AsyncMock()
    manager.service.repository.create_otp = AsyncMock(return_value={"id": "otp1"})
    
    with patch("src.modules.authentication.service.sender") as mock_sender:
        mock_sender.send_reset_password_verification = AsyncMock()
        result = await manager.reset_password_request("ada.obi@golfmail.ng")
        assert "message" in result


async def test_reset_password_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {"id": sample_account_id, "email": "ada.obi@golfmail.ng", "is_active": True}
    token_data = {
        "id": "token1", "otp": "123456", "is_used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    }
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.get_otp = AsyncMock(return_value=token_data)
    manager.service.repository.mark_otp_used = AsyncMock()
    manager.service.repository.update_account = AsyncMock()
    manager.service.repository.revoke_all_active_sessions = AsyncMock()
    manager.service.auth.hash_password = Mock(return_value="new_hash")
    
    with patch("src.modules.authentication.service.sender") as mock_sender:
        mock_sender.send_password_change_notification = AsyncMock()
        result = await manager.reset_password("123456", "new", "new", "ada.obi@golfmail.ng")
        assert result is True


async def test_send_email_verification_otp_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {"id": sample_account_id, "email": "ada.obi@golfmail.ng"}
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.invalidate_otps = AsyncMock()
    manager.service.repository.create_otp = AsyncMock()
    
    with patch("src.modules.authentication.service.sender") as mock_sender:
        mock_sender.send_email_verification = AsyncMock()
        result = await manager.send_email_verification_otp("ada.obi@golfmail.ng")
        assert "message" in result


async def test_verify_email_success(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    account_data = {"id": sample_account_id, "email": "ada.obi@golfmail.ng"}
    token_data = {
        "id": "token1", "otp": "123456", "is_used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    }
    
    manager.service.repository.get_account_by_email = AsyncMock(return_value=account_data)
    manager.service.repository.get_otp = AsyncMock(return_value=token_data)
    manager.service.repository.mark_otp_used = AsyncMock()
    manager.service.repository.mark_email_verified = AsyncMock()
    
    result = await manager.verify_email("123456", "ada.obi@golfmail.ng")
    assert result is True


# ------------------------------------------------------------- audit fixes

from fastapi import HTTPException  # noqa: E402


def _detail_message(exc):
    d = exc.value.detail
    return d.get("message") if isinstance(d, dict) else str(d)


async def test_login_unknown_account_and_wrong_password_look_identical(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as unknown:
        await manager.login({"email": "nobody@x.com", "password": "pw"})

    manager.service.repository.get_account_by_email = AsyncMock(return_value={
        "id": sample_account_id, "email": "a@x.com", "password_hash": "h", "is_active": True,
    })
    manager.service.auth.verify_password = Mock(return_value=False)
    with pytest.raises(HTTPException) as wrong:
        await manager.login({"email": "a@x.com", "password": "bad"})

    assert unknown.value.status_code == wrong.value.status_code == 401
    assert unknown.value.detail == wrong.value.detail
    assert _detail_message(wrong) == "Email, phone, Membership ID or password is incorrect"
    assert "field" not in wrong.value.detail


async def test_mobile_login_gets_short_access_and_long_refresh(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(return_value={
        "id": sample_account_id, "email": "a@x.com", "password_hash": "h", "is_active": True,
        "account_type": "golfer",
    })
    manager.service.repository.create_session = AsyncMock()
    manager.service.auth.verify_password = Mock(return_value=True)
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "a", "refresh_token": "r"}
    )
    manager.service.auth.hash_token = Mock(return_value="h")
    await manager.login({"email": "a@x.com", "password": "pw", "platform_type": "ios"})
    kwargs = manager.service.auth.generate_token_pair.call_args.kwargs
    assert kwargs["access_expires"] == timedelta(
        minutes=manager.service.auth.access_token_expire_minutes
    )
    assert kwargs["refresh_expires"] == timedelta(days=180)


async def test_refresh_rejects_revoked_session(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.auth.decode_token = Mock(return_value={
        "sub": sample_account_id, "session_id": "s1", "token_type": "refresh",
    })
    manager.service.repository.get_session = AsyncMock(return_value={
        "id": "s1", "account_id": sample_account_id, "status": "revoked", "refresh_token_hash": "h",
    })
    manager.service.auth.hash_token = Mock(return_value="h")
    with pytest.raises(HTTPException) as exc:
        await manager.refresh_token("r")
    assert exc.value.status_code == 401


async def test_refresh_keeps_mobile_refresh_lifetime_with_short_access(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    now = datetime.now(timezone.utc)
    manager.service.auth.decode_token = Mock(return_value={
        "sub": sample_account_id, "session_id": "s1", "token_type": "refresh",
        "iat": now.isoformat(), "exp": (now + timedelta(days=180)).isoformat(),
    })
    manager.service.repository.get_session = AsyncMock(return_value={
        "id": "s1", "account_id": sample_account_id, "status": "active", "refresh_token_hash": "h",
        "expires_at": (now + timedelta(days=100)).isoformat(),
    })
    manager.service.repository.get_account_by_id = AsyncMock(return_value={
        "id": sample_account_id, "is_active": True, "is_verified": True, "account_type": "golfer",
    })
    manager.service.repository.update_session = AsyncMock()
    manager.service.auth.hash_token = Mock(return_value="h")
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "a", "refresh_token": "r2"}
    )
    await manager.refresh_token("r")
    kwargs = manager.service.auth.generate_token_pair.call_args.kwargs
    assert kwargs["refresh_expires"] == timedelta(days=180)
    assert "access_expires" not in kwargs  # default short access lifetime


async def test_wrong_reset_otp_records_attempt(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(
        return_value={"id": sample_account_id, "email": "a@x.com", "is_active": True}
    )
    manager.service.repository.get_otp = AsyncMock(return_value=None)
    manager.service.repository.record_failed_otp_attempt = AsyncMock(return_value=1)
    with pytest.raises(HTTPException) as exc:
        await manager.reset_password("000000", "n", "n", "a@x.com")
    assert exc.value.status_code == 400
    manager.service.repository.record_failed_otp_attempt.assert_awaited_once_with(
        sample_account_id, "password_reset", 5
    )


async def test_otp_burned_after_max_attempts_is_rejected(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(
        return_value={"id": sample_account_id, "email": "a@x.com"}
    )
    manager.service.repository.get_otp = AsyncMock(return_value={
        "id": "t1", "attempts": 5, "is_used": True,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    })
    manager.service.repository.mark_email_verified = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await manager.verify_email("123456", "a@x.com")
    assert "Too many" in str(exc.value.detail)
    manager.service.repository.mark_email_verified.assert_not_called()


async def test_concurrent_otp_redeem_only_once(mock_db, sample_account_id):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(
        return_value={"id": sample_account_id, "email": "a@x.com"}
    )
    manager.service.repository.get_otp = AsyncMock(return_value={
        "id": "t1", "attempts": 0, "is_used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    })
    manager.service.repository.consume_otp = AsyncMock(return_value=False)  # lost the race
    manager.service.repository.mark_email_verified = AsyncMock()
    with pytest.raises(HTTPException):
        await manager.verify_email("123456", "a@x.com")
    manager.service.repository.mark_email_verified.assert_not_called()


async def test_reset_password_unknown_email_does_not_reveal_account(mock_db):
    manager = AuthenticationManager(mock_db)
    manager.service.repository.get_account_by_email = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as exc:
        await manager.reset_password("123456", "n", "n", "ghost@x.com")
    assert exc.value.status_code == 400


async def test_record_failed_otp_attempt_burns_at_limit(mock_db):
    from src.modules.authentication.repository import AuthenticationRepository

    mock_db.select = AsyncMock(return_value=[{"attempts": 5}])
    n = await AuthenticationRepository(mock_db).record_failed_otp_attempt("a1", "password_reset", 5)
    query, params = mock_db.select.call_args.args
    assert "attempts = COALESCE(attempts, 0) + 1" in query
    assert "THEN true ELSE is_used" in query
    assert params == ("a1", "password_reset", 5) and n == 5


async def test_google_login_requires_verified_email(mock_db):
    manager = AuthenticationManager(mock_db)
    mock_sso.google_auth_manager.decode_token.return_value = {
        "email": "victim@x.com", "email_verified": False,
    }
    manager.service.repository.get_account_by_email = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await manager.login_with_google({"id_token": "t"})
    assert exc.value.status_code == 401
    manager.service.repository.get_account_by_email.assert_not_called()


async def test_apple_login_ignores_client_supplied_email(mock_db):
    manager = AuthenticationManager(mock_db)
    with patch("src.modules.authentication.service.apple_auth_manager") as apple:
        apple.decode_token.return_value = {"sub": "apple-sub"}  # no email claim
        apple.extract_user_info.return_value = {}
        manager.service.repository.get_account_by_email = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await manager.login_with_apple({"id_token": "t", "email": "victim@x.com"})
        assert exc.value.status_code == 400
        manager.service.repository.get_account_by_email.assert_not_called()


def _refresh_manager(mock_db, account_id, account, session_overrides=None):
    manager = AuthenticationManager(mock_db)
    manager.service.auth.decode_token = Mock(return_value={
        "sub": account_id, "session_id": "s1", "token_type": "refresh",
    })
    session = {
        "id": "s1", "account_id": account_id, "status": "active", "refresh_token_hash": "h",
    }
    session.update(session_overrides or {})
    manager.service.repository.get_session = AsyncMock(return_value=session)
    manager.service.repository.get_account_by_id = AsyncMock(return_value=account)
    manager.service.repository.update_session = AsyncMock()
    manager.service.auth.hash_token = Mock(return_value="h")
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "a", "refresh_token": "r2"}
    )
    return manager


async def test_refresh_allows_unverified_account(mock_db, sample_account_id):
    """Verification gates payments/email actions only, not staying signed in."""
    manager = _refresh_manager(mock_db, sample_account_id, {
        "id": sample_account_id, "is_active": True, "is_verified": False,
        "account_type": "golfer",
    })
    result = await manager.refresh_token("r")
    assert result["access_token"] == "a"
    manager.service.repository.update_session.assert_awaited()


async def test_refresh_rejects_inactive_account(mock_db, sample_account_id):
    manager = _refresh_manager(mock_db, sample_account_id, {
        "id": sample_account_id, "is_active": False, "is_verified": True,
        "account_type": "golfer",
    })
    with pytest.raises(HTTPException) as exc:
        await manager.refresh_token("r")
    assert exc.value.status_code == 401


async def test_refresh_rejects_expired_session(mock_db, sample_account_id):
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    manager = _refresh_manager(mock_db, sample_account_id, {
        "id": sample_account_id, "is_active": True, "is_verified": False,
    }, {"expires_at": past})
    with pytest.raises(HTTPException) as exc:
        await manager.refresh_token("r")
    assert exc.value.status_code == 401


async def test_refresh_rejects_session_of_another_account(mock_db, sample_account_id):
    manager = _refresh_manager(mock_db, sample_account_id, {
        "id": sample_account_id, "is_active": True, "is_verified": True,
    }, {"account_id": "someone-else"})
    with pytest.raises(HTTPException) as exc:
        await manager.refresh_token("r")
    assert exc.value.status_code == 401


async def test_refresh_reuse_of_rotated_token_revokes_session(mock_db, sample_account_id):
    manager = _refresh_manager(mock_db, sample_account_id, {
        "id": sample_account_id, "is_active": True, "is_verified": True,
    }, {"refresh_token_hash": "older-hash"})
    with pytest.raises(HTTPException) as exc:
        await manager.refresh_token("r")
    assert exc.value.status_code == 401
    update = manager.service.repository.update_session.call_args.args[1]
    assert update["status"] == "revoked"



# ------------------------------------------------ register: whitelist + consent


def _register_manager(mock_db):
    manager = AuthenticationManager(mock_db)
    repo = manager.service.repository
    repo.get_account_by_email = AsyncMock(return_value=None)
    repo.get_account_by_phone = AsyncMock(return_value=None)
    repo.record_exists = AsyncMock(return_value=False)
    repo.create_account = AsyncMock(return_value={"id": "acc1"})
    repo.create_golfer = AsyncMock(return_value={"id": "golf1"})
    repo.create_session = AsyncMock(return_value={"id": "session1"})
    repo.get_active_membership_details = AsyncMock(return_value=[])
    repo.get_account_by_id = AsyncMock(return_value={
        "id": "acc1", "email": "new@golfmail.ng", "first_name": "John", "last_name": "Doe",
        "is_active": True, "is_verified": False, "account_type": "golfer",
    })
    manager.service.auth.generate_token_pair = Mock(return_value={"access_token": "t", "refresh_token": "r"})
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    repo.db.transaction = Mock(return_value=tx)
    return manager


async def test_register_ignores_privileged_fields(mock_db):
    manager = _register_manager(mock_db)
    payload = {
        "email": "new@golfmail.ng", "password": "password123", "first_name": "John",
        "last_name": "Doe", "username": "johnd", "phone_number": "+2348011112222",
        "gender": "male", "accepted_terms": True, "handicap": 12.4,
        # none of these may come from the client
        "is_verified": True, "is_guest": True, "is_active": False, "account_type": "admin",
        "membership_number": "TYB000000001", "tybid": "A123", "deletion_requested_at": "2020-01-01",
        "accepted_terms_at": "1999-01-01T00:00:00Z", "anonymized_at": "2020-01-01",
        "password_hash": "x", "public_id": "11111111-1111-1111-1111-111111111111", "id": "evil",
    }
    with patch("src.modules.authentication.service.sender") as sender:
        sender.send_welcome_email = AsyncMock()
        await manager.register(payload)
    created = manager.service.repository.create_account.await_args.args[0]
    assert set(created) == {
        "email", "first_name", "last_name", "username", "phone_number", "gender",
        "password_hash", "account_type", "accepted_terms_at",
    }
    assert created["account_type"] == "golfer" and created["password_hash"] != "x"
    # consent time is the server's, not the client's
    stamped = datetime.fromisoformat(created["accepted_terms_at"])
    assert abs((datetime.now(timezone.utc) - stamped).total_seconds()) < 60
    golfer = manager.service.repository.create_golfer.await_args.args[0]
    assert golfer["handicap"] == 12.4


async def test_register_requires_terms_consent(mock_db):
    from fastapi import HTTPException

    manager = _register_manager(mock_db)
    for consent in ({}, {"accepted_terms": False}, {"accepted_terms": "no"}, {"accepted_terms_at": ""}):
        with pytest.raises(HTTPException) as exc:
            await manager.register({
                "email": "new@golfmail.ng", "password": "password123",
                "first_name": "John", "last_name": "Doe", **consent,
            })
        assert exc.value.status_code == 400
        assert exc.value.detail["code"] == "TERMS_REQUIRED" and exc.value.detail["field"] == "accepted_terms"
    manager.service.repository.create_account.assert_not_called()


async def test_register_accepts_legacy_accepted_terms_at_from_current_app(mock_db):
    manager = _register_manager(mock_db)
    with patch("src.modules.authentication.service.sender") as sender:
        sender.send_welcome_email = AsyncMock()
        await manager.register({
            "email": "new@golfmail.ng", "password": "password123", "first_name": "John",
            "last_name": "Doe", "accepted_terms_at": "2026-10-10T10:00:00.000Z",
        })
    created = manager.service.repository.create_account.await_args.args[0]
    assert not created["accepted_terms_at"].startswith("2026-10-10T10:00:00")


# ------------------------------------------------ reset password: generic shape


def _reset_account(**over):
    account = {
        "id": "acc1", "email": "jo@golfmail.ng", "first_name": "Jo", "last_name": "A",
        "is_active": True, "is_verified": True, "username": "jo",
    }
    account.update(over)
    return account


@pytest.mark.parametrize("over", [{"is_active": False}, {"email": None}])
async def test_reset_request_is_generic_for_inactive_or_no_email(mock_db, over):
    manager = AuthenticationManager(mock_db)
    repo = manager.service.repository
    repo.get_account_by_email = AsyncMock(return_value=_reset_account(**over))
    repo.create_otp = AsyncMock()
    repo.invalidate_otps = AsyncMock()
    with patch("src.modules.authentication.service.sender") as sender:
        sender.send_reset_password_verification = AsyncMock()
        result = await manager.reset_password_request("jo@golfmail.ng")
    assert result == {"message": "Password reset OTP sent successfully"}
    repo.create_otp.assert_not_called()
    sender.send_reset_password_verification.assert_not_called()


@pytest.mark.parametrize("verified", [True, False])
async def test_reset_request_sends_to_any_active_email(mock_db, verified):
    manager = AuthenticationManager(mock_db)
    repo = manager.service.repository
    repo.get_account_by_email = AsyncMock(return_value=_reset_account(is_verified=verified))
    repo.create_otp = AsyncMock()
    repo.invalidate_otps = AsyncMock()
    with patch("src.modules.authentication.service.sender") as sender:
        sender.send_reset_password_verification = AsyncMock()
        result = await manager.reset_password_request("jo@golfmail.ng")
    assert result == {"message": "Password reset OTP sent successfully"}
    assert sender.send_reset_password_verification.await_args.kwargs["recipient_email"] == "jo@golfmail.ng"


async def test_reset_password_inactive_account_gets_generic_otp_error(mock_db):
    manager = AuthenticationManager(mock_db)
    repo = manager.service.repository
    repo.get_account_by_email = AsyncMock(return_value=_reset_account(is_active=False))
    repo.get_otp = AsyncMock()
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        await manager.reset_password("123456", "newpassword1", "newpassword1", "jo@golfmail.ng")
    assert exc.value.status_code == 400
    assert "Invalid or expired OTP" in str(exc.value.detail)
    assert "inactive" not in str(exc.value.detail).lower()
    repo.get_otp.assert_not_called()


# ------------------------------------------------ social sign-up consent


async def test_google_signup_records_consent_when_sent(mock_db):
    manager = AuthenticationManager(mock_db)
    service = manager.service
    with patch("src.modules.authentication.service.google_auth_manager") as g:
        g.decode_token = Mock(return_value={"email": "g@golfmail.ng", "email_verified": True, "name": "G User"})
        g.extract_user_info = Mock(return_value={})
        service.repository.get_account_by_email = AsyncMock(return_value=None)
        service.repository.record_exists = AsyncMock(return_value=False)
        service.repository.create_account = AsyncMock(return_value={"id": "acc1"})
        service.repository.create_golfer = AsyncMock()
        service.repository.get_account_by_id = AsyncMock(return_value={
            "id": "acc1", "email": "g@golfmail.ng", "is_active": True, "account_type": "golfer",
        })
        service._issue_session = AsyncMock(return_value={"access_token": "t"})
        service.repository.create_session = AsyncMock()
        service.repository.get_active_membership_details = AsyncMock(return_value=[])
        service.auth.generate_token_pair = Mock(return_value={"access_token": "t", "refresh_token": "r"})
        tx = AsyncMock()
        tx.__aenter__ = AsyncMock(return_value=None)
        tx.__aexit__ = AsyncMock(return_value=None)
        service.repository.db.transaction = Mock(return_value=tx)
        await manager.login_with_google({"id_token": "tok", "accepted_terms": True})
        created = service.repository.create_account.await_args.args[0]
        assert "accepted_terms_at" in created
        service.repository.create_account.reset_mock()
        await manager.login_with_google({"id_token": "tok"})
        assert "accepted_terms_at" not in service.repository.create_account.await_args.args[0]


async def test_register_sends_unactivated_member_to_activation(mock_db):
    from fastapi import HTTPException

    manager = _register_manager(mock_db)
    member = {"id": "m1", "password_hash": None, "is_active": True, "tybid": "D017", "membership_number": "TYB/D017"}
    manager.service.repository.get_account_by_phone = AsyncMock(return_value=member)
    with pytest.raises(HTTPException) as exc:
        await manager.register({
            "email": "Odunze.obinna3@gmail.com", "password": "password123", "first_name": "Obinna",
            "last_name": "Odunze", "phone_number": "+2348033029542", "accepted_terms": True,
        })
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "MEMBER_NOT_ACTIVATED"
    # The member's ID is a sign-in identifier: never echoed to whoever typed their phone.
    assert "D017" not in exc.value.detail["message"]
    manager.service.repository.create_account.assert_not_awaited()


async def test_phone_lookup_matches_local_and_international_formats(mock_db):
    from src.modules.authentication.repository import AuthenticationRepository

    mock_db.select = AsyncMock(return_value=[])
    await AuthenticationRepository(mock_db).get_account_by_phone("0803 302 9542")
    query, params = mock_db.select.call_args.args
    assert "right(regexp_replace(phone_number, '\\D', '', 'g'), 10)" in query
    assert params == ("0803 302 9542",)


async def test_google_login_to_unverified_account_drops_squatter_password_and_sessions(mock_db):
    """Someone who registered the victim's email (never verified) must lose
    access once Google proves the real owner signed in."""
    manager = AuthenticationManager(mock_db)
    service = manager.service
    squatted = {"id": "acc1", "email": "victim@golfmail.ng", "is_verified": False, "is_active": True,
                "account_type": "golfer", "password_hash": "attacker-hash"}
    with patch("src.modules.authentication.service.google_auth_manager") as g:
        g.decode_token = Mock(return_value={"email": "victim@golfmail.ng", "email_verified": True, "name": "Ada Obi"})
        g.extract_user_info = Mock(return_value={})
        service.repository.get_account_by_email = AsyncMock(return_value=squatted)
        service.repository.update_account = AsyncMock(return_value={**squatted, "is_verified": True})
        service.repository.revoke_all_active_sessions = AsyncMock()
        service.repository.get_account_by_id = AsyncMock(return_value={**squatted, "is_verified": True})
        service._issue_session = AsyncMock(return_value={"access_token": "t"})
        service.repository.create_session = AsyncMock()
        service.repository.get_active_membership_details = AsyncMock(return_value=[])
        service.auth.generate_token_pair = Mock(return_value={"access_token": "t", "refresh_token": "r"})
        tx = AsyncMock()
        tx.__aenter__ = AsyncMock(return_value=None)
        tx.__aexit__ = AsyncMock(return_value=None)
        service.repository.db.transaction = Mock(return_value=tx)
        await manager.login_with_google({"id_token": "tok"})

    fields = service.repository.update_account.await_args.args[1]
    assert fields["is_verified"] is True and fields["password_hash"] != "attacker-hash"
    service.repository.revoke_all_active_sessions.assert_awaited_once_with("acc1")
