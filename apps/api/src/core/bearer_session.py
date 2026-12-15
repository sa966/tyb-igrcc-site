"""Resolve mobile access tokens against current account and session state."""

from datetime import datetime, timezone

from src.core.access import BUILTIN_PERMISSIONS, DEFAULT_ROLE_KEY, MANAGE, VIEW, load_access
from src.core.auth import ADMIN_OR_STAFF_ROLES


async def resolve_bearer_session(db, claims, *, load_account=load_access, touch=False):
    if not claims or not claims.get("session_id") or not claims.get("sub"):
        return None
    if claims.get("platform") == "web":
        return None

    session_id, account_id = claims["session_id"], claims["sub"]
    rows = await db.select(
        "SELECT status, expires_at FROM sessions WHERE id = $1 AND account_id = $2",
        (session_id, account_id),
    )
    if not rows or rows[0]["status"] != "active":
        return None
    expires = rows[0].get("expires_at")
    if expires and expires <= datetime.now(timezone.utc):
        return None
    access = await load_account(db, account_id)
    if not access or str(access["account_type"] or "").lower() in ADMIN_OR_STAFF_ROLES:
        return None

    if touch:
        try:
            await db.commit(
                "UPDATE sessions SET last_seen_at = CURRENT_TIMESTAMP WHERE id = $1",
                (session_id,),
            )
        except Exception:
            pass
    # A phone session can use its built-in operational permissions. Extra
    # console grants require a verified browser session.
    role = DEFAULT_ROLE_KEY.get(str(access["account_type"] or "").lower(), "")
    permissions = {
        resource: MANAGE if level == ceiling == MANAGE else VIEW
        for resource, ceiling in BUILTIN_PERMISSIONS.get(role, {}).items()
        if (level := access["permissions"].get(resource)) in {VIEW, MANAGE}
    }
    return {**claims, **access, "permissions": permissions}
