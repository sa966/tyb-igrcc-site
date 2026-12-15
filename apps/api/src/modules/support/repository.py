"""SQL for in-app support requests and their message threads."""

from typing import Any, Dict, List, Optional, Tuple

from src import Database


def _one(rows) -> Optional[Dict[str, Any]]:
    return dict(rows[0]) if rows else None


# Request row plus golfer, booking and payment summaries.
REQUEST_SELECT = """
    SELECT r.id, r.reference, r.account_id, r.category, r.subject, r.message,
           r.booking_id, r.payment_id, r.status, r.assigned_to,
           r.last_message_at, r.resolved_at, r.created_at, r.updated_at,
           a.first_name AS golfer_first_name, a.last_name AS golfer_last_name,
           a.email AS golfer_email, a.phone_number AS golfer_phone, a.tybid AS golfer_tybid,
           b.booking_reference, b.total_price AS booking_total_price,
           b.booking_status, t.tee_date, t.tee_time,
           p.reference AS payment_reference, p.amount AS payment_amount,
           p.status AS payment_status
    FROM support_requests r
    JOIN accounts a ON a.id = r.account_id
    LEFT JOIN tee_time_bookings b ON b.id = r.booking_id
    LEFT JOIN tee_times t ON t.id = b.tee_time_id
    LEFT JOIN payments p ON p.id = r.payment_id
"""


