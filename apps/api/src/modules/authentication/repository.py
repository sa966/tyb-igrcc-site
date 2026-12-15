from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from src import Database
from src.core.manager import BaseManager


class AuthenticationRepository(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)

    async def get_account_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Case-insensitive (people type Chris@... or CHRIS@...); where an
        address exists twice in different case, the exact match wins."""
        email = str(email or "").strip()
        if not email:
            return None
        rows = await self.db.select(
            """
            SELECT * FROM accounts WHERE lower(email) = lower($1)
            ORDER BY (email = $1) DESC, created_at ASC LIMIT 1
            """,
            (email,),
        )
        return dict(rows[0]) if rows else None

    async def get_account_by_phone(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """"08033029542", "+2348033029542" and "0803 302 9542" are one number:
        match on the last 10 digits (an exact match still wins)."""
        phone_number = str(phone_number or "").strip()
        if not phone_number:
            return None
        rows = await self.db.select(
            """
            SELECT * FROM accounts
            WHERE phone_number = $1
               OR (length(regexp_replace($1, '\\D', '', 'g')) >= 10
                   AND right(regexp_replace(phone_number, '\\D', '', 'g'), 10)
                       = right(regexp_replace($1, '\\D', '', 'g'), 10))
            ORDER BY (phone_number = $1) DESC, created_at ASC LIMIT 1
            """,
            (phone_number,),
        )
        return dict(rows[0]) if rows else None
    
    async def get_account_by_id(self, account_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data("accounts", filters={"id": account_id})
        # logger.info(f"DEBUG: get_account_by_id id={account_id} result={result}")
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        # Check if result IS the data (direct return behavior sometimes happens in BaseManager if list or dict)
        if isinstance(result, dict) and "id" in result:
             return result
        return None

    async def get_guest_account_by_name(self, first_name: str, last_name: str, middle_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        name_query = """
            SELECT * FROM accounts 
            WHERE LOWER(TRIM(first_name)) = LOWER($1) 
            AND LOWER(TRIM(last_name)) = LOWER($2)
        """
        params = [first_name, last_name]
        
        if middle_name:
            name_query += " AND (middle_name IS NULL OR LOWER(TRIM(middle_name)) = LOWER($3))"
            params.append(middle_name)
        else:
            name_query += " AND middle_name IS NULL"

        name_query += " AND email IS NULL"

        result = await self.db.select(name_query, tuple(params))
        return dict(result[0]) if result else None

    async def get_usernames_by_prefix(self, prefix: str) -> List[str]:
        query = """
            SELECT username 
            FROM accounts 
            WHERE username LIKE $1 || '%'
            ORDER BY username
        """
        result = await self.db.select(query, (prefix,))
        return [row["username"] for row in result]

    async def create_account(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # TYB ID generation deferred to membership subscription

        result = await self.create_data("accounts", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def update_account(self, account_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.update_data("accounts", account_id, data)
        return result

    async def create_golfer(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.create_data("golfers", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def get_golfer(self, account_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data("golfers", filters={"account_id": account_id})
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        return None

    async def create_session(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.create_data("sessions", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data("sessions", filters={"id": session_id})
        # logger.info(f"DEBUG: get_session id={session_id} result={result}")
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        if isinstance(result, dict) and "id" in result:
             return result
        return None

    async def update_session(self, session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.update_data("sessions", session_id, data)
        return result

    async def revoke_all_active_sessions(self, account_id: str) -> None:
        await self.db.commit(
            """
            UPDATE sessions
            SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND status = 'active'
            """,
            (account_id,),
        )
        await self.db.commit(
            """
            UPDATE device_tokens
            SET is_active = false,
                invalidated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
              AND is_active = true
            """,
            (account_id,),
        )

    async def revoke_session_device_tokens(self, session_id: str) -> None:
        await self.db.commit(
            """
            UPDATE device_tokens
            SET is_active = false,
                invalidated_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE session_id = $1
              AND is_active = true
            """,
            (session_id,),
        )

    async def get_active_membership_details(self, account_id: str) -> List[Dict[str, Any]]:
        result = await self.get_data(
            "account_memberships",
            filters={"account_id": account_id, "status": "active"},
        )
        if result and isinstance(result, dict) and "data" in result:
            return result["data"]
        return []

    async def invalidate_otps(self, account_id: str, token_type: str) -> None:
        await self.db.commit(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND token_type = $2 AND is_used = false
            """,
            (account_id, token_type),
        )

    async def create_otp(self, data: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.create_data("verification_tokens", data)
        if isinstance(result, list):
            return result[0]
        return result

    async def create_web_login_challenge(
        self, challenge_id: str, account_id: str, code_hash: str,
        account_binding: str, expires_at: datetime,
    ) -> None:
        async with self.db.transaction():
            await self.db.select("SELECT id FROM accounts WHERE id = $1 FOR UPDATE", (account_id,))
            await self.invalidate_otps(account_id, "web_login")
            await self.db.commit(
                """
                INSERT INTO verification_tokens (id, account_id, otp_hash, token_type, expires_at, metadata)
                VALUES ($1, $2, $3, 'web_login', $4, jsonb_build_object('account_binding', $5::text))
                """,
                (challenge_id, account_id, code_hash, expires_at, account_binding),
            )

    async def attempt_web_login_challenge(
        self, challenge_id: str, code_hash: str, max_attempts: int,
    ) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            UPDATE verification_tokens
            SET attempts = attempts + 1,
                is_used = otp_hash = $2 OR attempts + 1 >= $3,
                used_at = CASE WHEN otp_hash = $2 OR attempts + 1 >= $3 THEN CURRENT_TIMESTAMP ELSE NULL END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND token_type = 'web_login'
              AND is_used = false AND attempts < $3 AND expires_at > CURRENT_TIMESTAMP
            RETURNING account_id, metadata->>'account_binding' AS account_binding, otp_hash = $2 AS verified
            """,
            (challenge_id, code_hash, max_attempts),
        )
        return dict(rows[0]) if rows else None

    async def get_otp(self, otp: str, token_type: str, account_id: str) -> Optional[Dict[str, Any]]:
        result = await self.get_data(
            "verification_tokens",
            filters={
                "otp": otp,
                "token_type": token_type,
                "account_id": account_id,
            },
        )
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        return None

    async def record_failed_otp_attempt(
        self, account_id: str, token_type: str, max_attempts: int = 5
    ) -> int:
        """Count a wrong OTP guess against the account's live token(s) of this
        type; the token is burned (is_used) once it reaches max_attempts.
        Returns the highest attempt count recorded (0 if no live token)."""
        rows = await self.db.select(
            """
            UPDATE verification_tokens
            SET attempts = COALESCE(attempts, 0) + 1,
                is_used = CASE WHEN COALESCE(attempts, 0) + 1 >= $3 THEN true ELSE is_used END,
                used_at = CASE WHEN COALESCE(attempts, 0) + 1 >= $3 THEN CURRENT_TIMESTAMP ELSE used_at END,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
              AND token_type = $2
              AND is_used = false
              AND expires_at > CURRENT_TIMESTAMP
            RETURNING attempts
            """,
            (account_id, token_type, max_attempts),
        )
        if not rows:
            return 0
        return max(int(r.get("attempts") or 0) for r in rows)

    async def consume_otp(self, token_id: str) -> bool:
        """Atomically mark a token used; False if it was already consumed
        (so two concurrent requests can't both redeem one OTP)."""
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

    async def mark_otp_used(self, token_id: str) -> None:
        await self.update_data(
            "verification_tokens",
            token_id,
            {
                "is_used": True,
                "used_at": datetime.now(timezone.utc).isoformat(),
            },
        )
    
    async def mark_email_verified(self, account_id: str) -> None:
        await self.update_data("accounts", account_id, {"is_verified": True})

    async def get_account_by_tybid(self, tybid: str) -> Optional[Dict[str, Any]]:
        from .identity import tybid_from_membership_no

        result = await self.get_data("accounts", filters={"tybid": tybid_from_membership_no(tybid)})
        if result and isinstance(result, dict) and "data" in result and result["data"]:
            return result["data"][0]
        return None

    async def delete_account(self, account_id: str) -> None:
        await self.db.commit("DELETE FROM accounts WHERE id = $1", (account_id,))

    # ------------------------------------------------------------------
    # TYBID sign-in & first-time activation
    # ------------------------------------------------------------------

    async def get_accounts_by_normalized_tybid(
        self, normalized_tybid: str, limit: int = 2
    ) -> List[Dict[str, Any]]:
        """Accounts whose stored TYBID normalises to `normalized_tybid`
        (stored values are never rewritten). Returns up to `limit` rows so
        callers can detect ambiguity."""
        from .identity import TYBID_NORMALIZED_SQL

        if not normalized_tybid:
            return []
        rows = await self.db.select(
            f"""
            SELECT * FROM accounts
            WHERE tybid IS NOT NULL AND {TYBID_NORMALIZED_SQL} = $1
            ORDER BY created_at
            LIMIT {int(limit)}
            """,
            (normalized_tybid,),
        )
        return [dict(r) for r in rows or []]

    async def count_recent_activations(
        self, column: str, value: str, window_minutes: int
    ) -> int:
        if column not in {"tybid_normalized", "ip_address", "device_id"}:
            raise ValueError(f"unsupported activation counter column {column}")
        rows = await self.db.select(
            f"""
            SELECT COUNT(*)::int AS n FROM account_activations
            WHERE {column} = $1
              AND initiated_by IS NULL
              AND created_at > CURRENT_TIMESTAMP - ($2::int * INTERVAL '1 minute')
            """,
            (value, int(window_minutes)),
        )
        return int((rows[0] or {}).get("n") or 0) if rows else 0

    async def create_activation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        rows = await self.db.select(
            """
            INSERT INTO account_activations
                (account_id, tybid_normalized, channel, destination, code_hash,
                 expires_at, ip_address, device_id, initiated_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            RETURNING *
            """,
            (
                data.get("account_id"),
                data["tybid_normalized"],
                data.get("channel"),
                data.get("destination"),
                data.get("code_hash"),
                data["expires_at"],
                data.get("ip_address"),
                data.get("device_id"),
                data.get("initiated_by"),
            ),
        )
        return dict(rows[0]) if rows else {}

    async def set_activation_code_hash(self, activation_id: str, code_hash: str) -> None:
        await self.db.commit(
            "UPDATE account_activations SET code_hash = $2 WHERE id = $1",
            (activation_id, code_hash),
        )

    async def get_activation(self, activation_id: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            "SELECT * FROM account_activations WHERE id = $1", (activation_id,)
        )
        return dict(rows[0]) if rows else None

    async def get_latest_pending_activation_for_tybid(
        self, normalized_tybid: str
    ) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT * FROM account_activations
            WHERE tybid_normalized = $1
              AND account_id IS NOT NULL
              AND code_hash IS NOT NULL
              AND verified_at IS NULL
              AND expires_at > CURRENT_TIMESTAMP
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (normalized_tybid,),
        )
        return dict(rows[0]) if rows else None

    async def record_activation_attempt(self, activation_id: str) -> int:
        rows = await self.db.select(
            """
            UPDATE account_activations SET attempts = attempts + 1
            WHERE id = $1
            RETURNING attempts
            """,
            (activation_id,),
        )
        return int((rows[0] or {}).get("attempts") or 0) if rows else 0

    async def mark_activation_verified(
        self, activation_id: str, token_hash: str, token_expires_at: datetime
    ) -> bool:
        """Atomic: only one request can verify a given activation."""
        rows = await self.db.select(
            """
            UPDATE account_activations
            SET verified_at = CURRENT_TIMESTAMP,
                activation_token_hash = $2,
                token_expires_at = $3
            WHERE id = $1 AND verified_at IS NULL
            RETURNING id
            """,
            (activation_id, token_hash, token_expires_at),
        )
        return bool(rows)

    async def invalidate_pending_activations(
        self,
        account_id: str,
        member_initiated_only: bool = False,
        keep_id: Optional[str] = None,
    ) -> None:
        """A new code supersedes older unverified ones for the account. A
        desk-issued code supersedes all of them; a member-requested one only
        supersedes earlier member-requested codes (member_initiated_only),
        older than keep_id (the new row itself)."""
        await self.db.commit(
            """
            UPDATE account_activations
            SET expires_at = CURRENT_TIMESTAMP
            WHERE account_id = $1 AND verified_at IS NULL
              AND expires_at > CURRENT_TIMESTAMP
              AND (NOT $2::boolean OR initiated_by IS NULL)
              AND ($3::uuid IS NULL OR (
                    id <> $3::uuid
                    AND created_at <= (SELECT created_at FROM account_activations WHERE id = $3::uuid)))
            """,
            (account_id, bool(member_initiated_only), keep_id),
        )

    async def get_pending_activations_for_tybid(
        self, normalized_tybid: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Live, unverified codes for a TYBID, newest first."""
        rows = await self.db.select(
            f"""
            SELECT * FROM account_activations
            WHERE tybid_normalized = $1
              AND account_id IS NOT NULL
              AND code_hash IS NOT NULL
              AND verified_at IS NULL
              AND expires_at > CURRENT_TIMESTAMP
            ORDER BY created_at DESC
            LIMIT {int(limit)}
            """,
            (normalized_tybid,),
        )
        return [dict(r) for r in rows or []]

    async def get_activation_by_token_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        rows = await self.db.select(
            "SELECT * FROM account_activations WHERE activation_token_hash = $1",
            (token_hash,),
        )
        return dict(rows[0]) if rows else None

    async def mark_activation_completed(self, activation_id: str) -> bool:
        rows = await self.db.select(
            """
            UPDATE account_activations SET completed_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND completed_at IS NULL
            RETURNING id
            """,
            (activation_id,),
        )
        return bool(rows)

    async def set_initial_password(self, account_id: str, password_hash: str) -> bool:
        """Sets the first password and marks the contact verified. Only for
        accounts that still have no password (activation can't be used to
        take over an account that's already been claimed)."""
        rows = await self.db.select(
            """
            UPDATE accounts
            SET password_hash = $2, is_verified = true, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND (password_hash IS NULL OR password_hash = '')
            RETURNING id
            """,
            (account_id, password_hash),
        )
        return bool(rows)
