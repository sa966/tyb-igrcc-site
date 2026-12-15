"""Account deletion: OTP/password confirmation with attempt limits, immediate
deactivation + sign-out everywhere, staff cancel, public request tickets and
the once-a-day 30-day anonymisation worker."""

import json
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

sys.modules.setdefault("src.services.sso", Mock())

from src.modules.account_deletion import service as svc_module  # noqa: E402
from src.modules.account_deletion.repository import AccountDeletionRepository  # noqa: E402
from src.modules.authentication.identity import hash_otp  # noqa: E402
from src.modules.account_deletion.service import (  # noqa: E402
    MAX_ATTEMPTS,
    RETENTION_DAYS,
    AccountDeletionService,
    run_daily_anonymisation,
)

pytestmark = pytest.mark.asyncio


class FakeDb:
    """Records every statement; transaction() is a no-op context manager."""

    def __init__(self, select_handler=None):
        self.queries = []
        self.select_handler = select_handler or (lambda q, p: [])
        self.transactions = 0

    async def select(self, query, params=None, *a, **k):
        self.queries.append((query, params))
        return self.select_handler(query, params)

    async def commit(self, query, params=None, *a, **k):
        self.queries.append((query, params))

    @asynccontextmanager
    async def transaction(self):
        self.transactions += 1
        yield None

    def sql(self) -> str:
        return "\n".join(q for q, _ in self.queries)


class FakeRepo:
    def __init__(self):
        self.accounts = {}
        self.tokens = []
        self.requests = {}
        self.signed_out = []
        self.reactivated = []

    def add_account(self, **over):
        account = {
            "id": str(uuid.uuid4()),
            "first_name": "Jo",
            "last_name": "Ade",
            "email": "jo@example.com",
            "is_verified": True,
            "password_hash": None,
            "account_type": "golfer",
            "is_active": True,
            "tybid": "JO/001",
            "phone_number": "+2348012345678",
            "deletion_requested_at": None,
            "anonymized_at": None,
        }
        account.update(over)
        self.accounts[account["id"]] = account
        return account

    async def get_account(self, account_id):
        a = self.accounts.get(account_id)
        return dict(a) if a else None

    async def count_recent_tokens(self, account_id, window):
        return sum(1 for t in self.tokens if t["account_id"] == account_id)

    async def create_token(self, account_id, otp, method, expires_at):
        for t in self.tokens:
            if t["account_id"] == account_id:
                t["is_used"] = True
        token_id = str(uuid.uuid4())
        self.tokens.append({
            "id": token_id, "account_id": account_id, "otp": None, "_code": otp,
            "otp_hash": hash_otp("account_deletion", token_id, otp) if otp else None,
            "metadata": {"method": method}, "attempts": 0, "is_used": False,
            "expires_at": expires_at,
        })

    async def get_live_token(self, account_id):
        live = [t for t in self.tokens if t["account_id"] == account_id and not t["is_used"]
                and t["expires_at"] > datetime.now(timezone.utc)]
        return dict(live[-1]) if live else None

    async def record_attempt(self, token_id, max_attempts):
        t = next(t for t in self.tokens if t["id"] == token_id)
        t["attempts"] += 1
        if t["attempts"] >= max_attempts:
            t["is_used"] = True
        return t["attempts"]

    async def consume_token(self, token_id):
        t = next(t for t in self.tokens if t["id"] == token_id)
        if t["is_used"]:
            return False
        t["is_used"] = True
        return True

    async def deactivate_account(self, account_id):
        a = self.accounts[account_id]
        if a["deletion_requested_at"] or a["anonymized_at"]:
            return None
        was = a["is_active"]
        a["is_active"] = False
        a["deletion_requested_at"] = datetime.now(timezone.utc)
        return {"id": account_id, "deletion_requested_at": a["deletion_requested_at"], "was_active": was}

    sign_out_changes = {
        "sessions_revoked": 2, "devices_signed_out": 1, "booking_reminders_cleared": 3,
        "auto_renewal_turned_off": [{"membership_id": "m1", "plan_name": "Gold"}],
    }
    subscription_codes = []

    async def sign_out_everywhere(self, account_id):
        self.signed_out.append(account_id)
        return dict(self.sign_out_changes)

    async def record_deactivation_changes(self, request_id, changes):
        self.requests[request_id]["deactivation_changes"] = dict(changes)

    async def paystack_subscription_codes(self, account_id):
        return list(self.subscription_codes)

    async def insert_request(self, fields):
        rid = str(uuid.uuid4())
        row = {"id": rid, "status": "pending", "requested_at": datetime.now(timezone.utc), **fields}
        self.requests[rid] = row
        return dict(row)

    async def get_request(self, rid):
        r = self.requests.get(rid)
        return dict(r) if r else None

    async def list_requests(self, status):
        return [dict(r) for r in self.requests.values() if status is None or r["status"] == status]

    async def find_accounts(self, email, phone, tybid):
        return [a for a in self.accounts.values() if email and a["email"] == email]

    async def count_recent_requests_from_ip(self, ip, window):
        return sum(1 for r in self.requests.values() if r.get("ip_address") == ip)

    async def mark_request_scheduled(self, rid, account_id, staff_id, was_active, note):
        r = self.requests[rid]
        if r["status"] != "pending":
            return False
        r.update(status="scheduled", account_id=account_id, processed_by=staff_id, was_active=was_active)
        return True

    async def reject_request(self, rid, staff_id, note):
        r = self.requests[rid]
        if r["status"] != "pending":
            return False
        r.update(status="rejected", staff_note=note)
        return True

    async def latest_request_for_account(self, account_id):
        rows = [r for r in self.requests.values() if r.get("account_id") == account_id]
        return dict(rows[-1]) if rows else None

    async def reactivate_account(self, account_id, was_active):
        a = self.accounts[account_id]
        if not a["deletion_requested_at"] or a["anonymized_at"]:
            return None
        a["deletion_requested_at"] = None
        a["is_active"] = True if was_active is None else was_active
        self.reactivated.append(account_id)
        return {"id": account_id, "is_active": a["is_active"]}

    async def cancel_requests_for_account(self, account_id, staff_id):
        for r in self.requests.values():
            if r.get("account_id") == account_id and r["status"] == "scheduled":
                r["status"] = "cancelled"


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def service(repo):
    return AccountDeletionService(FakeDb(), repository=repo)


