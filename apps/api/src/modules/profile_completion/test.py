"""Profile completion (email + first-time handicap) and desk-assisted contact
updates."""

import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

sys.modules.setdefault("src.services.sso", Mock())

from src.modules.authentication.identity import hash_otp  # noqa: E402
from src.modules.profile_completion.repository import ProfileCompletionRepository  # noqa: E402
from src.modules.profile_completion.service import ProfileCompletionService  # noqa: E402

pytestmark = pytest.mark.asyncio


class FakeRepo:
    def __init__(self):
        self.accounts = {}
        self.golfers = {}
        self.approved_requests = set()
        self.tokens = []
        self.audit = []
        self.activations = []

    def add_account(self, **over):
        account = {
            "id": str(uuid.uuid4()),
            "email": None,
            "is_verified": False,
            "account_type": "golfer",
            "is_guest": False,
            "first_name": "Jo",
            "last_name": "Ade",
            "phone_number": None,
            "tybid": "JO/001",
            "password_hash": None,
        }
        account.update(over)
        self.accounts[account["id"]] = account
        self.golfers[account["id"]] = {
            "handicap": 0.0,
            "handicap_confirmed_at": None,
            "handicap_source": None,
            "profile_prompt_snoozed_until": None,
        }
        return account

    async def get_completion_row(self, account_id):
        a = self.accounts.get(account_id)
        if not a:
            return None
        g = self.golfers.get(account_id, {})
        return {
            **a,
            **g,
            "has_approved_handicap_request": account_id in self.approved_requests,
        }

    async def snooze(self, account_id, until):
        self.golfers[account_id]["profile_prompt_snoozed_until"] = until

    async def confirm_handicap(self, account_id, handicap, source):
        g = self.golfers[account_id]
        if g["handicap_confirmed_at"] or account_id in self.approved_requests:
            return False
        g.update(handicap=handicap, handicap_source=source,
                 handicap_confirmed_at=datetime.now(timezone.utc))
        return True

    async def get_account(self, account_id):
        a = self.accounts.get(account_id)
        return dict(a) if a else None

    async def email_owner(self, email, exclude_account_id):
        for a in self.accounts.values():
            if (a.get("email") or "").lower() == email.lower() and a["id"] != exclude_account_id:
                return a["id"]
        return None

    async def phone_owner(self, phone, exclude_account_id):
        for a in self.accounts.values():
            if a.get("phone_number") == phone and a["id"] != exclude_account_id:
                return a["id"]
        return None

    async def count_recent_email_codes(self, account_id, window_minutes):
        return sum(1 for t in self.tokens if t["account_id"] == account_id)

    async def create_email_code(self, account_id, code, email, expires_at):
        for t in self.tokens:
            if t["account_id"] == account_id:
                t["is_used"] = True
        token_id = str(uuid.uuid4())
        self.tokens.append({
            "id": token_id, "account_id": account_id, "otp": None,
            "otp_hash": hash_otp("email_change", token_id, code),
            "metadata": {"email": email}, "attempts": 0, "is_used": False,
            "expires_at": expires_at,
        })

    async def record_email_probe(self, account_id):
        self.tokens.append({
            "id": str(uuid.uuid4()), "account_id": account_id, "otp": None, "otp_hash": None,
            "metadata": {"probe": True}, "attempts": 0, "is_used": True,
            "expires_at": datetime.now(timezone.utc),
        })

    async def get_live_email_code(self, account_id):
        now = datetime.now(timezone.utc)
        live = [t for t in self.tokens if t["account_id"] == account_id
                and not t["is_used"] and t["expires_at"] > now]
        return dict(live[-1]) if live else None

    def _token(self, token_id):
        return next(t for t in self.tokens if t["id"] == token_id)

    async def record_email_code_attempt(self, token_id, max_attempts):
        t = self._token(token_id)
        t["attempts"] += 1
        if t["attempts"] >= max_attempts:
            t["is_used"] = True
        return t["attempts"]

    async def consume_code(self, token_id):
        t = self._token(token_id)
        if t["is_used"]:
            return False
        t["is_used"] = True
        return True

    async def update_contact(self, account_id, fields):
        self.accounts[account_id].update(fields)
        return dict(self.accounts[account_id])

    async def add_contact_audit(self, account_id, field, old, new, changed_by, reason):
        self.audit.append({"account_id": account_id, "field": field, "old_value": old,
                           "new_value": new, "changed_by": changed_by, "reason": reason})

    async def list_contact_audit(self, account_id, limit=100):
        return [r for r in self.audit if r["account_id"] == account_id]

    async def latest_activation(self, account_id):
        return None


