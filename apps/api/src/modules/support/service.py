"""In-app support requests: golfers contact the club (complaints, refunds,
booking/payment problems) and staff work them in the admin Support inbox.

Golfer:
    POST /support/requests/                  {category, subject?, message, booking_id?, payment_id?}
    GET  /support/requests/
    GET  /support/requests/{id}/
    POST /support/requests/{id}/messages/    {body}  (reopens a resolved/closed request)
Staff:
    GET   /support/admin/requests/?status=&category=&q=&page=&page_size=
    GET   /support/admin/requests/{id}/
    POST  /support/admin/requests/{id}/messages/  {body, status?}  (open -> in_progress by default)
    PATCH /support/admin/requests/{id}/           {status?, assigned_to?}

Staff hear about new requests and golfer replies in-app (and new requests by
email to the club's support address when set); golfers get push + in-app
for staff replies and resolution.
"""

import html
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from src import Database, logger
from src.core.auth import auth

from .repository import SupportRepository

CATEGORIES = ("refund", "booking", "payment", "membership", "app", "other")
STATUSES = ("open", "in_progress", "resolved", "closed")
DEFAULT_SUBJECTS = {
    "refund": "Refund request",
    "booking": "Booking problem",
    "payment": "Payment problem",
    "membership": "Membership question",
    "app": "App problem",
    "other": "General enquiry",
}
SUBJECT_MAX = 120
BODY_MAX = 4000
MAX_OPEN = 5
MAX_PER_DAY = 10
REFERENCE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
GOLFER_ACTION_URL = "/player/support-request?id={id}"
ADMIN_ACTION_URL = "/support/{id}"


def _err(status: int, code: str, message: str, field: Optional[str] = None) -> HTTPException:
    detail: Dict[str, Any] = {"message": message, "code": code}
    if field:
        detail["field"] = field
    return HTTPException(status_code=status, detail=detail)


def _not_found() -> HTTPException:
    return _err(404, "support_not_found", "Support request not found.")


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _money(value: Any) -> Optional[float]:
    return float(value) if value is not None else None


def _uuid_or_none(value: Any) -> Optional[str]:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def _name(first: Any, last: Any) -> str:
    return " ".join(p for p in (first, last) if p).strip()


def generate_reference() -> str:
    return "SR-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))


def _text(payload: Dict[str, Any], key: str) -> str:
    value = payload.get(key)
    return value.strip() if isinstance(value, str) else ""


def _body(payload: Dict[str, Any], key: str) -> str:
    body = _text(payload, key)
    if not body:
        raise _err(400, "support_message_required", "Write a message.", key)
    if len(body) > BODY_MAX:
        raise _err(400, "support_message_too_long", f"Messages can be up to {BODY_MAX} characters.", key)
    return body


def _snippet(text: str, limit: int = 140) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _notifier():
    from src.services.notification import NotificationService

    return NotificationService()


async def _support_settings() -> Dict[str, str]:
    from src.services.settings_service import settings_service

    return await settings_service.get_support_contacts()


async def _send_email(recipient: str, subject: str, message: str) -> None:
    from src.services.email import sender

    await sender.send_notification_email(
        recipient_email=recipient, recipient_name="Club support", subject=subject, message=message
    )