@pytest.fixture(autouse=True)
def quiet_email():
    with patch.object(svc_module, "_send_code_email", AsyncMock()) as code_mail, patch.object(
        svc_module, "_send_scheduled_email", AsyncMock()
    ):
        yield code_mail


def _code(exc: pytest.ExceptionInfo) -> str:
    return exc.value.detail["code"]


# ---------------------------------------------------------------- request


async def test_request_emails_code_to_verified_email(service, repo, quiet_email):
    a = repo.add_account()
    result = await service.request_deletion(a["id"])
    assert result["method"] == "email_otp"
    assert result["email"] == "j***@example.com"
    sent_code = quiet_email.await_args.args[1]
    assert len(sent_code) == 6 and repo.tokens[-1]["_code"] == sent_code


async def test_request_without_verified_email_falls_back_to_password(service, repo, quiet_email):
    a = repo.add_account(is_verified=False, password_hash="hash")
    result = await service.request_deletion(a["id"])
    assert result["method"] == "password"
    assert repo.tokens[-1]["otp"] is None
    quiet_email.assert_not_awaited()


async def test_request_rate_limited(service, repo):
    a = repo.add_account()
    for _ in range(5):
        await service.request_deletion(a["id"])
    with pytest.raises(HTTPException) as exc:
        await service.request_deletion(a["id"])
    assert exc.value.status_code == 429


async def test_status_reports_method(service, repo):
    a = repo.add_account(email=None, is_verified=False, password_hash=None)
    status = await service.get_status(a["id"])
    assert status["method"] == "confirm_text" and status["pending"] is False


# ---------------------------------------------------------------- confirm


async def test_wrong_code_counts_attempts_then_locks(service, repo):
    a = repo.add_account()
    await service.request_deletion(a["id"])
    real = repo.tokens[-1]["_code"]
    wrong = "000000" if real != "000000" else "111111"
    for i in range(MAX_ATTEMPTS - 1):
        with pytest.raises(HTTPException) as exc:
            await service.confirm_deletion(a["id"], {"code": wrong})
        assert _code(exc) == "INVALID_CODE"
    with pytest.raises(HTTPException) as exc:
        await service.confirm_deletion(a["id"], {"code": wrong})
    assert _code(exc) == "TOO_MANY_ATTEMPTS"
    # the token is burned: even the right code no longer works
    with pytest.raises(HTTPException) as exc:
        await service.confirm_deletion(a["id"], {"code": real})
    assert _code(exc) == "REQUEST_EXPIRED"
    assert repo.accounts[a["id"]]["is_active"] is True


async def test_confirm_without_request_fails(service, repo):
    a = repo.add_account()
    with pytest.raises(HTTPException) as exc:
        await service.confirm_deletion(a["id"], {"code": "123456"})
    assert _code(exc) == "REQUEST_EXPIRED"


async def test_correct_code_deactivates_and_signs_out(service, repo):
    a = repo.add_account()
    await service.request_deletion(a["id"])
    result = await service.confirm_deletion(a["id"], {"code": repo.tokens[-1]["_code"], "reason": "moving"})
    acc = repo.accounts[a["id"]]
    assert acc["is_active"] is False and acc["deletion_requested_at"] is not None
    assert repo.signed_out == [a["id"]]
    assert result["signed_out"] is True
    after = datetime.fromisoformat(result["anonymise_after"])
    assert after - acc["deletion_requested_at"] == timedelta(days=RETENTION_DAYS)
    (req,) = repo.requests.values()
    assert req["source"] == "app" and req["status"] == "scheduled" and req["was_active"] is True
    # A second confirm can't run twice
    with pytest.raises(HTTPException) as exc:
        await service.confirm_deletion(a["id"], {"code": "x"})
    assert exc.value.status_code == 409


