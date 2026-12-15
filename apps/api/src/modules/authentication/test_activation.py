"""TYBID sign-in and first-time activation."""

import sys
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

mock_sso = Mock()
sys.modules.setdefault("src.services.sso", mock_sso)

from src.modules.authentication.identity import (  # noqa: E402
    classify_identifier,
    mask_email,
    normalize_tybid,
)
from src.modules.authentication.manager import AuthenticationManager  # noqa: E402

pytestmark = pytest.mark.asyncio


# --------------------------------------------------------------- identity


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("JO/001", "JO001"),
        ("jo/001", "JO001"),
        (" jo / 001 ", "JO001"),
        ("JO-001", "JO001"),
        ("j001", "J001"),
        # Membership numbers: "TYB/" + TYBID.
        ("TYB/E118", "E118"),
        ("tyb e118", "E118"),
        ("TYBE118", "E118"),
        ("TYB/AD/001", "AD001"),
        ("TYB", "TYB"),
        ("", ""),
        (None, ""),
    ],
)
async def test_normalize_tybid(raw, expected):
    assert normalize_tybid(raw) == expected


@pytest.mark.parametrize(
    "raw,kind",
    [
        ("john@example.com", "email"),
        ("+234 801 234 5678", "phone"),
        ("08012345678", "phone"),
        ("(0801) 234-5678", "phone"),
        ("JO/001", "tybid"),
        ("J001", "tybid"),
        ("001", "tybid"),  # too short to be a phone number
    ],
)
async def test_classify_identifier(raw, kind):
    assert classify_identifier(raw) == kind


async def test_mask_email():
    assert mask_email("john.doe@gmail.com") == "j***@gmail.com"
    assert mask_email(None) is None
    assert mask_email("nope") is None


# ------------------------------------------------------------------ login


def _login_manager(mock_db):
    manager = AuthenticationManager(mock_db)
    repo = manager.service.repository
    repo.get_account_by_email = AsyncMock(return_value=None)
    repo.get_account_by_phone = AsyncMock(return_value=None)
    repo.get_accounts_by_normalized_tybid = AsyncMock(return_value=[])
    repo.create_session = AsyncMock(return_value={"id": "s1"})
    manager.service._get_membership_info = AsyncMock(
        return_value={"is_member": True, "membership_number": "M1"}
    )
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "a", "refresh_token": "r"}
    )
    manager.service.auth.hash_token = Mock(return_value="h")
    return manager


def _account(**over):
    base = {
        "id": str(uuid.uuid4()),
        "email": None,
        "tybid": "JO/001",
        "password_hash": "hash",
        "is_active": True,
        "is_verified": True,
        "account_type": "golfer",
        "first_name": "Jo",
        "last_name": "Ade",
        "username": "jo_ade",
    }
    base.update(over)
    return base


async def test_login_with_tybid_normalises_before_lookup(mock_db):
    manager = _login_manager(mock_db)
    account = _account()
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[account]
    )
    manager.service.auth.verify_password = Mock(return_value=True)

    result = await manager.login({"email": " jo / 001 ", "password": "pw"})

    manager.service.repository.get_accounts_by_normalized_tybid.assert_awaited_once_with(
        "JO001", limit=2
    )
    manager.service.repository.get_account_by_email.assert_not_called()
    assert result["account"]["id"] == account["id"]
    assert result["account"]["tybid"] == "JO/001"


async def test_login_email_identifier_never_tries_tybid(mock_db):
    manager = _login_manager(mock_db)
    with pytest.raises(HTTPException) as exc:
        await manager.login({"email": "x@y.com", "password": "pw"})
    assert exc.value.status_code == 401
    manager.service.repository.get_accounts_by_normalized_tybid.assert_not_called()


async def test_login_phone_falls_back_to_tybid(mock_db):
    manager = _login_manager(mock_db)
    account = _account(tybid="1234567")
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[account]
    )
    manager.service.auth.verify_password = Mock(return_value=True)
    result = await manager.login({"email": "1234567", "password": "pw"})
    manager.service.repository.get_account_by_phone.assert_awaited_once()
    assert result["account"]["id"] == account["id"]