class SupportService:
    def __init__(self, db: Database, repository: Optional[SupportRepository] = None):
        self.db = db
        self.repository = repository or SupportRepository(db)

    # ------------------------------------------------------------- shaping

    @staticmethod
    def shape_request(row: Dict[str, Any], *, staff_view: bool = False) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "id": str(row["id"]),
            "reference": row.get("reference"),
            "category": row.get("category"),
            "subject": row.get("subject"),
            "message": row.get("message"),
            "status": row.get("status"),
            "booking_id": str(row["booking_id"]) if row.get("booking_id") else None,
            "payment_id": str(row["payment_id"]) if row.get("payment_id") else None,
            "booking": None,
            "payment": None,
            "assigned_to": str(row["assigned_to"]) if row.get("assigned_to") else None,
            "created_at": _iso(row.get("created_at")),
            "updated_at": _iso(row.get("updated_at")),
            "last_message_at": _iso(row.get("last_message_at")),
            "resolved_at": _iso(row.get("resolved_at")),
        }
        if row.get("booking_id"):
            out["booking"] = {
                "id": str(row["booking_id"]),
                "booking_reference": row.get("booking_reference"),
                "tee_date": _iso(row.get("tee_date")),
                "tee_time": _iso(row.get("tee_time")),
                "total_price": _money(row.get("booking_total_price")),
                "booking_status": row.get("booking_status"),
            }
        if row.get("payment_id"):
            out["payment"] = {
                "id": str(row["payment_id"]),
                "reference": row.get("payment_reference"),
                "amount": _money(row.get("payment_amount")),
                "status": row.get("payment_status"),
            }
        if staff_view:
            out["golfer"] = {
                "id": str(row["account_id"]),
                "name": _name(row.get("golfer_first_name"), row.get("golfer_last_name")),
                "email": row.get("golfer_email"),
                "phone": row.get("golfer_phone"),
                "tybid": row.get("golfer_tybid"),
            }
        return out

    @staticmethod
    def shape_message(row: Dict[str, Any], *, staff_view: bool = False) -> Dict[str, Any]:
        role = row.get("author_role")
        if role == "staff" and not staff_view:
            # Golfers see the staff member's first name only.
            author_name = row.get("author_first_name") or "Club staff"
        else:
            author_name = _name(row.get("author_first_name"), row.get("author_last_name")) or (
                "Club staff" if role == "staff" else "Golfer"
            )
        return {
            "id": str(row["id"]),
            "author_role": role,
            "author_name": author_name,
            "body": row.get("body"),
            "created_at": _iso(row.get("created_at")),
        }

    async def _with_messages(self, row: Dict[str, Any], *, staff_view: bool) -> Dict[str, Any]:
        out = self.shape_request(row, staff_view=staff_view)
        out["messages"] = [
            self.shape_message(m, staff_view=staff_view)
            for m in await self.repository.list_messages(str(row["id"]))
        ]
        return out

    async def _own_request(self, request_id: str, account_id: str) -> Dict[str, Any]:
        request_id = _uuid_or_none(request_id)
        row = await self.repository.get_request(request_id) if request_id else None
        if not row or str(row.get("account_id")) != str(account_id):
            raise _not_found()
        return row

    async def _any_request(self, request_id: str) -> Dict[str, Any]:
        request_id = _uuid_or_none(request_id)
        row = await self.repository.get_request(request_id) if request_id else None
        if not row:
            raise _not_found()
        return row

    # ------------------------------------------------------------ notifying

    async def _notify_staff(
        self, notification_type: str, title: str, message: str, row: Dict[str, Any]
    ) -> int:
        """In-app notification to every active admin/staff account. Never
        raises -- the golfer's request is already saved."""
        try:
            staff_ids = await self.repository.staff_account_ids()
        except Exception as exc:
            logger.error(f"support: could not load staff accounts for {notification_type}: {exc}")
            return 0
        service = _notifier()
        sent = 0
        for staff_id in staff_ids:
            try:
                await service.publish_user_notification(
                    user_id=staff_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    data={"request_id": str(row["id"]), "reference": row.get("reference")},
                    is_action_required=True,
                    action_url=ADMIN_ACTION_URL.format(id=row["id"]),
                    send_push=False,
                    send_email=False,
                )
                sent += 1
            except Exception as exc:
                logger.error(f"support: failed to notify staff {staff_id} ({notification_type}): {exc}")
        return sent

    async def _notify_golfer(
        self, notification_type: str, title: str, message: str, row: Dict[str, Any]
    ) -> None:
        try:
            await _notifier().publish_user_notification(
                user_id=str(row["account_id"]),
                notification_type=notification_type,
                title=title,
                message=message,
                data={"request_id": str(row["id"]), "reference": row.get("reference")},
                action_url=GOLFER_ACTION_URL.format(id=row["id"]),
                send_push=True,
                send_email=False,
            )
        except Exception as exc:
            logger.error(f"support: failed to notify golfer about {row.get('reference')}: {exc}")

    async def _email_club(self, row: Dict[str, Any], golfer: Dict[str, Any]) -> None:
        try:
            recipient = (await _support_settings()).get("email") or ""
        except Exception as exc:
            logger.warning(f"support: could not read support settings: {exc}")
            return
        if not recipient:
            return
        name = _name(golfer.get("first_name"), golfer.get("last_name")) or "A golfer"
        contact = ", ".join(
            str(v) for v in (golfer.get("email"), golfer.get("phone_number"), golfer.get("tybid")) if v
        )
        lines = [
            f"{name}{f' ({contact})' if contact else ''} sent a support request in the app.",
            f"Reference: {row.get('reference')}",
            f"Category: {DEFAULT_SUBJECTS.get(row.get('category'), row.get('category'))}",
            f"Subject: {row.get('subject')}",
            "",
            str(row.get("message") or ""),
            "",
            "Reply from the Support inbox in the admin dashboard so the golfer is notified in the app.",
        ]
        message = "<br>".join(html.escape(line) for line in lines)
        try:
            await _send_email(
                recipient,
                f"Support request {row.get('reference')}: {row.get('subject')}",
                message,
            )
        except Exception as exc:
            logger.error(f"support: email for {row.get('reference')} failed: {exc}")

    # -------------------------------------------------------------- golfer

    async def create_request(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        category = _text(payload, "category").lower()
        if category not in CATEGORIES:
            raise _err(400, "support_category_invalid", "Choose what your request is about.", "category")
        subject = _text(payload, "subject") or DEFAULT_SUBJECTS[category]
        if len(subject) > SUBJECT_MAX:
            raise _err(
                400, "support_subject_too_long", f"Subjects can be up to {SUBJECT_MAX} characters.", "subject"
            )
        message = _body(payload, "message")

        booking_id = payment_id = None
        if payload.get("booking_id"):
            booking_id = _uuid_or_none(payload.get("booking_id"))
            if not booking_id or not await self.repository.booking_belongs_to(booking_id, account_id):
                raise _err(404, "support_booking_not_found", "Booking not found.", "booking_id")
        if payload.get("payment_id"):
            payment_id = _uuid_or_none(payload.get("payment_id"))
            if not payment_id or not await self.repository.payment_belongs_to(payment_id, account_id):
                raise _err(404, "support_payment_not_found", "Payment not found.", "payment_id")

        if await self.repository.count_active(account_id) >= MAX_OPEN:
            raise _err(
                409,
                "support_too_many_open",
                f"You already have {MAX_OPEN} open requests. Please wait for the club to reply "
                "or add to one of them.",
            )
        if await self.repository.count_created_since(account_id, 24) >= MAX_PER_DAY:
            raise _err(
                429, "support_rate_limited", "You've sent a lot of requests today. Please try again tomorrow."
            )

        golfer = await self.repository.get_account(account_id)
        if not golfer:
            raise _err(404, "support_account_not_found", "Account not found.")

        request_id = None
        for attempt in range(5):
            try:
                async with self.db.transaction():
                    request_id = await self.repository.insert_request(
                        {
                            "reference": generate_reference(),
                            "account_id": account_id,
                            "category": category,
                            "subject": subject,
                            "message": message,
                            "booking_id": booking_id,
                            "payment_id": payment_id,
                        }
                    )
                    await self.repository.insert_message(request_id, account_id, "golfer", message)
                break
            except Exception as exc:
                if "support_requests_reference_key" not in str(exc) or attempt == 4:
                    raise

        row = await self.repository.get_request(request_id)
        name = _name(golfer.get("first_name"), golfer.get("last_name")) or "A golfer"
        await self._notify_staff(
            "support_request_created",
            "New support request",
            f"{name}: {subject} ({row.get('reference')})",
            row,
        )
        await self._email_club(row, golfer)
        return await self._with_messages(row, staff_view=False)

    async def list_requests(self, account_id: str) -> List[Dict[str, Any]]:
        return [self.shape_request(r) for r in await self.repository.list_for_account(account_id)]

    async def get_request(self, account_id: str, request_id: str) -> Dict[str, Any]:
        row = await self._own_request(request_id, account_id)
        return await self._with_messages(row, staff_view=False)

    async def add_golfer_message(
        self, account_id: str, request_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        row = await self._own_request(request_id, account_id)
        body = _body(payload, "body")
        status = "open" if row.get("status") in ("resolved", "closed") else row.get("status")
        async with self.db.transaction():
            await self.repository.insert_message(str(row["id"]), account_id, "golfer", body)
            await self.repository.set_status_after_message(str(row["id"]), status)
        row = await self.repository.get_request(str(row["id"]))
        name = _name(row.get("golfer_first_name"), row.get("golfer_last_name")) or "A golfer"
        await self._notify_staff(
            "support_message_golfer",
            f"New message on {row.get('reference')}",
            f"{name}: {_snippet(body)}",
            row,
        )
        return await self._with_messages(row, staff_view=False)

    # --------------------------------------------------------------- staff

    async def admin_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        status = str(params.get("status") or "").strip().lower() or None
        if status and status not in STATUSES:
            raise _err(400, "support_status_invalid", "Unknown status filter.", "status")
        category = str(params.get("category") or "").strip().lower() or None
        if category and category not in CATEGORIES:
            raise _err(400, "support_category_invalid", "Unknown category filter.", "category")
        q = str(params.get("q") or "").strip()[:100] or None
        try:
            page = max(1, int(params.get("page") or 1))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = min(100, max(1, int(params.get("page_size") or 20)))
        except (TypeError, ValueError):
            page_size = 20
        rows, total = await self.repository.admin_list(status, category, q, page, page_size)
        counts = await self.repository.status_counts()
        return {
            "data": [self.shape_request(r, staff_view=True) for r in rows],
            "meta": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size if total else 0,
            },
            "counts": {s: int(counts.get(s) or 0) for s in STATUSES},
        }

    async def admin_get(self, request_id: str) -> Dict[str, Any]:
        return await self._with_messages(await self._any_request(request_id), staff_view=True)

    @staticmethod
    def _status(payload: Dict[str, Any]) -> Optional[str]:
        if payload.get("status") in (None, ""):
            return None
        status = str(payload.get("status")).strip().lower()
        if status not in STATUSES:
            raise _err(400, "support_status_invalid", "Unknown status.", "status")
        return status

    async def add_staff_message(
        self, staff_id: str, request_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        row = await self._any_request(request_id)
        body = _body(payload, "body")
        status = self._status(payload)
        if status is None:
            status = "in_progress" if row.get("status") == "open" else row.get("status")
        async with self.db.transaction():
            await self.repository.insert_message(str(row["id"]), staff_id, "staff", body)
            await self.repository.set_status_after_message(str(row["id"]), status)
        row = await self.repository.get_request(str(row["id"]))
        await self._notify_golfer("support_reply", "Reply from the club", _snippet(body), row)
        return await self._with_messages(row, staff_view=True)

    async def admin_update(self, request_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = await self._any_request(request_id)
        status = self._status(payload)
        set_assigned = "assigned_to" in payload
        assigned_to = None
        if set_assigned and payload.get("assigned_to") not in (None, ""):
            assigned_to = _uuid_or_none(payload.get("assigned_to"))
            assignee = await self.repository.get_account(assigned_to) if assigned_to else None
            if not assignee or not auth.is_admin_or_staff(assignee):
                raise _err(400, "support_assignee_invalid", "Assign the request to a staff member.", "assigned_to")
        if status is None and not set_assigned:
            raise _err(400, "support_nothing_to_update", "Nothing to update.")
        await self.repository.update_request(str(row["id"]), status, assigned_to, set_assigned)
        newly_resolved = status == "resolved" and row.get("status") != "resolved"
        row = await self.repository.get_request(str(row["id"]))
        if newly_resolved:
            await self._notify_golfer(
                "support_resolved",
                "Support request resolved",
                f"Your request {row.get('reference')} ({row.get('subject')}) has been marked resolved. "
                "Reply if you still need help.",
                row,
            )
        return await self._with_messages(row, staff_view=True)