async def test_password_confirmation(service, repo):
    a = repo.add_account(is_verified=False, password_hash="hash")
    await service.request_deletion(a["id"])
    with patch.object(svc_module, "_verify_password", lambda plain, h: plain == "right"):
        with pytest.raises(HTTPException) as exc:
            await service.confirm_deletion(a["id"], {"password": "wrong"})
        assert _code(exc) == "INVALID_PASSWORD"
        assert repo.tokens[-1]["attempts"] == 1
        await service.confirm_deletion(a["id"], {"password": "right"})
    assert repo.accounts[a["id"]]["is_active"] is False


async def test_confirm_text_for_accounts_without_email_or_password(service, repo):
    a = repo.add_account(email=None, is_verified=False, password_hash=None)
    await service.request_deletion(a["id"])
    with pytest.raises(HTTPException):
        await service.confirm_deletion(a["id"], {"confirm": "yes"})
    await service.confirm_deletion(a["id"], {"confirm": "delete"})
    assert repo.accounts[a["id"]]["deletion_requested_at"] is not None


# -------------------------------------------------------------- staff undo


async def test_staff_cancel_restores_account(service, repo):
    a = repo.add_account()
    await service.request_deletion(a["id"])
    await service.confirm_deletion(a["id"], {"code": repo.tokens[-1]["_code"]})
    status = await service.cancel_deletion(a["id"], "staff-1")
    assert status["pending"] is False and status["is_active"] is True
    assert list(repo.requests.values())[0]["status"] == "cancelled"
    with pytest.raises(HTTPException) as exc:
        await service.cancel_deletion(a["id"], "staff-1")
    assert _code(exc) == "NOT_PENDING"


async def test_cancel_lists_follow_up_from_recorded_deactivation_changes(service, repo):
    a = repo.add_account()
    repo.subscription_codes = ["SUB_1"]
    with patch.object(
        svc_module, "_disable_paystack_subscriptions",
        AsyncMock(return_value={"cancelled": ["SUB_1"], "failed": []}),
    ):
        await service.schedule_deletion(await repo.get_account(a["id"]), source="app")
    (row,) = repo.requests.values()
    assert row["deactivation_changes"]["booking_reminders_cleared"] == 3
    assert row["deactivation_changes"]["paystack"] == {"cancelled": ["SUB_1"], "failed": []}

    result = await service.cancel_deletion(a["id"], "staff-1")
    follow_up = result["follow_up"]
    assert follow_up[0] == "Paystack subscription was cancelled -- the member must renew manually."
    assert any("Auto-renewal was turned off on Gold" in item for item in follow_up)
    assert any(item.startswith("3 booking reminders were cleared") for item in follow_up)
    assert any("signed out on all devices" in item for item in follow_up)
    # The cancelled request keeps the list for the admin requests view.
    assert service._shape_request(repo.requests[row["id"]])["follow_up"] == follow_up


async def test_cancel_follow_up_empty_when_deactivation_changed_nothing(service, repo):
    repo.sign_out_changes = {"sessions_revoked": 0, "devices_signed_out": 0,
                             "booking_reminders_cleared": 0, "auto_renewal_turned_off": []}
    a = repo.add_account()
    await service.schedule_deletion(await repo.get_account(a["id"]), source="app")
    assert (await service.cancel_deletion(a["id"], "staff-1"))["follow_up"] == []


async def test_cancel_follow_up_for_unrecorded_or_failed_paystack():
    from src.modules.account_deletion.service import follow_up_items
    assert "wasn't recorded" in follow_up_items(None)[0]
    items = follow_up_items({"paystack": {"cancelled": [], "failed": ["SUB_9"]}, "booking_reminders_cleared": 1})
    assert "SUB_9" in items[0] and "may still be active" in items[0]
    assert items[1].startswith("1 booking reminder was cleared")


async def test_processed_web_ticket_records_changes_on_that_ticket(service, repo):
    a = repo.add_account()
    await service.create_public_request({"name": "Jo", "email": "jo@example.com"}, "ip")
    rid = next(iter(repo.requests))
    await service.process_request(rid, {"account_id": a["id"]}, {"sub": "s1", "account_type": "staff"})
    assert repo.requests[rid]["deactivation_changes"]["sessions_revoked"] == 2


async def test_cancel_refused_after_anonymisation(service, repo):
    a = repo.add_account(deletion_requested_at=datetime.now(timezone.utc), anonymized_at=datetime.now(timezone.utc))
    with pytest.raises(HTTPException) as exc:
        await service.cancel_deletion(a["id"], "staff-1")
    assert _code(exc) == "ALREADY_ANONYMISED"


async def test_cancel_keeps_previously_inactive_account_inactive(service, repo):
    a = repo.add_account(is_active=False)
    await service.schedule_deletion(await repo.get_account(a["id"]), source="app")
    await service.cancel_deletion(a["id"], "staff-1")
    assert repo.accounts[a["id"]]["is_active"] is False


# ---------------------------------------------------------- public tickets


async def test_public_request_creates_pending_ticket_only(service, repo):
    a = repo.add_account()
    result = await service.create_public_request(
        {"name": "Jo Ade", "email": "JO@example.com", "reason": "no longer a member"}, "1.2.3.4"
    )
    assert result == {"received": True}
    (ticket,) = repo.requests.values()
    assert ticket["status"] == "pending" and ticket["source"] == "web_form"
    assert ticket["requester_email"] == "jo@example.com"
    # nothing deleted yet
    assert repo.accounts[a["id"]]["is_active"] is True and not repo.signed_out
    listed = await service.list_requests("pending")
    assert listed[0]["matches"][0]["id"] == a["id"]