async def test_login_ambiguous_tybid_is_refused(mock_db):
    manager = _login_manager(mock_db)
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[_account(tybid="JO/001"), _account(tybid="jo001")]
    )
    manager.service.auth.verify_password = Mock(return_value=True)
    with pytest.raises(HTTPException) as exc:
        await manager.login({"email": "JO001", "password": "pw"})
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "TYBID_AMBIGUOUS"
    assert exc.value.detail["message"] == "Please contact the club to sign in"
    manager.service.repository.create_session.assert_not_called()


async def test_login_unknown_tybid_and_wrong_password_look_identical(mock_db):
    manager = _login_manager(mock_db)
    with pytest.raises(HTTPException) as unknown:
        await manager.login({"email": "ZZ/999", "password": "pw"})

    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[_account()]
    )
    manager.service.auth.verify_password = Mock(return_value=False)
    with pytest.raises(HTTPException) as wrong:
        await manager.login({"email": "JO/001", "password": "bad"})

    assert unknown.value.status_code == wrong.value.status_code == 401
    assert unknown.value.detail == wrong.value.detail


async def test_login_tybid_without_password_gets_generic_error(mock_db):
    manager = _login_manager(mock_db)
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[_account(password_hash=None)]
    )
    with pytest.raises(HTTPException) as exc:
        await manager.login({"email": "JO/001", "password": "anything"})
    assert exc.value.status_code == 401
    assert exc.value.detail["code"] == "INVALID_CREDENTIALS"


# ------------------------------------------------------------- activation


class FakeActivationRepo:
    """In-memory stand-in for the account_activations queries."""

    def __init__(self, accounts):
        self.accounts = {a["id"]: a for a in accounts}
        self.rows = {}

    async def get_accounts_by_normalized_tybid(self, norm, limit=2):
        return [
            a for a in self.accounts.values() if normalize_tybid(a.get("tybid")) == norm
        ][:limit]

    async def count_recent_activations(self, column, value, window_minutes):
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        return sum(
            1
            for r in self.rows.values()
            if r.get(column) == value and r["created_at"] > cutoff and not r.get("initiated_by")
        )

    async def create_activation(self, data):
        row = {
            "id": str(uuid.uuid4()),
            "attempts": 0,
            "verified_at": None,
            "activation_token_hash": None,
            "token_expires_at": None,
            "completed_at": None,
            "code_hash": None,
            "created_at": datetime.now(timezone.utc),
            **data,
        }
        self.rows[row["id"]] = row
        return dict(row)

    async def set_activation_code_hash(self, activation_id, code_hash):
        self.rows[activation_id]["code_hash"] = code_hash

    async def invalidate_pending_activations(self, account_id, member_initiated_only=False, keep_id=None):
        now = datetime.now(timezone.utc)
        keep = self.rows.get(keep_id) if keep_id else None
        for r in self.rows.values():
            if r.get("account_id") != account_id or r["verified_at"] or r["expires_at"] <= now:
                continue
            if member_initiated_only and r.get("initiated_by"):
                continue
            if keep and (r["id"] == keep["id"] or r["created_at"] > keep["created_at"]):
                continue
            r["expires_at"] = now

    async def get_pending_activations_for_tybid(self, norm, limit=5):
        now = datetime.now(timezone.utc)
        live = [
            r for r in self.rows.values()
            if r["tybid_normalized"] == norm and r.get("account_id") and r.get("code_hash")
            and not r["verified_at"] and r["expires_at"] > now
        ]
        live.sort(key=lambda r: r["created_at"], reverse=True)
        return [dict(r) for r in live[:limit]]

    async def get_activation(self, activation_id):
        r = self.rows.get(activation_id)
        return dict(r) if r else None

    async def get_latest_pending_activation_for_tybid(self, norm):
        now = datetime.now(timezone.utc)
        live = [
            r for r in self.rows.values()
            if r["tybid_normalized"] == norm and r.get("account_id") and r.get("code_hash")
            and not r["verified_at"] and r["expires_at"] > now
        ]
        live.sort(key=lambda r: r["created_at"], reverse=True)
        return dict(live[0]) if live else None

    async def record_activation_attempt(self, activation_id):
        self.rows[activation_id]["attempts"] += 1
        return self.rows[activation_id]["attempts"]

    async def mark_activation_verified(self, activation_id, token_hash, token_expires_at):
        r = self.rows[activation_id]
        if r["verified_at"]:
            return False
        r.update(
            verified_at=datetime.now(timezone.utc),
            activation_token_hash=token_hash,
            token_expires_at=token_expires_at,
        )
        return True

    async def get_activation_by_token_hash(self, token_hash):
        for r in self.rows.values():
            if r["activation_token_hash"] == token_hash:
                return dict(r)
        return None

    async def mark_activation_completed(self, activation_id):
        r = self.rows[activation_id]
        if r["completed_at"]:
            return False
        r["completed_at"] = datetime.now(timezone.utc)
        return True

    async def set_initial_password(self, account_id, password_hash):
        a = self.accounts[account_id]
        if a.get("password_hash"):
            return False
        a["password_hash"] = password_hash
        a["is_verified"] = True
        return True

    async def get_account_by_id(self, account_id):
        return dict(self.accounts[account_id]) if account_id in self.accounts else None


