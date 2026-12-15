"""Support requests: validation, ownership, limits, status transitions,
notifications, public config contact fields and list envelopes."""

import json
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

sys.modules.setdefault("src.services.sso", Mock())

from src.modules.notification_center.templates import category_for_type  # noqa: E402
from src.modules.support import service as svc_module  # noqa: E402
from src.modules.support.service import (  # noqa: E402
    MAX_OPEN,
    MAX_PER_DAY,
    SupportService,
    generate_reference,
)
from src.services.settings_service import (  # noqa: E402
    SettingsValidationError,
    _coerce_section,
)

pytestmark = pytest.mark.asyncio


class FakeDb:
    @asynccontextmanager
    async def transaction(self):
        yield None


class FakeRepo:
    def __init__(self):
        self.accounts = {}
        self.requests = {}
        self.messages = []
        self.bookings = {}
        self.payments = {}
        self.created_today = {}

    def add_account(self, **over):
        account = {
            "id": str(uuid.uuid4()), "first_name": "Jo", "last_name": "Ade",
            "email": "jo@example.com", "phone_number": "+2348012345678",
            "tybid": "JO/001", "account_type": "golfer", "is_active": True,
        }
        account.update(over)
        self.accounts[account["id"]] = account
        return account

    async def get_account(self, account_id):
        a = self.accounts.get(account_id)
        return dict(a) if a else None

    async def staff_account_ids(self):
        return [a["id"] for a in self.accounts.values() if a["account_type"] in ("admin", "staff")]

    async def booking_belongs_to(self, booking_id, account_id):
        return self.bookings.get(booking_id) == account_id

    async def payment_belongs_to(self, payment_id, account_id):
        return self.payments.get(payment_id) == account_id

    async def count_active(self, account_id):
        return sum(1 for r in self.requests.values()
                   if r["account_id"] == account_id and r["status"] in ("open", "in_progress"))

    async def count_created_since(self, account_id, hours):
        return self.created_today.get(account_id, 0) + sum(
            1 for r in self.requests.values() if r["account_id"] == account_id)

    async def insert_request(self, fields):
        rid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        self.requests[rid] = {
            "id": rid, "status": "open", "assigned_to": None, "resolved_at": None,
            "created_at": now, "updated_at": now, "last_message_at": now,
            "booking_id": None, "payment_id": None, **fields,
        }
        return rid

    async def get_request(self, request_id):
        r = self.requests.get(request_id)
        if not r:
            return None
        a = self.accounts[r["account_id"]]
        return {**r, "golfer_first_name": a["first_name"], "golfer_last_name": a["last_name"],
                "golfer_email": a["email"], "golfer_phone": a["phone_number"], "golfer_tybid": a["tybid"]}

    async def list_for_account(self, account_id):
        return [await self.get_request(r) for r, v in self.requests.items() if v["account_id"] == account_id]

    async def admin_list(self, status, category, q, page, page_size):
        rows = [await self.get_request(r) for r, v in self.requests.items()
                if (not status or v["status"] == status) and (not category or v["category"] == category)]
        return rows, len(rows)

    async def status_counts(self):
        counts = {}
        for r in self.requests.values():
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        return counts

    async def set_status_after_message(self, request_id, status):
        r = self.requests[request_id]
        if status == "resolved" and r["status"] != "resolved":
            r["resolved_at"] = datetime.now(timezone.utc)
        elif status in ("open", "in_progress"):
            r["resolved_at"] = None
        r["status"] = status
        r["last_message_at"] = datetime.now(timezone.utc)

    async def update_request(self, request_id, status, assigned_to, set_assigned):
        r = self.requests[request_id]
        if status:
            await self.set_status_after_message(request_id, status)
        if set_assigned:
            r["assigned_to"] = assigned_to

    async def insert_message(self, request_id, author_id, role, body):
        a = self.accounts.get(author_id) or {}
        self.messages.append({
            "id": str(uuid.uuid4()), "request_id": request_id, "author_account_id": author_id,
            "author_role": role, "body": body, "created_at": datetime.now(timezone.utc),
            "author_first_name": a.get("first_name"), "author_last_name": a.get("last_name"),
        })

    async def list_messages(self, request_id):
        return [m for m in self.messages if m["request_id"] == request_id]


