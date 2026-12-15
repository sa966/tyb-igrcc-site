"""
The website CMS password, managed from the admin.

The CMS (apps/site) has no password of its own: its sign-in asks this API.
Only a hash is stored (table website_cms_access, one row), the plain password
is shown once when an admin resets it, and no generic collection or settings
route can read the table.
"""
import hmac
import secrets
from typing import Any, Dict, Optional

from decouple import config
from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db, logger
from src.core import rate_limit
from src.core.access import require_admin
from src.core.auth import auth
from src.utils.serializer import serialize_request, serialize_response

website_cms_admin = APIRouter()
website_cms_public = APIRouter()

PASSWORD_LENGTH = 24
VERIFY_GLOBAL_LIMIT = (120, 300)  # all callers together, per 5 minutes
# Checked against when nothing is configured, so "not set up" takes as long as "wrong".
_DUMMY_HASH = auth.hash_password(secrets.token_urlsafe(16))


def new_password() -> str:
    """Random password with upper, lower, digit and symbol; no look-alike characters."""
    from src.modules.authentication.service import AuthenticationService

    return AuthenticationService.generate_temporary_password(PASSWORD_LENGTH)


async def _row(db: Database) -> Optional[Dict[str, Any]]:
    rows = await db.select(
        """
        SELECT w.password_hash, w.updated_at, w.updated_by,
               TRIM(CONCAT_WS(' ', a.first_name, a.last_name)) AS updated_by_name
        FROM website_cms_access w LEFT JOIN accounts a ON a.id = w.updated_by
        WHERE w.id = 1
        """,
        (),
    )
    return dict(rows[0]) if rows else None


@website_cms_admin.get("/")
async def website_cms_status(request: Request, db: Database = Depends(get_db)):
    """Whether a CMS password is set, and when and by whom it was last reset. Never the password or hash."""
    require_admin(serialize_request(request.state.current_user) or {})
    row = await _row(db)
    return Ok(
        data=serialize_response(
            {
                "configured": bool(row and row.get("password_hash")),
                "updated_at": row.get("updated_at") if row else None,
                "updated_by_name": (row.get("updated_by_name") or None) if row else None,
            }
        )
    )


@website_cms_admin.post("/reset/")
async def website_cms_reset(request: Request, db: Database = Depends(get_db)):
    """Set a new random CMS password. It is returned once, here; only its hash is kept."""
    user = serialize_request(request.state.current_user) or {}
    require_admin(user)
    await rate_limit.enforce_identifier("website-cms-reset", user.get("sub"), 20, 3600)
    password = new_password()
    await db.commit(
        """
        INSERT INTO website_cms_access (id, password_hash, updated_at, updated_by)
        VALUES (1, $1, NOW(), $2)
        ON CONFLICT (id) DO UPDATE SET password_hash = EXCLUDED.password_hash,
            updated_at = NOW(), updated_by = EXCLUDED.updated_by
        """,
        (auth.hash_password(password), user.get("sub")),
    )
    logger.info(f"Website CMS password reset by {user.get('sub')}")
    return Ok(message="Website CMS password reset", data={"password": password})


@website_cms_public.post("/verify/")
async def website_cms_verify(request: Request, db: Database = Depends(get_db)):
    """
    Called by the website's server, not by browsers: needs the X-Site-Key header.
    Body {"password"}. Returns {ok, configured}; never anything about the hash.
    """
    expected = str(config("WEBSITE_SITE_KEY", default="") or "")
    if not expected:
        raise Error("Website CMS sign-in is not configured", 503)
    given = request.headers.get("x-site-key", "")
    if not hmac.compare_digest(given.encode(), expected.encode()):
        raise Error("Forbidden", 403)
    if not await rate_limit.hit("website-cms-verify:global", *VERIFY_GLOBAL_LIMIT):
        raise rate_limit.too_many_requests(VERIFY_GLOBAL_LIMIT[1])
    try:
        body = await request.json()
    except Exception:
        body = {}
    password = body.get("password") if isinstance(body, dict) else None
    password = password if isinstance(password, str) else ""
    row = await _row(db)
    stored = row.get("password_hash") if row else None
    ok = auth.verify_password(password[:200], stored or _DUMMY_HASH) and bool(stored) and bool(password)
    return Ok(data={"ok": bool(ok), "configured": bool(stored)})
