"""Email challenge for web staff sign-in. Only the verifier can open a web session."""

import hmac
import json
from datetime import datetime, timedelta, timezone
from secrets import randbelow
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from decouple import config
from fastapi import HTTPException

from src import logger
from src.core import rate_limit
from src.core.auth import ADMIN_OR_STAFF_ROLES
from src.core.identity_policy import has_valid_email_format
from src.services.email import sender

from .identity import mask_email
from .repository import AuthenticationRepository

CONSOLE_ROLES = ADMIN_OR_STAFF_ROLES | {"marshal", "starter"}
CODE_DIGITS = 8
LOCAL_SEED_ACCOUNT_ID = "550e8400-e29b-41d4-a716-446655440042"
LOCAL_SEED_EMAIL = "admin@tybgolf.com"
MAX_ATTEMPTS = 5
LIFETIME = timedelta(minutes=10)
INVALID_CODE = "The code is invalid or has expired. Check the code or start again."
WEB_SIGN_IN_REQUIRED = "Sign in to the club admin with your email and verification code."


def _digest(*parts: str) -> str:
    message = json.dumps(parts, separators=(",", ":")).encode()
    return hmac.digest(config("SECRET_KEY").encode(), message, "sha256").hex()


def _account_binding(challenge: str, account: dict) -> str:
    return _digest(
        "web-login-account", challenge, str(account["id"]), str(account.get("email") or ""),
        str(account.get("password_hash") or ""),
    )


def _is_local_seed_admin(account: dict, email: str) -> bool:
    return (
        config("ENV", default="prod") == "dev"
        and str(account["id"]) == LOCAL_SEED_ACCOUNT_ID
        and email.lower() == LOCAL_SEED_EMAIL
        and account.get("account_type") == "admin"
        and urlsplit(config("APP_BASE_URL", default="")).hostname in {"localhost", "127.0.0.1", "::1"}
    )


async def start_challenge(repository: AuthenticationRepository, account: dict) -> dict:
    if account.get("account_type") not in CONSOLE_ROLES:
        raise HTTPException(403, "This account cannot sign in to the club admin.")
    email = str(account.get("email") or "").strip()
    if not has_valid_email_format(email):
        raise HTTPException(403, "This account needs a valid email address on file. Contact the club.")

    account_id = str(account["id"])
    window = int(LIFETIME.total_seconds())
    if not await rate_limit.hit(f"web-login-mail:{account_id}", 3, window):
        raise rate_limit.too_many_requests(window)

    challenge_id = str(uuid4())
    local_seed = _is_local_seed_admin(account, email)
    code = "12345678" if local_seed else f"{randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    await repository.create_web_login_challenge(
        challenge_id, account_id, _digest("web-login-code", challenge_id, code),
        _account_binding(challenge_id, account), datetime.now(timezone.utc) + LIFETIME,
    )
    challenge = {"challenge_id": challenge_id, "email_hint": mask_email(email), "expires_in": window}
    if local_seed:
        return {**challenge, "delivery": "local"}

    try:
        sent = await sender.send_staff_sign_in_code(email, code, int(LIFETIME.total_seconds() // 60))
    except Exception:
        sent = False
    if not sent:
        await repository.consume_otp(challenge_id)
        logger.warning("Staff sign-in code delivery failed")
        raise HTTPException(503, "Couldn’t send the sign-in code. Try again in a moment.")

    return challenge


async def verify_challenge(repository: AuthenticationRepository, candidate: str, code: str) -> dict:
    try:
        challenge = str(UUID(candidate))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, INVALID_CODE) from None
    if not isinstance(code, str) or len(code) != CODE_DIGITS or not code.isascii() or not code.isdigit():
        raise HTTPException(400, INVALID_CODE)

    result = await repository.attempt_web_login_challenge(
        challenge, _digest("web-login-code", challenge, code), MAX_ATTEMPTS,
    )
    if not result or not result["verified"]:
        raise HTTPException(400, INVALID_CODE)

    account = await repository.get_account_by_id(str(result["account_id"]))
    if not (
        account and account.get("is_active", True) and account.get("account_type") in CONSOLE_ROLES
        and hmac.compare_digest(str(result["account_binding"]), _account_binding(challenge, account))
    ):
        raise HTTPException(400, INVALID_CODE)
    return account