@pytest.fixture
def env():
    repo = FakeRepo()
    golfer = repo.add_account()
    staff = repo.add_account(first_name="Sam", last_name="Staff", account_type="staff", email="sam@club.ng")
    admin = repo.add_account(first_name="Ada", last_name="Admin", account_type="admin", email="ada@club.ng")
    notifier = Mock()
    notifier.publish_user_notification = AsyncMock()
    send_email = AsyncMock()
    settings = AsyncMock(return_value={"email": "help@club.ng", "phone": "", "whatsapp": ""})
    with patch.object(svc_module, "_notifier", lambda: notifier), \
            patch.object(svc_module, "_send_email", send_email), \
            patch.object(svc_module, "_support_settings", settings):
        yield {
            "repo": repo, "service": SupportService(FakeDb(), repository=repo),
            "golfer": golfer, "staff": staff, "admin": admin,
            "notifier": notifier, "send_email": send_email, "settings": settings,
        }


def _code(exc):
    return exc.value.detail["code"], exc.value.status_code


def _calls(notifier):
    return [c.kwargs for c in notifier.publish_user_notification.await_args_list]


# ------------------------------------------------------------- creating


async def test_create_request_defaults_subject_stores_first_message_and_notifies_staff(env):
    result = await env["service"].create_request(env["golfer"]["id"], {"category": "refund", "message": " Please refund "})
    assert result["subject"] == "Refund request"
    assert result["status"] == "open"
    assert result["reference"].startswith("SR-")
    assert result["message"] == "Please refund"
    assert [m["author_role"] for m in result["messages"]] == ["golfer"]
    assert result["messages"][0]["body"] == "Please refund"
    calls = _calls(env["notifier"])
    assert {c["user_id"] for c in calls} == {env["staff"]["id"], env["admin"]["id"]}
    assert all(c["notification_type"] == "support_request_created" for c in calls)
    assert calls[0]["action_url"] == f"/support/{result['id']}"
    env["send_email"].assert_awaited_once()
    assert env["send_email"].await_args.args[0] == "help@club.ng"


async def test_create_request_without_support_email_skips_email(env):
    env["settings"].return_value = {"email": "", "phone": "", "whatsapp": ""}
    await env["service"].create_request(env["golfer"]["id"], {"category": "app", "message": "Crash"})
    env["send_email"].assert_not_awaited()


async def test_create_request_email_escapes_golfer_text(env):
    await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "<script>x</script>"})
    assert "<script>" not in env["send_email"].await_args.args[2]


@pytest.mark.parametrize(
    "payload,code,status",
    [
        ({"category": "nope", "message": "x"}, "support_category_invalid", 400),
        ({"message": "x"}, "support_category_invalid", 400),
        ({"category": "app", "message": "   "}, "support_message_required", 400),
        ({"category": "app", "message": "x" * 4001}, "support_message_too_long", 400),
        ({"category": "app", "message": "x", "subject": "s" * 121}, "support_subject_too_long", 400),
        ({"category": "booking", "message": "x", "booking_id": "not-a-uuid"}, "support_booking_not_found", 404),
        ({"category": "payment", "message": "x", "payment_id": str(uuid.uuid4())}, "support_payment_not_found", 404),
    ],
)
async def test_create_request_validation(env, payload, code, status):
    with pytest.raises(HTTPException) as exc:
        await env["service"].create_request(env["golfer"]["id"], payload)
    assert _code(exc) == (code, status)
    assert not env["repo"].requests


async def test_create_request_rejects_someone_elses_booking_and_payment(env):
    other = env["repo"].add_account()
    booking, payment = str(uuid.uuid4()), str(uuid.uuid4())
    env["repo"].bookings[booking] = other["id"]
    env["repo"].payments[payment] = other["id"]
    with pytest.raises(HTTPException) as exc:
        await env["service"].create_request(env["golfer"]["id"], {"category": "booking", "message": "x", "booking_id": booking})
    assert _code(exc) == ("support_booking_not_found", 404)
    with pytest.raises(HTTPException) as exc:
        await env["service"].create_request(env["golfer"]["id"], {"category": "payment", "message": "x", "payment_id": payment})
    assert _code(exc) == ("support_payment_not_found", 404)


async def test_create_request_links_own_booking_and_payment(env):
    booking, payment = str(uuid.uuid4()), str(uuid.uuid4())
    env["repo"].bookings[booking] = env["golfer"]["id"]
    env["repo"].payments[payment] = env["golfer"]["id"]
    result = await env["service"].create_request(
        env["golfer"]["id"], {"category": "refund", "message": "x", "booking_id": booking, "payment_id": payment}
    )
    assert result["booking_id"] == booking and result["payment_id"] == payment
    assert result["booking"]["id"] == booking and result["payment"]["id"] == payment


