"""Admin web sessions: an opaque, HttpOnly cookie instead of tokens.

The cookie holds "<session id>.<secret>"; only a hash of the secret is
stored (sessions.refresh_token_hash), so the session id shown on the admin
Sessions list can't be replayed. Page scripts never see the cookie.
"""

import hmac
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from decouple import config
from starlette.requests import HTTPConnection
from starlette.responses import Response

COOKIE_NAME = "tyb_session"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _verified_session_hash(secret: str, hash_token) -> str:
    # Older cookies used the unprefixed digest. Only a session issued after
    # email verification can match the new namespace.
    return hash_token(f"tyb-web-email-verified:{secret}")


def new_session_secret(session_id: str, hash_token) -> Tuple[str, str]:
    """(cookie value, hash to store) for a new web session."""
    secret = secrets.token_urlsafe(32)
    return f"{session_id}.{secret}", _verified_session_hash(secret, hash_token)


def set_session_cookie(response: Response, value: str, expires_at: datetime) -> None:
    max_age = max(0, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    response.set_cookie(
        COOKIE_NAME,
        value,
        max_age=max_age,
        httponly=True,
        secure=config("WEB_SESSION_COOKIE_SECURE", default=True, cast=bool),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")


async def resolve_session_cookie(db, value: Optional[str], *, touch=True) -> Optional[Dict[str, Any]]:
    """The signed-in user for a session cookie (same shape as access-token
    claims), or None when it's missing, wrong, ended, past 12h or idle."""
    from src.core.auth import auth
    from src.modules.authentication.service import web_session_idle

    session_id, _, secret = (value or "").partition(".")
    if not session_id or not secret:
        return None
    try:
        rows = await db.select(
            """
            SELECT s.id, s.account_id, s.status, s.expires_at, s.last_seen_at, s.refresh_token_hash,
                   a.account_type, a.is_active
            FROM sessions s JOIN accounts a ON a.id = s.account_id
            WHERE s.id = $1::uuid
            """,
            (session_id,),
        )
    except Exception:  # malformed id
        return None
    if not rows:
        return None
    s = dict(rows[0])
    if not hmac.compare_digest(str(s.get("refresh_token_hash") or ""), _verified_session_hash(secret, auth.hash_token)):
        return None
    if s.get("status") != "active" or not s.get("is_active", True):
        return None
    if s["expires_at"] <= datetime.now(timezone.utc) or web_session_idle(s.get("last_seen_at")):
        return None
    if touch:
        try:
            await db.commit("UPDATE sessions SET last_seen_at = CURRENT_TIMESTAMP WHERE id = $1", (session_id,))
        except Exception:
            pass
    return {
        "sub": str(s["account_id"]),
        "session_id": str(s["id"]),
        "account_type": s.get("account_type"),
        "is_active": True,
        "platform": "web",
        "token_type": "access",
    }


def same_origin(conn: HTTPConnection) -> bool:
    """CSRF guard for cookie-authenticated writes: the browser's Origin (or
    Referer) must be this site or one listed in ALLOWED_ORIGINS."""
    source = conn.headers.get("origin") or conn.headers.get("referer")
    if not source:
        return False
    host = (urlparse(source).netloc or "").lower()
    if not host:
        return False
    own = (conn.headers.get("x-forwarded-host") or conn.headers.get("host") or "").split(",")[0].strip().lower()
    allowed = {own} | {
        urlparse(o.strip()).netloc.lower()
        for o in config("ALLOWED_ORIGINS", default="").split(",")
        if o.strip() and o.strip() != "*"
    }
    return host in allowed
