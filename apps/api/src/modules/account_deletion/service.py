"""In-app account deletion (App Store guideline 5.1.1(v)) and public
deletion-request tickets.

Flow for a signed-in member:
    GET  /account-deletion/status/    -> which check confirm needs
    POST /account-deletion/request/   -> emails a 6-digit code to the verified
                                         email; accounts without one confirm
                                         with their password instead (or, with
                                         neither, by typing DELETE)
    POST /account-deletion/confirm/   {code | password | confirm: "DELETE", reason?}
        -> account deactivated now (is_active=false, deletion_requested_at),
           every session revoked + device tokens off (signed out everywhere),
           booking reminders cancelled, membership auto-renewal off.
The daily worker anonymises personal data 30 days later
(run_daily_anonymisation, claimed once per club day in scheduled_job_runs).
Until then staff can restore the account:
    POST /account-deletion/{account_id}/cancel/

People without the app use the public form (website /delete-account):
    POST /account-deletion/public-requests/  {name, email?, phone?, tybid?, reason?}
creates a 'pending' ticket. Nothing is deleted until staff verify the person
and process it (same deletion path as the app):
    GET  /account-deletion/requests/?status=
    POST /account-deletion/requests/{id}/process/ {account_id, note?}
    POST /account-deletion/requests/{id}/reject/  {note}
    GET  /account-deletion/accounts/{account_id}/
"""

import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from decouple import config
from fastapi import HTTPException

from src import Database, logger
from src.modules.authentication.identity import (
    is_valid_email,
    mask_email,
    normalize_email,
    normalize_tybid,
    otp_matches,
)
from src.modules.membership.active import claim_daily_job, club_today

from .repository import TOKEN_TYPE, AccountDeletionRepository

RETENTION_DAYS = 30
CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_CODES_PER_HOUR = 5
MAX_WEB_REQUESTS_PER_HOUR = 5
ANONYMISE_JOB = "account_deletion_anonymise"
CONFIRM_WORD = "DELETE"
STAFF_TYPES = {"admin", "staff", "dev"}

STATUS_VALUES = ("pending", "scheduled", "cancelled", "rejected", "completed")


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


def _iso(value: Any) -> Optional[str]:
    v = _aware(value) if value is not None else None
    return v.isoformat() if v else None


def _generate_code() -> str:
    return "".join(str(secrets.randbelow(10)) for _ in range(6))


def _clean(value: Any, limit: int) -> Optional[str]:
    text = str(value or "").strip()
    return text[:limit] if text else None


def verification_method(account: Dict[str, Any]) -> str:
    """'email_otp' when there is a verified email, else 'password' when the
    account has one, else 'confirm_text' (social sign-in without a verified
    email: the live session plus typing DELETE is the check)."""
    if account.get("email") and account.get("is_verified"):
        return "email_otp"
    if account.get("password_hash"):
        return "password"
    return "confirm_text"


def _verify_password(plain: str, hashed: str) -> bool:
    from src.core.auth import auth

    try:
        return bool(auth.verify_password(plain, hashed))
    except Exception:
        return False


async def _send_code_email(account: Dict[str, Any], code: str) -> None:
    from src.services.email import sender

    name = f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip()
    await sender.send_email_verification(
        recipient_email=account["email"],
        recipient_name=name or account["email"],
        template_variables={
            "name": account.get("first_name") or name or "there",
            "otp": code,
            "product_name": config("PRODUCT_NAME", default="GolfApp"),
            "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
            "brand": config("TEAM_NAME", default="GolfApp Team"),
        },
    )


async def _send_scheduled_email(account: Dict[str, Any], purge_on: date) -> None:
    """Best-effort confirmation so the member can ask the club to undo it."""
    email = account.get("email")
    if not email:
        return
    from src.services.email import sender

    name = f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip() or email
    try:
        await sender.send_notification_email(
            recipient_email=email,
            recipient_name=name,
            subject="Your account is being deleted",
            message=(
                "Your account has been switched off and you have been signed out on all devices. "
                f"Your personal details will be permanently anonymised on {purge_on.strftime('%d %B %Y')}. "
                "If you didn't ask for this, or you change your mind before then, contact the club office "
                "and staff can restore your account."
            ),
        )
    except Exception as exc:
        logger.warning(f"deletion confirmation email failed for {account.get('id')}: {exc}")


