"""Profile completion for golfers (verified email + first-time handicap
confirmation) and desk-assisted contact updates by staff.

Player endpoints (mounted at /profile-completion):
    GET  /                  -> {applicable, needs_email, needs_handicap, needs_gender, missing, ...}
    POST /email/start/      {email}         -> code sent to the NEW address
    POST /email/verify/     {email, code}   -> saves the email as verified
    POST /handicap/         {handicap} | {beginner: true}
    POST /snooze/                            -> hide the prompt for 3 days

Staff endpoints (mounted at /account-contacts):
    GET  /{account_id}/        contact + activation status
    POST /{account_id}/        {email?, phone_number?, reason, send_activation?}
    GET  /{account_id}/audit/  account_contact_audit rows
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from decouple import config
from fastapi import HTTPException
from oguild.response import Error

from src import Database, logger
from src.core.identity_policy import email_problem
from src.modules.authentication.identity import (
    is_valid_email,
    mask_email,
    normalize_email,
    otp_matches,
)
from src.services.email import sender

from .repository import EMAIL_CHANGE, ProfileCompletionRepository

SNOOZE_DAYS = 3
EMAIL_CODE_TTL = timedelta(minutes=10)
EMAIL_CODE_MAX_ATTEMPTS = 5
EMAIL_CODE_MAX_PER_HOUR = 5
HANDICAP_MIN = -10.0
HANDICAP_MAX = 54.0
BEGINNER_HANDICAP = 54.0

# Contact details of these accounts can only be changed by an admin (staff
# must not be able to redirect another staff/admin login).
PRIVILEGED_ACCOUNT_TYPES = {"admin", "staff", "dev", "starter", "marshal"}

EMAIL_IN_USE_MESSAGE = (
    "This email is already linked to another TYB account. If it's yours, sign "
    "in with it and link your membership from there, or use a different email."
)


def _err(status: int, code: str, message: str, field: Optional[str] = None) -> HTTPException:
    detail: Dict[str, Any] = {"message": message, "code": code}
    if field:
        detail["field"] = field
    return HTTPException(status_code=status, detail=detail)


def _aware(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


def _generate_code() -> str:
    import secrets

    return "".join(str(secrets.randbelow(10)) for _ in range(6))


def _is_unique_violation(exc: BaseException) -> bool:
    seen = exc
    for _ in range(3):
        if seen is None:
            break
        if type(seen).__name__ == "UniqueViolationError" or "unique" in str(seen).lower():
            return True
        seen = seen.__cause__
    return False


async def _notify_old_email(account: Dict[str, Any], new_email: str) -> None:
    """Best effort: tell the previous address that the club changed the
    account's email, so a hijack attempt via the desk doesn't go unseen."""
    old_email = account.get("email")
    if not old_email or normalize_email(old_email) == normalize_email(new_email):
        return
    name = (
        f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip()
        or old_email
    )
    try:
        await sender.send_notification_email(
            recipient_email=old_email,
            recipient_name=name,
            subject="The email on your account was changed",
            message=(
                "The club office changed the email address on your account to "
                f"{mask_email(new_email)}. If you didn't ask for this, contact the "
                "club office straight away."
            ),
        )
    except Exception as exc:
        logger.warning(f"old-email change notice failed for {account.get('id')}: {exc}")


class ProfileCompletionService:
    def __init__(self, db: Database):
        self.db = db
        self.repository = ProfileCompletionRepository(db)

    # ----------------------------------------------------------- status

    async def get_status(self, account_id: str) -> Dict[str, Any]:
        row = await self.repository.get_completion_row(account_id)
        if not row:
            raise Error("Account not found", 404)
        applicable = (
            str(row.get("account_type") or "").lower() == "golfer"
            and not row.get("is_guest")
        )
        email = row.get("email")
        needs_email = not email or not row.get("is_verified")
        needs_handicap = (
            row.get("handicap_confirmed_at") is None
            and not row.get("has_approved_handicap_request")
        )
        gender = str(row.get("gender") or "").strip().lower() or None
        needs_gender = gender is None
        snoozed_until = _aware(row.get("profile_prompt_snoozed_until"))
        if snoozed_until and snoozed_until <= datetime.now(timezone.utc):
            snoozed_until = None
        return {
            "applicable": applicable,
            "needs_email": bool(applicable and needs_email),
            "needs_handicap": bool(applicable and needs_handicap),
            # Women-only tee times (Ladies' morning) need it to book.
            "needs_gender": bool(applicable and needs_gender),
            "gender": gender,
            "missing": [
                field
                for field, needed in (
                    ("email", needs_email),
                    ("handicap", needs_handicap),
                    ("gender", needs_gender),
                )
                if applicable and needed
            ],
            # email status matters for payments even outside the prompt
            "email": email,
            "email_verified": bool(email and row.get("is_verified")),
            "handicap": float(row["handicap"]) if row.get("handicap") is not None else None,
            "snoozed_until": snoozed_until.isoformat() if snoozed_until else None,
        }

    async def snooze(self, account_id: str) -> Dict[str, Any]:
        until = datetime.now(timezone.utc) + timedelta(days=SNOOZE_DAYS)
        await self.repository.snooze(account_id, until)
        return await self.get_status(account_id)

    # ---------------------------------------------------------- handicap

    async def confirm_handicap(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = await self.repository.get_completion_row(account_id)
        if not row:
            raise Error("Account not found", 404)
        if str(row.get("account_type") or "").lower() != "golfer":
            raise _err(403, "NOT_A_GOLFER", "Only golfer accounts have a handicap to confirm.")

        beginner = payload.get("beginner") in (True, "true", "True", 1, "1")
        if beginner:
            handicap, source = BEGINNER_HANDICAP, "beginner_default"
        else:
            raw = payload.get("handicap")
            try:
                handicap = float(str(raw).strip().replace(",", "."))
            except (TypeError, ValueError):
                raise _err(400, "HANDICAP_INVALID", "Enter your handicap index as a number.", "handicap")
            if handicap != handicap or not (HANDICAP_MIN <= handicap <= HANDICAP_MAX):
                raise _err(
                    400,
                    "HANDICAP_OUT_OF_RANGE",
                    "A handicap index must be between -10 and 54.",
                    "handicap",
                )
            handicap, source = round(handicap, 1), "self_declared"

        if not await self.repository.confirm_handicap(account_id, handicap, source):
            raise _err(
                409,
                "HANDICAP_ALREADY_CONFIRMED",
                "Your handicap is already on file. To change it, send a handicap "
                "change request for the club to approve.",
            )
        return await self.get_status(account_id)

    # ------------------------------------------------------------- email

    async def start_email(self, account_id: str, raw_email: Any) -> Dict[str, Any]:
        email = normalize_email(raw_email)
        if not is_valid_email(email):
            raise _err(
                400,
                "EMAIL_INVALID",
                "That email address doesn't look right. Double-check it and try again.",
                "email",
            )
        issue = email_problem(email)
        if issue:
            raise _err(400, "EMAIL_NOT_ALLOWED", issue, "email")
        account = await self.repository.get_account(account_id)
        if not account:
            raise Error("Account not found", 404)

        if normalize_email(account.get("email")) == email and account.get("is_verified"):
            return {"already_verified": True, "email": email}

        # Rate limit first, and count in-use answers against it, so this
        # can't be used to probe which addresses have accounts.
        sent_recently = await self.repository.count_recent_email_codes(account_id, 60)
        if sent_recently >= EMAIL_CODE_MAX_PER_HOUR:
            raise _err(
                429,
                "RATE_LIMITED",
                "Too many codes requested. Please wait a while and try again.",
            )

        if await self.repository.email_owner(email, account_id):
            await self.repository.record_email_probe(account_id)
            raise _err(409, "EMAIL_IN_USE", EMAIL_IN_USE_MESSAGE, "email")

        code = _generate_code()
        expires_at = datetime.now(timezone.utc) + EMAIL_CODE_TTL
        await self.repository.create_email_code(account_id, code, email, expires_at)

        name = (
            f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip()
            or email
        )
        try:
            await sender.send_email_verification(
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
        except Exception as exc:
            logger.error(f"Failed to send email-change code: {exc}")
            raise _err(502, "EMAIL_SEND_FAILED", "We couldn't send the code. Please try again.")

        return {
            "email": email,
            "expires_in": int(EMAIL_CODE_TTL.total_seconds()),
            "message": f"We've sent a 6-digit code to {email}.",
        }

    async def verify_email(self, account_id: str, raw_email: Any, raw_code: Any) -> Dict[str, Any]:
        email = normalize_email(raw_email)
        code = str(raw_code or "").strip()
        if not email or not code:
            raise _err(400, "CODE_REQUIRED", "Enter the 6-digit code we emailed you.", "code")

        token = await self.repository.get_live_email_code(account_id)
        if not token:
            raise _err(400, "INVALID_CODE", "That code is invalid or has expired.", "code")
        if int(token.get("attempts") or 0) >= EMAIL_CODE_MAX_ATTEMPTS:
            raise _err(429, "TOO_MANY_ATTEMPTS", "Too many incorrect attempts. Request a new code.")

        token_email = normalize_email((token.get("metadata") or {}).get("email"))
        code_ok = otp_matches(token.get("otp_hash"), EMAIL_CHANGE, str(token["id"]), code)
        if token_email != email or not code_ok:
            attempts = await self.repository.record_email_code_attempt(
                str(token["id"]), EMAIL_CODE_MAX_ATTEMPTS
            )
            if attempts >= EMAIL_CODE_MAX_ATTEMPTS:
                raise _err(429, "TOO_MANY_ATTEMPTS", "Too many incorrect attempts. Request a new code.")
            raise _err(400, "INVALID_CODE", "That code is invalid or has expired.", "code")

        if not await self.repository.consume_code(str(token["id"])):
            raise _err(400, "INVALID_CODE", "That code is invalid or has expired.", "code")

        if await self.repository.email_owner(email, account_id):
            raise _err(409, "EMAIL_IN_USE", EMAIL_IN_USE_MESSAGE, "email")

        account = await self.repository.get_account(account_id)
        old_email = (account or {}).get("email")
        try:
            async with self.db.transaction():
                await self.repository.update_contact(
                    account_id, {"email": email, "is_verified": True}
                )
                if normalize_email(old_email) != email:
                    await self.repository.add_contact_audit(
                        account_id, "email", old_email, email, account_id,
                        "Verified by the member in the app",
                    )
        except Exception as exc:
            if _is_unique_violation(exc):
                raise _err(409, "EMAIL_IN_USE", EMAIL_IN_USE_MESSAGE, "email")
            raise
        return await self.get_status(account_id)

    # ------------------------------------------------------ staff contact

    async def get_contact(self, account_id: str) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise Error("Account not found", 404)
        latest = await self.repository.latest_activation(account_id)
        return {
            "account_id": str(account["id"]),
            "tybid": account.get("tybid"),
            "email": account.get("email"),
            "phone_number": account.get("phone_number"),
            "is_verified": bool(account.get("is_verified")),
            "is_activated": bool(account.get("password_hash")),
            "last_activation_sent_at": (latest or {}).get("created_at"),
        }

    async def update_contact_by_staff(
        self,
        staff_id: str,
        account_id: str,
        payload: Dict[str, Any],
        staff_account_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        reason = str(payload.get("reason") or "").strip()
        if len(reason) < 3:
            raise _err(400, "REASON_REQUIRED", "Enter a reason for this change.", "reason")

        account = await self.repository.get_account(account_id)
        if not account:
            raise Error("Account not found", 404)
        if (
            str(account.get("account_type") or "").lower() in PRIVILEGED_ACCOUNT_TYPES
            and str(staff_account_type or "").lower() != "admin"
        ):
            raise _err(
                403,
                "ADMIN_REQUIRED",
                "Only an admin can change the contact details of a staff account.",
            )

        changes: Dict[str, Any] = {}

        if "email" in payload and payload.get("email") not in (None, ""):
            email = normalize_email(payload.get("email"))
            if not is_valid_email(email):
                raise _err(400, "EMAIL_INVALID", "Enter a valid email address.", "email")
            if normalize_email(account.get("email")) != email:
                if await self.repository.email_owner(email, account_id):
                    raise _err(
                        409, "EMAIL_IN_USE",
                        "This email is already used by another account.", "email",
                    )
                changes["email"] = email
                # The new address hasn't been proven yet.
                changes["is_verified"] = False

        if "phone_number" in payload and payload.get("phone_number") not in (None, ""):
            phone = re.sub(r"[^\d+]", "", str(payload.get("phone_number")))
            if len(re.sub(r"\D", "", phone)) < 7 or len(phone) > 20:
                raise _err(400, "PHONE_INVALID", "Enter a valid phone number.", "phone_number")
            if (account.get("phone_number") or "") != phone:
                if await self.repository.phone_owner(phone, account_id):
                    raise _err(
                        409, "PHONE_IN_USE",
                        "This phone number is already used by another account.",
                        "phone_number",
                    )
                changes["phone_number"] = phone

        # Staff confirmed the address with the member (e.g. the code email never arrived).
        mark_verified = payload.get("mark_email_verified") in (True, "true", 1, "1")
        if mark_verified:
            if not (changes.get("email") or account.get("email")):
                raise _err(400, "EMAIL_REQUIRED", "This account has no email to verify.", "email")
            if changes.get("email") or not account.get("is_verified"):
                changes["is_verified"] = True

        if not changes and not payload.get("send_activation"):
            raise _err(400, "NO_CHANGES", "Nothing to update — the contact details are unchanged.")

        updated = account
        if changes:
            try:
                async with self.db.transaction():
                    updated = await self.repository.update_contact(account_id, changes) or account
                    for field in ("email", "phone_number"):
                        if field in changes:
                            await self.repository.add_contact_audit(
                                account_id, field, account.get(field), changes[field],
                                staff_id, reason,
                            )
                    if mark_verified and changes.get("is_verified"):
                        await self.repository.add_contact_audit(
                            account_id, "email_verified", "no", "yes", staff_id, reason,
                        )
            except HTTPException:
                raise
            except Exception as exc:
                if _is_unique_violation(exc):
                    raise _err(409, "CONTACT_IN_USE", "That email or phone is already used by another account.")
                raise

        if changes.get("email"):
            await _notify_old_email(account, changes["email"])

        activation: Dict[str, Any] = {"sent": False, "reason": "not_requested"}
        if payload.get("send_activation", True) not in (False, "false", 0, "0"):
            from src.modules.authentication.manager import AuthenticationManager

            activation = await AuthenticationManager(self.db).activation.issue_for_account(
                updated, initiated_by=staff_id
            )

        logger.info(
            f"Contact updated by staff staff_id={staff_id} account_id={account_id} "
            f"fields={sorted(k for k in changes if k != 'is_verified')}"
        )
        contact = await self.get_contact(account_id)
        return {
            **contact,
            "changed_fields": sorted(k for k in changes if k != "is_verified"),
            "activation": {
                **activation,
                "masked_destination": activation.get("masked_destination")
                or mask_email(contact.get("email")),
            },
        }

    async def issue_desk_code(
        self, staff_id: str, account_id: str, staff_account_type: Optional[str] = None
    ) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise Error("Account not found", 404)
        if (
            str(account.get("account_type") or "").lower() in PRIVILEGED_ACCOUNT_TYPES
            and str(staff_account_type or "").lower() != "admin"
        ):
            raise _err(
                403,
                "ADMIN_REQUIRED",
                "Only an admin can issue a sign-in code for a staff account.",
            )
        from src.modules.authentication.manager import AuthenticationManager

        return await AuthenticationManager(self.db).activation.issue_desk_code(
            account, initiated_by=staff_id
        )

    async def list_contact_audit(self, account_id: str) -> Any:
        return await self.repository.list_contact_audit(account_id)
