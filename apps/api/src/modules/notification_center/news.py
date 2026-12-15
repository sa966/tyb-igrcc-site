"""
Club news: rich posts (announcement, event, tournament, offer, course
update), the staff -> admin approval flow, scheduled publishing, event RSVPs
and the notifications around them.

Status flow
    draft --(admin publish)--------------------------------> published
    draft --(staff schedule)--> pending_approval --(admin approve)--> scheduled
    draft --(admin schedule)----------------------------------------> scheduled
    scheduled --(worker, publish_at <= now; DB-claimed)--> published
    pending_approval | scheduled --(unschedule / reject)--> draft
    published --(admin unpublish)--> draft
"expired" is not stored: it's a published post past its expires_at, which
players no longer see.

Who may do what
    staff + admin: create/edit drafts, schedule (staff -> needs approval),
                   unschedule, cancel an event, see attendees, upload media.
                   A staff edit of an approved (scheduled) post sends it back
                   to pending_approval.
    admin only:    publish now, approve a schedule, unpublish, set is_urgent,
                   edit or delete a published post.
    "staff" here means every STAFF_ROLES account (staff, dev).

Notifications on publish (once per post, claimed via push_sent_at)
    * every active golfer gets an in-app notification, whatever their
      preferences (it's the club's inbox);
    * push honours the golfer's club_news push opt-out and is capped at one
      club-news push per golfer per 4 hours (club_news_push_caps, claimed
      atomically), the rest are in-app only;
    * urgent posts push to every golfer, ignoring opt-out and the cap.
"""
import asyncio
import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Set

from oguild.logs import logger
from oguild.response import Error

from src import Database
from src.core.auth import STAFF_ROLES
from src.services.notification import notification_service
from src.utils.sanitizer import get_local_datetime

from .rich_text import RichTextError, doc_from_plain_text, doc_to_plain_text, safe_href, sanitize_doc
from .templates import render

POST_TYPES = ("announcement", "event", "tournament", "offer", "course_update")
CTA_TYPES = ("book_tee_time", "open_tournament", "external_url")
DEFAULT_CTA_LABELS = {
    "book_tee_time": "Book a tee time",
    "open_tournament": "Register",
    "external_url": "Learn more",
}
STATUSES = ("draft", "pending_approval", "scheduled", "published")
MAX_GALLERY = 10
PUSH_CAP_HOURS = 4
URGENT_BANNER_HOURS = 72
ATTENDEE_PREVIEW_LIMIT = 12
# kind -> (lead time before event_start, grace window to still send it)
EVENT_REMINDERS = {
    "24h": (timedelta(hours=24), timedelta(hours=4)),
    "2h": (timedelta(hours=2), timedelta(hours=2)),
}

# Club news goes to active golfer accounts only (not guests or staff).
NEWS_RECIPIENTS_SQL = """
    SELECT id, first_name FROM accounts
    WHERE is_active = true
      AND COALESCE(is_guest, false) = false
      AND account_type = 'golfer'
"""

# A post tied to a tournament that is still in draft must not reach the whole
# club — only that tournament's own people. Once the tournament leaves draft the
# post broadcasts club-wide like any other (NEWS_RECIPIENTS_SQL above).
TOURNAMENT_REGISTRANT_RECIPIENTS_SQL = """
    SELECT DISTINCT a.id, a.first_name
    FROM tournament_registrations r
    JOIN accounts a ON a.id = r.account_id
    WHERE r.tournament_id = $1::uuid
      AND r.status = 'confirmed'
      AND r.registration_role IN ('player', 'marshal', 'official')
      AND a.is_active = true
"""
# What a golfer can see: published and not past its expiry.
VISIBLE_SQL = "n.status = 'published' AND (n.expires_at IS NULL OR n.expires_at > CURRENT_TIMESTAMP)"
NEWS_SELECT = "SELECT n.*, t.name AS tournament_name FROM club_news n LEFT JOIN tournaments t ON t.id = n.tournament_id"

JSON_FIELDS = {"body_doc", "gallery", "cta"}
EVENT_LOGISTICS_FIELDS = ("event_start", "event_end", "location")
# Repeated logistics edits to a published event push at most once per window;
# a change inside the window is flagged and sent by the worker once it ends.
EVENT_UPDATE_DEBOUNCE = timedelta(minutes=10)

# Strong references to in-flight background dispatches (asyncio only keeps
# weak references to tasks).
_background_tasks: "set[asyncio.Task]" = set()


# ---------------------------------------------------------------------- #
# Helpers
# ---------------------------------------------------------------------- #


def _rows(result: Any) -> List[Dict[str, Any]]:
    """db.commit(... RETURNING) gives a dict for one row, a list for many."""
    if not result:
        return []
    if isinstance(result, list):
        return [dict(r) for r in result]
    return [dict(result)]


