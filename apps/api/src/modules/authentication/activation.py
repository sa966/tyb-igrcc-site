"""First-time activation for imported members: they have a TYBID but no
password. The member proves control of the contact on file with a 6-digit
code, then sets a password and is signed in.

    POST /auth/activate/start/    {tybid}                -> {activation_id}
    POST /auth/activate/verify/   {activation_id|tybid, code}
                                  -> {activation_token, masked_destination}
    POST /auth/activate/complete/ {activation_token, password} -> login response

`start` answers identically whether or not the TYBID exists, has a contact on
file or is already activated, so it can't be used to enumerate members. The
masked destination is only revealed once the code has been verified.

An account that already has a password still gets a code when it has an email:
completing then sets a new password, exactly like "Forgot password" (the code
only ever goes to the email on file), and signs out its other devices.
"""

import asyncio
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from decouple import config
from fastapi import HTTPException
from oguild.response import Error

from src import logger
from src.services.email import sender
from src.services.settings_service import settings_service

from .identity import classify_identifier, mask_email, normalize_tybid
from .repository import AuthenticationRepository

START_MESSAGE = (
    "If this Membership ID has an email on file, we've emailed you a code."
)
INVALID_CODE_MESSAGE = "That code is invalid or has expired."

# Strong references to in-flight background work (asyncio keeps only weak
# references to tasks, so an unreferenced task can be garbage-collected
# before it runs to completion).
_background_tasks: "set[asyncio.Task]" = set()


def _spawn(coro, label: str) -> "asyncio.Task":
    async def _run():
        try:
            await coro
        except Exception as exc:
            logger.error(f"{label} failed: {exc}")

    task = asyncio.create_task(_run())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