async def test_public_request_validation_and_rate_limit(service, repo):
    with pytest.raises(HTTPException) as exc:
        await service.create_public_request({"email": "a@b.co"}, "ip")
    assert _code(exc) == "NAME_REQUIRED"
    with pytest.raises(HTTPException) as exc:
        await service.create_public_request({"name": "X"}, "ip")
    assert _code(exc) == "CONTACT_REQUIRED"
    for _ in range(5):
        await service.create_public_request({"name": "X", "tybid": "JO/001"}, "ip")
    with pytest.raises(HTTPException) as exc:
        await service.create_public_request({"name": "X", "tybid": "JO/001"}, "ip")
    assert exc.value.status_code == 429


async def test_staff_process_runs_same_deletion_path(service, repo):
    a = repo.add_account()
    await service.create_public_request({"name": "Jo", "email": "jo@example.com"}, "ip")
    rid = next(iter(repo.requests))
    with pytest.raises(HTTPException) as exc:
        await service.process_request(rid, {}, {"sub": "s1", "account_type": "staff"})
    assert _code(exc) == "ACCOUNT_REQUIRED"
    await service.process_request(rid, {"account_id": a["id"]}, {"sub": "s1", "account_type": "staff"})
    assert repo.requests[rid]["status"] == "scheduled"
    assert repo.accounts[a["id"]]["is_active"] is False and repo.signed_out == [a["id"]]
    with pytest.raises(HTTPException) as exc:
        await service.process_request(rid, {"account_id": a["id"]}, {"sub": "s1", "account_type": "staff"})
    assert _code(exc) == "NOT_PENDING"


async def test_staff_cannot_delete_staff_account(service, repo):
    target = repo.add_account(account_type="staff")
    await service.create_public_request({"name": "Jo", "email": "jo@example.com"}, "ip")
    rid = next(iter(repo.requests))
    with pytest.raises(HTTPException) as exc:
        await service.process_request(rid, {"account_id": target["id"]}, {"sub": "s1", "account_type": "staff"})
    assert exc.value.status_code == 403


async def test_reject_needs_note(service, repo):
    await service.create_public_request({"name": "Jo", "email": "jo@example.com"}, "ip")
    rid = next(iter(repo.requests))
    with pytest.raises(HTTPException):
        await service.reject_request(rid, {}, "s1")
    result = await service.reject_request(rid, {"note": "Could not verify"}, "s1")
    assert result["status"] == "rejected"


# ------------------------------------------------------- repository SQL


async def test_deactivation_sql_revokes_sessions_and_tokens():
    db = FakeDb()
    repo = AccountDeletionRepository(db)
    await repo.deactivate_account("a1")
    await repo.sign_out_everywhere("a1")
    sql = db.sql()
    assert "SET is_active = false, deletion_requested_at = CURRENT_TIMESTAMP" in sql
    assert "UPDATE sessions SET status = 'revoked'" in sql
    assert "UPDATE device_tokens SET is_active = false" in sql
    assert "UPDATE booking_reminders SET status = 'cancelled'" in sql
    assert "UPDATE account_memberships SET auto_renewal = false" in sql


async def test_sign_out_everywhere_reports_what_it_changed():
    def handler(query, params):
        if "UPDATE account_memberships" in query:
            return [{"id": "m1", "plan_name": "Gold"}]
        if "UPDATE booking_reminders" in query:
            return [{"n": 4}]
        if "UPDATE sessions" in query:
            return [{"n": 2}]
        return [{"n": 0}]

    db = FakeDb(handler)
    changes = await AccountDeletionRepository(db).sign_out_everywhere("a1")
    assert changes == {
        "sessions_revoked": 2, "devices_signed_out": 0, "booking_reminders_cleared": 4,
        "auto_renewal_turned_off": [{"membership_id": "m1", "plan_name": "Gold"}],
    }
    await AccountDeletionRepository(db).record_deactivation_changes("r1", changes)
    assert db.queries[-1] == (
        "UPDATE account_deletion_requests SET deactivation_changes = $2::jsonb WHERE id = $1", ("r1", changes)
    )


async def test_anonymise_sql_tombstones_personal_data_and_keeps_records():
    db = FakeDb(lambda q, p: [{"id": "a1"}] if "UPDATE accounts" in q else [])
    assert await AccountDeletionRepository(db).anonymise_account("a1")
    sql = db.sql()
    assert "first_name = 'Deleted', last_name = 'user'" in sql
    for column in ("email = NULL", "phone_number = NULL", "username = NULL",
                   "profile_image_url = NULL", "address = NULL", "date_of_birth = NULL"):
        assert column in sql
    assert "anonymized_at IS NULL" in sql  # idempotent
    for kept in ("payments", "tee_time_bookings", "round_scores", "wallet_transactions"):
        assert f"DELETE FROM {kept}" not in sql


async def test_anonymise_noop_when_already_done():
    db = FakeDb(lambda q, p: [])
    assert await AccountDeletionRepository(db).anonymise_account("a1") is False
    assert len(db.queries) == 1