def _json(value: Any, default: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return default
    return value if value is not None else default


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _local_tz():
    return get_local_datetime().tzinfo or timezone.utc


def role_of(user: Optional[Dict[str, Any]]) -> str:
    return str((user or {}).get("account_type") or "").lower()


def is_admin(user: Optional[Dict[str, Any]]) -> bool:
    return role_of(user) == "admin"


def is_staff(user: Optional[Dict[str, Any]]) -> bool:
    """Admin or any staff role (STAFF_ROLES includes dev)."""
    return role_of(user) == "admin" or role_of(user) in STAFF_ROLES


def _aware(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return None


def parse_datetime(value: Any, field: str) -> Optional[datetime]:
    """ISO 8601 -> aware datetime. A value without an offset is club-local time."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=_local_tz())
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        raise Error(f"{field} must be an ISO 8601 date-time", 400)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=_local_tz())


def _uuid_or_none(value: Any, field: str) -> Optional[str]:
    if value in (None, ""):
        return None
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        raise Error(f"{field} must be a valid id", 400)


def _clean_image_url(value: Any, field: str) -> Optional[str]:
    if value in (None, ""):
        return None
    href = safe_href(str(value))
    if not href or not href.lower().startswith(("http://", "https://")) or len(href) > 1000:
        raise Error(f"{field} must be an http(s) URL", 400)
    return href


def _clean_text(value: Any, limit: int) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text[:limit] or None


def clean_gallery(value: Any) -> List[Dict[str, Any]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise Error("gallery must be a list of images", 400)
    if len(value) > MAX_GALLERY:
        raise Error(f"A gallery can have at most {MAX_GALLERY} photos", 400)
    images = []
    for item in value:
        if isinstance(item, str):
            item = {"url": item}
        if not isinstance(item, dict):
            raise Error("Each gallery image must be an object with a url", 400)
        image: Dict[str, Any] = {"url": _clean_image_url(item.get("url"), "gallery url")}
        if not image["url"]:
            raise Error("Each gallery image needs a url", 400)
        thumb = _clean_image_url(item.get("thumb_url"), "gallery thumb_url")
        if thumb:
            image["thumb_url"] = thumb
        for dim in ("width", "height"):
            try:
                n = int(item.get(dim)) if item.get(dim) is not None else None
            except (TypeError, ValueError):
                n = None
            if n and 0 < n <= 20000:
                image[dim] = n
        caption = _clean_text(item.get("caption"), 200)
        if caption:
            image["caption"] = caption
        images.append(image)
    return images


def clean_cta(value: Any, tournament_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if value in (None, "", {}):
        return None
    if not isinstance(value, dict):
        raise Error("cta must be an object", 400)
    kind = value.get("type")
    if kind not in CTA_TYPES:
        raise Error(f"cta.type must be one of: {', '.join(CTA_TYPES)}", 400)
    label = _clean_text(value.get("label"), 40) or DEFAULT_CTA_LABELS[kind]
    cta: Dict[str, Any] = {"type": kind, "label": label}
    if kind == "external_url":
        href = safe_href(value.get("url"))
        if not href or not href.lower().startswith(("http://", "https://")):
            raise Error("cta.url must be an http(s) URL", 400)
        cta["url"] = href
    elif kind == "open_tournament":
        tid = _uuid_or_none(value.get("tournament_id"), "cta.tournament_id") or tournament_id
        if not tid:
            raise Error("cta.tournament_id is required to open a tournament", 400)
        cta["tournament_id"] = tid
    return cta


def display_status(row: Dict[str, Any], now: Optional[datetime] = None) -> str:
    status = row.get("status") or "draft"
    expires = _aware(row.get("expires_at"))
    if status == "published" and expires and expires <= (now or _now()):
        return "expired"
    return status


def csv_safe(value: Any) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def local_time_text(value: Optional[datetime]) -> str:
    if not value:
        return ""
    local = _aware(value).astimezone(_local_tz())
    return local.strftime("%a %d %b, %H:%M")


# ---------------------------------------------------------------------- #
# Service
# ---------------------------------------------------------------------- #


class ClubNewsService:
    def __init__(self, db: Database):
        self.db = db

    # ---------------------------------------------------------- payloads

    @staticmethod
    def news_payload(row: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "title": row.get("title"),
            "summary": row.get("summary"),
            "body": row.get("body"),
            "body_doc": _json(row.get("body_doc"), None),
            "post_type": row.get("post_type") or "announcement",
            "image_url": row.get("image_url"),
            "image_thumb_url": row.get("image_thumb_url"),
            "gallery": _json(row.get("gallery"), []) or [],
            "cta": _json(row.get("cta"), None),
            "category": row.get("category"),
            "is_pinned": bool(row.get("is_pinned")),
            "is_urgent": bool(row.get("is_urgent")),
            "status": row.get("status"),
            "display_status": display_status(row, now),
            "publish_at": row.get("publish_at"),
            "published_at": row.get("published_at"),
            "expires_at": row.get("expires_at"),
            "tournament_id": str(row["tournament_id"]) if row.get("tournament_id") else None,
            "tournament_name": row.get("tournament_name"),
            "valid_until": row.get("valid_until"),
            "event_start": row.get("event_start"),
            "event_end": row.get("event_end"),
            "location": row.get("location"),
            "capacity": row.get("capacity"),
            "show_attendees": bool(row.get("show_attendees", True)),
            "event_cancelled_at": row.get("event_cancelled_at"),
            "event_cancel_reason": row.get("event_cancel_reason"),
            "push_sent_at": row.get("push_sent_at"),
            "approved_at": row.get("approved_at"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
        }

    # ---------------------------------------------------------- reads

    async def get_row(self, news_id: str, lock: bool = False) -> Dict[str, Any]:
        try:
            uuid.UUID(str(news_id))
        except (ValueError, TypeError):
            raise Error("News item not found", 404)
        query = (
            "SELECT * FROM club_news n WHERE n.id = $1::uuid FOR UPDATE"
            if lock
            else f"{NEWS_SELECT} WHERE n.id = $1::uuid"
        )
        rows = await self.db.select(query, (str(news_id),))
        if not rows:
            raise Error("News item not found", 404)
        return dict(rows[0])

    async def list_news(
        self,
        page: int,
        page_size: int,
        *,
        staff_view: bool,
        viewer_id: Optional[str] = None,
        post_type: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        where: List[str] = []
        params: List[Any] = []
        if not staff_view:
            where.append(VISIBLE_SQL)
        elif status:
            if status == "expired":
                where.append("n.status = 'published' AND n.expires_at IS NOT NULL AND n.expires_at <= CURRENT_TIMESTAMP")
            elif status == "published":
                where.append(VISIBLE_SQL)
            elif status in STATUSES:
                params.append(status)
                where.append(f"n.status = ${len(params)}")
            else:
                raise Error(f"status must be one of: {', '.join(STATUSES + ('expired',))}", 400)
        if post_type:
            if post_type not in POST_TYPES:
                raise Error(f"post_type must be one of: {', '.join(POST_TYPES)}", 400)
            params.append(post_type)
            where.append(f"n.post_type = ${len(params)}")
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        order = (
            "ORDER BY n.is_pinned DESC, COALESCE(n.published_at, n.created_at) DESC"
            if not staff_view
            else "ORDER BY COALESCE(n.published_at, n.publish_at, n.updated_at, n.created_at) DESC"
        )
        rows = await self.db.select(
            f"{NEWS_SELECT} {where_sql} {order} LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
            (*params, page_size, (page - 1) * page_size),
        ) or []
        total_rows = await self.db.select(
            f"SELECT COUNT(*) AS total FROM club_news n {where_sql}", tuple(params) if params else None
        ) or [{"total": 0}]
        total = int(total_rows[0]["total"] or 0)
        now = _now()
        items = [self.news_payload(r, now) for r in rows]
        await self._attach_rsvp_counts(rows, items, viewer_id, now)
        return {
            "data": items,
            "meta": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size if total else 0,
            },
        }

    async def get_news(self, news_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        row = await self.get_row(news_id)
        staff = is_staff(user)
        now = _now()
        if not staff and display_status(row, now) != "published":
            raise Error("News item not found", 404)
        payload = self.news_payload(row, now)
        if payload["post_type"] == "event":
            payload["rsvp"] = await self.rsvp_summary(row, user.get("sub"), include_attendees=staff or bool(row.get("show_attendees", True)))
        return payload

    async def list_urgent(self) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            {NEWS_SELECT}
            WHERE {VISIBLE_SQL} AND n.is_urgent = true
              AND (n.expires_at IS NOT NULL OR n.published_at > CURRENT_TIMESTAMP - make_interval(hours => $1))
            ORDER BY n.published_at DESC
            LIMIT 3
            """,
            (URGENT_BANNER_HOURS,),
        ) or []
        now = _now()
        return [self.news_payload(r, now) for r in rows]

    # ---------------------------------------------------------- writes

    async def _tournament_exists(self, tournament_id: str) -> bool:
        rows = await self.db.select("SELECT id FROM tournaments WHERE id = $1::uuid", (tournament_id,))
        return bool(rows)

    async def clean_payload(
        self, payload: Dict[str, Any], *, current: Optional[Dict[str, Any]], user: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate a create/update body into column values. Partial when `current` is given."""
        partial = current is not None
        out: Dict[str, Any] = {}

        if "title" in payload or not partial:
            title = _clean_text(payload.get("title"), 200)
            if not title:
                raise Error("title is required", 400)
            out["title"] = title
        if "summary" in payload:
            out["summary"] = _clean_text(payload.get("summary"), 500)
        if "body_doc" in payload:
            try:
                doc = sanitize_doc(payload.get("body_doc"))
            except RichTextError as e:
                raise Error(str(e), 400)
            out["body_doc"] = doc
            out["body"] = doc_to_plain_text(doc) or None
        elif "body" in payload:
            body = payload.get("body")
            if isinstance(body, dict):  # tolerate the doc sent under the old name
                try:
                    doc = sanitize_doc(body)
                except RichTextError as e:
                    raise Error(str(e), 400)
            else:
                doc = doc_from_plain_text(str(body) if body is not None else None)
            out["body_doc"] = doc
            out["body"] = doc_to_plain_text(doc) or None
        if "post_type" in payload or not partial:
            post_type = payload.get("post_type") or (current or {}).get("post_type") or "announcement"
            if post_type not in POST_TYPES:
                raise Error(f"post_type must be one of: {', '.join(POST_TYPES)}", 400)
            out["post_type"] = post_type
        for field in ("image_url", "image_thumb_url"):
            if field in payload:
                out[field] = _clean_image_url(payload.get(field), field)
        if "gallery" in payload:
            out["gallery"] = clean_gallery(payload.get("gallery"))
        if "tournament_id" in payload:
            tid = _uuid_or_none(payload.get("tournament_id"), "tournament_id")
            if tid and not await self._tournament_exists(tid):
                raise Error("Tournament not found", 400)
            out["tournament_id"] = tid
        if "cta" in payload:
            tid = out.get("tournament_id", (current or {}).get("tournament_id"))
            out["cta"] = clean_cta(payload.get("cta"), str(tid) if tid else None)
        for field in ("valid_until", "expires_at", "event_start", "event_end"):
            if field in payload:
                out[field] = parse_datetime(payload.get(field), field)
        if "location" in payload:
            out["location"] = _clean_text(payload.get("location"), 255)
        if "capacity" in payload:
            cap = payload.get("capacity")
            if cap in (None, "", 0, "0"):
                out["capacity"] = None
            else:
                try:
                    cap = int(cap)
                except (TypeError, ValueError):
                    raise Error("capacity must be a whole number", 400)
                if cap < 1 or cap > 100_000:
                    raise Error("capacity must be between 1 and 100000", 400)
                out["capacity"] = cap
        if "show_attendees" in payload:
            out["show_attendees"] = bool(payload.get("show_attendees"))
        if "is_pinned" in payload:
            out["is_pinned"] = bool(payload.get("is_pinned"))
        if "category" in payload:
            out["category"] = (_clean_text(payload.get("category"), 50) or "general")
        if "is_urgent" in payload:
            urgent = bool(payload.get("is_urgent"))
            if urgent != bool((current or {}).get("is_urgent")) and not is_admin(user):
                raise Error("Only an admin can mark a post as urgent", 403)
            out["is_urgent"] = urgent

        merged = {**(current or {}), **out}
        start, end = _aware(merged.get("event_start")), _aware(merged.get("event_end"))
        if start and end and end <= start:
            raise Error("event_end must be after event_start", 400)
        if merged.get("capacity") and current is not None and merged.get("post_type") == "event":
            going = await self._going_count(str(current["id"]))
            if merged["capacity"] < going and "capacity" in out:
                raise Error(f"{going} golfers are already going; capacity can't be lower than that", 400)
        # A tournament post's default action is "Register".
        if merged.get("post_type") == "tournament" and merged.get("tournament_id") and not _json(merged.get("cta"), None):
            out["cta"] = {"type": "open_tournament", "label": "Register", "tournament_id": str(merged["tournament_id"])}
        return out

    @staticmethod
    def validate_ready(row: Dict[str, Any], at: Optional[datetime] = None) -> None:
        """A post must be complete before it goes live (now or on schedule)."""
        at = at or _now()
        post_type = row.get("post_type") or "announcement"
        if not (row.get("title") or "").strip():
            raise Error("title is required", 400)
        if post_type == "event":
            start = _aware(row.get("event_start"))
            if not start:
                raise Error("An event needs a start time", 400)
        if post_type == "tournament" and not row.get("tournament_id"):
            raise Error("A tournament post needs a tournament", 400)
        expires = _aware(row.get("expires_at"))
        if expires and expires <= at:
            raise Error("expires_at must be after the post goes live", 400)

    async def _update_columns(self, news_id: str, values: Dict[str, Any], extra_sql: str = "") -> Dict[str, Any]:
        sets, params = [], []
        for i, (field, value) in enumerate(values.items(), start=2):
            if field in JSON_FIELDS:
                sets.append(f"{field} = ${i}::jsonb")
                params.append(value)  # the pool's jsonb codec encodes it
            else:
                sets.append(f"{field} = ${i}")
                params.append(value)
        if extra_sql:
            sets.append(extra_sql)
        sets.append("updated_at = CURRENT_TIMESTAMP")
        rows = _rows(
            await self.db.commit(
                f"UPDATE club_news SET {', '.join(sets)} WHERE id = $1::uuid RETURNING *",
                (news_id, *params),
            )
        )
        if not rows:
            raise Error("News item not found", 404)
        return rows[0]

    async def create_news(self, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        values = await self.clean_payload(payload, current=None, user=user)
        values.setdefault("gallery", [])
        values["created_by"] = user.get("sub")
        values["updated_by"] = user.get("sub")
        cols, placeholders, params = [], [], []
        for i, (field, value) in enumerate(values.items(), start=1):
            cols.append(field)
            if field in JSON_FIELDS:
                placeholders.append(f"${i}::jsonb")
                params.append(value)  # the pool's jsonb codec encodes it
            else:
                placeholders.append(f"${i}")
                params.append(value)
        rows = _rows(
            await self.db.commit(
                f"INSERT INTO club_news ({', '.join(cols)}) VALUES ({', '.join(placeholders)}) RETURNING *",
                tuple(params),
            )
        )
        return self.news_payload(await self.get_row(str(rows[0]["id"])))

    async def update_news(self, news_id: str, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        current = await self.get_row(news_id)
        # A published post is live in every golfer's feed: only an admin may
        # change it (staff unpublish isn't allowed either, so no back door).
        if current.get("status") == "published" and not is_admin(user):
            raise Error("Only an admin can edit a published post", 403)
        values = await self.clean_payload(payload, current=current, user=user)
        if not values:
            return self.news_payload(current)
        values["updated_by"] = user.get("sub")
        extra = ""
        # An approved schedule was approved for *that* content: a staff edit
        # needs a fresh approval.
        if current.get("status") == "scheduled" and not is_admin(user):
            values["status"] = "pending_approval"
            values["approved_by"] = None
            values["approved_at"] = None
        row = await self._update_columns(news_id, values, extra)

        changed = [
            f for f in EVENT_LOGISTICS_FIELDS
            if f in values and values[f] != (_aware(current.get(f)) if f != "location" else current.get(f))
        ]
        if (
            changed
            and row.get("post_type") == "event"
            and row.get("status") == "published"
            and not row.get("event_cancelled_at")
        ):
            claimed = await self.claim_event_update_notice(news_id)
            if claimed:
                self._spawn(self._notify_going(claimed, "updated"), f"club news {news_id}: event update notice")
        return self.news_payload(await self.get_row(news_id))

    async def claim_event_update_notice(self, news_id: str) -> Optional[Dict[str, Any]]:
        """Atomically claim the right to push an event-update notice now. If
        one went out within EVENT_UPDATE_DEBOUNCE, mark the post pending
        instead (send_pending_event_updates sends the latest details once
        the window has passed) and return None."""
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET event_update_notified_at = CURRENT_TIMESTAMP, event_update_pending = false
                WHERE id = $1::uuid
                  AND (event_update_notified_at IS NULL
                       OR event_update_notified_at <= CURRENT_TIMESTAMP - make_interval(secs => $2))
                RETURNING *
                """,
                (news_id, EVENT_UPDATE_DEBOUNCE.total_seconds()),
            )
        )
        if rows:
            return rows[0]
        await self.db.commit(
            "UPDATE club_news SET event_update_pending = true WHERE id = $1::uuid",
            (news_id,),
        )
        return None

    async def send_pending_event_updates(self, limit: int = 50) -> int:
        """Worker: trailing edge of the event-update debounce."""
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET event_update_notified_at = CURRENT_TIMESTAMP, event_update_pending = false
                WHERE id IN (
                    SELECT id FROM club_news
                    WHERE event_update_pending = true
                      AND post_type = 'event' AND status = 'published'
                      AND event_cancelled_at IS NULL
                      AND (event_update_notified_at IS NULL
                           OR event_update_notified_at <= CURRENT_TIMESTAMP - make_interval(secs => $1))
                    ORDER BY event_update_notified_at NULLS FIRST
                    LIMIT $2
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING *
                """,
                (EVENT_UPDATE_DEBOUNCE.total_seconds(), limit),
            )
        )
        sent = 0
        for row in rows:
            try:
                sent += await self._notify_going(row, "updated")
            except Exception as e:
                logger.error(f"club news {row.get('id')}: pending event update notice failed: {e}")
        return sent

    async def delete_news(self, news_id: str, user: Dict[str, Any]) -> None:
        row = await self.get_row(news_id)
        if row.get("status") == "published" and not is_admin(user):
            raise Error("Only an admin can delete a published post", 403)
        await self.db.commit("DELETE FROM club_news WHERE id = $1::uuid", (news_id,))

    # ---------------------------------------------------------- status flow

    async def publish_now(self, news_id: str, user: Dict[str, Any], send_push: bool = True) -> Dict[str, Any]:
        if not is_admin(user):
            raise Error("Only an admin can publish a post", 403)
        row = await self.get_row(news_id)
        self.validate_ready(row)
        published = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET status = 'published', published_at = COALESCE(published_at, CURRENT_TIMESTAMP),
                    publish_at = NULL, approved_by = $2, approved_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid
                RETURNING *
                """,
                (news_id, user.get("sub")),
            )
        )
        if not published:
            raise Error("News item not found", 404)
        recipients = await self.start_announcement(published[0], send_push, background=True)
        return {**self.news_payload(await self.get_row(news_id)), "recipients": recipients}

    async def schedule(self, news_id: str, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        row = await self.get_row(news_id)
        if row.get("status") == "published":
            raise Error("This post is already published", 409)
        publish_at = parse_datetime(payload.get("publish_at"), "publish_at")
        if not publish_at:
            raise Error("publish_at is required", 400)
        now = _now()
        if publish_at <= now + timedelta(minutes=1):
            raise Error("publish_at must be in the future", 400)
        if publish_at > now + timedelta(days=365):
            raise Error("Posts can be scheduled at most a year ahead", 400)
        self.validate_ready(row, at=publish_at)
        if is_admin(user):
            values = {"status": "scheduled", "publish_at": publish_at, "approved_by": user.get("sub"), "updated_by": user.get("sub")}
            updated = await self._update_columns(news_id, values, "approved_at = CURRENT_TIMESTAMP")
        else:
            values = {"status": "pending_approval", "publish_at": publish_at, "approved_by": None, "approved_at": None, "updated_by": user.get("sub")}
            updated = await self._update_columns(news_id, values)
        return self.news_payload(await self.get_row(str(updated["id"])))

    async def approve(self, news_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        if not is_admin(user):
            raise Error("Only an admin can approve a scheduled post", 403)
        row = await self.get_row(news_id)
        self.validate_ready(row, at=max(_aware(row.get("publish_at")) or _now(), _now()))
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET status = 'scheduled', approved_by = $2, approved_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid AND status = 'pending_approval' AND publish_at IS NOT NULL
                RETURNING id
                """,
                (news_id, user.get("sub")),
            )
        )
        if not rows:
            raise Error("Only a post waiting for approval can be approved", 409)
        return self.news_payload(await self.get_row(news_id))

    async def unschedule(self, news_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET status = 'draft', publish_at = NULL, approved_by = NULL, approved_at = NULL,
                    updated_by = $2, updated_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid AND status IN ('pending_approval', 'scheduled')
                RETURNING id
                """,
                (news_id, user.get("sub")),
            )
        )
        if not rows:
            await self.get_row(news_id)  # 404 when missing
            raise Error("Only a scheduled or pending post can be unscheduled", 409)
        return self.news_payload(await self.get_row(news_id))

    async def unpublish(self, news_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        if not is_admin(user):
            raise Error("Only an admin can unpublish a post", 403)
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news SET status = 'draft', updated_by = $2, updated_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid AND status = 'published'
                RETURNING id
                """,
                (news_id, user.get("sub")),
            )
        )
        if not rows:
            await self.get_row(news_id)
            raise Error("Only a published post can be unpublished", 409)
        return self.news_payload(await self.get_row(news_id))

    async def publish_due(self, limit: int = 20) -> int:
        """Publish scheduled posts whose time has come.

        The UPDATE claims rows (status scheduled -> published) with SKIP
        LOCKED, so concurrent workers never publish the same post twice; the
        announcement is then claimed separately via push_sent_at.
        """
        due = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET status = 'published', published_at = COALESCE(published_at, CURRENT_TIMESTAMP),
                    updated_at = CURRENT_TIMESTAMP
                WHERE id IN (
                    SELECT id FROM club_news
                    WHERE status = 'scheduled' AND publish_at <= CURRENT_TIMESTAMP
                    ORDER BY publish_at
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                )
                AND status = 'scheduled'
                RETURNING *
                """,
                (limit,),
            )
        )
        for row in due:
            try:
                await self.start_announcement(row, send_push=True, background=False)
            except Exception as e:
                logger.error(f"club news {row.get('id')}: scheduled announcement failed: {e}")
        return len(due)

    # ---------------------------------------------------------- announcing

    async def claim_announcement(self, news_id: str) -> bool:
        """push_sent_at doubles as the one-time announcement claim."""
        claimed = _rows(
            await self.db.commit(
                """
                UPDATE club_news SET push_sent_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid AND push_sent_at IS NULL
                RETURNING id
                """,
                (news_id,),
            )
        )
        return bool(claimed)

    async def _recipients_query(self, news: Dict[str, Any]) -> tuple[str, Optional[tuple]]:
        """The recipient SELECT (id, first_name) for a post. A post tied to a
        tournament still in draft is delivered only to that tournament's confirmed
        players/marshals/officials; any other post (including one whose tournament
        has left draft) broadcasts to every active golfer."""
        tournament_id = news.get("tournament_id")
        if tournament_id:
            rows = await self.db.select(
                "SELECT status FROM tournaments WHERE id = $1::uuid", (str(tournament_id),)
            ) or []
            status = rows[0].get("status") if rows else None
            if status == "draft":
                return TOURNAMENT_REGISTRANT_RECIPIENTS_SQL, (str(tournament_id),)
        return NEWS_RECIPIENTS_SQL, None

    async def start_announcement(self, news: Dict[str, Any], send_push: bool, background: bool) -> int:
        news_id = str(news["id"])
        if not await self.claim_announcement(news_id):
            return 0
        recipients_sql, recipients_params = await self._recipients_query(news)
        count_rows = await self.db.select(
            f"SELECT COUNT(*) AS total FROM ({recipients_sql}) r", recipients_params
        ) or [{"total": 0}]
        recipients = int(count_rows[0].get("total") or 0)
        if background:
            # The fan-out runs in the background so a slow push provider can't
            # time out the admin's request and cut the recipient list short.
            self._spawn(self.announce(dict(news), send_push), f"club news {news_id}: announcement")
        else:
            await self.announce(dict(news), send_push)
        return recipients

    def _spawn(self, coro, label: str) -> None:
        async def _run():
            try:
                result = await coro
                logger.info(f"{label}: done ({result})")
            except Exception as e:
                logger.error(f"{label}: failed: {e}")

        task = asyncio.create_task(_run())
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    async def _push_opted_out(self, account_ids: List[str]) -> Set[str]:
        if not account_ids:
            return set()
        rows = await self.db.select(
            """
            SELECT account_id FROM notification_preferences
            WHERE category = 'club_news' AND push = false AND account_id = ANY($1::uuid[])
            """,
            (account_ids,),
        ) or []
        return {str(r["account_id"]) for r in rows}

    async def claim_push_slots(self, account_ids: List[str], news_id: str) -> Set[str]:
        """Golfers who may get this club-news push: those whose last one was
        at least PUSH_CAP_HOURS ago. Claimed atomically (conditional upsert)
        so overlapping announcements can't both push the same golfer."""
        granted: Set[str] = set()
        for start in range(0, len(account_ids), 1000):
            chunk = account_ids[start:start + 1000]
            rows = _rows(
                await self.db.commit(
                    """
                    INSERT INTO club_news_push_caps (account_id, last_push_at, last_news_id)
                    SELECT unnest($1::uuid[]), CURRENT_TIMESTAMP, $2::uuid
                    ON CONFLICT (account_id) DO UPDATE
                        SET last_push_at = EXCLUDED.last_push_at, last_news_id = EXCLUDED.last_news_id
                        WHERE club_news_push_caps.last_push_at <= EXCLUDED.last_push_at - make_interval(hours => $3)
                    RETURNING account_id
                    """,
                    (chunk, news_id, PUSH_CAP_HOURS),
                )
            )
            granted.update(str(r["account_id"]) for r in rows)
        return granted

    async def announce(self, news: Dict[str, Any], send_push: bool) -> int:
        """In-app to every active golfer; push per the rules in the module doc."""
        from .service import NotificationCenterService  # templates live there

        template = await NotificationCenterService(self.db).get_active_template("club_news")
        recipients_sql, recipients_params = await self._recipients_query(news)
        accounts = await self.db.select(recipients_sql, recipients_params) or []
        news_id = str(news["id"])
        urgent = bool(news.get("is_urgent"))
        ids = [str(a["id"]) for a in accounts]
        channels = (template or {}).get("channels") or {}

        push_ids: Set[str] = set()
        if urgent:
            push_ids = set(ids)  # urgent: everyone, no opt-out, no cap
        elif send_push and channels.get("push", True) is not False:
            opted_out = await self._push_opted_out(ids)
            push_ids = await self.claim_push_slots([i for i in ids if i not in opted_out], news_id)

        today = get_local_datetime().date()
        values_base = {"title": news.get("title") or "", "summary": news.get("summary") or news.get("title") or ""}
        for account in accounts:
            account_id = str(account["id"])
            if template:
                copy = render(template, {**values_base, "first_name": account.get("first_name") or ""}, seed=account_id, on=today)
            else:
                copy = {"title": news.get("title") or "Club news", "body": news.get("summary") or ""}
            title = copy["title"]
            if urgent and not title.lower().startswith("urgent"):
                title = f"Urgent: {title}"
            try:
                await notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="club_news",
                    title=title,
                    message=copy["body"] or (news.get("title") or ""),
                    data={
                        "news_id": news_id,
                        "image_url": news.get("image_thumb_url") or news.get("image_url"),
                        "post_type": news.get("post_type") or "announcement",
                        "is_urgent": urgent,
                    },
                    action_url=f"/player/news/{news_id}",
                    send_push=account_id in push_ids,
                    send_email=bool(channels.get("email")),
                    # The inbox copy always lands; urgent posts also bypass
                    # the golfer's push opt-out (the cap was applied above).
                    force_in_app=True,
                    force_push=urgent,
                    idempotency_key=f"club_news:{news_id}",
                    idempotency_ttl_seconds=7 * 24 * 3600,
                )
            except Exception as e:
                logger.error(f"club news {news_id}: failed to notify {account_id}: {e}")
        return len(accounts)

    # ---------------------------------------------------------- events / RSVP

    async def _going_count(self, news_id: str) -> int:
        rows = await self.db.select(
            "SELECT COUNT(*) AS total FROM club_news_rsvps WHERE news_id = $1::uuid", (news_id,)
        ) or [{"total": 0}]
        return int(rows[0]["total"] or 0)

    @staticmethod
    def rsvp_open(row: Dict[str, Any], now: Optional[datetime] = None) -> bool:
        now = now or _now()
        start = _aware(row.get("event_start"))
        return (
            row.get("post_type") == "event"
            and display_status(row, now) == "published"
            and not row.get("event_cancelled_at")
            and (start is None or start > now)
        )

    async def rsvp_summary(self, row: Dict[str, Any], viewer_id: Optional[str], include_attendees: bool) -> Dict[str, Any]:
        news_id = str(row["id"])
        going = await self._going_count(news_id)
        is_going = False
        if viewer_id:
            mine = await self.db.select(
                "SELECT 1 AS going FROM club_news_rsvps WHERE news_id = $1::uuid AND account_id = $2::uuid",
                (news_id, str(viewer_id)),
            )
            is_going = bool(mine)
        capacity = row.get("capacity")
        summary: Dict[str, Any] = {
            "going_count": going,
            "capacity": capacity,
            "spots_left": max(capacity - going, 0) if capacity else None,
            "is_going": is_going,
            "is_full": bool(capacity) and going >= capacity,
            "is_open": self.rsvp_open(row),
        }
        if include_attendees:
            people = await self.db.select(
                """
                SELECT a.first_name, a.profile_image_url
                FROM club_news_rsvps r JOIN accounts a ON a.id = r.account_id
                WHERE r.news_id = $1::uuid
                  AND a.is_active = true AND a.deletion_requested_at IS NULL
                ORDER BY r.created_at
                LIMIT $2
                """,
                (news_id, ATTENDEE_PREVIEW_LIMIT),
            ) or []
            summary["attendees"] = [
                {"first_name": p.get("first_name") or "Golfer", "avatar_url": p.get("profile_image_url")} for p in people
            ]
        return summary

    async def _attach_rsvp_counts(
        self, rows: List[Dict[str, Any]], items: List[Dict[str, Any]], viewer_id: Optional[str], now: datetime
    ) -> None:
        event_ids = [str(r["id"]) for r in rows if r.get("post_type") == "event"]
        if not event_ids:
            return
        counts = await self.db.select(
            """
            SELECT news_id, COUNT(*) AS going,
                   COALESCE(BOOL_OR(account_id = $2::uuid), false) AS is_going
            FROM club_news_rsvps
            WHERE news_id = ANY($1::uuid[])
            GROUP BY news_id
            """,
            (event_ids, str(viewer_id) if viewer_id else None),
        ) or []
        by_id = {str(c["news_id"]): c for c in counts}
        for row, item in zip(rows, items):
            if row.get("post_type") != "event":
                continue
            c = by_id.get(str(row["id"]), {})
            going = int(c.get("going") or 0)
            capacity = row.get("capacity")
            item["rsvp"] = {
                "going_count": going,
                "capacity": capacity,
                "spots_left": max(capacity - going, 0) if capacity else None,
                "is_going": bool(c.get("is_going")),
                "is_full": bool(capacity) and going >= capacity,
                "is_open": self.rsvp_open(row, now),
            }

    async def rsvp(self, news_id: str, account_id: str) -> Dict[str, Any]:
        """Mark the golfer as going. Capacity is enforced under a row lock on
        the event, so two golfers racing for the last spot can't both get it."""
        async with self.db.transaction():
            row = await self.get_row(news_id, lock=True)
            now = _now()
            if row.get("post_type") != "event":
                raise Error("Only events take RSVPs", 400)
            if display_status(row, now) != "published":
                raise Error("News item not found", 404)
            if row.get("event_cancelled_at"):
                raise Error("This event was cancelled", 409)
            start = _aware(row.get("event_start"))
            if start and start <= now:
                raise Error("This event has already started", 409)
            existing = await self.db.select(
                "SELECT 1 AS going FROM club_news_rsvps WHERE news_id = $1::uuid AND account_id = $2::uuid",
                (news_id, account_id),
            )
            if not existing:
                capacity = row.get("capacity")
                # The FOR UPDATE above serialises RSVPs per event; this COUNT
                # runs as a new statement, so it sees every committed RSVP.
                if capacity and await self._going_count(news_id) >= capacity:
                    raise Error("Sorry, this event is full", 409)
                await self.db.commit(
                    """
                    INSERT INTO club_news_rsvps (news_id, account_id) VALUES ($1::uuid, $2::uuid)
                    ON CONFLICT (news_id, account_id) DO NOTHING
                    """,
                    (news_id, account_id),
                )
        row = await self.get_row(news_id)
        return await self.rsvp_summary(row, account_id, include_attendees=bool(row.get("show_attendees", True)))

    async def cancel_rsvp(self, news_id: str, account_id: str) -> Dict[str, Any]:
        row = await self.get_row(news_id)
        if row.get("post_type") != "event" or display_status(row) != "published":
            raise Error("News item not found", 404)
        start = _aware(row.get("event_start"))
        if start and start <= _now():
            raise Error("This event has already started", 409)
        await self.db.commit(
            "DELETE FROM club_news_rsvps WHERE news_id = $1::uuid AND account_id = $2::uuid",
            (news_id, account_id),
        )
        return await self.rsvp_summary(row, account_id, include_attendees=bool(row.get("show_attendees", True)))

    async def attendees(self, news_id: str) -> List[Dict[str, Any]]:
        row = await self.get_row(news_id)
        if row.get("post_type") != "event":
            raise Error("Only events have attendees", 400)
        people = await self.db.select(
            """
            SELECT r.account_id, a.first_name, a.last_name, a.email, a.phone_number AS phone, r.created_at AS rsvp_at
            FROM club_news_rsvps r JOIN accounts a ON a.id = r.account_id
            WHERE r.news_id = $1::uuid
            ORDER BY r.created_at
            """,
            (news_id,),
        ) or []
        return [{**dict(p), "account_id": str(p["account_id"])} for p in people]

    @staticmethod
    def attendees_csv(people: Iterable[Dict[str, Any]]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["First name", "Last name", "Email", "Phone", "RSVP at"])
        for p in people:
            rsvp_at = p.get("rsvp_at")
            if isinstance(rsvp_at, datetime):
                rsvp_at = _aware(rsvp_at).astimezone(_local_tz()).strftime("%Y-%m-%d %H:%M")
            writer.writerow([csv_safe(p.get(k)) for k in ("first_name", "last_name", "email", "phone")] + [csv_safe(rsvp_at)])
        return buf.getvalue()

    async def cancel_event(self, news_id: str, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        reason = _clean_text((payload or {}).get("reason"), 500)
        rows = _rows(
            await self.db.commit(
                """
                UPDATE club_news
                SET event_cancelled_at = CURRENT_TIMESTAMP, event_cancel_reason = $2,
                    updated_by = $3, updated_at = CURRENT_TIMESTAMP
                WHERE id = $1::uuid AND post_type = 'event' AND event_cancelled_at IS NULL
                RETURNING *
                """,
                (news_id, reason, user.get("sub")),
            )
        )
        if not rows:
            row = await self.get_row(news_id)
            if row.get("post_type") != "event":
                raise Error("Only events can be cancelled", 400)
            raise Error("This event is already cancelled", 409)
        if rows[0].get("status") == "published":
            self._spawn(self._notify_going(rows[0], "cancelled"), f"club news {news_id}: cancellation notice")
        return self.news_payload(await self.get_row(news_id))

    async def _going_accounts(self, news_id: str) -> List[Dict[str, Any]]:
        return await self.db.select(
            """
            SELECT r.account_id, a.first_name FROM club_news_rsvps r
            JOIN accounts a ON a.id = r.account_id
            WHERE r.news_id = $1::uuid AND a.is_active = true
            """,
            (news_id,),
        ) or []

    async def _notify_going(self, news: Dict[str, Any], change: str) -> int:
        """Tell everyone going that the event moved or was cancelled. They
        signed up for it, so this is delivered like a booking change: in-app
        and push regardless of the club-news switches."""
        news_id = str(news["id"])
        title = news.get("title") or "Club event"
        when = local_time_text(_aware(news.get("event_start")))
        where = news.get("location") or ""
        if change == "cancelled":
            heading = f"Cancelled: {title}"
            reason = news.get("event_cancel_reason")
            message = f"This event has been cancelled.{f' {reason}' if reason else ''}"
            ntype = "club_news_event_cancelled"
        else:
            heading = f"Event updated: {title}"
            message = " · ".join(x for x in (f"Now {when}" if when else "", where) if x) or "The event details changed."
            ntype = "club_news_event_updated"
        version = f"{change}:{news.get('event_start')}:{where}"
        sent = 0
        for account in await self._going_accounts(news_id):
            try:
                await notification_service.publish_user_notification(
                    user_id=str(account["account_id"]),
                    notification_type=ntype,
                    title=heading,
                    message=message,
                    data={"news_id": news_id, "post_type": "event", "change": change},
                    action_url=f"/player/news/{news_id}",
                    force_in_app=True,
                    force_push=True,
                    idempotency_key=f"club_news_event:{news_id}:{version}",
                    idempotency_ttl_seconds=24 * 3600,
                )
                sent += 1
            except Exception as e:
                logger.error(f"club news {news_id}: event {change} notice to {account['account_id']} failed: {e}")
        return sent

    async def claim_event_reminders(self, kind: str, limit: int = 500) -> List[Dict[str, Any]]:
        """Claim due reminders of one kind (insert-once per event/golfer/kind/start).

        Due when now is within [start - lead, start - lead + grace) (and before
        the start), for golfers who RSVP'd before that window opened.
        """
        lead, grace = EVENT_REMINDERS[kind]
        return _rows(
            await self.db.commit(
                """
                INSERT INTO club_news_event_reminders (news_id, account_id, kind, event_start)
                SELECT n.id, r.account_id, $1, n.event_start
                FROM club_news n
                JOIN club_news_rsvps r ON r.news_id = n.id
                JOIN accounts a ON a.id = r.account_id AND a.is_active = true
                WHERE n.post_type = 'event' AND n.status = 'published'
                  AND n.event_cancelled_at IS NULL
                  AND (n.expires_at IS NULL OR n.expires_at > CURRENT_TIMESTAMP)
                  AND n.event_start IS NOT NULL
                  AND CURRENT_TIMESTAMP >= n.event_start - make_interval(secs => $2)
                  AND CURRENT_TIMESTAMP < LEAST(n.event_start - make_interval(secs => $2) + make_interval(secs => $3), n.event_start)
                  AND r.created_at <= n.event_start - make_interval(secs => $2)
                LIMIT $4
                ON CONFLICT DO NOTHING
                RETURNING news_id, account_id, kind, event_start
                """,
                (kind, lead.total_seconds(), grace.total_seconds(), limit),
            )
        )

    async def send_event_reminders(self) -> int:
        sent = 0
        for kind in EVENT_REMINDERS:
            claimed = await self.claim_event_reminders(kind)
            if not claimed:
                continue
            news_cache: Dict[str, Dict[str, Any]] = {}
            for claim in claimed:
                news_id = str(claim["news_id"])
                if news_id not in news_cache:
                    try:
                        news_cache[news_id] = await self.get_row(news_id)
                    except Exception:
                        continue
                news = news_cache[news_id]
                start = _aware(claim.get("event_start"))
                local = start.astimezone(_local_tz()) if start else None
                title = news.get("title") or "Club event"
                where = f" at {news['location']}" if news.get("location") else ""
                if kind == "24h":
                    heading = f"Tomorrow: {title}"
                    message = f"Starts {local.strftime('%a %d %b, %H:%M') if local else 'soon'}{where}. See you there!"
                else:
                    heading = f"Starting soon: {title}"
                    message = f"Starts at {local.strftime('%H:%M') if local else 'soon'}{where}."
                try:
                    await notification_service.publish_user_notification(
                        user_id=str(claim["account_id"]),
                        notification_type="club_news_event_reminder",
                        title=heading,
                        message=message,
                        data={"news_id": news_id, "post_type": "event", "reminder": kind},
                        action_url=f"/player/news/{news_id}",
                        idempotency_key=f"club_news_event_reminder:{news_id}:{kind}:{start.isoformat() if start else ''}",
                        idempotency_ttl_seconds=26 * 3600,
                    )
                    sent += 1
                except Exception as e:
                    logger.error(f"club news {news_id}: {kind} reminder to {claim['account_id']} failed: {e}")
        return sent

    async def run_worker_pass(self) -> Dict[str, int]:
        """One pass of the club-news worker (scheduled publishing + event reminders)."""
        published = await self.publish_due()
        reminded = await self.send_event_reminders()
        try:
            updated = await self.send_pending_event_updates()
        except Exception as e:
            logger.error(f"club news: pending event updates failed: {e}")
            updated = 0
        return {"published": published, "reminded": reminded, "event_updates": updated}
