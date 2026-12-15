"""
The public member repository's requests (member_change_requests):
- profile: a member updates their own details (once: afterwards the
  repository shows a thank-you instead of their card).
- add_member: a family / corporate main member adds someone it covers.
- plan: a member says their membership plan is wrong.
- join: someone not in the repository asks to be added (no account yet).
Every request waits for staff approval.

An approved family member / colleague gets an account linked to the main
member (accounts.primary_account_id) with the main member's Membership ID plus
/N (TYB/A189/1), and a copy of the main member's membership rows; the
trg_account_memberships_mirror_linked trigger keeps those copies in step.
"""
import json
import re
import uuid
from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from oguild.response import Error

from src.core.manager import BaseManager

from .active import club_today
from .util import member_name_key

KINDS = ("profile", "add_member", "join", "plan")
GROUP_PLAN_TYPES = ("family", "corporate")
MAX_PENDING_PER_MEMBER = 5
NAME_FIELDS = ("first_name", "middle_name", "last_name")
PROFILE_FIELDS = ("title", *NAME_FIELDS, "date_of_birth", "gender", "handicap", "joined_date")
ADD_MEMBER_FIELDS = ("title", *NAME_FIELDS, "date_of_birth", "gender", "relationship")
JOIN_FIELDS = (*PROFILE_FIELDS, "membership_plan_id", "note")
# Only names and date of birth are compulsory (the club's instruction); contact is checked separately.
PROFILE_REQUIRED = ("first_name", "last_name", "date_of_birth")
ADD_MEMBER_REQUIRED = PROFILE_REQUIRED
JOIN_REQUIRED = (*PROFILE_REQUIRED, "membership_plan_id")
CLUB_DESK_EMAIL = "support@tybigrcc.ng"
FIELD_LABELS = {
    "title": "title", "first_name": "first name", "middle_name": "middle name", "last_name": "surname",
    "date_of_birth": "date of birth", "gender": "gender", "handicap": "handicap",
    "joined_date": "date joined", "relationship": "relationship", "membership_plan_id": "membership plan",
}
# Request field -> accounts column, for the fields that live on accounts.
ACCOUNT_COLUMNS = {
    "title": "title", "first_name": "first_name", "middle_name": "middle_name",
    "last_name": "last_name", "date_of_birth": "date_of_birth", "gender": "gender",
    "joined_date": "joined_date",
}


def _text(value: Any, label: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value)).strip()
    if len(text) > limit:
        raise Error(f"{label} is too long", 400)
    if re.search(r"[<>{}\\]", text):
        raise Error(f"{label} has characters that aren't allowed", 400)
    return text


def _date(value: Any, label: str, earliest: date) -> str:
    try:
        parsed = date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        raise Error(f"{label} must be a date", 400)
    if parsed < earliest or parsed > club_today():
        raise Error(f"{label} isn't a plausible date", 400)
    return parsed.isoformat()


def clean_changes(raw: Any, allowed: tuple) -> Dict[str, Any]:
    """Validate a submission's fields; blank fields mean "no change"."""
    if not isinstance(raw, dict):
        raise Error("Changes must be an object", 400)
    out: Dict[str, Any] = {}
    for key in allowed:
        value = raw.get(key)
        if value is None or str(value).strip() == "":
            continue
        if key in NAME_FIELDS:
            out[key] = _text(value, key.replace("_", " ").capitalize(), 60)
        elif key == "title":
            out[key] = _text(value, "Title", 40)
        elif key == "relationship":
            out[key] = _text(value, "Relationship", 40)
        elif key == "note":
            out[key] = _text(value, "Note", 500)
        elif key == "gender":
            gender = str(value).strip().lower()
            if gender not in ("male", "female"):
                raise Error("Gender must be male or female", 400)
            out[key] = gender
        elif key == "date_of_birth":
            out[key] = _date(value, "Date of birth", date(1900, 1, 1))
        elif key == "joined_date":
            out[key] = _date(value, "Date joined", date(1950, 1, 1))
        elif key == "membership_plan_id":
            try:
                out[key] = str(uuid.UUID(str(value)))
            except (ValueError, TypeError, AttributeError):
                raise Error("Choose a membership plan", 400)
        elif key == "handicap":
            try:
                handicap = round(float(value), 1)
            except (TypeError, ValueError):
                raise Error("Handicap must be a number", 400)
            if not -10 <= handicap <= 54:
                raise Error("Handicap must be between -10 and 54", 400)
            out[key] = handicap
    return out