@pytest.fixture
def svc(mock_db):
    service = ProfileCompletionService(mock_db)
    service.repository = FakeRepo()

    @asynccontextmanager
    async def tx():
        yield None

    mock_db.transaction = tx
    return service


@pytest.fixture
def sent():
    calls = []

    async def fake_send(recipient_email, recipient_name, template_variables):
        calls.append((recipient_email, template_variables["otp"]))

    with patch(
        "src.modules.profile_completion.service.sender.send_email_verification",
        side_effect=fake_send,
    ):
        yield calls


# ------------------------------------------------------------------ status


async def test_status_for_imported_member(svc):
    a = svc.repository.add_account()
    status = await svc.get_status(a["id"])
    assert status["applicable"] is True
    assert status["needs_email"] is True
    assert status["needs_handicap"] is True
    assert status["snoozed_until"] is None


async def test_status_unverified_email_still_needs_email(svc):
    a = svc.repository.add_account(email="jo@x.com", is_verified=False)
    assert (await svc.get_status(a["id"]))["needs_email"] is True
    svc.repository.accounts[a["id"]]["is_verified"] = True
    assert (await svc.get_status(a["id"]))["needs_email"] is False


async def test_status_not_applicable_to_staff(svc):
    a = svc.repository.add_account(account_type="staff")
    status = await svc.get_status(a["id"])
    assert status == {**status, "applicable": False, "needs_email": False, "needs_handicap": False}


async def test_status_approved_request_counts_as_confirmed(svc):
    a = svc.repository.add_account()
    svc.repository.approved_requests.add(a["id"])
    assert (await svc.get_status(a["id"]))["needs_handicap"] is False


async def test_snooze_hides_for_three_days(svc):
    a = svc.repository.add_account()
    status = await svc.snooze(a["id"])
    until = datetime.fromisoformat(status["snoozed_until"])
    assert timedelta(days=2, hours=23) < until - datetime.now(timezone.utc) <= timedelta(days=3)


async def test_expired_snooze_is_not_reported(svc):
    a = svc.repository.add_account()
    svc.repository.golfers[a["id"]]["profile_prompt_snoozed_until"] = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )
    assert (await svc.get_status(a["id"]))["snoozed_until"] is None


# ---------------------------------------------------------------- handicap


async def test_handicap_self_declared(svc):
    a = svc.repository.add_account()
    status = await svc.confirm_handicap(a["id"], {"handicap": "12.34"})
    g = svc.repository.golfers[a["id"]]
    assert g["handicap"] == 12.3 and g["handicap_source"] == "self_declared"
    assert status["needs_handicap"] is False


async def test_handicap_beginner_defaults_to_54(svc):
    a = svc.repository.add_account()
    await svc.confirm_handicap(a["id"], {"beginner": True})
    g = svc.repository.golfers[a["id"]]
    assert g["handicap"] == 54.0 and g["handicap_source"] == "beginner_default"


@pytest.mark.parametrize("value", [-10.1, 54.1, "abc", None, float("nan")])
async def test_handicap_out_of_range_or_invalid(svc, value):
    a = svc.repository.add_account()
    with pytest.raises(HTTPException) as exc:
        await svc.confirm_handicap(a["id"], {"handicap": value})
    assert exc.value.status_code == 400


@pytest.mark.parametrize("value", [-10, 0, 54])
async def test_handicap_bounds_inclusive(svc, value):
    a = svc.repository.add_account()
    await svc.confirm_handicap(a["id"], {"handicap": value})
    assert svc.repository.golfers[a["id"]]["handicap"] == float(value)


async def test_handicap_second_confirmation_points_to_request_flow(svc):
    a = svc.repository.add_account()
    await svc.confirm_handicap(a["id"], {"handicap": 10})
    with pytest.raises(HTTPException) as exc:
        await svc.confirm_handicap(a["id"], {"handicap": 5})
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "HANDICAP_ALREADY_CONFIRMED"
    assert svc.repository.golfers[a["id"]]["handicap"] == 10.0


async def test_handicap_only_for_golfers(svc):
    a = svc.repository.add_account(account_type="staff")
    with pytest.raises(HTTPException) as exc:
        await svc.confirm_handicap(a["id"], {"handicap": 10})
    assert exc.value.status_code == 403


