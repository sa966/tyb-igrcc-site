"""SQL for account deletion. Every multi-statement step runs inside the
caller's `db.transaction()` (Database routes select/commit through the
transaction's connection)."""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from src import Database
from src.modules.authentication.identity import hash_otp

TOKEN_TYPE = "account_deletion"


def _one(rows) -> Optional[Dict[str, Any]]:
    return dict(rows[0]) if rows else None


def _meta(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if row and isinstance(row.get("metadata"), str):
        try:
            row["metadata"] = json.loads(row["metadata"])
        except ValueError:
            row["metadata"] = {}
    return row


# Personal fields redacted inside audit_logs JSON snapshots (accounts and
# account_memberships rows) when the account is anonymised. membership_number
# is the club's record and stays.
AUDIT_PII_KEYS = (
    "title", "first_name", "middle_name", "last_name", "gender", "date_of_birth",
    "profile_image_url", "email", "username", "password_hash", "tybid",
    "phone_number", "address", "public_id", "form_url",
)

# Payment JSON keys holding the payer's contact details (matched case-
# insensitively; any key containing "email" or "phone" also matches).
PAYMENT_PII_KEYS = {
    "first_name", "last_name", "full_name", "customer_name", "customer_email",
    "customer_phone", "account_name",
}


def _scrub_json(value: Any, in_customer: bool = False) -> Any:
    """Null contact details anywhere in a payment's metadata / gateway
    response, keeping amounts, references, statuses and ids."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            k = str(key).lower()
            if "email" in k or "phone" in k or k in PAYMENT_PII_KEYS or (in_customer and k in ("name", "metadata")):
                out[key] = None
            else:
                out[key] = _scrub_json(item, in_customer=(k == "customer"))
        return out
    if isinstance(value, list):
        return [_scrub_json(v, in_customer) for v in value]
    return value


def _decode(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


REQUEST_COLUMNS = """
    r.id, r.account_id, r.source, r.status, r.requester_name, r.requester_email,
    r.requester_phone, r.requester_tybid, r.reason, r.staff_note, r.requested_at,
    r.processed_by, r.processed_at, r.cancelled_by, r.cancelled_at, r.completed_at,
    r.deactivation_changes
"""


class AccountDeletionRepository:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------ account

    async def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT id, first_name, last_name, email, is_verified, password_hash,
                   account_type, is_active, tybid, phone_number,
                   deletion_requested_at, anonymized_at
            FROM accounts WHERE id = $1
            """,
            (account_id,),
        )
        return _one(rows)

    async def find_accounts(
        self, email: Optional[str], phone: Optional[str], tybid_normalized: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Candidate accounts for a web-form ticket (exact email, phone or
        TYBID match), for staff to verify against."""
        if not (email or phone or tybid_normalized):
            return []
        rows = await self.db.select(
            """
            SELECT id, first_name, last_name, email, phone_number, tybid,
                   account_type, is_active, deletion_requested_at, anonymized_at
            FROM accounts
            WHERE anonymized_at IS NULL AND (
                   ($1::text IS NOT NULL AND LOWER(email) = LOWER($1::text))
                -- last 10 digits, so "0801..." matches "+234 801..."
                OR ($2::text IS NOT NULL AND LENGTH(REGEXP_REPLACE($2::text, '[^0-9]', '', 'g')) >= 7
                    AND RIGHT(REGEXP_REPLACE(phone_number, '[^0-9]', '', 'g'), 10)
                      = RIGHT(REGEXP_REPLACE($2::text, '[^0-9]', '', 'g'), 10))
                OR ($3::text IS NOT NULL AND tybid IS NOT NULL
                    AND UPPER(REGEXP_REPLACE(tybid, '[[:space:]/-]+', '', 'g')) = $3::text)
            )
            ORDER BY created_at
            LIMIT 5
            """,
            (email or None, phone or None, tybid_normalized or None),
        )
        return [dict(r) for r in rows or []]

    # ------------------------------------------------------- verification

    async def count_recent_tokens(self, account_id: str, window_minutes: int) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM verification_tokens
            WHERE account_id = $1 AND token_type = 'account_deletion'
              AND created_at > CURRENT_TIMESTAMP - ($2::int * INTERVAL '1 minute')
            """,
            (account_id, int(window_minutes)),
        )
        row = _one(rows)
        return int(row.get("n") or 0) if row else 0

    async def create_token(
        self, account_id: str, otp: Optional[str], method: str, expires_at: datetime
    ) -> None:
        """Burns any live deletion token, then issues a new one. Password and
        typed-confirmation methods get a token too (no code), so wrong
        guesses count against the same 5-attempt limit. The emailed code is
        stored only as hash_otp(TOKEN_TYPE, id, code) in otp_hash."""
        await self.db.commit(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND token_type = 'account_deletion' AND is_used = false
            """,
            (account_id,),
        )
        token_id = str(uuid.uuid4())
        await self.db.commit(
            """
            INSERT INTO verification_tokens
                (id, account_id, otp, otp_hash, token_type, is_used, expires_at, metadata)
            VALUES ($1, $2, NULL, $3, 'account_deletion', false, $4, $5::jsonb)
            """,
            (
                token_id,
                account_id,
                hash_otp(TOKEN_TYPE, token_id, otp) if otp else None,
                expires_at,
                json.dumps({"method": method}),
            ),
        )

    async def get_live_token(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT * FROM verification_tokens
            WHERE account_id = $1 AND token_type = 'account_deletion'
              AND is_used = false AND expires_at > CURRENT_TIMESTAMP
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (account_id,),
        )
        return _meta(_one(rows))

    async def record_attempt(self, token_id: str, max_attempts: int) -> int:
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

    async def consume_token(self, token_id: str) -> bool:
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

    # -------------------------------------------------------- deactivation

    async def deactivate_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Switches the account off and stamps deletion_requested_at. None if
        a deletion is already pending (or the account is anonymised)."""
        rows = await self.db.select(
            """
            UPDATE accounts a
            SET is_active = false, deletion_requested_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            FROM (SELECT id, is_active FROM accounts WHERE id = $1 FOR UPDATE) prev
            WHERE a.id = prev.id
              AND a.deletion_requested_at IS NULL AND a.anonymized_at IS NULL
            RETURNING a.id, a.deletion_requested_at, prev.is_active AS was_active
            """,
            (account_id,),
        )
        return _one(rows)

    async def _count(self, query: str, params: tuple) -> int:
        row = _one(await self.db.select(query, params) or [])
        return int((row or {}).get("n") or 0)

    async def sign_out_everywhere(self, account_id: str) -> Dict[str, Any]:
        """Revokes every session (the auth middleware rejects their access
        tokens at once), stops pushes, cancels booking reminders, turns off
        membership auto-renewal and burns outstanding codes. Returns what it
        changed, recorded on the deletion request so staff undoing it get an
        accurate follow-up list."""
        sessions = await self._count(
            """
            WITH changed AS (
                UPDATE sessions SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE account_id = $1 AND status = 'active' RETURNING 1
            ) SELECT COUNT(*)::int AS n FROM changed
            """,
            (account_id,),
        )
        devices = await self._count(
            """
            WITH changed AS (
                UPDATE device_tokens SET is_active = false, invalidated_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE account_id = $1 AND is_active = true RETURNING 1
            ) SELECT COUNT(*)::int AS n FROM changed
            """,
            (account_id,),
        )
        reminders = await self._count(
            """
            WITH changed AS (
                UPDATE booking_reminders SET status = 'cancelled'
                WHERE account_id = $1 AND status = 'scheduled' RETURNING 1
            ) SELECT COUNT(*)::int AS n FROM changed
            """,
            (account_id,),
        )
        renewal_rows = await self.db.select(
            """
            WITH changed AS (
                UPDATE account_memberships SET auto_renewal = false, updated_at = CURRENT_TIMESTAMP
                WHERE account_id = $1 AND auto_renewal = true
                RETURNING id, membership_plan_id
            )
            SELECT changed.id, mp.plan_name
            FROM changed LEFT JOIN membership_plans mp ON mp.id = changed.membership_plan_id
            """,
            (account_id,),
        )
        await self.db.commit(
            "UPDATE verification_tokens SET is_used = true, used_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE account_id = $1 AND is_used = false",
            (account_id,),
        )
        return {
            "sessions_revoked": sessions,
            "devices_signed_out": devices,
            "booking_reminders_cleared": reminders,
            "auto_renewal_turned_off": [
                {"membership_id": str(r["id"]), "plan_name": r.get("plan_name")}
                for r in (dict(x) for x in renewal_rows or [])
            ],
        }

    async def record_deactivation_changes(self, request_id: str, changes: Dict[str, Any]) -> None:
        await self.db.commit(
            "UPDATE account_deletion_requests SET deactivation_changes = $2::jsonb WHERE id = $1",
            (request_id, changes),
        )

    async def paystack_subscription_codes(self, account_id: str) -> List[str]:
        rows = await self.db.select(
            """
            SELECT DISTINCT paystack_subscription_code FROM account_memberships
            WHERE account_id = $1 AND paystack_subscription_code IS NOT NULL
              AND LOWER(COALESCE(status, '')) IN ('active', 'paid', 'new')
            """,
            (account_id,),
        )
        return [r["paystack_subscription_code"] for r in rows or [] if r.get("paystack_subscription_code")]

    async def reactivate_account(self, account_id: str, was_active: Optional[bool]) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            UPDATE accounts
            SET is_active = COALESCE($2::boolean, true), deletion_requested_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND deletion_requested_at IS NOT NULL AND anonymized_at IS NULL
            RETURNING id, is_active
            """,
            (account_id, was_active),
        )
        return _one(rows)

    # ------------------------------------------------------------ requests

    async def insert_request(self, fields: Dict[str, Any]) -> Dict[str, Any]:
        allowed = (
            "account_id", "source", "status", "requester_name", "requester_email",
            "requester_phone", "requester_tybid", "reason", "ip_address", "was_active",
            "processed_by",
        )
        cols = [k for k in allowed if k in fields]
        params = [fields[k] for k in cols]
        if "processed_by" in fields:
            cols.append("processed_at")
            placeholders = [f"${i + 1}" for i in range(len(params))] + ["CURRENT_TIMESTAMP"]
        else:
            placeholders = [f"${i + 1}" for i in range(len(params))]
        rows = await self.db.select(
            f"""
            INSERT INTO account_deletion_requests ({", ".join(cols)})
            VALUES ({", ".join(placeholders)})
            RETURNING id
            """,
            tuple(params),
        )
        return await self.get_request(str(rows[0]["id"]))

    async def count_recent_requests_from_ip(self, ip_address: str, window_minutes: int) -> int:
        rows = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM account_deletion_requests
            WHERE ip_address = $1 AND source = 'web_form'
              AND requested_at > CURRENT_TIMESTAMP - ($2::int * INTERVAL '1 minute')
            """,
            (ip_address, int(window_minutes)),
        )
        row = _one(rows)
        return int(row.get("n") or 0) if row else 0

    async def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {REQUEST_COLUMNS},
                   a.first_name AS account_first_name, a.last_name AS account_last_name,
                   a.email AS account_email, a.tybid AS account_tybid,
                   a.deletion_requested_at, a.anonymized_at
            FROM account_deletion_requests r
            LEFT JOIN accounts a ON a.id = r.account_id
            WHERE r.id = $1
            """,
            (request_id,),
        )
        return _one(rows)

    async def list_requests(self, status: Optional[str], limit: int = 200) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {REQUEST_COLUMNS},
                   a.first_name AS account_first_name, a.last_name AS account_last_name,
                   a.email AS account_email, a.tybid AS account_tybid,
                   a.deletion_requested_at, a.anonymized_at
            FROM account_deletion_requests r
            LEFT JOIN accounts a ON a.id = r.account_id
            WHERE ($1::text IS NULL OR r.status = $1::text)
            ORDER BY (r.status = 'pending') DESC, r.requested_at DESC
            LIMIT $2
            """,
            (status, int(limit)),
        )
        return [dict(r) for r in rows or []]

    async def latest_request_for_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT {REQUEST_COLUMNS}, r.was_active
            FROM account_deletion_requests r
            WHERE r.account_id = $1
            ORDER BY r.requested_at DESC
            LIMIT 1
            """,
            (account_id,),
        )
        return _one(rows)

    async def mark_request_scheduled(
        self, request_id: str, account_id: str, staff_id: str, was_active: Optional[bool], note: Optional[str]
    ) -> bool:
        rows = await self.db.select(
            """
            UPDATE account_deletion_requests
            SET status = 'scheduled', account_id = $2, processed_by = $3,
                processed_at = CURRENT_TIMESTAMP, was_active = $4,
                staff_note = COALESCE($5, staff_note)
            WHERE id = $1 AND status = 'pending'
            RETURNING id
            """,
            (request_id, account_id, staff_id, was_active, note),
        )
        return bool(rows)

    async def reject_request(self, request_id: str, staff_id: str, note: str) -> bool:
        rows = await self.db.select(
            """
            UPDATE account_deletion_requests
            SET status = 'rejected', processed_by = $2, processed_at = CURRENT_TIMESTAMP,
                staff_note = $3
            WHERE id = $1 AND status = 'pending'
            RETURNING id
            """,
            (request_id, staff_id, note),
        )
        return bool(rows)

    async def cancel_requests_for_account(self, account_id: str, staff_id: str) -> None:
        await self.db.commit(
            """
            UPDATE account_deletion_requests
            SET status = 'cancelled', cancelled_by = $2, cancelled_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND status = 'scheduled'
            """,
            (account_id, staff_id),
        )

    # ------------------------------------------------------- anonymisation

    async def due_for_anonymisation(self, cutoff: datetime, limit: int = 500) -> List[str]:
        rows = await self.db.select(
            """
            SELECT id FROM accounts
            WHERE deletion_requested_at IS NOT NULL AND anonymized_at IS NULL
              AND deletion_requested_at <= $1
            ORDER BY deletion_requested_at
            LIMIT $2
            """,
            (cutoff, int(limit)),
        )
        return [str(r["id"]) for r in rows or []]

    async def stored_image_urls(self, account_id: str) -> List[str]:
        """Profile photo and gallery images to delete from storage once the
        account is anonymised."""
        rows = await self.db.select(
            """
            SELECT profile_image_url AS url FROM accounts
             WHERE id = $1 AND profile_image_url IS NOT NULL
            UNION ALL
            SELECT m.file_url AS url FROM account_gallery ag
              JOIN media m ON m.id = ag.media_id WHERE ag.account_id = $1
            UNION ALL
            SELECT m.thumbnail_url AS url FROM account_gallery ag
              JOIN media m ON m.id = ag.media_id
             WHERE ag.account_id = $1 AND m.thumbnail_url IS NOT NULL
            """,
            (str(account_id),),
        )
        return [str(r["url"]) for r in rows or [] if r.get("url")]

    async def anonymise_account(self, account_id: str) -> bool:
        """Replaces personal data with a tombstone. Payment, booking, wallet
        and score rows are kept and keep pointing at this (now nameless)
        account. Idempotent: does nothing once anonymized_at is set."""
        rows = await self.db.select(
            """
            UPDATE accounts
            SET first_name = 'Deleted', last_name = 'user', middle_name = NULL,
                title = NULL, gender = NULL, date_of_birth = NULL,
                profile_image_url = NULL, email = NULL, username = NULL,
                phone_number = NULL, password_hash = NULL, address = NULL,
                tybid = NULL, is_verified = false, is_active = false,
                -- a new opaque id, so shared public member links stop resolving
                public_id = gen_random_uuid(),
                anonymized_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND deletion_requested_at IS NOT NULL AND anonymized_at IS NULL
            RETURNING id
            """,
            (account_id,),
        )
        if not rows:
            return False
        statements = (
            "UPDATE golfers SET club_id = NULL, profile_prompt_snoozed_until = NULL, updated_at = CURRENT_TIMESTAMP WHERE account_id = $1",
            "DELETE FROM sessions WHERE account_id = $1",
            "DELETE FROM device_tokens WHERE account_id = $1",
            "DELETE FROM verification_tokens WHERE account_id = $1",
            "DELETE FROM booking_reminders WHERE account_id = $1",
            "DELETE FROM notifications WHERE user_id = $1",
            "DELETE FROM notification_preferences WHERE account_id = $1",
            "DELETE FROM booking_nudge_preferences WHERE account_id = $1",
            "DELETE FROM account_connections WHERE account_id = $1 OR friend_id = $1",
            "DELETE FROM account_gallery WHERE account_id = $1",
            "DELETE FROM equipment WHERE account_id = $1",
            "UPDATE account_activations SET destination = NULL, ip_address = NULL, device_id = NULL WHERE account_id = $1",
            "UPDATE account_contact_audit SET old_value = NULL, new_value = NULL WHERE account_id = $1",
            """UPDATE account_deletion_requests
               SET requester_name = NULL, requester_email = NULL, requester_phone = NULL,
                   requester_tybid = NULL, ip_address = NULL, reason = NULL,
                   status = CASE WHEN status = 'scheduled' THEN 'completed' ELSE status END,
                   completed_at = CASE WHEN status = 'scheduled' THEN CURRENT_TIMESTAMP ELSE completed_at END
               WHERE account_id = $1""",
        )
        statements += (
            # Membership-link requests they made (their email) or that named
            # them (their TYBID).
            """UPDATE membership_sync_requests
               SET requester_email = CASE WHEN requester_account_id = $1 THEN NULL ELSE requester_email END,
                   tybid = '[deleted]', updated_at = CURRENT_TIMESTAMP
               WHERE requester_account_id = $1 OR target_account_id = $1""",
            # What they wrote in chats; conversations stay intact for others.
            """UPDATE messages SET content = '[deleted]', metadata = NULL, updated_at = CURRENT_TIMESTAMP
               WHERE sender_id = $1""",
            "DELETE FROM club_news_rsvps WHERE account_id = $1",
            "DELETE FROM club_news_push_caps WHERE account_id = $1",
            "DELETE FROM club_news_event_reminders WHERE account_id = $1",
            # Guest names/emails they typed into their own bookings, and any
            # name on a seat that was theirs in someone else's booking.
            """UPDATE tee_time_booking_players SET guest_name = NULL, guest_email = NULL
               WHERE account_id = $1
                  OR booking_id IN (SELECT id FROM tee_time_bookings WHERE account_id = $1)""",
        )
        for sql in statements:
            await self.db.commit(sql, (account_id,))
        await self._scrub_payments(account_id)
        await self._redact_audit_logs(account_id)
        return True

    async def _scrub_payments(self, account_id: str) -> None:
        """Payments stay (amounts, references, status) but lose the payer's
        email/phone/name in metadata and the gateway's customer block."""
        rows = await self.db.select(
            """
            SELECT id, metadata, gateway_response FROM payments
            WHERE metadata->>'account_id' = $1::text
               OR id IN (SELECT payment_id FROM tee_time_bookings WHERE account_id = $1::uuid AND payment_id IS NOT NULL)
               OR id IN (SELECT payment_id FROM account_memberships WHERE account_id = $1::uuid AND payment_id IS NOT NULL)
            """,
            (str(account_id),),
        )
        for row in rows or []:
            metadata, response = _decode(row.get("metadata")), _decode(row.get("gateway_response"))
            clean_meta, clean_resp = _scrub_json(metadata), _scrub_json(response)
            if clean_meta == metadata and clean_resp == response:
                continue
            await self.db.commit(
                "UPDATE payments SET metadata = $2::jsonb, gateway_response = $3::jsonb, updated_at = CURRENT_TIMESTAMP WHERE id = $1",
                (row["id"], clean_meta, clean_resp),
            )

    async def _redact_audit_logs(self, account_id: str) -> None:
        """Redact personal fields in the audit trail's JSON snapshots for
        this person's accounts / account_memberships rows (including the row
        the anonymising UPDATE above just wrote). The audit rows themselves
        (table, record, operation, who, when) are kept."""
        redact = """
            CASE WHEN {col} IS NULL OR jsonb_typeof({col}) <> 'object' THEN {col}
            ELSE COALESCE((
                SELECT jsonb_object_agg(e.key, CASE
                    WHEN e.key = ANY($2::text[]) AND e.value <> 'null'::jsonb THEN '"[redacted]"'::jsonb
                    ELSE e.value END)
                FROM jsonb_each({col}) e), '{{}}'::jsonb)
            END
        """
        await self.db.commit(
            f"""
            UPDATE audit_logs
            SET old_data = {redact.format(col="old_data")},
                new_data = {redact.format(col="new_data")}
            WHERE (table_name = 'accounts' AND record_id = $1::uuid)
               OR (table_name = 'account_memberships' AND record_id IN (
                       SELECT id FROM account_memberships WHERE account_id = $1::uuid))
            """,
            (str(account_id), list(AUDIT_PII_KEYS)),
        )