def require_fields(changes: Dict[str, Any], required: tuple) -> None:
    missing = [FIELD_LABELS[k] for k in required if k not in changes]
    if missing:
        raise Error(f"Fill in: {', '.join(missing)}", 400)


def clean_people(raw: Any) -> List[Dict[str, Any]]:
    """Validate every person in a bulk add_member submission before any is queued."""
    if not isinstance(raw, list) or not raw:
        raise Error("Add at least one person", 400)
    if len(raw) > MAX_PENDING_PER_MEMBER:
        raise Error(f"Add up to {MAX_PENDING_PER_MEMBER} people at a time", 400)
    people: List[Dict[str, Any]] = []
    seen = set()
    for n, item in enumerate(raw, 1):
        problem = None
        try:
            changes = clean_changes(item, ADD_MEMBER_FIELDS)
            require_fields(changes, ADD_MEMBER_REQUIRED)
        except HTTPException as exc:
            # Error raises at once; label the person outside the handler so it isn't re-raised as is.
            problem = exc.detail.get("message") if isinstance(exc.detail, dict) else str(exc.detail)
        if problem:
            raise Error(f"Person {n}: {problem}", 400)
        key = (member_name_key(changes["first_name"], changes["last_name"]), changes["date_of_birth"])
        if key in seen:
            raise Error(f"Person {n} is listed twice", 400)
        seen.add(key)
        people.append(changes)
    return people


def clean_contact(email: Optional[str], phone: Optional[str]) -> tuple:
    """The submitter's email (compulsory) and phone (optional, "" when not given)."""
    email = (email or "").strip().lower()
    phone = re.sub(r"[\s()-]", "", phone or "")
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]+\.[a-z]{2,}", email) or len(email) > 120:
        raise Error("Enter a valid email address", 400)
    if phone and not re.fullmatch(r"\+?\d{7,15}", phone):
        raise Error("Enter a valid phone number", 400)
    return email, phone


def contact_line(email: Optional[str], phone: Optional[str]) -> str:
    """Email and phone as one line for staff."""
    return " · ".join(part for part in clean_contact(email, phone) if part)