# ------------------------------------------------------------------- email


async def test_email_flow_saves_verified_email_and_audits(svc, sent):
    a = svc.repository.add_account()
    started = await svc.start_email(a["id"], "  Jo@Golfmail.ng ")
    assert started["email"] == "jo@golfmail.ng"
    assert sent[-1][0] == "jo@golfmail.ng"

    status = await svc.verify_email(a["id"], "jo@golfmail.ng", sent[-1][1])
    assert status["needs_email"] is False
    stored = svc.repository.accounts[a["id"]]
    assert stored["email"] == "jo@golfmail.ng" and stored["is_verified"] is True
    assert svc.repository.audit[-1]["field"] == "email"
    assert svc.repository.audit[-1]["new_value"] == "jo@golfmail.ng"


async def test_email_in_use_does_not_reveal_owner(svc, sent):
    other = svc.repository.add_account(email="taken@x.com", first_name="Secret")
    a = svc.repository.add_account()
    with pytest.raises(HTTPException) as exc:
        await svc.start_email(a["id"], "TAKEN@x.com")
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "EMAIL_IN_USE"
    assert other["id"] not in str(exc.value.detail)
    assert "Secret" not in str(exc.value.detail)
    assert sent == []


async def test_email_taken_between_start_and_verify(svc, sent):
    a = svc.repository.add_account()
    await svc.start_email(a["id"], "race@x.com")
    svc.repository.add_account(email="race@x.com")
    with pytest.raises(HTTPException) as exc:
        await svc.verify_email(a["id"], "race@x.com", sent[-1][1])
    assert exc.value.detail["code"] == "EMAIL_IN_USE"
    assert svc.repository.accounts[a["id"]]["email"] is None


async def test_email_code_for_a_different_address_is_rejected(svc, sent):
    a = svc.repository.add_account()
    await svc.start_email(a["id"], "first@x.com")
    with pytest.raises(HTTPException) as exc:
        await svc.verify_email(a["id"], "second@x.com", sent[-1][1])
    assert exc.value.detail["code"] == "INVALID_CODE"


async def test_email_code_attempts_are_limited(svc, sent):
    a = svc.repository.add_account()
    await svc.start_email(a["id"], "jo@x.com")
    real = sent[-1][1]
    wrong = "000000" if real != "000000" else "111111"
    for _ in range(4):
        with pytest.raises(HTTPException) as exc:
            await svc.verify_email(a["id"], "jo@x.com", wrong)
        assert exc.value.detail["code"] == "INVALID_CODE"
    with pytest.raises(HTTPException) as exc:
        await svc.verify_email(a["id"], "jo@x.com", wrong)
    assert exc.value.detail["code"] == "TOO_MANY_ATTEMPTS"
    with pytest.raises(HTTPException):
        await svc.verify_email(a["id"], "jo@x.com", real)


async def test_email_code_expires(svc, sent):
    a = svc.repository.add_account()
    await svc.start_email(a["id"], "jo@x.com")
    svc.repository.tokens[-1]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    with pytest.raises(HTTPException) as exc:
        await svc.verify_email(a["id"], "jo@x.com", sent[-1][1])
    assert exc.value.detail["code"] == "INVALID_CODE"


async def test_email_start_rate_limited(svc, sent):
    a = svc.repository.add_account()
    for _ in range(5):
        await svc.start_email(a["id"], "jo@x.com")
    with pytest.raises(HTTPException) as exc:
        await svc.start_email(a["id"], "jo@x.com")
    assert exc.value.status_code == 429


async def test_email_invalid_format(svc, sent):
    a = svc.repository.add_account()
    with pytest.raises(HTTPException) as exc:
        await svc.start_email(a["id"], "not-an-email")
    assert exc.value.detail["code"] == "EMAIL_INVALID"


async def test_own_verified_email_short_circuits(svc, sent):
    a = svc.repository.add_account(email="jo@x.com", is_verified=True)
    result = await svc.start_email(a["id"], "JO@x.com")
    assert result["already_verified"] is True
    assert sent == []


# ------------------------------------------------------------ staff/desk


async def test_staff_contact_update_requires_reason(svc):
    a = svc.repository.add_account()
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff("staff-1", a["id"], {"email": "jo@x.com"})
    assert exc.value.detail["code"] == "REASON_REQUIRED"