async def _disable_paystack_subscriptions(codes: List[str]) -> Dict[str, List[str]]:
    """Cancel each Paystack subscription so a deleted account is never
    charged again. Auto-renewal is also off in our DB; a failure here is
    logged for staff follow-up rather than blocking the deletion. Returns
    which codes were cancelled and which failed."""
    result: Dict[str, List[str]] = {"cancelled": [], "failed": []}
    if not codes:
        return result
    from src.services.payment import PaystackService

    paystack = PaystackService()
    for code in codes:
        try:
            await paystack.disable_subscription(code)
            logger.info(f"account deletion: disabled Paystack subscription {code}")
            result["cancelled"].append(code)
        except Exception as exc:
            logger.error(f"account deletion: could not disable Paystack subscription {code}: {exc}")
            result["failed"].append(code)
    return result


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def follow_up_items(changes: Any) -> List[str]:
    """What staff need to sort out by hand after undoing a deletion, from
    what deactivation recorded on the request row. Restoring the account
    doesn't re-subscribe, re-enable auto-renewal or recreate reminders."""
    if isinstance(changes, str):
        import json

        try:
            changes = json.loads(changes)
        except ValueError:
            changes = None
    if not isinstance(changes, dict):
        return [
            "What deactivation changed wasn't recorded for this request -- check the member's "
            "membership auto-renewal, Paystack subscription and upcoming booking reminders."
        ]
    items: List[str] = []
    paystack = changes.get("paystack") or {}
    cancelled = list(paystack.get("cancelled") or [])
    failed = list(paystack.get("failed") or [])
    if cancelled:
        what = (
            "Paystack subscription was cancelled"
            if len(cancelled) == 1
            else f"{len(cancelled)} Paystack subscriptions were cancelled"
        )
        items.append(f"{what} -- the member must renew manually.")
    if failed:
        items.append(
            f"{_plural(len(failed), 'Paystack subscription', 'Paystack subscriptions')} "
            f"({', '.join(failed)}) couldn't be cancelled during deletion and may still be active -- "
            "check it in Paystack."
        )
    renewals = changes.get("auto_renewal_turned_off") or []
    if renewals:
        plans = sorted({str(r.get("plan_name")) for r in renewals if isinstance(r, dict) and r.get("plan_name")})
        on = f" on {', '.join(plans)}" if plans else ""
        items.append(
            f"Auto-renewal was turned off{on} -- turn it back on if the member wants it "
            "(they'll need to set up card payment again)."
        )
    reminders = int(changes.get("booking_reminders_cleared") or 0)
    if reminders:
        items.append(
            f"{_plural(reminders, 'booking reminder was', 'booking reminders were')} cleared -- "
            "the member won't be reminded about bookings made before the deletion."
        )
    if int(changes.get("sessions_revoked") or 0) or int(changes.get("devices_signed_out") or 0):
        items.append(
            "The member was signed out on all devices -- they need to sign in again "
            "(push notifications resume when they do)."
        )
    return items


def _delete_stored_images(urls: List[str]) -> None:
    """Best-effort removal of a deleted person's photos from object storage
    (the database rows are already gone)."""
    if not urls:
        return
    try:
        from src.services.media import MediaService

        media = MediaService()
    except Exception as exc:
        logger.error(f"account deletion: media storage unavailable, images left: {exc}")
        return
    for url in urls:
        media._remove_object_by_url(url)


