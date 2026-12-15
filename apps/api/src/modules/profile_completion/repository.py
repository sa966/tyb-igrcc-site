import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from src import Database
from src.modules.authentication.identity import hash_otp

EMAIL_CHANGE = "email_change"


def _one(rows) -> Optional[Dict[str, Any]]:
    if isinstance(rows, list):
        return dict(rows[0]) if rows else None
    if isinstance(rows, dict):
        return rows
    return None


class ProfileCompletionRepository:
    def __init__(self, db: Database):
        self.db = db

    # ---------------------------------------------------------------- status

    async def get_completion_row(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT a.id, a.email, a.is_verified, a.account_type, a.is_guest, a.gender,
                   a.first_name, a.last_name, a.phone_number, a.tybid,
                   g.handicap, g.handicap_confirmed_at, g.handicap_source,
                   g.profile_prompt_snoozed_until,
                   EXISTS (
                       SELECT 1 FROM handicap_change_requests r
                       WHERE r.account_id = a.id AND r.status = 'approved'
                   ) AS has_approved_handicap_request
            FROM accounts a
            LEFT JOIN golfers g ON g.account_id = a.id
            WHERE a.id = $1
            """,
            (account_id,),
        )
        return _one(rows)

    async def ensure_golfer(self, account_id: str) -> None:
        await self.db.commit(
            """
            INSERT INTO golfers (account_id) VALUES ($1)
            ON CONFLICT (account_id) DO NOTHING
            """,
            (account_id,),
        )

    async def snooze(self, account_id: str, until: datetime) -> None:
        await self.ensure_golfer(account_id)
        await self.db.commit(
            """
            UPDATE golfers SET profile_prompt_snoozed_until = $2,
                               updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
            """,
            (account_id, until),
        )

    async def confirm_handicap(
        self, account_id: str, handicap: float, source: str
    ) -> bool:
        """First-time confirmation only: refuses (False) once a handicap has
        been confirmed or set through an approved change request."""
        await self.ensure_golfer(account_id)
        rows = await self.db.select(
            """
            UPDATE golfers
            SET handicap = $2, playing_hcp = $2, handicap_source = $3,
                handicap_confirmed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
              AND handicap_confirmed_at IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM handicap_change_requests r
                  WHERE r.account_id = $1 AND r.status = 'approved'
              )
            RETURNING id
            """,
            (account_id, handicap, source),
        )
        return bool(rows)

    # ----------------------------------------------------------------- email

    async def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select("SELECT * FROM accounts WHERE id = $1", (account_id,))
        return _one(rows)

    async def email_owner(self, email: str, exclude_account_id: Optional[str]) -> Optional[str]:
        rows = await self.db.select(
            """
            SELECT id FROM accounts
            WHERE LOWER(email) = LOWER($1)
              AND ($2::uuid IS NULL OR id <> $2::uuid)
            LIMIT 1
            """,
            (email, exclude_account_id),
        )
        row = _one(rows)
        return str(row["id"]) if row else None

    async def phone_owner(self, phone: str, exclude_account_id: Optional[str]) -> Optional[str]:
        rows = await self.db.select(
            """
            SELECT id FROM accounts
            WHERE phone_number = $1
              AND ($2::uuid IS NULL OR id <> $2::uuid)
            LIMIT 1
            """,
            (phone, exclude_account_id),
        )
        row = _one(rows)
        return str(row["id"]) if row else None

    async def count_recent_email_codes(self, account_id: str, window_minutes: int) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM verification_tokens
            WHERE account_id = $1 AND token_type = 'email_change'
              AND created_at > CURRENT_TIMESTAMP - ($2::int * INTERVAL '1 minute')
            """,
            (account_id, int(window_minutes)),
        )
        row = _one(rows)
        return int(row.get("n") or 0) if row else 0

    async def create_email_code(
        self, account_id: str, code: str, email: str, expires_at: datetime
    ) -> None:
        await self.db.commit(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND token_type = 'email_change' AND is_used = false
            """,
            (account_id,),
        )
        # Only hash_otp(EMAIL_CHANGE, id, code) is stored (otp stays NULL).
        token_id = str(uuid.uuid4())
        await self.db.commit(
            """
            INSERT INTO verification_tokens
                (id, account_id, otp, otp_hash, token_type, is_used, expires_at, metadata)
            VALUES ($1, $2, NULL, $3, 'email_change', false, $4, $5::jsonb)
            """,
            (token_id, account_id, hash_otp(EMAIL_CHANGE, token_id, code), expires_at,
             json.dumps({"email": email})),
        )

    async def record_email_probe(self, account_id: str) -> None:
        """An address-in-use answer counts against the hourly code limit
        (a burned, code-less email_change row), so the endpoint can't be
        used to test many addresses for existing accounts."""
        await self.db.commit(
            """
            INSERT INTO verification_tokens
                (account_id, otp, token_type, is_used, used_at, expires_at, metadata)
            VALUES ($1, NULL, 'email_change', true, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, $2::jsonb)
            """,
            (account_id, json.dumps({"probe": True})),
        )

    async def get_live_email_code(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT * FROM verification_tokens
            WHERE account_id = $1 AND token_type = 'email_change'
              AND is_used = false AND expires_at > CURRENT_TIMESTAMP
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (account_id,),
        )
        row = _one(rows)
        if row and isinstance(row.get("metadata"), str):
            try:
                row["metadata"] = json.loads(row["metadata"])
            except ValueError:
                row["metadata"] = {}
        return row

    async def record_email_code_attempt(self, token_id: str, max_attempts: int) -> int:
        rows = await self.db.select(
            """
            UPDATE verification_tokens
            SET attempts = COALESCE(attempts, 0) + 1,
                is_used = CASE WHEN COALESCE(attempts, 0) + 1 >= $2 THEN true ELSE is_used END,
                used_at = CASE WHEN COALESCE(attempts, 0) + 1 >= $2 THEN CURRENT_TIMESTAMP ELSE used_at END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            RETURNING attempts
            """,
            (token_id, max_attempts),
        )
        row = _one(rows)
        return int(row.get("attempts") or 0) if row else 0

    async def consume_code(self, token_id: str) -> bool:
        rows = await self.db.select(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND is_used = false
            RETURNING id
            """,
            (token_id,),
        )
        return bool(rows)

    # --------------------------------------------------------------- contact

    async def update_contact(
        self, account_id: str, fields: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        allowed = {"email", "phone_number", "is_verified"}
        sets, params = [], [account_id]
        for key, value in fields.items():
            if key not in allowed:
                raise ValueError(f"unsupported contact field {key}")
            params.append(value)
            sets.append(f"{key} = ${len(params)}")
        if not sets:
            return await self.get_account(account_id)
        rows = await self.db.select(
            f"""
            UPDATE accounts SET {", ".join(sets)}, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            RETURNING *
            """,
            tuple(params),
        )
        return _one(rows)

    async def add_contact_audit(
        self,
        account_id: str,
        field: str,
        old_value: Optional[str],
        new_value: Optional[str],
        changed_by: Optional[str],
        reason: str,
    ) -> None:
        await self.db.commit(
            """
            INSERT INTO account_contact_audit
                (account_id, field, old_value, new_value, changed_by, reason)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            (account_id, field, old_value, new_value, changed_by, reason),
        )

    async def list_contact_audit(self, account_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT c.id, c.account_id, c.field, c.old_value, c.new_value,
                   c.changed_by, c.reason, c.created_at,
                   NULLIF(TRIM(CONCAT(s.first_name, ' ', s.last_name)), '') AS changed_by_name,
                   s.account_type AS changed_by_role
            FROM account_contact_audit c
            LEFT JOIN accounts s ON s.id = c.changed_by
            WHERE c.account_id = $1
            ORDER BY c.created_at DESC
            LIMIT {int(limit)}
            """,
            (account_id,),
        )
        return [dict(r) for r in rows or []]

    async def latest_activation(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT created_at, completed_at, initiated_by
            FROM account_activations
            WHERE account_id = $1
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (account_id,),
        )
        return _one(rows)
