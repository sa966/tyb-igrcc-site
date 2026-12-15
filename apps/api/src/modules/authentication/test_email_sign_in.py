from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from src.modules.authentication import email_sign_in
from src.modules.authentication.service import AuthenticationService


@pytest.mark.parametrize("email", ["ada@golfmail.ng", "admin@tybgolf.com"])
async def test_web_password_requires_code_before_issuing_session(monkeypatch, email):
    account = {
        "id": "a1", "account_type": "admin", "email": email,
        "password_hash": "hash", "is_active": True,
    }
    repo = Mock()
    repo.create_web_login_challenge = AsyncMock()
    repo.get_account_by_id = AsyncMock(return_value=account)
    service = AuthenticationService(repo)
    service._find_login_account = AsyncMock(return_value=account)
    service.auth = Mock()
    service.auth.verify_password.return_value = True
    service._issue_session = AsyncMock(return_value={"web_session_cookie": "issued"})
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(email_sign_in.sender, "send_staff_sign_in_code", send)
    monkeypatch.setattr(email_sign_in.rate_limit, "hit", AsyncMock(return_value=True))

    challenge = await service.login({"email": account["email"], "password": "valid", "platform_type": "web"})
    service._issue_session.assert_not_awaited()
    assert challenge.keys() == {"challenge_id", "email_hint", "expires_in"}
    assert challenge["email_hint"] != account["email"]
    challenge_id, _, stored_digest, binding, _ = repo.create_web_login_challenge.await_args.args
    send.assert_awaited_once()
    assert send.await_args.args[0] == email
    code = send.await_args.args[1]
    assert len(code) == 8 and code != stored_digest

    async def check_digest(candidate, digest, max_attempts):
        assert candidate == challenge_id and max_attempts == 5
        return {"verified": digest == stored_digest, "account_id": "a1", "account_binding": binding}

    repo.attempt_web_login_challenge = AsyncMock(side_effect=check_digest)
    repo.get_account_by_id.return_value = {**account, "password_hash": "new hash"}
    with pytest.raises(HTTPException) as exc:
        await service.complete_web_login(challenge_id, code, {})
    assert exc.value.status_code == 400
    service._issue_session.assert_not_awaited()

    repo.get_account_by_id.return_value = account
    await service.complete_web_login(challenge_id, code, {})
    service._issue_session.assert_awaited_once_with(account, {"platform_type": "web"}, web_email_verified=True)


@pytest.mark.parametrize("email", [None, "admin", "admin@tybgolf..com"])
async def test_missing_or_malformed_staff_email_cannot_start_challenge(monkeypatch, email):
    send = AsyncMock()
    monkeypatch.setattr(email_sign_in.sender, "send_staff_sign_in_code", send)
    repo = Mock()
    repo.create_web_login_challenge = AsyncMock()

    with pytest.raises(HTTPException) as exc:
        await email_sign_in.start_challenge(repo, {"id": "a1", "account_type": "admin", "email": email})

    assert exc.value.status_code == 403
    repo.create_web_login_challenge.assert_not_awaited()
    send.assert_not_awaited()


@pytest.mark.parametrize(
    "environment, app_url, account_id, local",
    [
        ("dev", "http://localhost:3804", email_sign_in.LOCAL_SEED_ACCOUNT_ID, True),
        ("dev", "https://dev.tybigrcc.ng", email_sign_in.LOCAL_SEED_ACCOUNT_ID, False),
        ("dev", "http://localhost:3804", "another-account", False),
        ("staging", "http://localhost:3804", email_sign_in.LOCAL_SEED_ACCOUNT_ID, False),
        ("prod", "http://localhost:3804", email_sign_in.LOCAL_SEED_ACCOUNT_ID, False),
    ],
)
async def test_fixed_code_is_only_for_the_local_seed_admin(monkeypatch, environment, app_url, account_id, local):
    monkeypatch.setenv("ENV", environment)
    monkeypatch.setenv("APP_BASE_URL", app_url)
    monkeypatch.setattr(email_sign_in.rate_limit, "hit", AsyncMock(return_value=True))
    monkeypatch.setattr(email_sign_in, "randbelow", Mock(return_value=1234567))
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(email_sign_in.sender, "send_staff_sign_in_code", send)
    account = {"id": account_id, "email": email_sign_in.LOCAL_SEED_EMAIL, "account_type": "admin"}
    repo = Mock()
    repo.create_web_login_challenge = AsyncMock()

    challenge = await email_sign_in.start_challenge(repo, account)

    code = "12345678" if local else "01234567"
    stored_hash = repo.create_web_login_challenge.await_args.args[2]
    assert stored_hash == email_sign_in._digest("web-login-code", challenge["challenge_id"], code)
    if local:
        assert challenge["delivery"] == "local"
        send.assert_not_awaited()
    else:
        assert "delivery" not in challenge
        send.assert_awaited_once_with(account["email"], code, 10)