# ------------------------------------------------------------------ worker


async def test_worker_claimed_once_per_day_with_30_day_cutoff():
    now = datetime(2026, 10, 10, 9, 0, tzinfo=timezone.utc)
    claimed = set()

    def handler(query, params):
        if "INSERT INTO scheduled_job_runs" in query:
            key = (params[0], params[1])
            if key in claimed:
                return []
            claimed.add(key)
            return [{"job_name": params[0]}]
        if "FROM accounts" in query and "deletion_requested_at <= $1" in query:
            return [{"id": "a1"}, {"id": "a2"}]
        if query.strip().startswith("UPDATE accounts"):
            return [{"id": params[0]}]
        return []

    db = FakeDb(handler)
    first = await run_daily_anonymisation(db, date(2026, 10, 10), now)
    assert first == {"claimed": True, "anonymised": 2, "date": "2026-10-10"}
    (cutoff,) = [p[0] for q, p in db.queries if "deletion_requested_at <= $1" in q]
    assert cutoff == now - timedelta(days=30)

    before = len(db.queries)
    second = await run_daily_anonymisation(db, date(2026, 10, 10), now)
    assert second["claimed"] is False and second["anonymised"] == 0
    assert len(db.queries) == before + 1  # only the failed claim


async def test_worker_skips_accounts_inside_retention_window(repo):
    """Only accounts requested >= 30 days ago are passed to anonymise."""
    now = datetime(2026, 10, 10, tzinfo=timezone.utc)
    rows = {"old": now - timedelta(days=31), "new": now - timedelta(days=29)}

    def handler(query, params):
        if "deletion_requested_at <= $1" in query:
            return [{"id": k} for k, v in rows.items() if v <= params[0]]
        if query.strip().startswith("UPDATE accounts"):
            return [{"id": params[0]}]
        return []

    db = FakeDb(handler)
    assert await AccountDeletionService(db).anonymise_due(now) == 1
    anonymised = [p[0] for q, p in db.queries if q.strip().startswith("UPDATE accounts")]
    assert anonymised == ["old"]


async def test_disable_paystack_subscriptions_calls_paystack_for_each_code():
    from unittest.mock import AsyncMock, patch

    from src.modules.account_deletion.service import _disable_paystack_subscriptions

    with patch("src.services.payment.PaystackService.disable_subscription", new_callable=AsyncMock) as disable:
        disable.side_effect = [None, RuntimeError("paystack down")]
        await _disable_paystack_subscriptions(["SUB_1", "SUB_2"])  # a failure must not raise
    assert [c.args[0] for c in disable.await_args_list] == ["SUB_1", "SUB_2"]


async def test_paystack_disable_subscription_uses_email_token():
    from unittest.mock import AsyncMock

    from src.services.payment import PaystackService

    svc = PaystackService.__new__(PaystackService)
    svc.get_subscription = AsyncMock(return_value={"data": {"email_token": "tok123"}})
    svc.make_request = AsyncMock(return_value={"status": True})
    await svc.disable_subscription("SUB_9")
    svc.make_request.assert_awaited_once()
    assert svc.make_request.await_args.kwargs["payload"] == {"code": "SUB_9", "token": "tok123"}