def _like(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SupportRepository:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------ accounts

    async def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT id, first_name, last_name, email, phone_number, tybid, account_type, is_active
            FROM accounts WHERE id = $1
            """,
            (account_id,),
        )
        return _one(rows)

    async def staff_account_ids(self) -> List[str]:
        rows = await self.db.select(
            """
            SELECT id FROM accounts
            WHERE account_type IN ('admin', 'staff') AND COALESCE(is_active, true) = true
            """,
            (),
        )
        return [str(r["id"]) for r in rows or []]

    async def booking_belongs_to(self, booking_id: str, account_id: str) -> bool:
        rows = await self.db.select(
            "SELECT 1 FROM tee_time_bookings WHERE id = $1 AND account_id = $2",
            (booking_id, account_id),
        )
        return bool(rows)

    async def payment_belongs_to(self, payment_id: str, account_id: str) -> bool:
        """Payments have no owner column: they're the golfer's when the
        metadata says so, they created it, or it paid for something of theirs."""
        rows = await self.db.select(
            """
            SELECT 1 FROM payments p
            WHERE p.id = $1::uuid AND (
                   p.metadata->>'account_id' = $2::text
                OR p.created_by = $2::uuid
                OR EXISTS (SELECT 1 FROM tee_time_bookings WHERE payment_id = p.id AND account_id = $2::uuid)
                OR EXISTS (SELECT 1 FROM account_memberships WHERE payment_id = p.id AND account_id = $2::uuid)
                OR EXISTS (SELECT 1 FROM tournament_registrations WHERE payment_id = p.id AND account_id = $2::uuid)
                OR EXISTS (SELECT 1 FROM round_participants WHERE payment_id = p.id AND account_id = $2::uuid)
                OR EXISTS (SELECT 1 FROM wallet_transactions WHERE payment_id = p.id AND account_id = $2::uuid)
            )
            """,
            (payment_id, account_id),
        )
        return bool(rows)

    # ------------------------------------------------------------- limits

    async def count_active(self, account_id: str) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM support_requests
            WHERE account_id = $1 AND status IN ('open', 'in_progress')
            """,
            (account_id,),
        )
        return int((_one(rows) or {}).get("n") or 0)

    async def count_created_since(self, account_id: str, hours: int) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM support_requests
            WHERE account_id = $1 AND created_at > now() - ($2::int * INTERVAL '1 hour')
            """,
            (account_id, int(hours)),
        )
        return int((_one(rows) or {}).get("n") or 0)

    # ----------------------------------------------------------- requests

    async def insert_request(self, fields: Dict[str, Any]) -> str:
        rows = await self.db.select(
            """
            INSERT INTO support_requests
                (reference, account_id, category, subject, message, booking_id, payment_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
            """,
            (
                fields["reference"],
                fields["account_id"],
                fields["category"],
                fields["subject"],
                fields["message"],
                fields.get("booking_id"),
                fields.get("payment_id"),
            ),
        )
        return str(rows[0]["id"])

    async def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(f"{REQUEST_SELECT} WHERE r.id = $1", (request_id,))
        return _one(rows)

    async def list_for_account(self, account_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            {REQUEST_SELECT}
            WHERE r.account_id = $1
            ORDER BY r.last_message_at DESC, r.created_at DESC
            LIMIT $2
            """,
            (account_id, int(limit)),
        )
        return [dict(r) for r in rows or []]

    async def admin_list(
        self,
        status: Optional[str],
        category: Optional[str],
        q: Optional[str],
        page: int,
        page_size: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        where = """
            WHERE ($1::text IS NULL OR r.status = $1::text)
              AND ($2::text IS NULL OR r.category = $2::text)
              AND ($3::text IS NULL
                   OR r.reference ILIKE $3::text
                   OR r.subject ILIKE $3::text
                   OR COALESCE(a.first_name, '') || ' ' || COALESCE(a.last_name, '') ILIKE $3::text
                   OR a.email ILIKE $3::text
                   OR a.tybid ILIKE $3::text)
        """
        params = (status, category, _like(q) if q else None)
        rows = await self.db.select(
            f"""
            {REQUEST_SELECT}
            {where}
            ORDER BY r.last_message_at DESC, r.created_at DESC
            LIMIT $4 OFFSET $5
            """,
            params + (int(page_size), int((page - 1) * page_size)),
        )
        total_rows = await self.db.select(
            f"""
            SELECT COUNT(*)::int AS n
            FROM support_requests r JOIN accounts a ON a.id = r.account_id
            {where}
            """,
            params,
        )
        return [dict(r) for r in rows or []], int((_one(total_rows) or {}).get("n") or 0)

    async def status_counts(self) -> Dict[str, int]:
        rows = await self.db.select(
            "SELECT status, COUNT(*)::int AS n FROM support_requests GROUP BY status",
            (),
        )
        return {str(r["status"]): int(r["n"] or 0) for r in rows or []}

    async def set_status_after_message(self, request_id: str, status: str) -> None:
        """Bumps last_message_at and moves the request to `status`
        (resolved stamps resolved_at; open/in_progress clear it)."""
        await self.db.commit(
            """
            UPDATE support_requests
            SET status = $2::text,
                resolved_at = CASE
                    WHEN $2::text = 'resolved' THEN COALESCE(CASE WHEN status = 'resolved' THEN resolved_at END, now())
                    WHEN $2::text IN ('open', 'in_progress') THEN NULL
                    ELSE resolved_at END,
                last_message_at = now(), updated_at = now()
            WHERE id = $1
            """,
            (request_id, status),
        )

    async def update_request(
        self, request_id: str, status: Optional[str], assigned_to: Optional[str], set_assigned: bool
    ) -> None:
        await self.db.commit(
            """
            UPDATE support_requests
            SET status = COALESCE($2::text, status),
                resolved_at = CASE
                    WHEN $2::text = 'resolved' THEN COALESCE(CASE WHEN status = 'resolved' THEN resolved_at END, now())
                    WHEN $2::text IN ('open', 'in_progress') THEN NULL
                    ELSE resolved_at END,
                assigned_to = CASE WHEN $4::boolean THEN $3::uuid ELSE assigned_to END,
                updated_at = now()
            WHERE id = $1
            """,
            (request_id, status, assigned_to, bool(set_assigned)),
        )

    # ----------------------------------------------------------- messages

    async def insert_message(
        self, request_id: str, author_account_id: Optional[str], author_role: str, body: str
    ) -> None:
        await self.db.commit(
            """
            INSERT INTO support_messages (request_id, author_account_id, author_role, body)
            VALUES ($1, $2, $3, $4)
            """,
            (request_id, author_account_id, author_role, body),
        )

    async def list_messages(self, request_id: str) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT m.id, m.author_account_id, m.author_role, m.body, m.created_at,
                   a.first_name AS author_first_name, a.last_name AS author_last_name
            FROM support_messages m
            LEFT JOIN accounts a ON a.id = m.author_account_id
            WHERE m.request_id = $1
            ORDER BY m.created_at, m.id
            """,
            (request_id,),
        )
        return [dict(r) for r in rows or []]