class AccountDeletionService:
    def __init__(self, db: Database, repository: Optional[AccountDeletionRepository] = None):
        self.db = db
        self.repository = repository or AccountDeletionRepository(db)

    # ------------------------------------------------------------- status

    @staticmethod
    def _purge_date(requested_at: Any) -> Optional[str]:
        at = _aware(requested_at)
        return (at + timedelta(days=RETENTION_DAYS)).isoformat() if at else None

    def _account_status(self, account: Dict[str, Any]) -> Dict[str, Any]:
        requested = account.get("deletion_requested_at")
        return {
            "account_id": str(account["id"]),
            "is_active": bool(account.get("is_active")),
            "deletion_requested_at": _iso(requested),
            "anonymise_after": self._purge_date(requested),
            "anonymized_at": _iso(account.get("anonymized_at")),
            "pending": bool(requested) and not account.get("anonymized_at"),
            "retention_days": RETENTION_DAYS,
        }

    async def get_status(self, account_id: str) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise _err(404, "NOT_FOUND", "Account not found.")
        method = verification_method(account)
        return {
            **self._account_status(account),
            "method": method,
            "email": mask_email(account.get("email")) if method == "email_otp" else None,
        }

    async def get_staff_status(self, account_id: str) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise _err(404, "NOT_FOUND", "Account not found.")
        latest = await self.repository.latest_request_for_account(account_id)
        return {
            **self._account_status(account),
            "request": self._shape_request(latest) if latest else None,
        }

    # ------------------------------------------------------ member request

    async def request_deletion(self, account_id: str) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise _err(404, "NOT_FOUND", "Account not found.")
        if account.get("deletion_requested_at"):
            raise _err(409, "ALREADY_REQUESTED", "This account is already being deleted.")

        if await self.repository.count_recent_tokens(account_id, 60) >= MAX_CODES_PER_HOUR:
            raise _err(429, "RATE_LIMITED", "Too many attempts. Please wait a while and try again.")

        method = verification_method(account)
        expires_at = datetime.now(timezone.utc) + CODE_TTL
        code = _generate_code() if method == "email_otp" else None
        await self.repository.create_token(account_id, code, method, expires_at)

        if method == "email_otp":
            try:
                await _send_code_email(account, code)
            except Exception as exc:
                logger.error(f"account deletion code email failed: {exc}")
                raise _err(502, "EMAIL_SEND_FAILED", "We couldn't send the code. Please try again.")
            email = mask_email(account.get("email"))
            message = f"We've sent a 6-digit code to {email}."
        elif method == "password":
            email = None
            message = "Enter your password to confirm."
        else:
            email = None
            message = f"Type {CONFIRM_WORD} to confirm."
        return {
            "method": method,
            "email": email,
            "expires_in": int(CODE_TTL.total_seconds()),
            "message": message,
        }

    async def confirm_deletion(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise _err(404, "NOT_FOUND", "Account not found.")
        if account.get("deletion_requested_at"):
            raise _err(409, "ALREADY_REQUESTED", "This account is already being deleted.")

        token = await self.repository.get_live_token(account_id)
        if not token:
            raise _err(400, "REQUEST_EXPIRED", "Your request has expired. Start again.")
        if int(token.get("attempts") or 0) >= MAX_ATTEMPTS:
            raise _err(429, "TOO_MANY_ATTEMPTS", "Too many incorrect attempts. Start again.")

        method = (token.get("metadata") or {}).get("method") or verification_method(account)
        if method == "email_otp":
            code = str(payload.get("code") or "").strip()
            field = "code"
            ok = otp_matches(token.get("otp_hash"), TOKEN_TYPE, str(token["id"]), code)
            wrong = ("INVALID_CODE", "That code is incorrect or has expired.")
        elif method == "password":
            password = str(payload.get("password") or "")
            field = "password"
            ok = bool(password) and bool(account.get("password_hash")) and _verify_password(
                password, account["password_hash"]
            )
            wrong = ("INVALID_PASSWORD", "That password is incorrect.")
        else:
            field = "confirm"
            ok = str(payload.get("confirm") or "").strip().upper() == CONFIRM_WORD
            wrong = ("CONFIRMATION_REQUIRED", f"Type {CONFIRM_WORD} to confirm.")

        if not ok:
            attempts = await self.repository.record_attempt(str(token["id"]), MAX_ATTEMPTS)
            if attempts >= MAX_ATTEMPTS:
                raise _err(429, "TOO_MANY_ATTEMPTS", "Too many incorrect attempts. Start again.")
            raise _err(400, wrong[0], wrong[1], field)

        if not await self.repository.consume_token(str(token["id"])):
            raise _err(400, "REQUEST_EXPIRED", "Your request has expired. Start again.")

        result = await self.schedule_deletion(
            account,
            source="app",
            reason=_clean(payload.get("reason"), 1000),
        )
        from src.services.staff_alerts import notify_staff

        await notify_staff(self.db, "account_deletion", "Account deletion requested",
                           " ".join(p for p in (account.get("first_name"), account.get("last_name")) if p) or "A member",
                           "/account-deletions")
        return result

    # ------------------------------------------------- shared deletion path

    async def schedule_deletion(
        self,
        account: Dict[str, Any],
        *,
        source: str,
        reason: Optional[str] = None,
        staff_id: Optional[str] = None,
        request_id: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Deactivate now, sign out everywhere, anonymise in RETENTION_DAYS.
        Used by the app confirm and by staff processing a web-form ticket."""
        account_id = str(account["id"])
        async with self.db.transaction():
            deactivated = await self.repository.deactivate_account(account_id)
            if not deactivated:
                raise _err(409, "ALREADY_REQUESTED", "This account is already being deleted.")
            was_active = deactivated.get("was_active")
            changes = dict(await self.repository.sign_out_everywhere(account_id) or {})
            if request_id:
                if not await self.repository.mark_request_scheduled(
                    request_id, account_id, staff_id, was_active, note
                ):
                    raise _err(409, "NOT_PENDING", "This request has already been handled.")
            else:
                inserted = await self.repository.insert_request(
                    {
                        "account_id": account_id,
                        "source": source,
                        "status": "scheduled",
                        "reason": reason,
                        "was_active": was_active,
                        **({"processed_by": staff_id} if staff_id else {}),
                    }
                )
                request_id = str(inserted["id"])
            # Recorded with the deactivation so an undo can list exactly
            # what staff need to put back by hand.
            await self.repository.record_deactivation_changes(request_id, changes)

        try:
            changes["paystack"] = await _disable_paystack_subscriptions(
                await self.repository.paystack_subscription_codes(account_id)
            )
            if changes["paystack"]["cancelled"] or changes["paystack"]["failed"]:
                await self.repository.record_deactivation_changes(request_id, changes)
        except Exception as exc:
            logger.warning(f"paystack subscription cancel/record failed for {account_id}: {exc}")

        requested_at = _aware(deactivated.get("deletion_requested_at")) or datetime.now(timezone.utc)
        purge_at = requested_at + timedelta(days=RETENTION_DAYS)
        await _send_scheduled_email(account, purge_at.date())
        return {
            "account_id": account_id,
            "deletion_requested_at": requested_at.isoformat(),
            "anonymise_after": purge_at.isoformat(),
            "retention_days": RETENTION_DAYS,
            "signed_out": True,
        }

    # ---------------------------------------------------------- staff undo

    async def cancel_deletion(self, account_id: str, staff_id: str) -> Dict[str, Any]:
        account = await self.repository.get_account(account_id)
        if not account:
            raise _err(404, "NOT_FOUND", "Account not found.")
        if account.get("anonymized_at"):
            raise _err(409, "ALREADY_ANONYMISED", "This account has already been anonymised and can't be restored.")
        if not account.get("deletion_requested_at"):
            raise _err(409, "NOT_PENDING", "This account isn't scheduled for deletion.")
        latest = await self.repository.latest_request_for_account(account_id)
        scheduled = (latest or {}).get("status") == "scheduled"
        was_active = (latest or {}).get("was_active") if scheduled else None
        async with self.db.transaction():
            restored = await self.repository.reactivate_account(account_id, was_active)
            if not restored:
                raise _err(409, "NOT_PENDING", "This account isn't scheduled for deletion.")
            await self.repository.cancel_requests_for_account(account_id, staff_id)
        return {
            **await self.get_staff_status(account_id),
            # Restoring doesn't undo these; staff follow up by hand.
            "follow_up": follow_up_items((latest or {}).get("deactivation_changes") if scheduled else None),
        }

    # ------------------------------------------------------ public tickets

    async def create_public_request(
        self, payload: Dict[str, Any], ip_address: Optional[str]
    ) -> Dict[str, Any]:
        name = _clean(payload.get("name"), 200)
        email = normalize_email(payload.get("email")) or None
        phone = _clean(payload.get("phone") or payload.get("phone_number"), 50)
        tybid = _clean(payload.get("tybid"), 40)
        reason = _clean(payload.get("reason"), 2000)
        # Honeypot: bots fill every field.
        if _clean(payload.get("website"), 10):
            return {"received": True}
        if not name:
            raise _err(400, "NAME_REQUIRED", "Enter your full name.", "name")
        if email and not is_valid_email(email):
            raise _err(400, "EMAIL_INVALID", "That email address doesn't look right.", "email")
        if phone and sum(ch.isdigit() for ch in phone) < 7:
            raise _err(400, "PHONE_INVALID", "That phone number doesn't look right.", "phone")
        if not (email or phone or tybid):
            raise _err(
                400, "CONTACT_REQUIRED",
                "Enter the email, phone number or Membership ID on your account so we can find it.",
                "email",
            )
        if ip_address and (
            await self.repository.count_recent_requests_from_ip(ip_address, 60)
            >= MAX_WEB_REQUESTS_PER_HOUR
        ):
            raise _err(429, "RATE_LIMITED", "Too many requests. Please try again later.")
        await self.repository.insert_request(
            {
                "source": "web_form",
                "status": "pending",
                "requester_name": name,
                "requester_email": email,
                "requester_phone": phone,
                "requester_tybid": tybid,
                "reason": reason,
                "ip_address": ip_address,
            }
        )
        from src.services.staff_alerts import notify_staff

        await notify_staff(self.db, "account_deletion", "Account deletion request (web form)", name or "Someone",
                           "/account-deletions")
        # Same answer whether or not an account matches (no account probing).
        return {"received": True}

    @staticmethod
    def _shape_request(row: Dict[str, Any]) -> Dict[str, Any]:
        account_name = " ".join(
            p for p in (row.get("account_first_name"), row.get("account_last_name")) if p
        ) or None
        return {
            "id": str(row["id"]),
            "account_id": str(row["account_id"]) if row.get("account_id") else None,
            "source": row.get("source"),
            "status": row.get("status"),
            "requester_name": row.get("requester_name"),
            "requester_email": row.get("requester_email"),
            "requester_phone": row.get("requester_phone"),
            "requester_tybid": row.get("requester_tybid"),
            "reason": row.get("reason"),
            "staff_note": row.get("staff_note"),
            "requested_at": _iso(row.get("requested_at")),
            "processed_at": _iso(row.get("processed_at")),
            "cancelled_at": _iso(row.get("cancelled_at")),
            "completed_at": _iso(row.get("completed_at")),
            "account_name": account_name,
            "account_email": row.get("account_email"),
            "account_tybid": row.get("account_tybid"),
            "anonymise_after": AccountDeletionService._purge_date(row.get("deletion_requested_at"))
            if row.get("status") == "scheduled" else None,
            # After an undo: what staff still need to put back by hand.
            "follow_up": follow_up_items(row.get("deactivation_changes"))
            if row.get("status") == "cancelled" else [],
        }

    @staticmethod
    def _shape_match(row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "name": " ".join(p for p in (row.get("first_name"), row.get("last_name")) if p),
            "email": row.get("email"),
            "phone_number": row.get("phone_number"),
            "tybid": row.get("tybid"),
            "account_type": row.get("account_type"),
            "is_active": bool(row.get("is_active")),
            "deletion_pending": bool(row.get("deletion_requested_at")),
        }

    async def list_requests(self, status: Optional[str]) -> List[Dict[str, Any]]:
        status = (status or "").strip().lower() or None
        if status and status not in STATUS_VALUES:
            raise _err(400, "STATUS_INVALID", "Unknown status filter.")
        rows = await self.repository.list_requests(status)
        out = []
        for row in rows:
            item = self._shape_request(row)
            if row.get("status") == "pending":
                matches = await self.repository.find_accounts(
                    normalize_email(row.get("requester_email")) or None,
                    row.get("requester_phone"),
                    normalize_tybid(row.get("requester_tybid")) or None,
                )
                item["matches"] = [self._shape_match(m) for m in matches]
            else:
                item["matches"] = []
            out.append(item)
        return out

    async def process_request(
        self, request_id: str, payload: Dict[str, Any], staff: Dict[str, Any]
    ) -> Dict[str, Any]:
        staff_id = str(staff.get("sub"))
        request = await self.repository.get_request(request_id)
        if not request:
            raise _err(404, "NOT_FOUND", "Request not found.")
        if request.get("status") != "pending":
            raise _err(409, "NOT_PENDING", "This request has already been handled.")
        account_id = str(payload.get("account_id") or "").strip()
        if not account_id:
            raise _err(400, "ACCOUNT_REQUIRED", "Choose the account you verified.", "account_id")
        try:
            account_id = str(uuid.UUID(account_id))
        except (ValueError, AttributeError, TypeError):
            raise _err(400, "ACCOUNT_INVALID", "That account id isn't valid.", "account_id")
        account = await self.repository.get_account(account_id)
        if not account or account.get("anonymized_at"):
            raise _err(404, "NOT_FOUND", "Account not found.")
        if (
            str(account.get("account_type") or "").lower() in STAFF_TYPES
            and str(staff.get("account_type") or "").lower() != "admin"
        ):
            raise _err(403, "ADMIN_REQUIRED", "Only an admin can delete a staff account.")
        await self.schedule_deletion(
            account,
            source="web_form",
            staff_id=staff_id,
            request_id=request_id,
            note=_clean(payload.get("note"), 2000),
        )
        return self._shape_request(await self.repository.get_request(request_id))

    async def reject_request(self, request_id: str, payload: Dict[str, Any], staff_id: str) -> Dict[str, Any]:
        note = _clean(payload.get("note"), 2000)
        if not note:
            raise _err(400, "NOTE_REQUIRED", "Add a note explaining why.", "note")
        request = await self.repository.get_request(request_id)
        if not request:
            raise _err(404, "NOT_FOUND", "Request not found.")
        if not await self.repository.reject_request(request_id, staff_id, note):
            raise _err(409, "NOT_PENDING", "This request has already been handled.")
        return self._shape_request(await self.repository.get_request(request_id))

    # ----------------------------------------------------------- worker

    async def anonymise_due(self, now: Optional[datetime] = None) -> int:
        now = now or datetime.now(timezone.utc)
        cutoff = now - timedelta(days=RETENTION_DAYS)
        done = 0
        for account_id in await self.repository.due_for_anonymisation(cutoff):
            try:
                image_urls = await self.repository.stored_image_urls(account_id)
                async with self.db.transaction():
                    anonymised = await self.repository.anonymise_account(account_id)
                if anonymised:
                    done += 1
                    _delete_stored_images(image_urls)
            except Exception as exc:
                logger.error(f"anonymising account {account_id} failed: {exc}")
        return done


async def run_daily_anonymisation(
    db, today: Optional[date] = None, now: Optional[datetime] = None
) -> Dict[str, Any]:
    """Once-per-club-day (DB-claimed) anonymisation of accounts whose
    deletion was requested more than RETENTION_DAYS ago. Safe to call from
    every uvicorn worker."""
    today = today or club_today(now)
    if not await claim_daily_job(db, ANONYMISE_JOB, today):
        return {"claimed": False, "anonymised": 0, "date": str(today)}
    anonymised = await AccountDeletionService(db).anonymise_due(now)
    logger.info(f"account anonymisation {today}: {anonymised} accounts")
    return {"claimed": True, "anonymised": anonymised, "date": str(today)}