async def test_anonymisation_deletes_stored_images_after_anonymising():
    from datetime import datetime, timezone
    from unittest.mock import AsyncMock, MagicMock, patch

    from src.modules.account_deletion.service import AccountDeletionService

    repo = MagicMock()
    repo.due_for_anonymisation = AsyncMock(return_value=["acc-1"])
    repo.stored_image_urls = AsyncMock(return_value=["https://cdn/x/a.jpg", "https://cdn/x/b.jpg"])
    repo.anonymise_account = AsyncMock(return_value=True)
    db = MagicMock()
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    db.transaction = MagicMock(return_value=tx)
    svc = AccountDeletionService(db, repository=repo)
    with patch("src.services.media.MediaService") as media_cls:
        done = await svc.anonymise_due(datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert done == 1
    removed = [c.args[0] for c in media_cls.return_value._remove_object_by_url.call_args_list]
    assert removed == ["https://cdn/x/a.jpg", "https://cdn/x/b.jpg"]


# ------------------------------------------- review fixes (items 1/2/7/9/13)


async def test_deletion_code_is_stored_hashed(service, repo, quiet_email):
    a = repo.add_account()
    await service.request_deletion(a["id"])
    code = quiet_email.await_args.args[1]
    token = repo.tokens[-1]
    assert token["otp"] is None and token["otp_hash"] and code not in token["otp_hash"]
    # A hash minted for another row id doesn't verify.
    token["otp_hash"] = hash_otp("account_deletion", str(uuid.uuid4()), code)
    with pytest.raises(HTTPException) as exc:
        await service.confirm_deletion(a["id"], {"code": code})
    assert _code(exc) == "INVALID_CODE"


async def test_create_token_sql_never_carries_the_plain_code():
    db = FakeDb()
    await AccountDeletionRepository(db).create_token("acc", "123456", "email_otp", datetime.now(timezone.utc))
    insert_sql, params = db.queries[-1]
    assert "otp_hash" in insert_sql and "123456" not in [str(p) for p in params]
    assert params[2] == hash_otp("account_deletion", params[0], "123456")


@pytest.mark.parametrize("bad", ["not-a-uuid", "1; DROP TABLE accounts", "123"])
async def test_process_request_rejects_non_uuid_account_id(service, repo, bad):
    await service.create_public_request({"name": "Jo", "email": "jo@example.com"}, "ip")
    rid = next(iter(repo.requests))
    repo.get_account = AsyncMock(side_effect=AssertionError("must not query"))
    with pytest.raises(HTTPException) as exc:
        await service.process_request(rid, {"account_id": bad}, {"sub": "s1", "account_type": "admin"})
    assert exc.value.status_code == 400 and _code(exc) == "ACCOUNT_INVALID"


async def test_anonymise_sql_scrubs_related_personal_data():
    db = FakeDb(lambda q, p: [{"id": "a1"}] if "UPDATE accounts" in q else [])
    assert await AccountDeletionRepository(db).anonymise_account("a1")
    sql = db.sql()
    assert "public_id = gen_random_uuid()" in sql
    assert "UPDATE membership_sync_requests" in sql and "tybid = '[deleted]'" in sql
    assert "UPDATE messages SET content = '[deleted]'" in sql
    assert "reason = NULL" in sql
    for table in ("club_news_rsvps", "club_news_push_caps", "club_news_event_reminders"):
        assert f"DELETE FROM {table} WHERE account_id = $1" in sql
    assert "UPDATE tee_time_booking_players SET guest_name = NULL, guest_email = NULL" in sql
    assert "UPDATE audit_logs" in sql
    # records are kept: nothing deletes payments, bookings or scores
    for kept in ("payments", "tee_time_bookings", "round_scores", "wallet_transactions", "audit_logs"):
        assert f"DELETE FROM {kept}" not in sql
    # the audit redaction runs after the anonymising UPDATE (whose own audit row it must cover)
    order = [q for q, _ in db.queries]
    first_update = next(i for i, q in enumerate(order) if q.strip().startswith("UPDATE accounts"))
    redact = next(i for i, q in enumerate(order) if "UPDATE audit_logs" in q)
    assert redact > first_update and redact == len(order) - 1


async def test_payment_json_scrub_keeps_amounts_and_references():
    from src.modules.account_deletion.repository import _scrub_json

    meta = {"account_id": "a1", "email": "jo@x.com", "customer_email": "jo@x.com", "amount": 5000,
            "booking_reference": "TT123", "nested": {"payer_phone": "+234", "plan": "Gold"}}
    resp = {"reference": "PSK_1", "amount": 500000, "status": "success",
            "customer": {"id": 9, "email": "jo@x.com", "first_name": "Jo", "last_name": "A",
                         "phone": "+234", "customer_code": "CUS_1", "metadata": {"x": 1}},
            "authorization": {"last4": "4081", "bank": "TEST"}}
    m, r = _scrub_json(meta), _scrub_json(resp)
    assert m["email"] is None and m["customer_email"] is None and m["nested"]["payer_phone"] is None
    assert m["amount"] == 5000 and m["booking_reference"] == "TT123" and m["account_id"] == "a1"
    assert m["nested"]["plan"] == "Gold"
    c = r["customer"]
    assert c["email"] is None and c["first_name"] is None and c["phone"] is None and c["metadata"] is None
    assert c["customer_code"] == "CUS_1" and r["reference"] == "PSK_1" and r["amount"] == 500000


async def test_non_staff_member_listings_hide_deletion_pending_accounts():
    from src.modules.membership.repository import MembershipRepository

    db = Mock()
    db.select = AsyncMock(return_value=[])
    repo = MembershipRepository(db)
    with patch("src.modules.membership.repository.club_today", return_value=date(2026, 10, 10)):
        await repo.search_members("jo", 1, 20, match_tybid=False)  # public search
        public_sql = db.select.await_args_list[0].args[0]
        db.select.reset_mock()
        await repo.get_all_members_with_filters({"match_tybid": False})  # signed-in directory
        directory_sql = db.select.await_args_list[0].args[0]
        db.select.reset_mock()
        await repo.get_all_members_with_filters({"match_tybid": True})  # staff listing
        staff_sql = db.select.await_args_list[0].args[0]
    for sql in (public_sql, directory_sql):
        assert "a.is_active = true AND a.deletion_requested_at IS NULL" in sql
    assert "a.deletion_requested_at IS NULL" not in staff_sql


# ------------------------------------------- real Postgres: trigger + scrub

import os  # noqa: E402

PG_DSN = os.environ.get("ACCOUNT_DELETION_TEST_PG_DSN")


@pytest.fixture
async def pg_db():
    """Scratch database with the full schema (01 + functions + triggers).
    The schema is dropped and rebuilt, so point this at a throwaway DB."""
    if not PG_DSN:
        pytest.skip("set ACCOUNT_DELETION_TEST_PG_DSN to run the Postgres anonymisation tests")
    from pathlib import Path

    from src.core.database import Database

    schema_dir = Path(__file__).resolve().parents[3] / "schema"
    db = Database(database_url=PG_DSN)
    await db.initialize(retries=1, delay=1)
    async with db.pool.acquire() as conn:
        await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        for name in ("01-schema.sql", "03-functions.sql", "04-triggers.sql"):
            await conn.execute((schema_dir / name).read_text())
    yield db
    await db.close()


async def test_audit_trigger_never_stores_password_hash(pg_db):
    row = await pg_db.commit(
        "INSERT INTO accounts (first_name, last_name, email, password_hash) VALUES ('Jo', 'A', 'jo@x.com', 'argon-secret') RETURNING id"
    )
    await pg_db.commit("UPDATE accounts SET password_hash = 'argon-new', first_name = 'Joe' WHERE id = $1", (row["id"],))
    logs = await pg_db.select("SELECT old_data, new_data FROM audit_logs WHERE record_id = $1", (row["id"],))
    assert len(logs) == 1
    blob = str(logs[0]["old_data"]) + str(logs[0]["new_data"])
    assert "argon" not in blob and "password_hash" not in blob
    assert logs[0]["new_data"]["password_changed"] is True and logs[0]["new_data"]["first_name"] == "Joe"


async def test_anonymisation_scrubs_everything_in_one_transaction(pg_db):
    async def one(sql, *params):
        return await pg_db.commit(sql + " RETURNING id", params)

    me = (await one(
        "INSERT INTO accounts (first_name, last_name, email, username, phone_number, tybid, password_hash, "
        "date_of_birth, address, membership_number) VALUES ('Jo', 'Ade', 'jo@x.com', 'joade', '+2348011112222', "
        "'JO/001', 'argon-secret', '1990-01-01', '{\"city\": \"Lagos\"}', 'TYB000000001')"
    ))["id"]
    other = (await one("INSERT INTO accounts (first_name, last_name, email) VALUES ('Ola', 'B', 'ola@x.com')"))["id"]
    old_public = (await pg_db.select("SELECT public_id FROM accounts WHERE id = $1", (me,)))[0]["public_id"]

    gw = (await one("INSERT INTO payment_gateways (name) VALUES ('paystack')"))["id"]
    pay = (await one(
        "INSERT INTO payments (reference, gateway_id, amount, metadata, gateway_response) VALUES ('REF1', $1, 5000, $2::jsonb, $3::jsonb)",
        gw, {"account_id": str(me), "email": "jo@x.com", "amount": 5000},
        {"reference": "REF1", "customer": {"email": "jo@x.com", "customer_code": "CUS_1"}},
    ))["id"]
    plan = (await one(
        "INSERT INTO membership_plans (plan_name, membership_type, duration_months, base_price, final_price) "
        "VALUES ('Gold', 'individual', 12, 100, 100)"
    ))["id"]
    am = (await one(
        "INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status, start_date, end_date, form_url) "
        "VALUES ($1, $2, 'TYB000000001', 'active', '2026-01-01', '2026-12-31', 'https://forms/jo-ade.pdf')",
        me, plan,
    ))["id"]
    await pg_db.commit("UPDATE account_memberships SET status = 'cancelled' WHERE id = $1", (am,))
    await pg_db.commit("UPDATE accounts SET first_name = 'Joanna' WHERE id = $1", (me,))
    await pg_db.commit(
        "INSERT INTO membership_sync_requests (requester_account_id, target_account_id, tybid, requester_email) VALUES ($1, $2, 'OL/009', 'jo@x.com')",
        (me, other),
    )
    conv = (await one("INSERT INTO conversations (created_by) VALUES ($1)", me))["id"]
    await pg_db.commit("INSERT INTO messages (conversation_id, sender_id, content) VALUES ($1, $2, 'my number is 0801')", (conv, me))
    await pg_db.commit("INSERT INTO messages (conversation_id, sender_id, content) VALUES ($1, $2, 'hi Jo')", (conv, other))
    news = (await one("INSERT INTO club_news (title, post_type, status) VALUES ('Quiz', 'event', 'published')"))["id"]
    await pg_db.commit("INSERT INTO club_news_rsvps (news_id, account_id) VALUES ($1, $2)", (news, me))
    await pg_db.commit("INSERT INTO club_news_push_caps (account_id, last_push_at) VALUES ($1, now())", (me,))
    await pg_db.commit(
        "INSERT INTO club_news_event_reminders (news_id, account_id, kind, event_start) VALUES ($1, $2, '24h', now())", (news, me)
    )
    tee = (await one(
        "INSERT INTO tee_times (tee_date, tee_time, time_slot, member_base_price, non_member_base_price) "
        "VALUES ('2026-10-20', '08:00', 'morning', 100, 150)"
    ))["id"]
    booking = (await one(
        "INSERT INTO tee_time_bookings (tee_time_id, account_id, booking_reference, players_count, total_price, payment_id) "
        "VALUES ($1, $2, 'BK1', 2, 100, $3)", tee, me, pay,
    ))["id"]
    await pg_db.commit(
        "INSERT INTO tee_time_booking_players (booking_id, guest_name, guest_email, position) VALUES ($1, 'Guest Friend', 'friend@x.com', 2)",
        (booking,),
    )
    await pg_db.commit(
        "INSERT INTO account_deletion_requests (account_id, source, status, reason) VALUES ($1, 'app', 'scheduled', 'I am moving to Abuja')",
        (me,),
    )
    await pg_db.commit("UPDATE accounts SET deletion_requested_at = now() - interval '31 days', is_active = false WHERE id = $1", (me,))

    service = AccountDeletionService(pg_db)
    assert await service.anonymise_due() == 1

    acc = (await pg_db.select("SELECT * FROM accounts WHERE id = $1", (me,)))[0]
    assert acc["email"] is None and acc["tybid"] is None and acc["anonymized_at"] is not None
    assert acc["public_id"] != old_public and acc["membership_number"] == "TYB000000001"

    sync = (await pg_db.select("SELECT requester_email, tybid FROM membership_sync_requests"))[0]
    assert sync["requester_email"] is None and sync["tybid"] == "[deleted]"
    msgs = {r["sender_id"]: r["content"] for r in await pg_db.select("SELECT sender_id, content FROM messages")}
    assert msgs[me] == "[deleted]" and msgs[other] == "hi Jo"
    for table in ("club_news_rsvps", "club_news_push_caps", "club_news_event_reminders"):
        assert not await pg_db.select(f"SELECT 1 FROM {table} WHERE account_id = $1", (me,))
    player = (await pg_db.select("SELECT guest_name, guest_email FROM tee_time_booking_players"))[0]
    assert player["guest_name"] is None and player["guest_email"] is None
    p = (await pg_db.select("SELECT amount, reference, metadata, gateway_response FROM payments WHERE id = $1", (pay,)))[0]
    assert p["metadata"]["email"] is None and p["metadata"]["amount"] == 5000 and p["reference"] == "REF1"
    assert p["gateway_response"]["customer"]["email"] is None
    assert p["gateway_response"]["customer"]["customer_code"] == "CUS_1"
    req = (await pg_db.select("SELECT reason, status FROM account_deletion_requests WHERE account_id = $1", (me,)))[0]
    assert req["reason"] is None and req["status"] == "completed"

    # Audit trail: rows kept (incl. the anonymising update's own row), PII redacted.
    logs = await pg_db.select(
        "SELECT table_name, old_data, new_data FROM audit_logs WHERE record_id = ANY($1::uuid[]) ORDER BY changed_at",
        ([me, am],),
    )
    assert {r["table_name"] for r in logs} == {"accounts", "account_memberships"}
    assert len([r for r in logs if r["table_name"] == "accounts"]) >= 3
    blob = " ".join(str(r["old_data"]) + str(r["new_data"]) for r in logs)
    for secret in ("Jo", "Ade", "jo@x.com", "joade", "2348011112222", "JO/001", "argon", "1990", "Lagos",
                   str(old_public), "jo-ade.pdf"):
        assert secret not in blob, secret
    assert "TYB000000001" in blob  # club record kept
    # The other person's audit rows are untouched.
    await pg_db.commit("UPDATE accounts SET last_name = 'Bello' WHERE id = $1", (other,))
    theirs = await pg_db.select("SELECT new_data FROM audit_logs WHERE record_id = $1", (other,))
    assert theirs[-1]["new_data"]["first_name"] == "Ola"


async def test_deletion_records_changes_and_undo_lists_follow_up(pg_db):
    async def one(sql, *params):
        return await pg_db.commit(sql + " RETURNING id", params)

    me = (await one("INSERT INTO accounts (first_name, last_name, email) VALUES ('Jo', 'Ade', 'jo@x.com')"))["id"]
    await pg_db.commit(
        "INSERT INTO sessions (account_id, refresh_token_hash, expires_at) VALUES ($1, 'h', now() + interval '1 day')", (me,)
    )
    for _ in range(2):
        await pg_db.commit("INSERT INTO booking_reminders (account_id, remind_at) VALUES ($1, now() + interval '1 day')", (me,))
    plan = (await one(
        "INSERT INTO membership_plans (plan_name, membership_type, duration_months, base_price, final_price) "
        "VALUES ('Gold', 'individual', 12, 100, 100)"
    ))["id"]
    await pg_db.commit(
        "INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status, start_date, end_date, auto_renewal) "
        "VALUES ($1, $2, 'TYB1', 'active', '2026-01-01', '2026-12-31', true)",
        (me, plan),
    )
    service = AccountDeletionService(pg_db)
    with patch.object(svc_module, "_send_scheduled_email", AsyncMock()):
        await service.schedule_deletion(await service.repository.get_account(str(me)), source="app")
    req = (await pg_db.select("SELECT deactivation_changes FROM account_deletion_requests WHERE account_id = $1", (me,)))[0]
    changes = req["deactivation_changes"]
    changes = json.loads(changes) if isinstance(changes, str) else changes
    assert changes["sessions_revoked"] == 1 and changes["booking_reminders_cleared"] == 2
    assert changes["auto_renewal_turned_off"][0]["plan_name"] == "Gold"

    result = await service.cancel_deletion(str(me), str(me))
    assert result["is_active"] is True
    assert any("Auto-renewal was turned off on Gold" in item for item in result["follow_up"])
    assert any(item.startswith("2 booking reminders were cleared") for item in result["follow_up"])
