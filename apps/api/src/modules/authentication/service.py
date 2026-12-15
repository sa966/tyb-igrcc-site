import re

import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union
from uuid import uuid4

from decouple import config
from fastapi import HTTPException
from oguild.response import Error

from src import logger
from src.core.identity_policy import email_problem, name_problem
from src.core.auth import ADMIN_OR_STAFF_ROLES, Auth
from src.services.email import sender
from src.services.settings_service import settings_service
from src.services.sso import apple_auth_manager, google_auth_manager
from .identity import classify_identifier, normalize_tybid
from .repository import AuthenticationRepository
from .email_sign_in import WEB_SIGN_IN_REQUIRED, start_challenge, verify_challenge


def precise_error(
    status_code: int, code: str, message: str, field: Optional[str] = None
) -> HTTPException:
    """Structured auth error the client can render verbatim and map to a
    field. Raised as HTTPException-detail-dict so the API's exception handler
    passes it through unchanged ({code, message, field[]}) instead of
    flattening it to an ambiguous string."""
    detail: Dict[str, Any] = {"message": message, "code": code}
    if field:
        detail["field"] = field
    return HTTPException(status_code=status_code, detail=detail)


# A real argon2 hash of a random string, used only to equalise login timing
# when the account doesn't exist / has no password.
_DUMMY_PASSWORD_HASH = Auth().hash_password(secrets.token_urlsafe(16))


def _claim_is_true(value: Any) -> bool:
    return value is True or str(value).strip().lower() == "true"


# Account columns a client may set when signing up. Everything else
# (account_type, is_verified, is_guest, is_active, tybid, membership_number,
# deletion_requested_at, accepted_terms_at, ...) is server-controlled.
REGISTER_ACCOUNT_FIELDS = (
    "title", "first_name", "middle_name", "last_name", "gender",
    "date_of_birth", "email", "username", "phone_number",
)
TERMS_REQUIRED_MESSAGE = (
    "Please agree to the Terms of Use, Privacy Policy and Club Rules to create an account."
)


def accepted_terms(payload: Dict[str, Any]) -> bool:
    """`accepted_terms: true`. Older app builds send `accepted_terms_at`
    (a client timestamp) instead; its presence counts as the tick, but the
    stored time is always the server's."""
    if _claim_is_true((payload or {}).get("accepted_terms")):
        return True
    return bool(str((payload or {}).get("accepted_terms_at") or "").strip())



WEB_PLATFORM = "web"
WEB_SESSION_MAX = timedelta(hours=12)
WEB_IDLE_LIMIT = timedelta(minutes=60)


def web_session_idle(last_seen_at: Any, now: Optional[datetime] = None) -> bool:
    """True when an admin web session has had no request for 60 minutes."""
    if not last_seen_at:
        return False
    if isinstance(last_seen_at, str):
        last_seen_at = datetime.fromisoformat(last_seen_at.replace("Z", "+00:00"))
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=timezone.utc)
    return (now or datetime.now(timezone.utc)) - last_seen_at > WEB_IDLE_LIMIT

