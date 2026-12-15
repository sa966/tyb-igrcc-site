"""Staff email: send to chosen accounts or addresses, or broadcast to an audience."""
import asyncio
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from uuid import UUID

from oguild.logs import logger
from oguild.response import Error

from src import Database
from src.services.email import sender

from .message import clean_message

SEND_MAX = 200
ACCOUNT_TYPES = ("golfer", "staff", "starter", "marshal", "admin")
MEMBERSHIP_STATUSES = ("active", "expired", "unpaid", "none")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_background_tasks: Set[asyncio.Task] = set()

# Rows in account_memberships.status that mean the member is paid up, owes money, or lapsed.
_ACTIVE = ("active", "paid")
_UNPAID = ("new", "pending")


def clean_audience(raw: Any) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    types = [str(t) for t in (raw.get("account_types") or [])]
    if any(t not in ACCOUNT_TYPES for t in types):
        raise Error("Unknown account type", 400)
    plans: List[str] = []
    for value in raw.get("plan_ids") or []:
        try:
            plans.append(str(UUID(str(value))))
        except ValueError:
            raise Error("Unknown membership plan", 400)
    status = str(raw.get("membership_status") or "").strip().lower() or None
    if status and status not in MEMBERSHIP_STATUSES:
        raise Error("Unknown membership status", 400)
    if plans and status == "none":
        raise Error("Choose either plans or 'no membership'", 400)
    return {"account_types": types, "plan_ids": plans, "membership_status": status}


def audience_where(audience: Dict[str, Any]) -> Tuple[str, list]:
    """The WHERE clause shared by the count and the send, so the preview matches what goes out."""
    clauses = [
        "a.is_active = true",
        "COALESCE(a.is_guest, false) = false",
        "COALESCE(TRIM(a.email), '') <> ''",
    ]
    params: list = []

    def add(value: Any) -> str:
        params.append(value)
        return f"${len(params)}"

    if audience["account_types"]:
        clauses.append(f"a.account_type = ANY({add(audience['account_types'])}::text[])")
    status = audience["membership_status"]
    if status == "none":
        clauses.append("NOT EXISTS (SELECT 1 FROM account_memberships am WHERE am.account_id = a.id)")
    elif status or audience["plan_ids"]:
        inner = ["am.account_id = a.id"]
        if audience["plan_ids"]:
            inner.append(f"am.membership_plan_id = ANY({add(audience['plan_ids'])}::uuid[])")
        if status == "active":
            inner.append(f"LOWER(COALESCE(am.status, '')) = ANY({add(list(_ACTIVE))}::text[]) AND am.end_date >= CURRENT_DATE")
        elif status == "unpaid":
            inner.append(f"LOWER(COALESCE(am.status, '')) = ANY({add(list(_UNPAID))}::text[])")
        elif status == "expired":
            inner.append("(LOWER(COALESCE(am.status, '')) = 'expired' OR am.end_date < CURRENT_DATE)")
        clauses.append(f"EXISTS (SELECT 1 FROM account_memberships am WHERE {' AND '.join(inner)})")
    return " AND ".join(clauses), params