def _aware(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


def _is_uuid(value: Any) -> bool:
    try:
        UUID(str(value))
        return True
    except (TypeError, ValueError):
        return False


def _activation_error(status: int, code: str, message: str):
    from .service import precise_error

    return precise_error(status, code, message)


class ActivationService:
    CODE_TTL = timedelta(minutes=10)
    # Handed over in person, so it can outlive an emailed code.
    DESK_CODE_TTL = timedelta(hours=24)
    TOKEN_TTL = timedelta(minutes=15)
    MAX_ATTEMPTS = 5
    RATE_WINDOW_MINUTES = 60
    MAX_STARTS_PER_TYBID = 5
    MAX_STARTS_PER_IP = 20
    MAX_STARTS_PER_DEVICE = 10

    def __init__(self, repository: AuthenticationRepository, auth_service):
        self.repository = repository
        self.auth_service = auth_service
        self.auth = auth_service.auth

    # -------------------------------------------------------------- helpers

    def _code_hash(self, activation_id: str, code: str) -> str:
        return self.auth.hash_token(f"activation:{activation_id}:{code}")

    async def _enforce_rate_limits(
        self, tybid_normalized: str, ip_address: Optional[str], device_id: Optional[str]
    ) -> None:
        checks = [("tybid_normalized", tybid_normalized, self.MAX_STARTS_PER_TYBID)]
        if ip_address:
            checks.append(("ip_address", ip_address, self.MAX_STARTS_PER_IP))
        if device_id:
            checks.append(("device_id", device_id, self.MAX_STARTS_PER_DEVICE))
        for column, value, limit in checks:
            count = await self.repository.count_recent_activations(
                column, value, self.RATE_WINDOW_MINUTES
            )
            if count >= limit:
                raise _activation_error(
                    429,
                    "RATE_LIMITED",
                    "Too many activation requests. Please wait a while and try "
                    "again, or visit the club desk.",
                )

    async def _send_code(self, account: Dict[str, Any], code: str) -> bool:
        email = account.get("email")
        if not email:
            return False
        name = (
            f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip()
            or email
        )
        try:
            sent = await sender.send_email_verification(
                recipient_email=email,
                recipient_name=name,
                template_variables={
                    "name": account.get("first_name") or name,
                    "otp": code,
                    "product_name": config("PRODUCT_NAME", default="GolfApp"),
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                    "brand": config("TEAM_NAME", default="GolfApp Team"),
                },
            )
            if sent is False:  # the provider refused it; the sender only logs at debug
                logger.error(f"Activation code email was not accepted for account {account.get('id')}")
                return False
            return True
        except Exception as exc:
            logger.error(f"Failed to send activation code: {exc}")
            return False

    async def _resolve_activatable(self, tybid_normalized: str, typed: str = "") -> Optional[Dict[str, Any]]:
        """The one account this Membership ID (or email / phone, as at sign-in)
        activates, or None (unknown, ambiguous, inactive, or already has a
        password and no email to send a reset code to)."""
        if classify_identifier(typed) in ("email", "phone"):
            try:
                account = await self.auth_service._find_login_account(typed.strip())
            except HTTPException:  # ambiguous TYBID fallback
                account = None
            if not account:
                return None
        else:
            matches = await self.repository.get_accounts_by_normalized_tybid(
                tybid_normalized, limit=2
            )
            if len(matches) != 1:
                return None
            account = matches[0]
        if account.get("password_hash") and not account.get("email"):
            return None
        if not account.get("is_active", True):
            return None
        return account

    async def _issue_code(
        self,
        account: Optional[Dict[str, Any]],
        tybid_normalized: str,
        ip_address: Optional[str],
        device_id: Optional[str],
        initiated_by: Optional[str] = None,
        background: bool = False,
    ) -> Dict[str, Any]:
        channel = "email" if account and account.get("email") else None
        if account and channel and not background:
            # Desk-issued: supersedes every earlier code for the account.
            await self.repository.invalidate_pending_activations(str(account["id"]))
        row = await self.repository.create_activation(
            {
                "account_id": str(account["id"]) if account else None,
                "tybid_normalized": tybid_normalized,
                "channel": channel,
                "destination": account.get("email") if channel else None,
                "expires_at": datetime.now(timezone.utc) + self.CODE_TTL,
                "ip_address": ip_address,
                "device_id": device_id,
                "initiated_by": initiated_by,
            }
        )
        activation_id = str(row.get("id"))
        if account and channel:
            code = self.auth_service.generate_otp(6)
            if background:
                # Member-initiated: the request did the same single insert as
                # an unknown TYBID; everything else (supersede, code hash,
                # email) runs after the response so its timing can't reveal
                # whether the TYBID exists.
                _spawn(
                    self._finish_member_issue(str(account["id"]), activation_id, account, code),
                    f"activation {activation_id}",
                )
                row["sent"] = True
            else:
                await self.repository.set_activation_code_hash(
                    activation_id, self._code_hash(activation_id, code)
                )
                row["sent"] = await self._send_code(account, code)
        return row

    async def _finish_member_issue(
        self, account_id: str, activation_id: str, account: Dict[str, Any], code: str
    ) -> None:
        # Only earlier member-initiated codes are superseded: a code the desk
        # sent stays valid when the member also taps "send me a code".
        await self.repository.invalidate_pending_activations(
            account_id, member_initiated_only=True, keep_id=activation_id
        )
        await self.repository.set_activation_code_hash(
            activation_id, self._code_hash(activation_id, code)
        )
        await self._send_code(account, code)

    # ------------------------------------------------------------ endpoints

    async def start(
        self,
        tybid: Optional[str],
        ip_address: Optional[str] = None,
        device_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        tybid_normalized = normalize_tybid(tybid)
        if not tybid_normalized or len(tybid_normalized) > 40:
            raise _activation_error(400, "TYBID_REQUIRED", "Enter your Membership ID (e.g. TYB/E118) to continue.")
        device_id = (str(device_id).strip()[:128] or None) if device_id else None

        await self._enforce_rate_limits(tybid_normalized, ip_address, device_id)

        account = await self._resolve_activatable(tybid_normalized, str(tybid or ""))
        row = await self._issue_code(
            account, tybid_normalized, ip_address, device_id, background=True
        )
        return {
            "activation_id": str(row.get("id")),
            "expires_in": int(self.CODE_TTL.total_seconds()),
            "message": START_MESSAGE,
        }

    async def issue_for_account(
        self, account: Dict[str, Any], initiated_by: Optional[str]
    ) -> Dict[str, Any]:
        """Desk-assisted: send an activation code to an account's (new)
        email on staff's behalf. Not counted against member rate limits."""
        if account.get("password_hash"):
            return {"sent": False, "reason": "already_activated"}
        if not account.get("tybid"):
            return {"sent": False, "reason": "no_tybid"}
        if not account.get("email"):
            return {"sent": False, "reason": "no_email"}
        row = await self._issue_code(
            account,
            normalize_tybid(account.get("tybid")),
            None,
            None,
            initiated_by=initiated_by,
        )
        return {
            "sent": bool(row.get("sent")),
            "masked_destination": mask_email(account.get("email")),
            "reason": None if row.get("sent") else "delivery_failed",
        }

    async def issue_desk_code(
        self, account: Dict[str, Any], initiated_by: Optional[str]
    ) -> Dict[str, Any]:
        """Desk-assisted, no email needed: make a one-time code and hand it to
        staff to give the member in person. The member enters TYBID + code
        in the app ("I already have a code") and sets a password."""
        if account.get("password_hash"):
            return {"issued": False, "reason": "already_activated"}
        if not account.get("tybid"):
            return {"issued": False, "reason": "no_tybid"}
        if not account.get("is_active", True):
            return {"issued": False, "reason": "inactive"}
        tybid_normalized = normalize_tybid(account.get("tybid"))
        if len(await self.repository.get_accounts_by_normalized_tybid(tybid_normalized, limit=2)) != 1:
            return {"issued": False, "reason": "tybid_ambiguous"}
        await self.repository.invalidate_pending_activations(str(account["id"]))
        expires_at = datetime.now(timezone.utc) + self.DESK_CODE_TTL
        row = await self.repository.create_activation(
            {
                "account_id": str(account["id"]),
                "tybid_normalized": tybid_normalized,
                "channel": "desk",
                "destination": None,
                "expires_at": expires_at,
                "ip_address": None,
                "device_id": None,
                "initiated_by": initiated_by,
            }
        )
        code = self.auth_service.generate_otp(6)
        await self.repository.set_activation_code_hash(
            str(row["id"]), self._code_hash(str(row["id"]), code)
        )
        logger.info(f"Desk sign-in code issued account_id={account['id']} by={initiated_by}")
        return {
            "issued": True,
            "code": code,
            "tybid": account.get("tybid"),
            "name": f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip(),
            "expires_at": expires_at.isoformat(),
        }

    async def verify(
        self,
        activation_id: Optional[str],
        code: Optional[str],
        tybid: Optional[str] = None,
    ) -> Dict[str, Any]:
        code = str(code or "").strip()
        if not code:
            raise _activation_error(400, "CODE_REQUIRED", "Enter the 6-digit code.")

        row: Optional[Dict[str, Any]] = None
        if activation_id:
            if _is_uuid(activation_id):
                row = await self.repository.get_activation(str(activation_id))
        elif tybid:
            # "I already have a code" (e.g. sent from the club desk). A desk
            # code and a member-requested code may both be live: match
            # against each, so a later member request doesn't strand the
            # desk code.
            candidates = await self.repository.get_pending_activations_for_tybid(
                normalize_tybid(tybid)
            )
            row = next(
                (
                    c for c in candidates
                    if c.get("code_hash")
                    and int(c.get("attempts") or 0) < self.MAX_ATTEMPTS
                    and hmac.compare_digest(
                        str(c.get("code_hash")), self._code_hash(str(c["id"]), code)
                    )
                ),
                candidates[0] if candidates else None,
            )
        else:
            raise _activation_error(400, "ACTIVATION_REQUIRED", "Start activation again.")

        if not row:
            raise _activation_error(400, "INVALID_CODE", INVALID_CODE_MESSAGE)

        if int(row.get("attempts") or 0) >= self.MAX_ATTEMPTS:
            raise _activation_error(
                429,
                "TOO_MANY_ATTEMPTS",
                "Too many incorrect attempts. Request a new code.",
            )

        expires_at = _aware(row.get("expires_at"))
        usable = (
            row.get("account_id")
            and row.get("code_hash")
            and not row.get("verified_at")
            and expires_at is not None
            and datetime.now(timezone.utc) <= expires_at
        )
        matches = bool(usable) and hmac.compare_digest(
            str(row.get("code_hash")), self._code_hash(str(row["id"]), code)
        )
        if not matches:
            # Unknown-TYBID rows count attempts too, so they behave the same.
            attempts = await self.repository.record_activation_attempt(str(row["id"]))
            if attempts >= self.MAX_ATTEMPTS:
                raise _activation_error(
                    429,
                    "TOO_MANY_ATTEMPTS",
                    "Too many incorrect attempts. Request a new code.",
                )
            raise _activation_error(400, "INVALID_CODE", INVALID_CODE_MESSAGE)

        token = secrets.token_urlsafe(32)
        token_expires_at = datetime.now(timezone.utc) + self.TOKEN_TTL
        if not await self.repository.mark_activation_verified(
            str(row["id"]), self.auth.hash_token(token), token_expires_at
        ):
            raise _activation_error(400, "INVALID_CODE", INVALID_CODE_MESSAGE)

        return {
            "activation_token": token,
            "expires_in": int(self.TOKEN_TTL.total_seconds()),
            "masked_destination": mask_email(row.get("destination")),
        }

    async def complete(
        self, activation_token: Optional[str], password: Optional[str], payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        if not activation_token:
            raise _activation_error(400, "ACTIVATION_REQUIRED", "Start activation again.")
        password = password or ""
        min_length = await settings_service.get_password_min_length()
        if len(password) < min_length:
            raise _activation_error(
                400,
                "PASSWORD_TOO_SHORT",
                f"Your password must be at least {min_length} characters.",
            )

        row = await self.repository.get_activation_by_token_hash(
            self.auth.hash_token(str(activation_token))
        )
        token_expires_at = _aware((row or {}).get("token_expires_at"))
        if (
            not row
            or not row.get("account_id")
            or row.get("completed_at")
            or token_expires_at is None
            or datetime.now(timezone.utc) > token_expires_at
        ):
            raise _activation_error(
                400,
                "ACTIVATION_EXPIRED",
                "This activation has expired. Please start again.",
            )

        account_id = str(row["account_id"])
        account = await self.repository.get_account_by_id(account_id)
        if not account or not account.get("is_active", True):
            raise _activation_error(
                400, "ACTIVATION_EXPIRED", "This activation has expired. Please start again."
            )
        if not await self.repository.mark_activation_completed(str(row["id"])):
            raise _activation_error(
                400, "ACTIVATION_EXPIRED", "This activation has expired. Please start again."
            )
        password_hash = self.auth.hash_password(password)
        if not await self.repository.set_initial_password(account_id, password_hash):
            # Already has a password: the emailed code works as a password reset.
            await self.repository.update_account(account_id, {"password_hash": password_hash, "is_verified": True})
            await self.repository.revoke_all_active_sessions(account_id)
            logger.info(f"Password reset via activation code account_id={account_id}")
        else:
            logger.info(f"Account activated via TYBID account_id={account_id}")

        account = await self.repository.get_account_by_id(account_id) or account
        return await self.auth_service._issue_session(account, payload)