async def test_too_many_open_requests(env):
    for _ in range(MAX_OPEN):
        await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    with pytest.raises(HTTPException) as exc:
        await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    assert _code(exc) == ("support_too_many_open", 409)


async def test_daily_rate_limit(env):
    env["repo"].created_today[env["golfer"]["id"]] = MAX_PER_DAY
    with pytest.raises(HTTPException) as exc:
        await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    assert _code(exc) == ("support_rate_limited", 429)


async def test_reference_format():
    for _ in range(50):
        ref = generate_reference()
        assert len(ref) == 9 and ref.startswith("SR-")
        assert not set(ref[3:]) & set("01OIL")


# ------------------------------------------------------------- golfer views


async def test_golfer_cannot_see_or_reply_to_someone_elses_request(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    other = env["repo"].add_account()
    for call in (
        env["service"].get_request(other["id"], created["id"]),
        env["service"].add_golfer_message(other["id"], created["id"], {"body": "hi"}),
        env["service"].get_request(env["golfer"]["id"], "bogus"),
    ):
        with pytest.raises(HTTPException) as exc:
            await call
        assert exc.value.status_code == 404


async def test_golfer_reply_reopens_resolved_request_and_notifies_staff(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    env["repo"].requests[created["id"]]["status"] = "resolved"
    env["repo"].requests[created["id"]]["resolved_at"] = datetime.now(timezone.utc)
    env["notifier"].publish_user_notification.reset_mock()
    result = await env["service"].add_golfer_message(env["golfer"]["id"], created["id"], {"body": "Still broken"})
    assert result["status"] == "open"
    assert result["resolved_at"] is None
    assert [m["body"] for m in result["messages"]] == ["x", "Still broken"]
    types = {c["notification_type"] for c in _calls(env["notifier"])}
    assert types == {"support_message_golfer"}


async def test_golfer_reply_keeps_in_progress(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    env["repo"].requests[created["id"]]["status"] = "in_progress"
    result = await env["service"].add_golfer_message(env["golfer"]["id"], created["id"], {"body": "more"})
    assert result["status"] == "in_progress"


async def test_golfer_reply_validation(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    with pytest.raises(HTTPException) as exc:
        await env["service"].add_golfer_message(env["golfer"]["id"], created["id"], {"body": "x" * 4001})
    assert _code(exc) == ("support_message_too_long", 400)


# ------------------------------------------------------------------ staff


async def test_staff_reply_moves_open_to_in_progress_and_notifies_golfer(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    env["notifier"].publish_user_notification.reset_mock()
    result = await env["service"].add_staff_message(env["staff"]["id"], created["id"], {"body": "On it"})
    assert result["status"] == "in_progress"
    assert result["messages"][-1]["author_role"] == "staff"
    assert result["messages"][-1]["author_name"] == "Sam Staff"
    (call,) = _calls(env["notifier"])
    assert call["user_id"] == env["golfer"]["id"]
    assert call["notification_type"] == "support_reply"
    assert call["title"] == "Reply from the club"
    assert call["action_url"] == f"/player/support-request?id={created['id']}"
    assert call["send_push"] is True
    golfer_view = await env["service"].get_request(env["golfer"]["id"], created["id"])
    assert golfer_view["messages"][-1]["author_name"] == "Sam"


async def test_staff_reply_with_status_resolved_sets_resolved_at(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    result = await env["service"].add_staff_message(env["staff"]["id"], created["id"], {"body": "Done", "status": "resolved"})
    assert result["status"] == "resolved" and result["resolved_at"]
    with pytest.raises(HTTPException) as exc:
        await env["service"].add_staff_message(env["staff"]["id"], created["id"], {"body": "x", "status": "weird"})
    assert _code(exc) == ("support_status_invalid", 400)


async def test_patch_resolve_sets_resolved_at_and_notifies(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    env["notifier"].publish_user_notification.reset_mock()
    result = await env["service"].admin_update(created["id"], {"status": "resolved"})
    assert result["status"] == "resolved" and result["resolved_at"]
    (call,) = _calls(env["notifier"])
    assert call["notification_type"] == "support_resolved"
    assert call["user_id"] == env["golfer"]["id"]


async def test_patch_assign_validates_staff(env):
    created = await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    result = await env["service"].admin_update(created["id"], {"assigned_to": env["staff"]["id"]})
    assert result["assigned_to"] == env["staff"]["id"]
    result = await env["service"].admin_update(created["id"], {"assigned_to": None})
    assert result["assigned_to"] is None
    with pytest.raises(HTTPException) as exc:
        await env["service"].admin_update(created["id"], {"assigned_to": env["golfer"]["id"]})
    assert _code(exc) == ("support_assignee_invalid", 400)
    with pytest.raises(HTTPException) as exc:
        await env["service"].admin_update(str(uuid.uuid4()), {"status": "closed"})
    assert exc.value.status_code == 404


async def test_admin_list_has_golfer_summary_counts_and_validates_filters(env):
    await env["service"].create_request(env["golfer"]["id"], {"category": "other", "message": "x"})
    result = await env["service"].admin_list({"page": "1", "page_size": "500"})
    assert result["meta"]["page_size"] == 100
    assert result["data"][0]["golfer"]["tybid"] == "JO/001"
    assert result["counts"] == {"open": 1, "in_progress": 0, "resolved": 0, "closed": 0}
    with pytest.raises(HTTPException) as exc:
        await env["service"].admin_list({"status": "weird"})
    assert _code(exc) == ("support_status_invalid", 400)


async def test_support_notification_types_are_account_category():
    for t in ("support_request_created", "support_message_golfer", "support_reply", "support_resolved"):
        assert category_for_type(t) == "account"


# ---------------------------------------------------------------- router


def _request(user):
    from fastapi import Request

    request = Mock(spec=Request)
    request.state = Mock(current_user=user)
    request.query_params = {}
    return request


async def test_list_endpoints_return_empty_list_not_missing_data():
    from src.modules.support import router

    empty_admin = {"data": [], "meta": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
                   "counts": {"open": 0, "in_progress": 0, "resolved": 0, "closed": 0}}
    with patch.object(router.SupportService, "list_requests", AsyncMock(return_value=[])), \
            patch.object(router.SupportService, "admin_list", AsyncMock(return_value=empty_admin)):
        golfer = await router.list_requests(_request({"sub": "g1", "account_type": "golfer"}), db=Mock())
        admin = await router.admin_list_requests(_request({"sub": "s1", "account_type": "staff"}), db=Mock())
    assert json.loads(golfer.body)["data"] == []
    body = json.loads(admin.body)
    assert body["data"] == [] and body["counts"]["open"] == 0 and body["meta"]["total"] == 0


async def test_admin_endpoints_require_staff():
    from src.modules.support import router

    with pytest.raises(Exception) as exc:
        await router.admin_list_requests(_request({"sub": "g1", "account_type": "golfer"}), db=Mock())
    assert exc.value.status_code == 403


# --------------------------------------------------------- settings/config


async def test_support_settings_validation():
    assert _coerce_section("support", {"email": " help@club.ng ", "phone": "+234 801-234", "whatsapp": ""}) == {
        "email": "help@club.ng", "phone": "+234 801-234", "whatsapp": "",
    }
    for bad in ({"email": "not-an-email"}, {"phone": "080x"}, {"whatsapp": "call me"}, {"phone": 123}, {"fax": "1"}):
        with pytest.raises(SettingsValidationError):
            _coerce_section("support", bad)


async def test_support_contacts_fall_back_to_general_email_only():
    from src.services.settings_service import settings_service

    stored = {"general": {"support_email": "old@club.ng"}, "support": {"email": "", "phone": "0801", "whatsapp": ""}}
    with patch.object(settings_service, "get_system_settings", AsyncMock(return_value=stored)):
        assert await settings_service.get_support_contacts() == {"email": "old@club.ng", "phone": "0801", "whatsapp": ""}
    with patch.object(settings_service, "get_system_settings", AsyncMock(return_value={})):
        assert await settings_service.get_support_contacts() == {"email": "", "phone": "", "whatsapp": ""}


async def test_public_config_exposes_support_contacts():
    from src.modules.config import router as config_router

    contacts = {"email": "help@club.ng", "phone": "+234 801", "whatsapp": "+234 802"}
    with patch.object(config_router.settings_service, "get_app_update_settings", AsyncMock(return_value=None)), \
            patch.object(config_router.settings_service, "get_support_contacts", AsyncMock(return_value=contacts)):
        data = json.loads((await config_router.get_public_config()).body)["data"]
    assert (data["support_email"], data["support_phone"], data["support_whatsapp"]) == ("help@club.ng", "+234 801", "+234 802")

    with patch.object(config_router.settings_service, "get_app_update_settings", AsyncMock(return_value=None)), \
            patch.object(config_router.settings_service, "get_support_contacts", AsyncMock(side_effect=RuntimeError)):
        data = json.loads((await config_router.get_public_config()).body)["data"]
    assert (data["support_email"], data["support_phone"], data["support_whatsapp"]) == ("", "", "")