async def test_staff_contact_update_audits_and_sends_activation(svc):
    a = svc.repository.add_account(phone_number="+2348000000000")
    staff_id = str(uuid.uuid4())
    issue = AsyncMock(return_value={"sent": True, "masked_destination": "j***@x.com", "reason": None})
    with patch("src.modules.authentication.manager.AuthenticationManager") as manager_cls:
        manager_cls.return_value.activation.issue_for_account = issue
        result = await svc.update_contact_by_staff(
            staff_id, a["id"],
            {"email": "Jo@X.com", "phone_number": "+234 801 111 2222", "reason": "Member at desk with ID"},
        )

    stored = svc.repository.accounts[a["id"]]
    assert stored["email"] == "jo@x.com" and stored["is_verified"] is False
    assert stored["phone_number"] == "+2348011112222"
    fields = {r["field"]: r for r in svc.repository.audit}
    assert fields["email"]["old_value"] is None and fields["email"]["new_value"] == "jo@x.com"
    assert fields["phone_number"]["old_value"] == "+2348000000000"
    assert all(r["changed_by"] == staff_id and r["reason"] == "Member at desk with ID" for r in svc.repository.audit)
    assert result["changed_fields"] == ["email", "phone_number"]
    assert result["activation"]["sent"] is True
    issue.assert_awaited_once()


async def test_staff_contact_update_email_in_use(svc):
    svc.repository.add_account(email="taken@x.com")
    a = svc.repository.add_account()
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff("s", a["id"], {"email": "taken@x.com", "reason": "desk"})
    assert exc.value.detail["code"] == "EMAIL_IN_USE"
    assert svc.repository.audit == []


async def test_staff_contact_update_without_changes(svc):
    a = svc.repository.add_account(email="jo@x.com")
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff("s", a["id"], {"email": "jo@x.com", "reason": "desk"})
    assert exc.value.detail["code"] == "NO_CHANGES"


async def test_staff_can_mark_email_verified(svc):
    a = svc.repository.add_account(email="salisu@aol.com", is_verified=False)
    staff_id = str(uuid.uuid4())
    await svc.update_contact_by_staff(
        staff_id, a["id"],
        {"mark_email_verified": True, "send_activation": False, "reason": "Confirmed by phone, code email not arriving"},
    )
    assert svc.repository.accounts[a["id"]]["is_verified"] is True
    assert [(r["field"], r["old_value"], r["new_value"]) for r in svc.repository.audit] == [("email_verified", "no", "yes")]

    # Already verified: nothing to do.
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff("s", a["id"], {"mark_email_verified": True, "send_activation": False, "reason": "desk"})
    assert exc.value.detail["code"] == "NO_CHANGES"


async def test_staff_cannot_verify_without_an_email(svc):
    a = svc.repository.add_account(phone_number="+2348000000000")
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff("s", a["id"], {"mark_email_verified": True, "reason": "desk"})
    assert exc.value.detail["code"] == "EMAIL_REQUIRED"


# ------------------------------------------------- review fixes (items 3/8/9)


async def test_email_in_use_probes_count_against_rate_limit(svc, sent):
    svc.repository.add_account(email="taken@x.com")
    a = svc.repository.add_account()
    for _ in range(5):
        with pytest.raises(HTTPException) as exc:
            await svc.start_email(a["id"], "taken@x.com")
        assert exc.value.detail["code"] == "EMAIL_IN_USE"
    # The 6th probe (or a real request) is rate limited before the lookup.
    for email in ("taken@x.com", "free@x.com"):
        with pytest.raises(HTTPException) as exc:
            await svc.start_email(a["id"], email)
        assert exc.value.status_code == 429
    assert sent == []


async def test_email_change_code_is_stored_hashed(svc, sent):
    a = svc.repository.add_account()
    await svc.start_email(a["id"], "jo@x.com")
    code = sent[-1][1]
    token = svc.repository.tokens[-1]
    assert token["otp"] is None and code not in str(token)
    # The stored hash for one row doesn't verify against another row's id.
    token["otp_hash"] = hash_otp("email_change", str(uuid.uuid4()), code)
    with pytest.raises(HTTPException) as exc:
        await svc.verify_email(a["id"], "jo@x.com", code)
    assert exc.value.detail["code"] == "INVALID_CODE"