@pytest.fixture(autouse=True)
def _fresh_background_tasks():
    # Tasks from an earlier test's (closed) loop never run their done-callback.
    from src.modules.authentication import activation as A

    A._background_tasks.clear()


@pytest.fixture
def sent_codes():
    return []


@pytest.fixture
def activation_env(mock_db, sent_codes):
    member = _account(
        id=str(uuid.uuid4()), tybid="JO/001", email="john.doe@gmail.com",
        password_hash=None, is_verified=False,
    )
    activated = _account(id=str(uuid.uuid4()), tybid="AB/002", email="ab@x.com")
    no_contact = _account(
        id=str(uuid.uuid4()), tybid="NC/003", email=None, phone_number=None,
        password_hash=None,
    )
    dup1 = _account(id=str(uuid.uuid4()), tybid="DU/004", email="d1@x.com", password_hash=None)
    dup2 = _account(id=str(uuid.uuid4()), tybid="du004", email="d2@x.com", password_hash=None)

    manager = AuthenticationManager(mock_db)
    repo = FakeActivationRepo([member, activated, no_contact, dup1, dup2])
    manager.activation.repository = repo
    manager.service.repository.create_session = AsyncMock(return_value={"id": "s1"})
    manager.service._get_membership_info = AsyncMock(
        return_value={"is_member": True, "membership_number": "M1"}
    )
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "a", "refresh_token": "r"}
    )

    async def fake_send(account, code):
        sent_codes.append((account.get("email"), code))
        return True

    manager.activation._send_code = fake_send
    return manager, repo, member


def _last_code(sent_codes):
    return sent_codes[-1][1]


async def _flush_tasks():
    import asyncio

    from src.modules.authentication import activation as A

    await asyncio.sleep(0)
    # Tasks left by earlier tests belong to their (closed) loops: skip them.
    mine = [t for t in A._background_tasks if t.get_loop() is asyncio.get_running_loop()]
    if mine:
        await asyncio.gather(*mine)
        await asyncio.sleep(0)  # let done-callbacks drop the references


async def test_activation_start_shape_is_identical_for_known_and_unknown(activation_env, sent_codes):
    manager, repo, member = activation_env
    known = await manager.start_activation("jo/001", "1.1.1.1", None)
    unknown = await manager.start_activation("ZZ/999", "1.1.1.1", None)
    already = await manager.start_activation("AB/002", "1.1.1.1", None)
    no_contact = await manager.start_activation("NC/003", "1.1.1.1", None)
    ambiguous = await manager.start_activation("DU004", "1.1.1.1", None)
    await _flush_tasks()

    for result in (known, unknown, already, no_contact, ambiguous):
        assert set(result) == {"activation_id", "expires_in", "message"}
        assert result["message"] == known["message"]
        assert "masked_destination" not in result
        uuid.UUID(result["activation_id"])

    # Unique accounts with an email got a code, including the already-activated
    # one (its code works as a password reset); no email / ambiguous got none.
    assert sorted(email for email, _ in sent_codes) == ["ab@x.com", "john.doe@gmail.com"]