class AuthenticationService:
    def __init__(self, repository: AuthenticationRepository):
        self.repository = repository
        self.auth = Auth()

    MAX_OTP_ATTEMPTS = 5
    GENERIC_LOGIN_ERROR = "Email, phone, Membership ID or password is incorrect"
    AMBIGUOUS_TYBID_ERROR = "Please contact the club to sign in"

    @staticmethod
    def generate_otp(length: int = 6) -> str:
        """Generate a numeric OTP of specified length."""
        return "".join([str(secrets.randbelow(10)) for _ in range(length)])

    def _token_lifetimes(self, is_mobile_platform: bool):
        """(access, refresh) lifetimes. Access tokens are always short-lived;
        mobile only gets a long refresh token (sessions survive app restarts
        via /auth/refresh/, while a leaked access token expires quickly)."""
        access_delta = timedelta(minutes=self.auth.access_token_expire_minutes)
        refresh_delta = (
            timedelta(days=180)
            if is_mobile_platform
            else timedelta(days=self.auth.refresh_token_expire_days)
        )
        return access_delta, refresh_delta

    def _refresh_lifetime_from_token(self, token_data: Dict[str, Any]) -> timedelta:
        default = timedelta(days=self.auth.refresh_token_expire_days)
        try:
            iat = datetime.fromisoformat(str(token_data.get("iat")))
            exp = datetime.fromisoformat(str(token_data.get("exp")))
            span = exp - iat
        except Exception:
            return default
        return max(default, min(span, timedelta(days=180)))

    async def _redeem_otp(
        self, otp: str, token_type: str, account_id: Optional[str]
    ) -> Dict[str, Any]:
        """Validate and atomically consume an OTP. Every wrong guess counts
        against the account's live token; after MAX_OTP_ATTEMPTS it is burned
        and a new code must be requested."""
        token_data = (
            await self.repository.get_otp(otp, token_type, account_id)
            if account_id
            else None
        )
        if not token_data:
            if account_id:
                await self.repository.record_failed_otp_attempt(
                    account_id, token_type, self.MAX_OTP_ATTEMPTS
                )
            raise Error("Invalid or expired OTP", 400)

        if int(token_data.get("attempts") or 0) >= self.MAX_OTP_ATTEMPTS:
            raise Error(
                "Too many incorrect attempts. Please request a new code.", 400
            )

        if token_data.get("is_used", False):
            raise Error("OTP has already been used", 400)

        expires_at = token_data.get("expires_at")
        if expires_at:
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(
                    expires_at.replace("Z", "+00:00")
                )
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires_at:
                raise Error("OTP has expired", 400)

        if not await self.repository.consume_otp(token_data.get("id")):
            raise Error("OTP has already been used", 400)
        return token_data

    async def _get_membership_info(self, account_id: str) -> Dict[str, Any]:
        """
        Get user's active membership information (shared is_active_member
        rule: status active and start_date <= Lagos today <= end_date).
        """
        from src.modules.membership.active import get_active_membership

        try:
            membership = await get_active_membership(
                self.repository.db, account_id
            )
        except Exception as e:
            logger.warning(f"membership lookup failed for {account_id}: {e}")
            membership = None
        if membership:
            return {
                "is_member": True,
                "membership_number": membership.get("membership_number"),
            }
        return {"is_member": False, "membership_number": None}

    async def _find_login_account(self, identifier: str) -> Optional[Dict[str, Any]]:
        """Resolve "email, phone or TYBID" to one account (or None).

        Contains "@" -> email; phone-shaped -> phone (falling back to TYBID,
        in case a club ID is all digits); anything else -> TYBID, matched
        case/space/slash/dash-insensitively. A TYBID that normalises to more
        than one account is refused outright rather than guessed."""
        kind = classify_identifier(identifier)
        if kind == "email":
            return await self.repository.get_account_by_email(identifier)
        if kind == "phone":
            account = await self.repository.get_account_by_phone(identifier)
            if account:
                return account
        matches = await self.repository.get_accounts_by_normalized_tybid(
            normalize_tybid(identifier), limit=2
        )
        if len(matches) > 1:
            logger.warning(
                "TYBID sign-in refused: %s matches %d accounts",
                normalize_tybid(identifier),
                len(matches),
            )
            raise precise_error(
                409, "TYBID_AMBIGUOUS", self.AMBIGUOUS_TYBID_ERROR, field="email"
            )
        return matches[0] if matches else None

    async def login(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Authenticate a user and generate access and refresh tokens.
        The identifier may be an email, phone number or TYBID.
        Supports page parameter to restrict login access based on account type.
        """

        identifier = str(
            payload.get("email") or payload.get("identifier") or ""
        ).strip()
        password = payload.get("password")
        page = payload.get("page")  # Optional: "admin", "staff", "golfer", or "user"

        if not identifier or not password:
            raise Error("Email, phone or Membership ID and password are required", 400)

        account_data = await self._find_login_account(identifier)

        # Same response for "no such account" and "wrong password" so the
        # login form can't be used to discover which emails/phones exist.
        password_hash = (account_data or {}).get("password_hash")
        password_ok = False
        try:
            if password_hash:
                password_ok = self.auth.verify_password(password, password_hash)
            else:
                # Burn comparable time when there is no hash to check.
                self.auth.verify_password(password, _DUMMY_PASSWORD_HASH)
        except Exception:
            password_ok = False

        if not account_data or not password_ok:
            raise precise_error(
                401,
                "INVALID_CREDENTIALS",
                self.GENERIC_LOGIN_ERROR,
            )

        if not account_data.get("is_active", True):
            raise Error("Account is inactive", 403)

        is_guest = account_data.get("is_guest", False)
        if is_guest and not account_data.get("username"):
            updated = await self.repository.update_account(
                account_data["id"],
                {"username": "Guest"},
            )
            account_data = updated if isinstance(updated, dict) and "id" in updated else updated.get("data", [None])[0] or account_data # Fallback handling

        # Validate page access if page parameter is provided
        account_type = account_data.get("account_type")
        if page:
            self.auth.validate_page_access(page, account_type)

        if str(payload.get("platform_type") or "").strip().lower() == WEB_PLATFORM:
            return await start_challenge(self.repository, account_data)
        if str(account_type or "").lower() in ADMIN_OR_STAFF_ROLES:
            raise Error(WEB_SIGN_IN_REQUIRED, 403)
        return await self._issue_session(account_data, payload)

    async def complete_web_login(self, challenge_id: str, code: str, context: Dict[str, Any]) -> Dict[str, Any]:
        account = await verify_challenge(self.repository, challenge_id, code)
        return await self._issue_session(account, {**context, "platform_type": WEB_PLATFORM}, web_email_verified=True)

    async def _device_fields(self, account_id: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Session log columns for a sign-in (shown on the admin Sessions
        list). Any account may sign in on any device."""
        device_id = str(payload.get("device_id") or "").strip()[:200] or None
        return {
            "device_id": device_id,
            "device_name": (str(payload.get("device_name") or "").strip()[:200] or None),
            "app_version": (str(payload.get("app_version") or "").strip()[:32] or None),
            "platform": (str(payload.get("platform_type") or "").strip().lower()[:16] or None),
        }

    async def _issue_session(
        self, account_data: Dict[str, Any], payload: Dict[str, Any], *, web_email_verified: bool = False
    ) -> Dict[str, Any]:
        """Create a session + token pair for an authenticated account and
        build the standard login response."""
        platform_type = (payload.get("platform_type") or "").lower()
        mobile_platforms = {"mobile", "ios", "android"}
        is_mobile_platform = platform_type in mobile_platforms
        is_web = platform_type == WEB_PLATFORM
        if (is_web and not web_email_verified) or (
            not is_web and str(account_data.get("account_type") or "").lower() in ADMIN_OR_STAFF_ROLES
        ):
            raise Error(WEB_SIGN_IN_REQUIRED, 403)

        access_token_delta, refresh_token_delta = self._token_lifetimes(
            is_mobile_platform
        )
        if is_web:
            refresh_token_delta = WEB_SESSION_MAX

        now_utc = datetime.now(timezone.utc)
        session_expires_at = now_utc + refresh_token_delta
        access_token_expires_at = now_utc + access_token_delta

        session_id = str(uuid4())
        if is_web:
            # Browsers get no tokens: an HttpOnly cookie set by the router.
            from src.core.web_session import new_session_secret

            cookie_value, secret_hash = new_session_secret(session_id, self.auth.hash_token)
            token = {"web_session_cookie": cookie_value, "session_expires_at": session_expires_at}
        else:
            token = self.auth.generate_token_pair(
                {
                    "sub": str(account_data.get("id")),
                    "account_type": account_data.get("account_type"),
                    "is_active": account_data.get("is_active", True),
                    "session_id": str(session_id),
                },
                access_expires=access_token_delta,
                refresh_expires=refresh_token_delta,
            )
            secret_hash = self.auth.hash_token(token["refresh_token"])

        user_agent = payload.get("user_agent")
        ip_address = payload.get("ip_address")

        await self.repository.create_session(
            {
                "id": session_id,
                "account_id": account_data.get("id"),
                "refresh_token_hash": secret_hash,
                "user_agent": user_agent,
                "ip_address": ip_address,
                **(await self._device_fields(account_data.get("id"), payload)),
                "status": "active",
                "expires_at": session_expires_at.isoformat(),
            },
        )

        membership_info = await self._get_membership_info(
            account_data.get("id")
        )

        is_guest = account_data.get("is_guest", False)
        username = account_data.get("username")
        # For guests, use "Guest" as username if username is not set
        if is_guest and not username:
            username = "Guest"

        return {
            **token,
            **({} if is_web else {"access_token_expires_at": access_token_expires_at.isoformat()}),
            "account": {
                "id": account_data["id"],
                "email": account_data.get("email"),
                "first_name": account_data.get("first_name"),
                "last_name": account_data.get("last_name"),
                "username": username or "Guest",
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "is_verified": account_data.get("is_verified", False),
                "profile_image_url": account_data.get("profile_image_url"),
                "is_guest": is_guest,
                "is_member": membership_info["is_member"],
                "membership_number": membership_info["membership_number"],
                "tybid": account_data.get("tybid"),
            },
        }

    async def login_with_google(
        self, payload: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Authenticate via Google ID token. Create account if needed.
        Supports page parameter to restrict login access based on account type.
        """
        id_token = payload.get("id_token") or payload.get("token")
        page = payload.get("page")  # Optional: "admin", "staff", "golfer", or "user"
        if not id_token:
            logger.warning("Google login failed: missing id_token")
            raise Error("id_token is required", 400)

        logger.info("Google login started")
        decoded = google_auth_manager.decode_token(id_token)
        user_info = google_auth_manager.extract_user_info(decoded)

        email = decoded.get("email")
        if not email:
            logger.warning("Google login failed: email missing in token")
            raise Error("Email not present in Google token", 400)
        if not _claim_is_true(decoded.get("email_verified")):
            # Accounts are matched by email, so an unverified Google email
            # must never be allowed to sign into an existing account.
            logger.warning("Google login failed: email not verified")
            raise Error("Your Google email address is not verified", 401)

        first_name = (
            (decoded.get("name") or "").split(" ")[0]
            if decoded.get("name")
            else None
        )
        last_name = (
            (decoded.get("name") or "").split(" ")[-1]
            if decoded.get("name")
            else None
        )

        account_data = await self.repository.get_account_by_email(email)
        
        if account_data:
            profile_image_url = decoded.get("picture") or user_info.get(
                "profile_image"
            )
            update_fields = {}
            if profile_image_url and not account_data.get("profile_image_url"):
                update_fields["profile_image_url"] = profile_image_url
            
            if not account_data.get("is_verified"):
                update_fields["is_verified"] = True
                # Nobody had proven they own this email until now: whoever set
                # the password (or holds a session) may not be its owner, so
                # neither survives the provider vouching for the real one.
                update_fields["password_hash"] = self.auth.hash_password(secrets.token_urlsafe(24))
                await self.repository.revoke_all_active_sessions(str(account_data["id"]))

            if _claim_is_true(payload.get("accepted_terms")) and not account_data.get("accepted_terms_at"):
                update_fields["accepted_terms_at"] = datetime.now(timezone.utc).isoformat()
                
            if account_data.get("account_type") == "guest":
                update_fields["account_type"] = "golfer"

            if update_fields:
                updated = await self.repository.update_account(
                    account_data["id"],
                    update_fields,
                )
                # Handle inconsistent return types from update_data
                if isinstance(updated, dict) and "data" in updated and updated["data"]:
                     account_data = updated["data"][0]
                elif updated: 
                     account_data = updated if isinstance(updated, dict) and "id" in updated else updated
                else:
                     # Fetch fresh copy if update occurred but return was ambiguous
                     account_data = await self.repository.get_account_by_id(account_data["id"])
        else:
            # Only new accounts are checked: the provider verified the inbox,
            # but a test / throwaway address still doesn't make a player.
            email_issue = email_problem(email)
            if email_issue:
                raise precise_error(400, "EMAIL_NOT_ALLOWED", email_issue, field="email")
            username = await self._generate_golfer_username(first_name, last_name)
            profile_image_url = decoded.get("picture") or user_info.get(
                "profile_image"
            )
            new_account = {
                "email": email,
                "username": username,
                "first_name": first_name or "",
                "last_name": last_name or "",
                "profile_image_url": profile_image_url,
                "password_hash": self.auth.hash_password(
                    secrets.token_urlsafe(12)
                ),
                "account_type": "golfer",
                "is_active": True,
                "is_verified": True,
            }
            # Social sign-up consent is optional for now (decision pending);
            # record it when the app sends the tick.
            if _claim_is_true(payload.get("accepted_terms")):
                new_account["accepted_terms_at"] = datetime.now(timezone.utc).isoformat()
            async with self.repository.db.transaction():
                created = await self.repository.create_account(new_account)
                account_id = created.get("id")
                await self.repository.create_golfer({"account_id": account_id})
            
            account_data = await self.repository.get_account_by_id(account_id)

        if not account_data.get("is_active", True):
            logger.warning(f"Google login blocked: inactive account email={email}")
            raise Error("Account is inactive", 403)

        # Validate page access if page parameter is provided
        account_type = account_data.get("account_type")
        if page:
            self.auth.validate_page_access(page, account_type)

        platform_type = (payload.get("platform_type") or "").lower()
        if platform_type == WEB_PLATFORM or str(account_type or "").lower() in ADMIN_OR_STAFF_ROLES:
            raise Error(WEB_SIGN_IN_REQUIRED, 403)
        mobile_platforms = {"mobile", "ios", "android"}
        is_mobile_platform = platform_type in mobile_platforms

        access_token_delta, refresh_token_delta = self._token_lifetimes(
            is_mobile_platform
        )

        now_utc = datetime.now(timezone.utc)
        session_expires_at = now_utc + refresh_token_delta
        access_token_expires_at = now_utc + access_token_delta
        session_id = str(uuid4())
        token = self.auth.generate_token_pair(
            {
                "sub": str(account_data.get("id")),
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "session_id": str(session_id),
            },
            access_expires=access_token_delta,
            refresh_expires=refresh_token_delta,
        )

        user_agent = payload.get("user_agent")
        ip_address = payload.get("ip_address")

        await self.repository.create_session(
            {
                "id": session_id,
                "account_id": account_data.get("id"),
                "refresh_token_hash": self.auth.hash_token(
                    token["refresh_token"]
                ),
                "user_agent": user_agent,
                "ip_address": ip_address,
                **(await self._device_fields(account_data.get("id"), payload)),
                "status": "active",
                "expires_at": session_expires_at.isoformat(),
            },
        )
        logger.info(
            f"Google login successful account_id={account_data.get('id')} email={email}"
        )

        membership_info = await self._get_membership_info(
            account_data.get("id")
        )

        is_guest = account_data.get("is_guest", False)
        username = account_data.get("username")
        if is_guest and not username:
            username = "Guest"

        return {
            **token,
            "access_token_expires_at": access_token_expires_at.isoformat(),
            "account": {
                "id": account_data["id"],
                "email": account_data["email"],
                "first_name": account_data.get("first_name"),
                "last_name": account_data.get("last_name"),
                "username": username or "Guest",
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "is_verified": account_data.get("is_verified", False),
                "profile_image_url": account_data.get("profile_image_url"),
                "is_guest": is_guest,
                "is_member": membership_info["is_member"],
                "membership_number": membership_info["membership_number"],
            },
        }

    async def login_with_apple(
        self, payload: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Authenticate via Apple ID token. Create account if needed.
        Supports page parameter to restrict login access based on account type.
        """
        id_token = (
            payload.get("id_token")
            or payload.get("token")
        )
        page = payload.get("page")
        if not id_token:
            logger.warning("Apple login failed: missing id_token")
            raise Error("id_token is required", 400)

        logger.info("Apple login started")
        decoded = apple_auth_manager.decode_token(id_token)
        user_info = apple_auth_manager.extract_user_info(decoded)

        # Only the signed token's email is trusted: accounts are matched by
        # email, so a client-supplied email would let anyone with an Apple ID
        # sign into someone else's account.
        email = decoded.get("email")
        if not email:
            logger.warning("Apple login failed: email missing in token")
            raise Error("Email not present in Apple token", 400)
        if "email_verified" in decoded and not _claim_is_true(
            decoded.get("email_verified")
        ):
            logger.warning("Apple login failed: email not verified")
            raise Error("Your Apple email address is not verified", 401)

        first_name = (
            payload.get("first_name")
            or decoded.get("given_name")
            or (decoded.get("name") or "").split(" ")[0]
            or None
        )
        last_name = (
            payload.get("last_name")
            or decoded.get("family_name")
            or (decoded.get("name") or "").split(" ")[-1]
            or None
        )

        if not first_name:
            first_name = "Apple"
        if not last_name:
            email_prefix = email.split("@")[0] if "@" in email else "User"
            last_name = re.sub(r"[^a-zA-Z0-9]+", "", email_prefix)[:30] or "User"

        account_data = await self.repository.get_account_by_email(email)

        if account_data:
            update_fields = {}

            if not account_data.get("is_verified"):
                update_fields["is_verified"] = True
                # Nobody had proven they own this email until now: whoever set
                # the password (or holds a session) may not be its owner, so
                # neither survives the provider vouching for the real one.
                update_fields["password_hash"] = self.auth.hash_password(secrets.token_urlsafe(24))
                await self.repository.revoke_all_active_sessions(str(account_data["id"]))

            if _claim_is_true(payload.get("accepted_terms")) and not account_data.get("accepted_terms_at"):
                update_fields["accepted_terms_at"] = datetime.now(timezone.utc).isoformat()

            if account_data.get("account_type") == "guest":
                update_fields["account_type"] = "golfer"

            if (
                first_name
                and not account_data.get("first_name")
                and account_data.get("first_name") != first_name
            ):
                update_fields["first_name"] = first_name
            if (
                last_name
                and not account_data.get("last_name")
                and account_data.get("last_name") != last_name
            ):
                update_fields["last_name"] = last_name

            if update_fields:
                updated = await self.repository.update_account(
                    account_data["id"],
                    update_fields,
                )
                if isinstance(updated, dict) and "data" in updated and updated["data"]:
                    account_data = updated["data"][0]
                elif updated:
                    account_data = (
                        updated if isinstance(updated, dict) and "id" in updated else updated
                    )
                else:
                    account_data = await self.repository.get_account_by_id(account_data["id"])
        else:
            # Only new accounts are checked: the provider verified the inbox,
            # but a test / throwaway address still doesn't make a player.
            email_issue = email_problem(email)
            if email_issue:
                raise precise_error(400, "EMAIL_NOT_ALLOWED", email_issue, field="email")
            username = await self._generate_golfer_username(first_name, last_name)
            new_account = {
                "email": email,
                "username": username,
                "first_name": first_name or "",
                "last_name": last_name or "",
                "profile_image_url": user_info.get("profile_image"),
                "password_hash": self.auth.hash_password(
                    secrets.token_urlsafe(12)
                ),
                "account_type": "golfer",
                "is_active": True,
                "is_verified": True,
            }
            # Social sign-up consent is optional for now (decision pending);
            # record it when the app sends the tick.
            if _claim_is_true(payload.get("accepted_terms")):
                new_account["accepted_terms_at"] = datetime.now(timezone.utc).isoformat()
            async with self.repository.db.transaction():
                created = await self.repository.create_account(new_account)
                account_id = created.get("id")
                await self.repository.create_golfer({"account_id": account_id})

            account_data = await self.repository.get_account_by_id(account_id)

        if not account_data.get("is_active", True):
            logger.warning(f"Apple login blocked: inactive account email={email}")
            raise Error("Account is inactive", 403)

        account_type = account_data.get("account_type")
        if page:
            self.auth.validate_page_access(page, account_type)

        platform_type = (payload.get("platform_type") or "").lower()
        if platform_type == WEB_PLATFORM or str(account_type or "").lower() in ADMIN_OR_STAFF_ROLES:
            raise Error(WEB_SIGN_IN_REQUIRED, 403)
        mobile_platforms = {"mobile", "ios", "android"}
        is_mobile_platform = platform_type in mobile_platforms

        access_token_delta, refresh_token_delta = self._token_lifetimes(
            is_mobile_platform
        )

        now_utc = datetime.now(timezone.utc)
        session_expires_at = now_utc + refresh_token_delta
        access_token_expires_at = now_utc + access_token_delta
        session_id = str(uuid4())
        token = self.auth.generate_token_pair(
            {
                "sub": str(account_data.get("id")),
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "session_id": str(session_id),
            },
            access_expires=access_token_delta,
            refresh_expires=refresh_token_delta,
        )

        user_agent = payload.get("user_agent")
        ip_address = payload.get("ip_address")

        await self.repository.create_session(
            {
                "id": session_id,
                "account_id": account_data.get("id"),
                "refresh_token_hash": self.auth.hash_token(
                    token["refresh_token"]
                ),
                "user_agent": user_agent,
                "ip_address": ip_address,
                **(await self._device_fields(account_data.get("id"), payload)),
                "status": "active",
                "expires_at": session_expires_at.isoformat(),
            },
        )
        logger.info(
            f"Apple login successful account_id={account_data.get('id')} email={email}"
        )

        membership_info = await self._get_membership_info(
            account_data.get("id")
        )

        is_guest = account_data.get("is_guest", False)
        username = account_data.get("username")
        if is_guest and not username:
            username = "Guest"

        return {
            **token,
            "access_token_expires_at": access_token_expires_at.isoformat(),
            "account": {
                "id": account_data["id"],
                "email": account_data["email"],
                "first_name": account_data.get("first_name"),
                "last_name": account_data.get("last_name"),
                "username": username or "Guest",
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "is_verified": account_data.get("is_verified", False),
                "profile_image_url": account_data.get("profile_image_url"),
                "is_guest": is_guest,
                "is_member": membership_info["is_member"],
                "membership_number": membership_info["membership_number"],
            },
        }

    async def _generate_golfer_username(self, first_name: str = "", last_name: str = "") -> str:
        """
        Generate a unique username in format firstname_lastname.
        """
        import re

        first_clean = re.sub(r"[^a-z0-9]+", "", (first_name or "").lower())[:20]
        last_clean = re.sub(r"[^a-z0-9]+", "", (last_name or "").lower())[:20]

        if first_clean and last_clean:
            base_username = f"{first_clean}_{last_clean}"
        elif first_clean:
            base_username = first_clean
        elif last_clean:
            base_username = last_clean
        else:
            base_username = "golfer"

        # Find existing usernames with the same base
        existing_usernames = await self.repository.get_usernames_by_prefix(base_username)

        # Extract numbers from existing usernames
        existing_numbers = []
        for username in existing_usernames:
            if username == base_username:
                existing_numbers.append(0)
            elif username.startswith(base_username):
                suffix = username[len(base_username):]
                if suffix.isdigit():
                    existing_numbers.append(int(suffix))

        # Find the next available number
        next_number = 0
        while next_number in existing_numbers:
            next_number += 1

        if next_number == 0:
            candidate = base_username
        else:
            candidate = f"{base_username}{next_number}"

        exists = await self.repository.record_exists(
            "accounts", candidate, column="username", db=self.repository.db
        )
        if not exists:
            return candidate

        max_attempts = 100
        for attempt in range(max_attempts):
            random_suffix = secrets.randbelow(999999)
            candidate = f"{base_username}_{random_suffix}"
            exists = await self.repository.record_exists(
                "accounts", candidate, column="username", db=self.repository.db
            )
            if not exists:
                return candidate

        return f"{base_username}_{secrets.randbelow(999999)}"

    # ... (previous methods) ...

    async def _find_reset_account(self, identifier: Optional[str]) -> Optional[Dict[str, Any]]:
        """Password reset accepts an email, phone or TYBID (same rules as
        sign-in). Ambiguous TYBIDs resolve to nothing rather than a guess."""
        identifier = str(identifier or "").strip()
        if not identifier:
            return None
        try:
            return await self._find_login_account(identifier)
        except HTTPException:
            return None

    async def reset_password_request(self, email: str) -> Dict[str, Any]:
        """
        Request password reset. Generates an OTP, stores it, invalidates old OTPs,
        and sends an email with the OTP code. `email` may also be a phone
        number or TYBID; the code always goes to the account's email.
        """
        account_data = await self._find_reset_account(email)
        generic = {"message": "Password reset OTP sent successfully"}

        # Same answer for every case so the endpoint can't tell anyone
        # whether an account exists or is inactive (incl. deletion pending).
        # Any active account with an email gets the code, verified or not:
        # only whoever reads that inbox can use it, and using it verifies it.
        if (
            not account_data
            or not account_data.get("email")
            or not account_data.get("is_active", True)
        ):
            return generic
        email = account_data.get("email")

        account_id = account_data.get("id")
        first_name = account_data.get("first_name", "User")
        last_name = account_data.get("last_name", "")

        await self.repository.invalidate_otps(account_id, "password_reset")

        reset_otp = self.generate_otp(6)
        # OTP expires in 15 minutes
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

        await self.repository.create_otp(
            {
                "account_id": account_id,
                "otp": reset_otp,
                "token_type": "password_reset",
                "is_used": False,
                "expires_at": expires_at.isoformat(),
            },
        )

        recipient_name = f"{first_name} {last_name}".strip() or email
        username = account_data.get("username", email)

        expiry_datetime = expires_at.strftime("%B %d, %Y at %I:%M %p UTC")

        product_name = config("PRODUCT_NAME", default="GolfApp")
        brand_name = config("TEAM_NAME", default="GolfApp Team")
        support_email = config("SUPPORT_EMAIL", default="support@golfapp.com")

        try:
            await sender.send_reset_password_verification(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables={
                    "product_name": product_name,
                    "username": username,
                    "otp": reset_otp,
                    "data_time": expiry_datetime,
                    "support_id": support_email,
                    "brand": brand_name,
                },
            )
        except Exception as e:
            logger.error(f"Failed to send password reset email: {e}")

        return {
            "message": "Password reset OTP sent successfully",
        }

    SET_PASSWORD_LINK_HOURS = 24

    async def send_set_password_link(self, account: Dict[str, Any]) -> bool:
        """New account made by staff: email a one-time link (valid 24 hours)
        that opens the reset-password page with the code filled in. No
        password is ever emailed."""
        email = (account.get("email") or "").strip()
        if not email:
            return False
        from urllib.parse import quote

        from src.modules.legal.service import public_web_base_url

        account_id = account.get("id")
        await self.repository.invalidate_otps(account_id, "password_reset")
        code = self.generate_otp(6)
        await self.repository.create_otp(
            {
                "account_id": account_id,
                "otp": code,
                "token_type": "password_reset",
                "is_used": False,
                "expires_at": (
                    datetime.now(timezone.utc) + timedelta(hours=self.SET_PASSWORD_LINK_HOURS)
                ).isoformat(),
            },
        )
        base = (await public_web_base_url()).rstrip("/")
        link = f"{base}/reset-password?email={quote(email)}&code={code}"
        name = f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip() or email
        try:
            await sender.send_set_password_email(
                recipient_email=email,
                recipient_name=name,
                template_variables={
                    "name": account.get("first_name") or name,
                    "email": email,
                    "username": account.get("username") or email,
                    "link": link,
                    "product_name": config("PRODUCT_NAME", default="GolfApp"),
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                    "brand": config("TEAM_NAME", default="GolfApp Team"),
                },
            )
            return True
        except Exception as e:
            logger.error(f"Failed to send set-password email: {e}")
            return False

    @staticmethod
    def generate_temporary_password(length: int = 14) -> str:
        """Random password with upper, lower, digit and symbol (no look-alike
        characters, so it can be read out or retyped)."""
        classes = (
            "ABCDEFGHJKLMNPQRSTUVWXYZ",
            "abcdefghijkmnopqrstuvwxyz",
            "23456789",
            "!@#$%&*?",
        )
        pool = "".join(classes)
        chars = [secrets.choice(c) for c in classes]
        chars += [secrets.choice(pool) for _ in range(length - len(chars))]
        secrets.SystemRandom().shuffle(chars)
        return "".join(chars)

    async def admin_reset_password(self, account: Dict[str, Any], mode: str) -> Dict[str, Any]:
        """Staff reset: set a new random password and sign every device out.
        "manual" returns the password once; "email" sends it to the account's
        address and never returns it."""
        account_id = account["id"]
        email = (account.get("email") or "").strip()
        if mode == "email" and not email:
            raise Error("This account has no email address; show the password instead", 400)

        password = self.generate_temporary_password()
        await self.repository.update_account(
            account_id, {"password_hash": self.auth.hash_password(password)}
        )
        await self.repository.revoke_all_active_sessions(account_id)
        # A pending reset code must not outlive the password staff just set.
        await self.repository.invalidate_otps(account_id, "password_reset")

        if mode == "manual":
            return {"temporary_password": password}

        name = f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip() or email
        try:
            sent = bool(
                await sender.send_admin_password_reset_email(
                    recipient_email=email,
                    recipient_name=name,
                    template_variables={
                        "name": account.get("first_name") or name,
                        "email": email,
                        "username": account.get("username") or email,
                        "temporary_password": password,
                        "product_name": config("PRODUCT_NAME", default="GolfApp"),
                        "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                        "brand": config("TEAM_NAME", default="GolfApp Team"),
                    },
                )
            )
        except Exception as e:
            logger.error(f"Failed to send admin password reset email: {type(e).__name__}")
            sent = False
        return {"email_sent": sent}

    async def reset_password(
        self,
        reset_otp: str,
        new_password: str,
        confirm_new_password: str,
        email: str,
    ) -> bool:
        """
        Reset password using OTP. Validates OTP, checks expiry,
        marks OTP as used, updates password, and revokes all sessions.
        """
        if (
            not reset_otp
            or not new_password
            or not confirm_new_password
            or not email
        ):
            raise Error(
                "OTP, email, new password, and confirmation are required", 400
            )

        if new_password != confirm_new_password:
            raise Error("New password and confirmation do not match", 400)

        account_data = await self._find_reset_account(email)
        if not account_data:
            # Don't reveal whether the email is registered.
            raise Error("Invalid or expired OTP", 400)

        account_id = account_data.get("id")

        if not account_data.get("is_active", True):
            # No code is ever sent to an inactive account; answer like a
            # wrong code rather than revealing the account's state.
            raise Error("Invalid or expired OTP", 400)

        await self._redeem_otp(reset_otp, "password_reset", account_id)

        new_password_hash = self.auth.hash_password(new_password)
        # The code reached this inbox, which proves the email is theirs.
        await self.repository.update_account(
            account_id, {"password_hash": new_password_hash, "is_verified": True}
        )

        await self.repository.revoke_all_active_sessions(account_id)

        first_name = account_data.get("first_name", "User")
        last_name = account_data.get("last_name", "")
        email = account_data.get("email")

        try:
            await sender.send_password_change_notification(
                recipient_email=email,
                recipient_name=f"{first_name} {last_name}".strip() or email,
                template_variables={
                    "username": account_data.get("username", email),
                    "product_name": config("PRODUCT_NAME", default="GolfApp"),
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                    "brand": config("TEAM_NAME", default="GolfApp Team"),
                },
            )
        except Exception as e:
            logger.error(f"Failed to send password change notification: {e}")

        return True

    async def send_email_verification_otp(self, email: str) -> Dict[str, Any]:
        """
        Send email verification OTP. Generates an OTP, stores it,
        invalidates old OTPs, and sends an email with the OTP code.
        """
        account_data = await self.repository.get_account_by_email(email)

        if not account_data:
            # Security: Return success even if account not found
            return {
                "message": "Email verification OTP sent successfully",
            }

        account_id = account_data.get("id")
        first_name = account_data.get("first_name", "User")
        last_name = account_data.get("last_name", "")

        await self.repository.invalidate_otps(account_id, "email_verification")

        verification_otp = self.generate_otp(6)
        # OTP expires in 15 minutes
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

        await self.repository.create_otp(
            {
                "account_id": account_id,
                "otp": verification_otp,
                "token_type": "email_verification",
                "is_used": False,
                "expires_at": expires_at.isoformat(),
            },
        )

        recipient_name = f"{first_name} {last_name}".strip() or email

        try:
            await sender.send_email_verification(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables={
                    "name": first_name,
                    "otp": verification_otp,
                    "product_name": config("PRODUCT_NAME", default="GolfApp"),
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                    "brand": config("TEAM_NAME", default="GolfApp Team"),
                },
            )
        except Exception as e:
            logger.error(f"Failed to send email verification: {e}")

        return {
            "message": "Email verification OTP sent successfully",
        }

    async def verify_email(self, verification_otp: str, email: str) -> bool:
        """
        Verify email using OTP. Validates OTP, checks expiry,
        marks OTP as used, and updates account to mark email as verified.
        """
        if not verification_otp or not email:
            raise Error("OTP and email are required", 400)

        account_data = await self.repository.get_account_by_email(email)
        if not account_data:
            raise Error("Invalid or expired OTP", 400)

        account_id = account_data.get("id")

        await self._redeem_otp(
            verification_otp, "email_verification", account_id
        )
        await self.repository.mark_email_verified(account_id)

        return True

    @staticmethod
    def _raise_if_unactivated_member(account: Optional[Dict[str, Any]], field: str) -> None:
        """An imported club member who never set a password must activate
        that record (which keeps their membership), not sign up again: a new
        account would have no membership and pay non-member prices."""
        if not account or account.get("password_hash") or account.get("is_active") is False:
            return
        # No Membership ID in the message: whoever typed this email or phone
        # may not be the member, and the ID is a sign-in identifier.
        raise precise_error(
            409,
            "MEMBER_NOT_ACTIVATED",
            "You're already a TYB club member. "
            "Activate your account instead so it keeps your membership.",
            field=field,
        )

    async def register(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        # Check if registration is enabled
        if not await settings_service.is_registration_enabled():
            raise precise_error(
                403, "REGISTRATION_DISABLED", "Registration is currently disabled"
            )
        
        if not accepted_terms(payload):
            raise precise_error(400, "TERMS_REQUIRED", TERMS_REQUIRED_MESSAGE, field="accepted_terms")

        # Validate password length against settings
        password = payload.get("password", "")
        if not isinstance(password, str):
            password = ""
        min_length = await settings_service.get_password_min_length()
        if len(password) < min_length:
            raise precise_error(
                400,
                "PASSWORD_TOO_SHORT",
                f"Your password must be at least {min_length} characters.",
                field="password",
            )
        
        password_hash = self.auth.hash_password(password)
        handicap = payload.get("handicap")
        # Whitelist: only sign-up fields reach the accounts row.
        payload = {
            k: (v.strip() if isinstance(v, str) else v)
            for k, v in payload.items()
            if k in REGISTER_ACCOUNT_FIELDS and v not in (None, "")
        }
        email = payload.get("email")
        phone_number = payload.get("phone_number") or None
        first_name = str(payload.get("first_name") or "").strip()
        last_name = str(payload.get("last_name") or "").strip()

        if not first_name or not last_name:
            raise precise_error(
                400,
                "NAME_REQUIRED",
                "First name and last name are required.",
                field="first_name",
            )
        name_issue = name_problem(first_name, last_name)
        if name_issue:
            raise precise_error(400, "NAME_NOT_ALLOWED", name_issue, field="first_name")
        email_issue = email_problem(email) if email else None
        if email_issue:
            raise precise_error(400, "EMAIL_NOT_ALLOWED", email_issue, field="email")

        if email and not re.match(
            r"^[^@\s]+@[^@\s]+\.[^@\s]+$", str(email).strip()
        ):
            raise precise_error(
                400,
                "EMAIL_INVALID",
                "That email address doesn't look right. Double-check it and try again.",
                field="email",
            )

        if email:
            email_check = await self.repository.get_account_by_email(email)
            self._raise_if_unactivated_member(email_check, "email")
            if email_check:
                raise precise_error(
                    409,
                    "EMAIL_TAKEN",
                    "An account with this email already exists. Try signing in instead.",
                    field="email",
                )

        if phone_number:
            phone_account = await self.repository.get_account_by_phone(phone_number)
            self._raise_if_unactivated_member(phone_account, "phone_number")
            if phone_account:
                raise precise_error(
                    409,
                    "PHONE_TAKEN",
                    "This phone number is already in use. If it belongs to you, try signing in instead.",
                    field="phone_number",
                )
        
        payload["password_hash"] = password_hash
        payload["account_type"] = "golfer"
        payload["accepted_terms_at"] = datetime.now(timezone.utc).isoformat()

        golfer_data = {"account_id": None}
        if handicap is not None:
             golfer_data["handicap"] = handicap
             golfer_data["playing_hcp"] = handicap
             # Declared at sign-up: don't ask again in profile completion.
             golfer_data["handicap_confirmed_at"] = datetime.now(timezone.utc).isoformat()
             golfer_data["handicap_source"] = "self_declared"

        async with self.repository.db.transaction():
            if not payload.get("username"):
                payload["username"] = (
                    await self._generate_golfer_username(payload.get("first_name", ""), payload.get("last_name", ""))
                )

            created_account = await self.repository.create_account(payload)
            if not created_account:
                raise Error("Failed to create account", 500)
            
            account_id = created_account.get("id")
            golfer_data["account_id"] = account_id
            await self.repository.create_golfer(golfer_data)

        session_expires_at = datetime.now(timezone.utc) + timedelta(
            days=self.auth.refresh_token_expire_days
        )
        session_id = str(uuid4())

        token_response = self.auth.generate_token_pair(
            {
                "sub": str(account_id),
                "account_type": "golfer",
                "is_active": True,
                "session_id": str(session_id),
            }
        )

        await self.repository.create_session(
            {
                "id": session_id,
                "account_id": account_id,
                "refresh_token_hash": self.auth.hash_token(
                    token_response["refresh_token"]
                ),
                "status": "active",
                "expires_at": session_expires_at.isoformat(),
            },
        )

        try:
            email = payload.get("email")
            first_name = payload.get("first_name", "User")
            last_name = payload.get("last_name", "")
            recipient_name = f"{first_name} {last_name}".strip() or email
            product_name = config("PRODUCT_NAME", default="GolfApp")
            team_name = config("TEAM_NAME", default="GolfApp Team")
            login_url = config("LOGIN_URL", default="/login")

            await sender.send_welcome_email(
                recipient_email=email,
                recipient_name=recipient_name,
                template_variables={
                    "name": first_name,
                    "product_name": product_name,
                    "login_url_link": login_url,
                    "login_url_text": "Log In",
                    "username": payload.get("username", email),
                    "team": team_name,
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                },
            )
        except Exception as e:
            logger.error(f"Failed to send welcome email: {e}")

        membership_info = await self._get_membership_info(account_id)
        account_data = await self.repository.get_account_by_id(account_id)

        return {
            **token_response,
            "account": {
                "id": account_data["id"],
                "email": account_data["email"],
                "first_name": account_data.get("first_name"),
                "last_name": account_data.get("last_name"),
                "username": account_data.get("username"),
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "is_verified": account_data.get("is_verified", False),
                "profile_image_url": account_data.get("profile_image_url"),
                "is_member": membership_info["is_member"],
                "membership_number": membership_info["membership_number"],
                "tybid": account_data.get("tybid"),
            },
        }


    async def refresh_token(
        self, refresh_token: str
    ) -> Optional[Dict[str, Any]]:
        """
        Refresh access token using refresh token.
        """

        token_data = self.auth.decode_token(refresh_token)
        if not token_data or token_data.get("token_type") != "refresh":
            raise Error("Invalid or expired token", 401)

        account_id = token_data.get("sub")
        session_id = token_data.get("session_id")
        if not session_id:
            raise Error("Invalid session", 401)

        session = await self.repository.get_session(session_id)
        if not session:
            raise Error("Session not found", 401)
        if str(session.get("account_id") or account_id) != str(account_id):
            raise Error("Invalid session", 401)
        if (session.get("status") or "active") != "active":
            # Logged out / revoked sessions must not be revivable.
            raise Error("Session revoked", 401)
        session_expires = session.get("expires_at")
        if session_expires:
            if isinstance(session_expires, str):
                session_expires = datetime.fromisoformat(
                    session_expires.replace("Z", "+00:00")
                )
            if session_expires.tzinfo is None:
                session_expires = session_expires.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > session_expires:
                raise Error("Session expired", 401)

        stored_hash = session.get("refresh_token_hash")
        if not stored_hash or stored_hash != self.auth.hash_token(
            refresh_token
        ):
            await self.repository.update_session(
                session_id,
                {
                    "status": "revoked",
                    "revoked_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            raise Error("Session revoked", 401)

        account_data = await self.repository.get_account_by_id(account_id)
        if not account_data:
            raise Error("Invalid or expired token", 401)

        if not account_data.get("is_active", True):
            raise Error("Account is inactive", 401)

        # Unverified accounts may keep their session: email verification is
        # only required for payments / email actions (gated there), not for
        # staying signed in.

        if str(account_data.get("account_type") or "").lower() in ADMIN_OR_STAFF_ROLES:
            raise Error(WEB_SIGN_IN_REQUIRED, 403)
        is_web = token_data.get("platform") == WEB_PLATFORM
        now = datetime.now(timezone.utc)
        if is_web:
            # Admin web: a fixed 12h session (refresh never extends it),
            # ended early after 60 minutes without a request.
            if web_session_idle(session.get("last_seen_at"), now):
                await self.repository.update_session(
                    session_id, {"status": "expired", "revoked_at": now.isoformat()}
                )
                raise Error("Session expired", 401)
            new_expires = session_expires or now + WEB_SESSION_MAX
            refresh_delta = new_expires - now
        else:
            # Keep the session's refresh lifetime (mobile sessions get a long
            # sliding refresh window); the access token is always short-lived.
            refresh_delta = self._refresh_lifetime_from_token(token_data)
            new_expires = now + refresh_delta
        response = self.auth.generate_token_pair(
            {
                "sub": str(account_id),
                "account_type": account_data.get("account_type"),
                "is_active": account_data.get("is_active", True),
                "session_id": str(session_id),
                **({"platform": WEB_PLATFORM} if is_web else {}),
            },
            refresh_expires=refresh_delta,
        )
        await self.repository.update_session(
            session_id,
            {
                "refresh_token_hash": self.auth.hash_token(
                    response["refresh_token"]
                ),
                "expires_at": new_expires.isoformat(),
                "last_seen_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return response

    async def logout(self, session_id: str) -> bool:
        """
        Logout by revoking the current session using session_id from access token.
        """
        if not session_id:
            return False
        await self.repository.update_session(
            session_id,
            {
                "status": "revoked",
                "revoked_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        await self.repository.revoke_session_device_tokens(session_id)
        return True

    async def logout_all_sessions(self, account_id: str) -> bool:
        """
        Revoke all active sessions for an account (e.g., after password change).
        """
        await self.repository.revoke_all_active_sessions(account_id)
        return True

    async def change_password(
        self,
        account_id: str,
        old_password: str,
        new_password: str,
        confirm_new_password: str,
    ) -> bool:
        if not new_password or not confirm_new_password:
            raise Error("New password and confirmation are required", 400)

        if new_password != confirm_new_password:
            raise Error("New password and confirmation do not match", 400)

        account_data = await self.repository.get_account_by_id(account_id)
        if not account_data:
            raise Error("Account not found", 404)

        if not self.auth.verify_password(
            old_password, account_data.get("password_hash")
        ):
            raise Error("Current password is incorrect", 401)

        new_password_hash = self.auth.hash_password(new_password)

        await self.repository.update_account(account_id, {"password_hash": new_password_hash})
        return True