async def test_repository_never_writes_plain_email_code():
    db = Mock()
    db.commit = AsyncMock()
    await ProfileCompletionRepository(db).create_email_code(
        "acc", "123456", "jo@x.com", datetime.now(timezone.utc)
    )
    sql, params = db.commit.await_args.args
    assert "otp_hash" in sql and "123456" not in [str(p) for p in params]
    token_id = params[0]
    assert params[2] == hash_otp("email_change", token_id, "123456")


@pytest.mark.parametrize("target_type", ["admin", "staff", "dev", "starter", "marshal"])
async def test_only_admin_changes_staff_contacts(svc, target_type):
    target = svc.repository.add_account(account_type=target_type, email="old@x.com")
    with pytest.raises(HTTPException) as exc:
        await svc.update_contact_by_staff(
            "s", target["id"], {"email": "new@x.com", "reason": "desk", "send_activation": False},
            staff_account_type="staff",
        )
    assert exc.value.status_code == 403
    assert svc.repository.accounts[target["id"]]["email"] == "old@x.com"
    with patch("src.modules.profile_completion.service.sender.send_notification_email", AsyncMock()):
        result = await svc.update_contact_by_staff(
            "a", target["id"], {"email": "new@x.com", "reason": "desk", "send_activation": False},
            staff_account_type="admin",
        )
    assert result["changed_fields"] == ["email"]


async def test_staff_may_change_golfer_contacts(svc):
    a = svc.repository.add_account(email="old@x.com")
    with patch("src.modules.profile_completion.service.sender.send_notification_email", AsyncMock()):
        result = await svc.update_contact_by_staff(
            "s", a["id"], {"email": "new@x.com", "reason": "desk", "send_activation": False},
            staff_account_type="staff",
        )
    assert result["changed_fields"] == ["email"]


async def test_staff_email_change_notifies_old_address(svc):
    a = svc.repository.add_account(email="old@x.com", is_verified=True)
    notify = AsyncMock(side_effect=RuntimeError("smtp down"))  # best effort
    with patch("src.modules.profile_completion.service.sender.send_notification_email", notify):
        await svc.update_contact_by_staff(
            "s", a["id"], {"email": "new@x.com", "reason": "desk", "send_activation": False},
            staff_account_type="staff",
        )
    kwargs = notify.await_args.kwargs
    assert kwargs["recipient_email"] == "old@x.com"
    assert "n***@x.com" in kwargs["message"] and "new@x.com" not in kwargs["message"]
    stored = svc.repository.accounts[a["id"]]
    assert stored["email"] == "new@x.com" and stored["is_verified"] is False


async def test_staff_router_passes_caller_role():
    from src.modules.profile_completion import router as R

    request = Mock()
    request.state.current_user = {"sub": str(uuid.uuid4()), "account_type": "staff"}
    request.json = AsyncMock(return_value={"email": "x@y.com", "reason": "desk"})
    target = str(uuid.uuid4())
    with patch.object(R, "ProfileCompletionService") as cls:
        cls.return_value.update_contact_by_staff = AsyncMock(return_value={})
        await R.update_account_contact(target, request, db=Mock())
    assert cls.return_value.update_contact_by_staff.await_args.kwargs["staff_account_type"] == "staff"


async def test_status_reports_missing_gender(svc):
    a = svc.repository.add_account(email="jo@x.com", is_verified=True, gender=None)
    status = await svc.get_status(a["id"])
    assert status["needs_gender"] is True
    assert "gender" in status["missing"]
    svc.repository.accounts[a["id"]]["gender"] = "female"
    status = await svc.get_status(a["id"])
    assert status["needs_gender"] is False
    assert status["gender"] == "female"
    assert "gender" not in status["missing"]


async def test_only_admin_issues_desk_code_for_staff_accounts(svc):
    target = svc.repository.add_account(account_type="starter")
    with pytest.raises(HTTPException) as exc:
        await svc.issue_desk_code("s", target["id"], staff_account_type="staff")
    assert exc.value.status_code == 403


async def test_starter_may_issue_desk_codes_but_not_edit_contacts():
    from types import SimpleNamespace
    from src.modules.profile_completion.router import _staff_id

    acc = str(uuid.uuid4())
    req = SimpleNamespace(method="POST", state=SimpleNamespace(current_user={"sub": "st", "account_type": "starter"}))
    assert _staff_id(req, acc, allow_starter=True) == "st"
    with pytest.raises(HTTPException) as exc:
        _staff_id(req, acc)
    assert exc.value.status_code == 403