async def test_activation_full_flow_sets_password_and_signs_in(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO 001", "1.1.1.1", None)
    await _flush_tasks()

    verified = await manager.verify_activation(started["activation_id"], _last_code(sent_codes))
    assert verified["masked_destination"] == "j***@gmail.com"
    assert verified["activation_token"]

    with patch(
        "src.modules.authentication.activation.settings_service.get_password_min_length",
        AsyncMock(return_value=8),
    ):
        result = await manager.complete_activation(
            verified["activation_token"], "correct-horse", {"platform_type": "mobile"}
        )

    assert result["access_token"] == "a"
    assert result["account"]["id"] == member["id"]
    stored = repo.accounts[member["id"]]
    assert stored["password_hash"] and stored["password_hash"] != "correct-horse"
    assert stored["is_verified"] is True

    # Token is single use.
    with patch(
        "src.modules.authentication.activation.settings_service.get_password_min_length",
        AsyncMock(return_value=8),
    ), pytest.raises(HTTPException) as exc:
        await manager.complete_activation(verified["activation_token"], "another-pass", {})
    assert exc.value.detail["code"] == "ACTIVATION_EXPIRED"


async def test_activation_verify_by_tybid_for_desk_sent_code(activation_env, sent_codes):
    manager, repo, member = activation_env
    result = await manager.activation.issue_for_account(
        repo.accounts[member["id"]], initiated_by=str(uuid.uuid4())
    )
    assert result["sent"] is True and result["masked_destination"] == "j***@gmail.com"
    verified = await manager.verify_activation(None, _last_code(sent_codes), tybid="jo-001")
    assert verified["activation_token"]


async def test_desk_code_works_without_email(activation_env, sent_codes):
    manager, repo, member = activation_env
    repo.accounts[member["id"]]["email"] = None
    sent_before = len(sent_codes)
    issued = await manager.activation.issue_desk_code(
        repo.accounts[member["id"]], initiated_by=str(uuid.uuid4())
    )
    assert issued["issued"] is True and len(issued["code"]) == 6
    assert len(sent_codes) == sent_before  # nothing emailed
    verified = await manager.verify_activation(None, issued["code"], tybid="JO/001")
    assert verified["activation_token"] and verified["masked_destination"] is None


async def test_desk_code_refused_once_activated(activation_env):
    manager, repo, member = activation_env
    repo.accounts[member["id"]]["password_hash"] = "x"
    issued = await manager.activation.issue_desk_code(repo.accounts[member["id"]], initiated_by=None)
    assert issued == {"issued": False, "reason": "already_activated"}


async def test_activation_wrong_code_attempts_are_limited(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    real = _last_code(sent_codes)
    wrong = "000000" if real != "000000" else "111111"

    for _ in range(4):
        with pytest.raises(HTTPException) as exc:
            await manager.verify_activation(started["activation_id"], wrong)
        assert exc.value.detail["code"] == "INVALID_CODE"
    with pytest.raises(HTTPException) as exc:
        await manager.verify_activation(started["activation_id"], wrong)
    assert exc.value.detail["code"] == "TOO_MANY_ATTEMPTS"
    # Even the right code is refused once the attempts are used up.
    with pytest.raises(HTTPException) as exc:
        await manager.verify_activation(started["activation_id"], real)
    assert exc.value.detail["code"] == "TOO_MANY_ATTEMPTS"


async def test_activation_unknown_tybid_verify_behaves_like_wrong_code(activation_env):
    manager, repo, member = activation_env
    started = await manager.start_activation("ZZ/999", "1.1.1.1", None)
    with pytest.raises(HTTPException) as exc:
        await manager.verify_activation(started["activation_id"], "123456")
    assert exc.value.detail["code"] == "INVALID_CODE"
    assert repo.rows[started["activation_id"]]["attempts"] == 1


async def test_activation_code_expires_after_ten_minutes(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    repo.rows[started["activation_id"]]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(HTTPException) as exc:
        await manager.verify_activation(started["activation_id"], _last_code(sent_codes))
    assert exc.value.detail["code"] == "INVALID_CODE"


async def test_activation_new_code_supersedes_old_one(activation_env, sent_codes):
    manager, repo, member = activation_env
    first = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    first_code = _last_code(sent_codes)
    await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    with pytest.raises(HTTPException):
        await manager.verify_activation(first["activation_id"], first_code)


async def test_activation_rate_limited_per_tybid(activation_env):
    manager, repo, member = activation_env
    for i in range(manager.activation.MAX_STARTS_PER_TYBID):
        await manager.start_activation("JO/001", f"10.0.0.{i}", None)
    with pytest.raises(HTTPException) as exc:
        await manager.start_activation("jo001", "10.0.0.99", None)
    assert exc.value.status_code == 429
    # Unknown TYBIDs are limited the same way (no enumeration via 429s).
    for i in range(manager.activation.MAX_STARTS_PER_TYBID):
        await manager.start_activation("ZZ/999", f"10.0.1.{i}", None)
    with pytest.raises(HTTPException) as exc:
        await manager.start_activation("ZZ/999", "10.0.1.99", None)
    assert exc.value.status_code == 429


async def test_activation_rate_limited_per_ip_and_device(activation_env):
    manager, repo, member = activation_env
    for i in range(manager.activation.MAX_STARTS_PER_IP):
        await manager.start_activation(f"XX/{i:03d}", "9.9.9.9", None)
    with pytest.raises(HTTPException) as exc:
        await manager.start_activation("YY/001", "9.9.9.9", None)
    assert exc.value.status_code == 429

    for i in range(manager.activation.MAX_STARTS_PER_DEVICE):
        await manager.start_activation(f"DV/{i:03d}", f"8.8.{i}.8", "device-1")
    with pytest.raises(HTTPException) as exc:
        await manager.start_activation("DV/999", "7.7.7.7", "device-1")
    assert exc.value.status_code == 429


async def test_activation_complete_refuses_short_password_and_claimed_accounts(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    verified = await manager.verify_activation(started["activation_id"], _last_code(sent_codes))

    with patch(
        "src.modules.authentication.activation.settings_service.get_password_min_length",
        AsyncMock(return_value=8),
    ):
        with pytest.raises(HTTPException) as exc:
            await manager.complete_activation(verified["activation_token"], "short", {})
        assert exc.value.detail["code"] == "PASSWORD_TOO_SHORT"

        # Someone set a password in the meantime: the emailed code resets it.
        repo.accounts[member["id"]]["password_hash"] = "already"
        repo.update_account = AsyncMock()
        repo.revoke_all_active_sessions = AsyncMock()
        await manager.complete_activation(verified["activation_token"], "long-enough", {})
        repo.update_account.assert_awaited_once()
        repo.revoke_all_active_sessions.assert_awaited_once_with(member["id"])


async def test_activation_token_expires(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    verified = await manager.verify_activation(started["activation_id"], _last_code(sent_codes))
    repo.rows[started["activation_id"]]["token_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    with patch(
        "src.modules.authentication.activation.settings_service.get_password_min_length",
        AsyncMock(return_value=8),
    ), pytest.raises(HTTPException) as exc:
        await manager.complete_activation(verified["activation_token"], "long-enough", {})
    assert exc.value.detail["code"] == "ACTIVATION_EXPIRED"


async def test_activation_rejects_malformed_activation_id(activation_env):
    manager, repo, member = activation_env
    with pytest.raises(HTTPException) as exc:
        await manager.verify_activation("not-a-uuid", "123456")
    assert exc.value.detail["code"] == "INVALID_CODE"


# ---------------------------------------------------------- password reset


async def test_reset_request_by_tybid_sends_to_email_on_file(mock_db):
    manager = _login_manager(mock_db)
    account = _account(email="jo@x.com")
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(return_value=[account])
    manager.service.repository.invalidate_otps = AsyncMock()
    manager.service.repository.create_otp = AsyncMock()
    with patch("src.modules.authentication.service.sender.send_reset_password_verification", AsyncMock()) as send:
        await manager.reset_password_request("jo/001")
    assert send.await_args.kwargs["recipient_email"] == "jo@x.com"


async def test_reset_request_ambiguous_or_no_email_is_silent(mock_db):
    manager = _login_manager(mock_db)
    manager.service.repository.create_otp = AsyncMock()
    manager.service.repository.invalidate_otps = AsyncMock()
    manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
        return_value=[_account(), _account()]
    )
    with patch("src.modules.authentication.service.sender.send_reset_password_verification", AsyncMock()) as send:
        result = await manager.reset_password_request("JO001")
        manager.service.repository.get_accounts_by_normalized_tybid = AsyncMock(
            return_value=[_account(email=None)]
        )
        result2 = await manager.reset_password_request("JO001")
    assert result == result2
    send.assert_not_called()
    manager.service.repository.create_otp.assert_not_called()


# ------------------------------------------------------- review fixes (item 6)


async def test_member_start_keeps_a_strong_task_reference_and_defers_writes(activation_env, sent_codes):
    from src.modules.authentication import activation as A

    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    # Before the background task runs: only the insert happened (same as an
    # unknown TYBID), and the task is strongly referenced.
    row = repo.rows[started["activation_id"]]
    assert row["code_hash"] is None and sent_codes == []
    assert len(A._background_tasks) == 1
    await _flush_tasks()
    assert repo.rows[started["activation_id"]]["code_hash"] and len(sent_codes) == 1
    assert not A._background_tasks


async def test_member_start_does_the_same_sync_writes_for_known_and_unknown(activation_env):
    manager, repo, member = activation_env
    calls = []
    for name in ("create_activation", "set_activation_code_hash", "invalidate_pending_activations"):
        original = getattr(repo, name)

        async def wrapper(*a, _o=original, _n=name, **k):
            calls.append(_n)
            return await _o(*a, **k)

        setattr(repo, name, wrapper)
    await manager.start_activation("JO/001", "1.1.1.1", None)
    known = list(calls)
    calls.clear()
    await manager.start_activation("ZZ/999", "1.1.1.1", None)
    assert known == calls == ["create_activation"]
    await _flush_tasks()


async def test_member_start_does_not_invalidate_desk_code(activation_env, sent_codes):
    manager, repo, member = activation_env
    await manager.activation.issue_for_account(repo.accounts[member["id"]], initiated_by=str(uuid.uuid4()))
    desk_code = _last_code(sent_codes)
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    member_code = _last_code(sent_codes)
    # The desk code still works by TYBID, even though a newer member code exists...
    verified = await manager.verify_activation(None, desk_code, tybid="JO/001")
    assert verified["activation_token"]
    # ...and the member's own code still works too.
    if member_code != desk_code:
        assert (await manager.verify_activation(started["activation_id"], member_code))["activation_token"]


async def test_desk_issue_still_supersedes_member_codes(activation_env, sent_codes):
    manager, repo, member = activation_env
    started = await manager.start_activation("JO/001", "1.1.1.1", None)
    await _flush_tasks()
    member_code = _last_code(sent_codes)
    await manager.activation.issue_for_account(repo.accounts[member["id"]], initiated_by=str(uuid.uuid4()))
    with pytest.raises(HTTPException):
        await manager.verify_activation(started["activation_id"], member_code)


async def test_invalidate_sql_scopes_member_starts():
    from src.modules.authentication.repository import AuthenticationRepository

    db = Mock()
    db.commit = AsyncMock()
    await AuthenticationRepository(db).invalidate_pending_activations("acc", member_initiated_only=True, keep_id="k")
    sql, params = db.commit.await_args.args
    assert "initiated_by IS NULL" in sql and "id <> $3::uuid" in sql
    assert params == ("acc", True, "k")


def test_tybid_from_membership_no():
    from src.modules.authentication.identity import tybid_from_membership_no

    assert tybid_from_membership_no("TYB/E118") == "E118"
    assert tybid_from_membership_no("tyb / AD/001") == "AD/001"
    assert tybid_from_membership_no("E118") == "E118"
    assert tybid_from_membership_no(None) == ""
