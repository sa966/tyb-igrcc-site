"""
Notification center: templates, per-category preferences, notification
detail, the daily booking nudge and book-later reminders. Club news lives in
news.py.
"""
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from oguild.logs import logger
from oguild.response import Error

from src import Database
from src.services.notification import notification_service
from src.services.settings_service import settings_service
from src.utils.sanitizer import get_local_datetime

from .templates import (
    ALWAYS_DELIVERED_CATEGORIES,
    CATEGORIES,
    CATEGORY_KEYS,
    DEFAULT_TEMPLATES,
    category_for_type,
    render,
    validate_variants,
)

MAX_SCHEDULED_REMINDERS = 10
TEMPLATE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,79}$")
CONFIRMED_BOOKING_STATUSES = ("confirmed", "success")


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


def _parse_hhmm(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", text)
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        return None
    return f"{hours:02d}:{minutes:02d}"


def _time_text(value: Any) -> Optional[str]:
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return _parse_hhmm(value)


def is_nudge_due(
    *,
    now_local: datetime,
    nudge_time: str,
    enabled: bool,
    last_nudged_on: Optional[date],
    has_upcoming_booking: bool,
) -> bool:
    """One golfer, right now: should they get today's "book a round" nudge?"""
    if not enabled or has_upcoming_booking:
        return False
    if last_nudged_on is not None and last_nudged_on >= now_local.date():
        return False
    hhmm = _parse_hhmm(nudge_time) or "08:00"
    return now_local.strftime("%H:%M") >= hhmm


def _local_tz():
    return get_local_datetime().tzinfo or timezone.utc


class NotificationCenterService:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ #
    # Templates
    # ------------------------------------------------------------------ #

    @staticmethod
    def _template_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
        channels = _json(row.get("channels"), {"push": True, "in_app": True, "email": False})
        if row["key"].startswith("booking_nudge"):
            channels = {**channels, "email": False}
        return {
            "key": row["key"],
            "category": row["category"],
            "name": row["name"],
            "variants": _json(row.get("variants"), []),
            "channels": channels,
            "is_active": bool(row.get("is_active", True)),
            "is_default": False,
            "updated_at": row.get("updated_at"),
        }

    @staticmethod
    def _template_from_default(key: str) -> Dict[str, Any]:
        d = DEFAULT_TEMPLATES[key]
        return {**json.loads(json.dumps(d)), "is_active": True, "is_default": True, "updated_at": None}

    async def list_templates(self) -> List[Dict[str, Any]]:
        rows = await self.db.select("SELECT * FROM notification_templates") or []
        by_key = {r["key"]: self._template_from_row(r) for r in rows}
        for key in DEFAULT_TEMPLATES:
            by_key.setdefault(key, self._template_from_default(key))
        return sorted(by_key.values(), key=lambda t: (t["category"], t["key"]))

    async def find_template(self, key: str) -> Optional[Dict[str, Any]]:
        """Saved template, else the built-in default, else None."""
        rows = await self.db.select("SELECT * FROM notification_templates WHERE key = $1", (key,))
        if rows:
            return self._template_from_row(rows[0])
        if key in DEFAULT_TEMPLATES:
            return self._template_from_default(key)
        return None

    async def get_template(self, key: str) -> Dict[str, Any]:
        template = await self.find_template(key)
        if template is None:
            raise Error("Template not found", 404)
        return template

    async def get_active_template(self, key: str) -> Optional[Dict[str, Any]]:
        """The template to send with, or None when an admin switched it off."""
        template = await self.find_template(key)
        return template if template and template["is_active"] else None

    async def upsert_template(self, key: str, payload: Dict[str, Any], updated_by: Optional[str]) -> Dict[str, Any]:
        if not TEMPLATE_KEY_PATTERN.match(key or ""):
            raise Error("Template key must be lowercase letters, numbers and underscores", 400)
        current = await self.find_template(key)
        try:
            variants = validate_variants(payload.get("variants", (current or {}).get("variants")))
        except ValueError as e:
            raise Error(str(e), 400)
        category = str(payload.get("category") or (current or {}).get("category") or "").strip()
        if category not in CATEGORY_KEYS:
            raise Error(f"category must be one of: {', '.join(sorted(CATEGORY_KEYS))}", 400)
        name = str(payload.get("name") or (current or {}).get("name") or key).strip()[:120]
        channels_in = payload.get("channels", (current or {}).get("channels")) or {}
        channels = {
            "push": bool(channels_in.get("push", True)),
            "in_app": bool(channels_in.get("in_app", True)),
            "email": not key.startswith("booking_nudge") and bool(channels_in.get("email", False)),
        }
        is_active = payload.get("is_active", (current or {}).get("is_active", True))
        rows = _rows(
            await self.db.commit(
                """
                INSERT INTO notification_templates (key, category, name, variants, channels, is_active, updated_by)
                VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6, $7)
                ON CONFLICT (key) DO UPDATE SET
                    category = EXCLUDED.category,
                    name = EXCLUDED.name,
                    variants = EXCLUDED.variants,
                    channels = EXCLUDED.channels,
                    is_active = EXCLUDED.is_active,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING *
                """,
                (key, category, name, json.dumps(variants), json.dumps(channels), bool(is_active), updated_by),
            )
        )
        return self._template_from_row(rows[0])

    async def preview_template(self, key: str, payload: Dict[str, Any]) -> List[Dict[str, str]]:
        """Every variant rendered with sample (or supplied) placeholder values."""
        template = await self.get_template(key)
        if payload.get("variants") is not None:
            try:
                template = {**template, "variants": validate_variants(payload["variants"])}
            except ValueError as e:
                raise Error(str(e), 400)
        today = get_local_datetime().date()
        sample = {
            "first_name": "Ada",
            "day": today.strftime("%A"),
            "date": today.strftime("%d %b"),
            "for_date": f" for {today.strftime('%A %d %b')}",
            "note": "",
            "title": "Club championship entries open",
            "summary": "Sign up at the pro shop or in the app before Friday.",
            **(payload.get("values") or {}),
        }
        previews = []
        for variant in template["variants"]:
            rendered = render({"variants": [variant]}, sample)
            previews.append(rendered)
        return previews

    # ------------------------------------------------------------------ #
    # Preferences
    # ------------------------------------------------------------------ #

    async def get_preferences(self, account_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT category, push, in_app FROM notification_preferences WHERE account_id = $1",
            (account_id,),
        ) or []
        stored = {r["category"]: r for r in rows}
        categories = []
        for c in CATEGORIES:
            row = stored.get(c["key"])
            locked = c["key"] in ALWAYS_DELIVERED_CATEGORIES
            categories.append(
                {
                    **c,
                    "push": True if locked or not row else bool(row["push"]),
                    "in_app": True if locked or not row else bool(row["in_app"]),
                    "locked": locked,
                }
            )
        nudge_settings = await settings_service.get_booking_nudge_settings()
        nudge_rows = await self.db.select(
            "SELECT enabled, nudge_time FROM booking_nudge_preferences WHERE account_id = $1",
            (account_id,),
        ) or []
        nudge = nudge_rows[0] if nudge_rows else {}
        return {
            "categories": categories,
            "booking_nudge": {
                "enabled": bool(nudge.get("enabled", True)),
                "time": _time_text(nudge.get("nudge_time")) or nudge_settings["default_time"],
            },
        }

    async def update_preferences(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        categories = payload.get("categories") or []
        if not isinstance(categories, list):
            raise Error("categories must be a list", 400)
        for item in categories:
            if not isinstance(item, dict):
                raise Error("Each category must be an object", 400)
            key = item.get("key")
            if key not in CATEGORY_KEYS:
                raise Error(f"Unknown category: {key}", 400)
            if key in ALWAYS_DELIVERED_CATEGORIES:
                continue
            await self.db.commit(
                """
                INSERT INTO notification_preferences (account_id, category, push, in_app)
                VALUES ($1, $2, COALESCE($3, true), COALESCE($4, true))
                ON CONFLICT (account_id, category) DO UPDATE SET
                    push = COALESCE($3, notification_preferences.push),
                    in_app = COALESCE($4, notification_preferences.in_app),
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    account_id,
                    key,
                    None if item.get("push") is None else bool(item["push"]),
                    None if item.get("in_app") is None else bool(item["in_app"]),
                ),
            )

        nudge = payload.get("booking_nudge")
        if isinstance(nudge, dict):
            nudge_time = None
            if nudge.get("time") is not None:
                nudge_time = _parse_hhmm(nudge["time"])
                if not nudge_time:
                    raise Error("booking_nudge.time must be HH:MM", 400)
            await self.db.commit(
                """
                INSERT INTO booking_nudge_preferences (account_id, enabled, nudge_time)
                VALUES ($1, COALESCE($2, true), $3::time)
                ON CONFLICT (account_id) DO UPDATE SET
                    enabled = COALESCE($2, booking_nudge_preferences.enabled),
                    nudge_time = COALESCE($3::time, booking_nudge_preferences.nudge_time),
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    account_id,
                    None if nudge.get("enabled") is None else bool(nudge["enabled"]),
                    datetime.strptime(nudge_time, "%H:%M").time() if nudge_time else None,
                ),
            )
        return await self.get_preferences(account_id)

    # ------------------------------------------------------------------ #
    # Notification detail
    # ------------------------------------------------------------------ #

    @staticmethod
    def _notification_payload(row: Dict[str, Any]) -> Dict[str, Any]:
        data = _json(row.get("data"), {}) or {}
        return {
            "id": str(row["id"]),
            "type": row.get("type"),
            "category": category_for_type(row.get("type")),
            "title": row.get("title"),
            "message": row.get("message"),
            "data": data,
            "action_url": row.get("action_url"),
            "image_url": data.get("image_url") if isinstance(data, dict) else None,
            "is_read": bool(row.get("is_read")),
            "is_action_required": bool(row.get("is_action_required")),
            "created_at": row.get("created_at"),
            "read_at": row.get("read_at"),
        }

    async def get_notification(self, account_id: str, notification_id: str) -> Dict[str, Any]:
        try:
            rows = await self.db.select(
                "SELECT * FROM notifications WHERE id = $1::uuid AND user_id = $2::uuid",
                (notification_id, account_id),
            )
        except Exception:
            rows = []
        if not rows:
            raise Error("Notification not found", 404)
        return self._notification_payload(rows[0])

    async def mark_all_read(self, account_id: str) -> Dict[str, Any]:
        rows = _rows(
            await self.db.commit(
                """
                UPDATE notifications SET is_read = true, read_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $1 AND is_read = false
                RETURNING id
                """,
                (account_id,),
            )
        )
        return {"updated": len(rows)}

    # ------------------------------------------------------------------ #
    # Book-later reminders
    # ------------------------------------------------------------------ #

    @staticmethod
    def _reminder_payload(row: Dict[str, Any]) -> Dict[str, Any]:
        target = row.get("target_date")
        return {
            "id": str(row["id"]),
            "remind_at": row.get("remind_at"),
            "target_date": target.isoformat() if isinstance(target, date) else target,
            "note": row.get("note"),
            "status": row.get("status"),
            "created_at": row.get("created_at"),
        }

    @staticmethod
    def parse_reminder(payload: Dict[str, Any], now: datetime) -> Tuple[datetime, Optional[date], Optional[str]]:
        """Validate a book-later reminder request. `now` must be tz-aware."""
        raw = str(payload.get("remind_at") or "").strip()
        if not raw:
            raise Error("remind_at is required", 400)
        try:
            remind_at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            raise Error("remind_at must be an ISO 8601 date-time", 400)
        if remind_at.tzinfo is None:
            remind_at = remind_at.replace(tzinfo=now.tzinfo or timezone.utc)
        if remind_at <= now + timedelta(seconds=30):
            raise Error("remind_at must be in the future", 400)
        if remind_at > now + timedelta(days=90):
            raise Error("Reminders can be at most 90 days ahead", 400)

        target_date = None
        raw_target = payload.get("target_date")
        if raw_target:
            try:
                target_date = date.fromisoformat(str(raw_target)[:10])
            except ValueError:
                raise Error("target_date must be YYYY-MM-DD", 400)
            if target_date < now.astimezone(_local_tz()).date():
                raise Error("target_date can't be in the past", 400)

        note = payload.get("note")
        note = str(note).strip()[:280] if note else None
        return remind_at, target_date, note or None

    async def list_reminders(self, account_id: str) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT * FROM booking_reminders
            WHERE account_id = $1 AND status = 'scheduled' AND remind_at > CURRENT_TIMESTAMP
            ORDER BY remind_at ASC
            """,
            (account_id,),
        ) or []
        return [self._reminder_payload(r) for r in rows]

    async def create_reminder(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        remind_at, target_date, note = self.parse_reminder(payload, datetime.now(timezone.utc))
        count_rows = await self.db.select(
            """
            SELECT COUNT(*) AS total FROM booking_reminders
            WHERE account_id = $1 AND status = 'scheduled' AND remind_at > CURRENT_TIMESTAMP
            """,
            (account_id,),
        ) or [{"total": 0}]
        if int(count_rows[0]["total"] or 0) >= MAX_SCHEDULED_REMINDERS:
            raise Error(f"You can have up to {MAX_SCHEDULED_REMINDERS} reminders scheduled", 400)
        rows = _rows(
            await self.db.commit(
                """
                INSERT INTO booking_reminders (account_id, remind_at, target_date, note)
                VALUES ($1, $2, $3, $4)
                RETURNING *
                """,
                (account_id, remind_at, target_date, note),
            )
        )
        return self._reminder_payload(rows[0])

    async def cancel_reminder(self, account_id: str, reminder_id: str) -> None:
        try:
            rows = _rows(
                await self.db.commit(
                    """
                    UPDATE booking_reminders SET status = 'cancelled'
                    WHERE id = $1::uuid AND account_id = $2::uuid AND status = 'scheduled'
                    RETURNING id
                    """,
                    (reminder_id, account_id),
                )
            )
        except Exception:
            rows = []
        if not rows:
            raise Error("Reminder not found", 404)

    async def send_due_reminders(self, limit: int = 200) -> int:
        """Send every reminder whose time has come. Claims rows atomically
        (status -> sent) before sending, so concurrent workers never double-send."""
        due = _rows(
            await self.db.commit(
                """
                UPDATE booking_reminders r SET status = 'sent', sent_at = CURRENT_TIMESTAMP
                FROM accounts a
                WHERE r.id IN (
                    SELECT id FROM booking_reminders
                    WHERE status = 'scheduled' AND remind_at <= CURRENT_TIMESTAMP
                    ORDER BY remind_at
                    LIMIT $1
                    FOR UPDATE SKIP LOCKED
                )
                AND a.id = r.account_id
                RETURNING r.*, a.first_name
                """,
                (limit,),
            )
        )
        if not due:
            return 0
        template = await self.get_active_template("booking_reminder")
        for row in due:
            target = row.get("target_date")
            for_date = f" for {target.strftime('%A %d %b')}" if isinstance(target, date) else ""
            note = row.get("note")
            copy = render(
                template,
                {
                    "first_name": row.get("first_name") or "",
                    "for_date": for_date,
                    "date": target.strftime("%d %b") if isinstance(target, date) else "",
                    "day": target.strftime("%A") if isinstance(target, date) else "",
                    "note": f" Note: {note}" if note else "",
                },
                seed=str(row["id"]),
            ) if template else {"title": "Time to book your round", "body": "Tee times are open now."}
            action_url = f"/player/book?date={target.isoformat()}" if isinstance(target, date) else "/player/book"
            try:
                await notification_service.publish_user_notification(
                    user_id=str(row["account_id"]),
                    notification_type="booking_reminder",
                    title=copy["title"],
                    message=copy["body"],
                    data={
                        "reminder_id": str(row["id"]),
                        "target_date": target.isoformat() if isinstance(target, date) else None,
                        "note": note,
                    },
                    action_url=action_url,
                    channels=(template or {}).get("channels"),
                    idempotency_key=f"booking_reminder:{row['id']}",
                    idempotency_ttl_seconds=24 * 3600,
                )
            except Exception as e:
                logger.error(f"booking reminder {row['id']}: send failed: {e}")
        return len(due)

    # ------------------------------------------------------------------ #
    # Daily booking nudge
    # ------------------------------------------------------------------ #

    async def nudge_candidates(self, now_local: datetime, default_time: str, lookahead_days: int, limit: int = 500) -> List[Dict[str, Any]]:
        """Active golfers whose nudge time has passed today, who haven't been
        nudged today and have no confirmed booking in the lookahead window."""
        today = now_local.date()
        return await self.db.select(
            """
            SELECT a.id, a.first_name, a.last_name, a.title, a.account_type
            FROM accounts a
            LEFT JOIN booking_nudge_preferences p ON p.account_id = a.id
            WHERE a.is_active = true
              AND COALESCE(a.is_guest, false) = false
              AND a.account_type = 'golfer'
              AND COALESCE(p.enabled, true) = true
              AND (p.last_nudged_on IS NULL OR p.last_nudged_on < $1)
              AND COALESCE(p.nudge_time, $2::time) <= $3::time
              AND NOT EXISTS (
                  SELECT 1 FROM tee_time_bookings b
                  JOIN tee_times t ON t.id = b.tee_time_id
                  WHERE b.booking_status = ANY($4::text[])
                    AND t.tee_date BETWEEN $1 AND $1 + $5::int
                    AND (
                        b.account_id = a.id
                        -- tagged as a player on someone else's booking
                        OR EXISTS (
                            SELECT 1 FROM tee_time_booking_players bp
                            WHERE bp.booking_id = b.id AND bp.account_id = a.id
                        )
                    )
              )
            ORDER BY a.id
            LIMIT $6
            """,
            (
                today,
                datetime.strptime(default_time, "%H:%M").time(),
                now_local.time().replace(tzinfo=None),
                list(CONFIRMED_BOOKING_STATUSES),
                int(lookahead_days),
                limit,
            ),
        ) or []

    async def claim_nudge(self, account_id: str, today: date) -> bool:
        claimed = _rows(
            await self.db.commit(
                """
                INSERT INTO booking_nudge_preferences (account_id, last_nudged_on)
                VALUES ($1, $2)
                ON CONFLICT (account_id) DO UPDATE
                    SET last_nudged_on = EXCLUDED.last_nudged_on, updated_at = CURRENT_TIMESTAMP
                    WHERE booking_nudge_preferences.last_nudged_on IS NULL
                       OR booking_nudge_preferences.last_nudged_on < EXCLUDED.last_nudged_on
                RETURNING account_id
                """,
                (account_id, today),
            )
        )
        return bool(claimed)

    async def _tomorrow_sheet(self, tomorrow: date) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT tee_time,
                   (COALESCE(is_available, true) AND NOT COALESCE(is_cancelled, false)
                    AND COALESCE(current_players, 0) < COALESCE(max_players, 4)) AS open
            FROM tee_times WHERE tee_date = $1 ORDER BY tee_time
            """,
            (tomorrow,),
        ) or []
        return [{"tee_time": r["tee_time"], "open": bool(r["open"])} for r in rows]

    async def _usual_and_balance(self, account_id: str):
        usual = await self.db.select(
            """
            SELECT t.tee_time, COUNT(*) AS n
            FROM tee_time_bookings b JOIN tee_times t ON t.id = b.tee_time_id
            WHERE b.account_id = $1 AND b.booking_status = ANY($2::text[])
            GROUP BY t.tee_time ORDER BY n DESC, MAX(t.tee_date) DESC LIMIT 1
            """,
            (account_id, list(CONFIRMED_BOOKING_STATUSES)),
        )
        wallet = await self.db.select(
            """
            SELECT w.balance, EXISTS (SELECT 1 FROM wallet_transactions t WHERE t.account_id = w.account_id) AS used
            FROM wallets w WHERE w.account_id = $1
            """,
            (account_id,),
        )
        # Two or more bookings at the same time make it their "usual".
        usual_time = usual[0]["tee_time"] if usual and int(usual[0]["n"]) >= 2 else None
        balance = float(wallet[0]["balance"]) if wallet else None
        # Only someone who has topped up or paid with the wallet gets "top up".
        uses_wallet = bool(wallet and wallet[0]["used"])
        return usual_time, balance, uses_wallet

    async def compose_nudge(
        self,
        account: Dict[str, Any],
        today: date,
        flags_by_key: Dict[str, Dict[str, Any]],
        sheet: Optional[List[Dict[str, Any]]] = None,
        templates: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """{type, title, body, tone, channels} for one golfer today, or None
        when the template is switched off. Smart reminders (usual time,
        filling up, wallet low) only when that feature is on for them."""
        from src.modules.config.flags import account_feature_enabled
        from .smart_nudge import display_name, pick_message, without_pidgin

        templates = templates if templates is not None else {}

        async def template_for(key: str):
            if key not in templates:
                templates[key] = await self.get_active_template(key)
            return templates[key]

        account_id = str(account["id"])
        values: Dict[str, Any] = {
            "first_name": account.get("first_name") or "there",
            "day": today.strftime("%A"),
            "date": today.strftime("%d %b"),
        }
        key = "booking_nudge"
        if account_feature_enabled(flags_by_key, "smart_booking_nudges", account):
            tomorrow = today + timedelta(days=1)
            if sheet is None:
                sheet = await self._tomorrow_sheet(tomorrow)
            usual, balance, uses_wallet = await self._usual_and_balance(account_id)
            key, extra = pick_message(
                name=display_name(account.get("title"), account.get("first_name"), account.get("last_name")),
                usual=usual, sheet=sheet, balance=balance, tomorrow=tomorrow, uses_wallet=uses_wallet,
            )
            values.update(extra)
        template = await template_for(key)
        if template is None and key != "booking_nudge":
            key, template = "booking_nudge", await template_for("booking_nudge")
        if template is None:
            return None
        if not account_feature_enabled(flags_by_key, "pidgin_notifications", account):
            template = without_pidgin(template)
        copy = render(template, values, seed=account_id, on=today)
        return {"type": key, **copy, "channels": template.get("channels")}

    async def run_booking_nudges(self) -> int:
        settings = await settings_service.get_booking_nudge_settings()
        if not settings["enabled_globally"]:
            return 0
        if await self.get_active_template("booking_nudge") is None:
            return 0
        now_local = get_local_datetime()
        today = now_local.date()
        candidates = await self.nudge_candidates(now_local, settings["default_time"], settings["lookahead_days"])
        if not candidates:
            return 0
        flags_by_key = {f["key"]: f for f in await settings_service.get_feature_flags()}
        sheet = await self._tomorrow_sheet(today + timedelta(days=1))
        templates: Dict[str, Any] = {}
        sent = 0
        for account in candidates:
            account_id = str(account["id"])
            # Claim today's nudge in the DB before sending. The conditional
            # upsert only returns a row for the one worker that moved
            # last_nudged_on to today, so the 4 uvicorn workers (or
            # overlapping passes) can't double-send. A crash mid-send loses
            # one nudge rather than spamming the golfer on every pass.
            if not await self.claim_nudge(account_id, today):
                continue
            try:
                copy = await self.compose_nudge(account, today, flags_by_key, sheet, templates)
                if copy is None:
                    continue
                await notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type=copy["type"],
                    title=copy["title"],
                    message=copy["body"],
                    data={"tone": copy["tone"]},
                    action_url="/player/transactions" if copy["type"] == "booking_nudge_wallet" else "/player/book",
                    channels={**(copy.get("channels") or {}), "email": False},
                    idempotency_key=f"booking_nudge:{account_id}:{today.isoformat()}",
                    idempotency_ttl_seconds=26 * 3600,
                )
                sent += 1
            except Exception as e:
                logger.error(f"booking nudge {account_id}: send failed: {e}")
        return sent