class MemberChangeRequests(BaseManager):
    async def _member(self, public_id: str) -> Dict[str, Any]:
        try:
            public_uuid = str(uuid.UUID(str(public_id)))
        except (ValueError, TypeError, AttributeError):
            raise Error("Member not found", 404)
        rows = await self.db.select(
            "SELECT id, tybid, primary_account_id, profile_image_url FROM accounts WHERE public_id = $1 AND is_active = true",
            (public_uuid,),
        )
        if not rows:
            raise Error("Member not found", 404)
        return dict(rows[0])

    async def _current_plan_type(self, account_id: str) -> Optional[str]:
        rows = await self.db.select(
            """
            SELECT LOWER(mp.membership_type) AS membership_type
            FROM account_memberships am JOIN membership_plans mp ON mp.id = am.membership_plan_id
            WHERE am.account_id = $1 AND LOWER(COALESCE(am.status, '')) NOT IN ('pending', 'cancelled')
            ORDER BY am.end_date DESC LIMIT 1
            """,
            (str(account_id),),
        )
        return rows[0]["membership_type"] if rows else None

    async def public_extras(self, account_id: str) -> Dict[str, Any]:
        """What the repository needs beyond the member card: who the
        membership covers, whether more can be added, and pending reviews."""
        rows = await self.db.select(
            "SELECT primary_account_id FROM accounts WHERE id = $1", (str(account_id),)
        )
        primary_id = rows[0]["primary_account_id"] if rows else None
        main_id = str(primary_id or account_id)
        linked = await self.db.select(
            """
            SELECT public_id, title, first_name, middle_name, last_name, membership_number, member_relationship
            FROM accounts WHERE primary_account_id = $1 AND is_active = true ORDER BY tybid
            """,
            (main_id,),
        )
        main = None
        if primary_id:
            main_rows = await self.db.select(
                "SELECT public_id, title, first_name, middle_name, last_name, membership_number FROM accounts WHERE id = $1",
                (main_id,),
            )
            main = dict(main_rows[0]) if main_rows else None
        plan_type = await self._current_plan_type(main_id)
        pending = await self.db.select(
            "SELECT kind, COUNT(*) AS n FROM member_change_requests WHERE account_id = $1 AND status = 'pending' GROUP BY kind",
            (str(account_id),),
        )
        return {
            "profile_submitted": await self._profile_submitted(str(account_id)),
            "plan_type": plan_type,
            "can_add_members": not primary_id and plan_type in GROUP_PLAN_TYPES,
            "main_member": main,
            "linked_members": [dict(r) for r in linked or []],
            "pending_requests": {r["kind"]: int(r["n"]) for r in pending or []},
        }

    async def submit(
        self, public_id: str, kind: str, raw_changes: Any,
        photo_url: Optional[str] = None, email: Optional[str] = None, phone: Optional[str] = None,
    ) -> Dict[str, Any]:
        """A member's own details apply at once; adding someone to a family /
        corporate membership waits for staff. Either way the submitter's email
        and phone are kept on the row (for the club to follow up), never
        written to the account: they are sign-in identifiers, and this page is
        public."""
        if kind not in KINDS:
            raise Error("Unknown request type", 400)
        member = await self._member(public_id)
        account_id = str(member["id"])
        contact = contact_line(email, phone)

        if kind == "profile":
            changes = clean_changes(raw_changes, PROFILE_FIELDS)
            require_fields(changes, PROFILE_REQUIRED)
            if await self._profile_submitted(account_id):
                raise Error(f"Your profile has already been updated. Contact the club desk at {CLUB_DESK_EMAIL}.", 409)
            result = await self._queue(account_id, "profile", changes, photo_url, contact)
            await self._alert("Profile update", f"{changes['first_name']} {changes['last_name']} updated their details")
            return result

        if kind == "plan":
            changes = clean_changes(raw_changes, ("membership_plan_id",))
            require_fields(changes, ("membership_plan_id",))
            if member.get("primary_account_id"):
                raise Error("Your plan follows the main member's; ask them to correct it", 400)
            await self._active_plan(changes["membership_plan_id"])
            current = await self._latest_membership(account_id)
            if not current:
                raise Error("This member has no membership to correct", 400)
            if str(current["membership_plan_id"]) == changes["membership_plan_id"]:
                raise Error("That's already the plan on record", 400)
            await self._check_pending_cap(account_id)
            result = await self._queue(account_id, "plan", changes, None, contact)
            await self._alert("Plan correction", f"A member asks to change their plan to {(await self._active_plan(changes['membership_plan_id']))['plan_name']}")
            return result
        if kind == "join":
            raise Error("Unknown request type", 400)

        changes = clean_changes(raw_changes, ADD_MEMBER_FIELDS)
        require_fields(changes, ADD_MEMBER_REQUIRED)
        await self._check_can_add(member)
        await self._check_pending_cap(account_id)
        result = await self._queue(account_id, "add_member", changes, photo_url, contact)
        await self._alert("New family member / colleague", f"{changes['first_name']} {changes['last_name']} to be added to a membership")
        return result

    async def check_add_members(
        self, public_id: str, raw_people: Any, email: Optional[str] = None, phone: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Everything a bulk add_member submission must pass, so photos are
        only stored for a submission that will be queued."""
        people = clean_people(raw_people)
        contact_line(email, phone)
        member = await self._member(public_id)
        await self._check_can_add(member)
        await self._check_pending_cap(str(member["id"]), adding=len(people))
        return people

    async def submit_members(
        self, public_id: str, raw_people: Any, photo_urls: Optional[List[Optional[str]]] = None,
        email: Optional[str] = None, phone: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """A family / corporate main member adds several people at once: one
        request per person, all queued together or none."""
        people = await self.check_add_members(public_id, raw_people, email, phone)
        account_id = str((await self._member(public_id))["id"])
        contact = contact_line(email, phone)
        photos = list(photo_urls or [])
        results = []
        async with self.db.transaction():
            for n, changes in enumerate(people):
                photo_url = photos[n] if n < len(photos) else None
                results.append(await self._queue(account_id, "add_member", changes, photo_url, contact))
        names = ", ".join(f"{p['first_name']} {p['last_name']}" for p in people)
        title = "New family member / colleague" if len(people) == 1 else f"{len(people)} new family members / colleagues"
        await self._alert(title, f"{names} to be added to a membership")
        return results

    async def _check_can_add(self, member: Dict[str, Any]) -> None:
        if member.get("primary_account_id"):
            raise Error("Only the main member can add people to this membership", 400)
        if not member.get("tybid"):
            raise Error("This member doesn't have a Membership ID yet", 400)
        if await self._current_plan_type(str(member["id"])) not in GROUP_PLAN_TYPES:
            raise Error("Only family and corporate memberships can add people", 400)

    async def submit_join(
        self, raw_changes: Any, photo_url: Optional[str] = None,
        email: Optional[str] = None, phone: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Someone who isn't in the repository asks to be added, with the plan
        they hold. Staff approval creates their account and membership."""
        email, phone = clean_contact(email, phone)
        changes = clean_changes(raw_changes, JOIN_FIELDS)
        require_fields(changes, JOIN_REQUIRED)
        await self._active_plan(changes["membership_plan_id"])
        pending = await self.db.select(
            "SELECT COUNT(*) AS n FROM member_change_requests WHERE kind = 'join' AND status = 'pending' "
            "AND (contact = $1 OR contact LIKE $1 || ' ·%')",
            (email,),
        )
        if pending and int(pending[0]["n"]) >= 3:
            raise Error("You already have requests waiting for the club's review", 429)
        result = await self._queue(None, "join", {**changes, "email": email, "phone": phone}, photo_url, contact_line(email, phone))
        await self._alert("Asks to be added", f"{changes['first_name']} {changes['last_name']} is not in the repository")
        return result

    async def _alert(self, title: str, message: str) -> None:
        from src.services.staff_alerts import notify_staff

        await notify_staff(self.db, "member_request", title, message, "/memberships?tab=requests")

    async def _queue(self, account_id: Optional[str], kind: str, changes: Dict[str, Any],
                     photo_url: Optional[str], contact: str) -> Dict[str, Any]:
        rows = await self.db.select(
            """
            INSERT INTO member_change_requests (account_id, kind, changes, photo_url, contact)
            VALUES ($1, $2, $3::jsonb, $4, $5)
            RETURNING id, status, created_at
            """,
            (account_id, kind, json.dumps(changes), photo_url, contact),
        )
        return {**dict(rows[0]), "applied": False}

    async def _profile_submitted(self, account_id: str) -> bool:
        """Locked: the member updated their profile once (a rejected update can
        be redone) and staff haven't reopened it, or staff locked it."""
        rows = await self.db.select(
            "SELECT 1 FROM accounts WHERE id = $1 AND repository_locked "
            "UNION ALL "
            "SELECT 1 FROM member_change_requests WHERE account_id = $1 AND kind = 'profile' "
            "AND status IN ('pending', 'approved') AND reopened_at IS NULL LIMIT 1",
            (str(account_id),),
        )
        return bool(rows)

    async def repository_locked(self, account_id: str) -> bool:
        return await self._profile_submitted(str(account_id))

    async def set_repository_lock(self, account_id: str, locked: bool) -> Dict[str, Any]:
        """Staff: lock the member's repository profile, or let them update it once more."""
        if not locked:
            await self.db.commit(
                "UPDATE member_change_requests SET reopened_at = NOW(), updated_at = NOW() "
                "WHERE account_id = $1 AND kind = 'profile' AND status IN ('pending', 'approved') "
                "AND reopened_at IS NULL",
                (str(account_id),),
            )
        rows = await self.db.select(
            "UPDATE accounts SET repository_locked = $2 WHERE id = $1 RETURNING id", (str(account_id), locked)
        )
        if not rows:
            raise Error("Account not found", 404)
        return {"repository_locked": locked}

    async def _check_pending_cap(self, account_id: str, adding: int = 1) -> None:
        pending = await self.db.select(
            "SELECT COUNT(*) AS n FROM member_change_requests WHERE account_id = $1 AND status = 'pending'",
            (account_id,),
        )
        waiting = int(pending[0]["n"]) if pending else 0
        if waiting + adding <= MAX_PENDING_PER_MEMBER:
            return
        if waiting >= MAX_PENDING_PER_MEMBER:
            raise Error("There are already requests waiting for review for this member", 429)
        room = MAX_PENDING_PER_MEMBER - waiting
        raise Error(f"Only {room} more {'person' if room == 1 else 'people'} can wait for review right now", 429)

    async def _active_plan(self, plan_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT id, plan_name, membership_type FROM membership_plans WHERE id = $1 AND is_active = true",
            (str(plan_id),),
        )
        if not rows:
            raise Error("Choose a membership plan", 400)
        return dict(rows[0])

    async def _latest_membership(self, account_id: str) -> Optional[Dict[str, Any]]:
        """The member's own latest membership row (not an unpaid checkout, not a copy)."""
        rows = await self.db.select(
            """
            SELECT id, membership_plan_id FROM account_memberships
            WHERE account_id = $1 AND mirrored_from IS NULL
              AND LOWER(COALESCE(status, '')) NOT IN ('pending', 'cancelled')
            ORDER BY end_date DESC LIMIT 1
            """,
            (str(account_id),),
        )
        return dict(rows[0]) if rows else None

    async def public_plans(self) -> list:
        rows = await self.db.select(
            """
            SELECT id, plan_name, membership_type, description, duration_months, final_price, base_price, benefits
            FROM membership_plans WHERE is_active = true ORDER BY plan_name
            """,
            (),
        )
        return [public_plan(dict(r)) for r in rows or []]

    async def list_requests(
        self,
        status: Optional[str] = "pending",
        page: int = 1,
        page_size: int = 50,
        kind: Optional[str] = None,
        q: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        sort: Optional[str] = None,
    ) -> Dict[str, Any]:
        clauses, params = [], []

        def add(value: Any) -> str:
            params.append(value)
            return f"${len(params)}"

        if status:
            clauses.append(f"r.status = {add(status)}")
        if kind:
            clauses.append(f"r.kind = {add(kind)}")
        if date_from:
            clauses.append(f"r.created_at >= {add(date_from)}::date")
        if date_to:
            clauses.append(f"r.created_at < ({add(date_to)}::date + 1)")
        if q:
            like = add("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
            clauses.append(
                f"""(CONCAT_WS(' ', a.first_name, a.middle_name, a.last_name, a.email, a.phone_number,
                                a.membership_number, a.tybid, r.contact,
                                r.changes->>'first_name', r.changes->>'last_name',
                                r.changes->>'firstName', r.changes->>'lastName') ILIKE {like})"""
            )
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        newest_first = sort == "newest" or (sort != "oldest" and status != "pending")
        offset = (page - 1) * page_size
        rows = await self.db.select(
            f"""
            SELECT r.id, r.kind, r.changes, r.photo_url, r.contact, r.status, r.review_note,
                   r.reviewed_at, r.created_at, r.created_account_id,
                   r.account_id, a.title, a.first_name, a.middle_name, a.last_name,
                   a.date_of_birth, a.gender, a.joined_date, a.profile_image_url,
                   a.membership_number, a.tybid, a.email, a.phone_number AS phone,
                   (SELECT plan_name FROM membership_plans WHERE id::text = r.changes->>'membership_plan_id') AS requested_plan_name,
                   (SELECT mp.plan_name FROM account_memberships am JOIN membership_plans mp ON mp.id = am.membership_plan_id
                    WHERE am.account_id = a.id AND am.mirrored_from IS NULL
                      AND LOWER(COALESCE(am.status, '')) NOT IN ('pending', 'cancelled')
                    ORDER BY am.end_date DESC LIMIT 1) AS current_plan_name,
                   (SELECT g.handicap FROM golfers g WHERE g.account_id = a.id LIMIT 1) AS handicap,
                   TRIM(CONCAT_WS(' ', rv.first_name, rv.last_name)) AS reviewed_by_name,
                   COUNT(*) OVER () AS total
            FROM member_change_requests r
            LEFT JOIN accounts a ON a.id = r.account_id
            LEFT JOIN accounts rv ON rv.id = r.reviewed_by
            {where}
            ORDER BY r.created_at {"DESC" if newest_first else "ASC"}, r.id
            LIMIT {int(page_size)} OFFSET {int(offset)}
            """,
            tuple(params),
        )
        items = []
        for row in rows or []:
            item = dict(row)
            item.pop("total", None)
            if isinstance(item.get("changes"), str):
                item["changes"] = json.loads(item["changes"])
            items.append(item)
        total = int(rows[0]["total"]) if rows else 0
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def _pending(self, request_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT * FROM member_change_requests WHERE id = $1 FOR UPDATE", (str(request_id),)
        )
        if not rows:
            raise Error("Request not found", 404)
        request = dict(rows[0])
        if request["status"] != "pending":
            raise Error(f"This request was already {request['status']}", 409)
        if isinstance(request.get("changes"), str):
            request["changes"] = json.loads(request["changes"])
        return request

    async def approve(self, request_id: str, staff_id: str, note: Optional[str] = None) -> Dict[str, Any]:
        async with self.db.transaction():
            request = await self._pending(request_id)
            created_account_id = None
            kind = request["kind"]
            if kind == "profile":
                await self._apply_profile(str(request["account_id"]), request["changes"], request.get("photo_url"))
            elif kind == "plan":
                await self._change_plan(str(request["account_id"]), request["changes"]["membership_plan_id"])
            elif kind == "join":
                created_account_id = await self._create_member(request["changes"], request.get("photo_url"))
            else:
                created_account_id = await self._add_linked_member(
                    str(request["account_id"]), request["changes"], request.get("photo_url")
                )
            await self.db.commit(
                """
                UPDATE member_change_requests
                SET status = 'approved', review_note = $2, reviewed_by = $3, reviewed_at = NOW(),
                    created_account_id = $4, updated_at = NOW()
                WHERE id = $1
                """,
                (str(request_id), note, str(staff_id), created_account_id),
            )
        return {"id": str(request_id), "status": "approved", "created_account_id": created_account_id}

    async def reject(self, request_id: str, staff_id: str, note: Optional[str] = None) -> Dict[str, Any]:
        async with self.db.transaction():
            await self._pending(request_id)
            await self.db.commit(
                """
                UPDATE member_change_requests
                SET status = 'rejected', review_note = $2, reviewed_by = $3, reviewed_at = NOW(), updated_at = NOW()
                WHERE id = $1
                """,
                (str(request_id), note, str(staff_id)),
            )
        return {"id": str(request_id), "status": "rejected"}

    async def _apply_profile(self, account_id: str, changes: Dict[str, Any], photo_url: Optional[str]) -> None:
        columns = {ACCOUNT_COLUMNS[k]: v for k, v in changes.items() if k in ACCOUNT_COLUMNS}
        for key in ("date_of_birth", "joined_date"):
            if key in columns:
                columns[key] = date.fromisoformat(columns[key])
        if photo_url:
            columns["profile_image_url"] = photo_url
        if columns:
            sets = ", ".join(f"{col} = ${i + 2}" for i, col in enumerate(columns))
            await self.db.commit(
                f"UPDATE accounts SET {sets}, updated_at = NOW() WHERE id = $1",
                (account_id, *columns.values()),
            )
        if "handicap" in changes:
            updated = await self.db.select(
                """
                UPDATE golfers SET handicap = $2, handicap_source = 'staff', handicap_confirmed_at = NOW(), updated_at = NOW()
                WHERE account_id = $1 RETURNING id
                """,
                (account_id, changes["handicap"]),
            )
            if not updated:
                await self.db.commit(
                    """
                    INSERT INTO golfers (account_id, handicap, handicap_source, handicap_confirmed_at)
                    VALUES ($1, $2, 'staff', NOW())
                    """,
                    (account_id, changes["handicap"]),
                )

    async def _change_plan(self, account_id: str, plan_id: str) -> None:
        await self._active_plan(plan_id)
        current = await self._latest_membership(account_id)
        if not current:
            raise Error("This member no longer has a membership to correct", 409)
        # Copies on linked members follow via trg_account_memberships_mirror_linked.
        await self.db.commit(
            "UPDATE account_memberships SET membership_plan_id = $2, updated_at = NOW() WHERE id = $1",
            (str(current["id"]), str(plan_id)),
        )

    async def _create_member(self, changes: Dict[str, Any], photo_url: Optional[str]) -> str:
        """An approved join request: the account, a Membership ID, and this
        year's membership on the plan they gave, marked unpaid for staff to
        update once payment is confirmed."""
        from .period import ensure_account_membership_number
        from .repository import MembershipRepository

        await self._active_plan(changes["membership_plan_id"])
        username = await MembershipRepository(self.db).generate_golfer_username(
            changes["first_name"], changes["last_name"], changes.get("middle_name")
        )
        rows = await self.db.select(
            """
            INSERT INTO accounts (title, first_name, middle_name, last_name, date_of_birth, gender,
                                  profile_image_url, username, joined_date, account_type, is_active, is_verified)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'golfer', true, false)
            RETURNING id
            """,
            (
                changes.get("title"), changes["first_name"], changes.get("middle_name"), changes["last_name"],
                date.fromisoformat(changes["date_of_birth"]), changes.get("gender"), photo_url, username,
                date.fromisoformat(changes["joined_date"]) if changes.get("joined_date") else None,
            ),
        )
        new_id = str(rows[0]["id"])
        # Their email / phone become sign-in details only if no one else uses them.
        for column, value in (("email", changes.get("email")), ("phone_number", changes.get("phone"))):
            if value:
                await self.db.commit(
                    f"UPDATE accounts SET {column} = $2 WHERE id = $1 "
                    f"AND NOT EXISTS (SELECT 1 FROM accounts o WHERE o.{column} = $2)",
                    (new_id, value),
                )
        await self.db.commit(
            "INSERT INTO golfers (account_id, handicap, handicap_source, handicap_confirmed_at) VALUES ($1, $2, 'staff', NOW())",
            (new_id, changes.get("handicap")),
        )
        await ensure_account_membership_number(self.db, new_id)
        year = club_today().year
        await self.db.commit(
            """
            INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status, start_date, end_date)
            VALUES ($1, $2, 'PENDING', 'unpaid', $3, $4)
            """,
            (new_id, changes["membership_plan_id"], date(year, 1, 1), date(year, 12, 31)),
        )
        return new_id

    async def _add_linked_member(self, main_id: str, changes: Dict[str, Any], photo_url: Optional[str]) -> str:
        main = await self.db.select(
            "SELECT tybid, primary_account_id FROM accounts WHERE id = $1 FOR UPDATE", (main_id,)
        )
        if not main or not main[0]["tybid"] or main[0]["primary_account_id"]:
            raise Error("The main member can no longer add people to this membership", 409)
        if await self._current_plan_type(main_id) not in GROUP_PLAN_TYPES:
            raise Error("The main member's membership is no longer family or corporate", 409)
        base = main[0]["tybid"].strip()
        # The next /N under this member; suffixes are never reused while held.
        taken = await self.db.select(
            "SELECT tybid FROM accounts WHERE tybid LIKE $1", (base + "/%",)
        )
        suffixes = [int(t["tybid"].rsplit("/", 1)[1]) for t in taken or [] if t["tybid"].rsplit("/", 1)[1].isdigit()]
        tybid = f"{base}/{max(suffixes, default=0) + 1}"

        from .repository import MembershipRepository

        username = await MembershipRepository(self.db).generate_golfer_username(
            changes.get("first_name"), changes.get("last_name"), changes.get("middle_name")
        )
        dob = changes.get("date_of_birth")
        rows = await self.db.select(
            """
            INSERT INTO accounts (title, first_name, middle_name, last_name, date_of_birth, gender,
                                  profile_image_url, username, tybid, primary_account_id, member_relationship,
                                  account_type, is_active, is_verified)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'golfer', true, false)
            RETURNING id
            """,
            (
                changes.get("title"), changes["first_name"], changes.get("middle_name"), changes["last_name"],
                date.fromisoformat(dob) if dob else None, changes.get("gender"), photo_url,
                username, tybid, main_id, changes.get("relationship"),
            ),
        )
        new_id = str(rows[0]["id"])
        await self.db.commit("INSERT INTO golfers (account_id) VALUES ($1)", (new_id,))
        # Copy the main member's membership; the mirror trigger keeps it in step from here.
        await self.db.commit(
            """
            INSERT INTO account_memberships (account_id, membership_plan_id, membership_number, status,
                                             start_date, end_date, renewal_date, mirrored_from)
            SELECT $1, m.membership_plan_id, 'PENDING', m.status, m.start_date, m.end_date, m.renewal_date, m.id
            FROM account_memberships m
            WHERE m.account_id = $2 AND m.mirrored_from IS NULL
              AND LOWER(COALESCE(m.status, '')) <> 'pending'
            """,
            (new_id, main_id),
        )
        return new_id


def public_photo_ok(content_type: Optional[str], size: Optional[int]) -> None:
    if not (content_type or "").startswith("image/") or content_type == "image/svg+xml":
        raise Error("The photo must be an image (JPG, PNG or WebP)", 400)
    if size is not None and size > 5 * 1024 * 1024:
        raise Error("The photo must be 5 MB or smaller", 400)


REQUEST_KINDS = ("profile", "add_member", "plan", "join")


def plan_benefits(value: Any) -> List[str]:
    """The plan's benefits JSONB as a plain list of sentences, whatever shape it was saved in."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value.strip()] if value.strip() else []
    items: List[str] = []
    if isinstance(value, dict):
        value = [v if isinstance(v, str) else k for k, v in value.items() if v]
    for item in value if isinstance(value, list) else []:
        if isinstance(item, dict):
            item = item.get("text") or item.get("title") or item.get("name") or item.get("label")
        text = str(item).strip() if item is not None else ""
        if text:
            items.append(text)
    return items


def public_plan(row: Dict[str, Any]) -> Dict[str, Any]:
    """One active plan as the public site sees it (no recurring fee, no billing codes)."""
    return {
        "id": row["id"],
        "plan_name": row.get("plan_name"),
        "membership_type": row.get("membership_type"),
        "description": row.get("description"),
        "duration_months": row.get("duration_months"),
        "final_price": row.get("final_price"),
        "base_price": row.get("base_price"),
        "benefits": plan_benefits(row.get("benefits")),
    }


def staff_filter_kind(kind: Optional[str]) -> Optional[str]:
    if kind in (None, "", "all"):
        return None
    if kind not in REQUEST_KINDS:
        raise Error("Unknown request type", 400)
    return kind


def staff_filter_date(value: Optional[str], label: str) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise Error(f"{label} must be a date (YYYY-MM-DD)", 400)


def staff_list_params(status: Optional[str]) -> Optional[str]:
    if status in (None, "", "all"):
        return None
    if status not in ("pending", "approved", "rejected"):
        raise Error("Unknown status", 400)
    return status