def _dedupe(recipients: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for r in recipients:
        key = (r.get("email") or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(r)
    return out


def _name(r: Dict[str, Any]) -> str:
    return " ".join(p for p in (r.get("first_name"), r.get("last_name")) if p).strip()


async def _deliver(recipient: Dict[str, Any], message: Dict[str, Any]) -> bool:
    try:
        return bool(
            await sender.send_staff_message(
                recipient_email=recipient["email"],
                recipient_name=_name(recipient) or recipient["email"],
                message=message,
                greeting_name=recipient.get("first_name") or "",
            )
        )
    except Exception as e:  # one bad address must not stop the rest
        logger.error(f"Staff email to {recipient.get('email')} failed: {e}")
        return False


class MailService:
    def __init__(self, db: Database):
        self.db = db

    async def audience_count(self, audience: Dict[str, Any]) -> int:
        where, params = audience_where(audience)
        rows = await self.db.select(f"SELECT COUNT(*) AS total FROM accounts a WHERE {where}", tuple(params))
        return int(rows[0]["total"]) if rows else 0

    async def _audience(self, audience: Dict[str, Any]) -> List[Dict[str, Any]]:
        where, params = audience_where(audience)
        rows = await self.db.select(
            f"SELECT a.id, a.email, a.first_name, a.last_name FROM accounts a WHERE {where} ORDER BY a.created_at",
            tuple(params),
        )
        return _dedupe([dict(r) for r in rows or []])

    async def send(self, account_ids: List[str], emails: List[str], raw_message: Any) -> Dict[str, Any]:
        message = clean_message(raw_message)
        if not account_ids and not emails:
            raise Error("Choose at least one recipient", 400)
        if len(account_ids) + len(emails) > SEND_MAX:
            raise Error(f"Send to at most {SEND_MAX} recipients at a time; use a broadcast for more", 400)
        recipients: List[Dict[str, Any]] = []
        failed: List[Dict[str, str]] = []
        if account_ids:
            try:
                ids = [str(UUID(str(i))) for i in account_ids]
            except ValueError:
                raise Error("Unknown account", 400)
            rows = await self.db.select(
                "SELECT id, email, first_name, last_name FROM accounts WHERE id = ANY($1::uuid[])", (ids,)
            )
            found = {str(r["id"]): dict(r) for r in rows or []}
            for i in ids:
                row = found.get(i)
                if not row or not (row.get("email") or "").strip():
                    failed.append({"recipient": i, "error": "No email address on this account"})
                else:
                    recipients.append(row)
        for address in emails:
            address = str(address or "").strip()
            if not _EMAIL.match(address):
                failed.append({"recipient": address, "error": "Not a valid email address"})
            else:
                recipients.append({"email": address})
        sent = 0
        for recipient in _dedupe(recipients):
            if await _deliver(recipient, message):
                sent += 1
            else:
                failed.append({"recipient": recipient["email"], "error": "The email provider refused it"})
        return {"sent": sent, "failed": failed}

    async def start_broadcast(self, raw_audience: Any, raw_message: Any, name: Optional[str], created_by: str) -> Dict[str, Any]:
        audience = clean_audience(raw_audience)
        message = clean_message(raw_message)
        recipients = await self._audience(audience)
        if not recipients:
            raise Error("No one matches this audience", 400)
        title = (name or "").strip()[:120] or message["subject"][:120]
        rows = await self.db.select(
            """
            INSERT INTO email_campaigns (name, subject, message, audience, recipient_count, status, created_by)
            VALUES ($1, $2, $3::jsonb, $4::jsonb, $5, 'sending', $6)
            RETURNING id
            """,
            (title, message["subject"], json.dumps(message), json.dumps(audience), len(recipients), created_by),
        )
        campaign_id = str(rows[0]["id"])
        task = asyncio.create_task(self._run(campaign_id, recipients, message))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return {"id": campaign_id, "recipients": len(recipients)}

    async def _run(self, campaign_id: str, recipients: List[Dict[str, Any]], message: Dict[str, Any]) -> None:
        sent = failed = 0
        try:
            for recipient in recipients:
                if await _deliver(recipient, message):
                    sent += 1
                else:
                    failed += 1
                if (sent + failed) % 20 == 0:
                    await self._progress(campaign_id, sent, failed)
        except Exception as e:
            logger.error(f"Email campaign {campaign_id} stopped: {e}")
        status = "sent" if failed == 0 else ("failed" if sent == 0 else "partial")
        try:
            await self._progress(campaign_id, sent, failed, status)
        except Exception as e:
            logger.error(f"Email campaign {campaign_id}: could not save the result: {e}")

    async def _progress(self, campaign_id: str, sent: int, failed: int, status: Optional[str] = None) -> None:
        await self.db.select(
            """
            UPDATE email_campaigns SET sent_count = $2, failed_count = $3, status = COALESCE($4, status),
                   finished_at = CASE WHEN $4 IS NULL THEN finished_at ELSE CURRENT_TIMESTAMP END
            WHERE id = $1 RETURNING id
            """,
            (campaign_id, sent, failed, status),
        )

    async def history(self, page: int, page_size: int) -> Dict[str, Any]:
        offset = (page - 1) * page_size
        rows = await self.db.select(
            """
            SELECT c.id, c.name, c.subject, c.audience, c.recipient_count, c.sent_count, c.failed_count,
                   c.status, c.created_at, c.finished_at,
                   TRIM(CONCAT_WS(' ', a.first_name, a.last_name)) AS created_by_name,
                   COUNT(*) OVER () AS total
            FROM email_campaigns c LEFT JOIN accounts a ON a.id = c.created_by
            ORDER BY c.created_at DESC LIMIT $1 OFFSET $2
            """,
            (page_size, offset),
        )
        items = []
        for row in rows or []:
            item = dict(row)
            item.pop("total", None)
            if isinstance(item.get("audience"), str):
                item["audience"] = json.loads(item["audience"])
            items.append(item)
        total = int(rows[0]["total"]) if rows else 0
        return {"data": items, "meta": {"page": page, "page_size": page_size, "total": total}}
