"""Admin console access: roles grant "view" or "manage" on resources.

A resource is an admin page plus the endpoints behind it. Reads need view,
writes need manage. Admin accounts have every resource; any other account
uses its role (accounts.role_id), else the built-in role for its account
type (staff/dev -> "staff", marshal -> "marshal"), else nothing.
"""

from typing import Any, Dict, Iterable, Optional, Union

from oguild.response import Error

VIEW, MANAGE = "view", "manage"
LEVELS = (VIEW, MANAGE)

# key -> (label, admin page). The admin builds its sidebar from this.
RESOURCES: Dict[str, tuple] = {
    "dashboard": ("Dashboard", "/dashboard"),
    "support": ("Support", "/support-requests"),
    "tee_times": ("Tee times", "/tee-times"),
    "starter": ("Starter desk", "/starter"),
    "rounds": ("Rounds", "/rounds"),
    "tournaments": ("Tournaments", "/tournaments"),
    "marshal": ("Marshal", "/marshal"),
    "scorecards": ("Scorecards & tee boxes", "/scorecards"),
    "accounts": ("Accounts", "/accounts"),
    "memberships": ("Memberships", "/memberships"),
    "handicap_requests": ("Handicap requests", "/handicap-requests"),
    "account_deletions": ("Account deletions", "/account-deletions"),
    "payments": ("Payments", "/payments"),
    "wallet": ("Wallet", "/wallet"),
    "payment_setup": ("Payment setup", "/payments/infrastructure"),
    "club_news": ("Club news", "/club-news"),
    "broadcasts": ("Broadcasts", "/broadcast"),
    "notification_templates": ("Notification templates", "/notification-templates"),
    "legal_pages": ("Legal pages", "/legal-pages"),
    "settings": ("System settings", "/settings"),
}

# Account type -> built-in role used when the account has no role of its own.
DEFAULT_ROLE_KEY = {"staff": "staff", "dev": "staff", "marshal": "marshal"}

ALL = "*"

# Built-in role permissions, as seeded by migration 20261019100000. Used only
# when a user dict wasn't loaded through the middleware (no "permissions").
BUILTIN_PERMISSIONS: Dict[str, Dict[str, str]] = {
    "staff": {r: MANAGE for r in (
        "memberships", "accounts", "payments", "broadcasts", "club_news", "notification_templates",
        "handicap_requests", "support", "account_deletions", "legal_pages", "tee_times", "starter",
    )},
    "marshal": {"marshal": MANAGE, "rounds": VIEW, "tournaments": VIEW, "scorecards": VIEW},
}


async def load_access(db, account_id: str) -> Optional[Dict[str, Any]]:
    """account_type, role and {resource: level} for an account, or None if
    the account doesn't exist. One query; the middleware calls it per request."""
    rows = await db.select(
        """
        SELECT a.account_type, r.id AS role_id, r.name AS role_name, rp.resource, rp.level
        FROM accounts a
        LEFT JOIN roles r ON r.id = COALESCE(
            a.role_id,
            (SELECT d.id FROM roles d WHERE d.key = CASE
                WHEN a.account_type IN ('staff', 'dev') THEN 'staff'
                WHEN a.account_type = 'marshal' THEN 'marshal' END)
        )
        LEFT JOIN role_permissions rp ON rp.role_id = r.id
        WHERE a.id = $1 AND a.is_active = true
        """,
        (str(account_id),),
    )
    if not rows:
        return None
    first = dict(rows[0])
    account_type = first.get("account_type")
    if str(account_type or "").lower() == "admin":
        permissions: Union[str, Dict[str, str]] = ALL
    else:
        permissions = {
            r["resource"]: r["level"]
            for r in (dict(x) for x in rows)
            if r.get("resource") in RESOURCES and r.get("level") in LEVELS
        }
    return {
        "account_type": account_type,
        "role_id": str(first["role_id"]) if first.get("role_id") else None,
        "role_name": "Admin" if permissions == ALL else first.get("role_name"),
        "permissions": permissions,
    }


def level_for(user: Optional[Dict[str, Any]], resource: str) -> Optional[str]:
    user = user or {}
    perms = user.get("permissions")
    if perms is None:
        account_type = str(user.get("account_type") or "").lower()
        perms = ALL if account_type == "admin" else BUILTIN_PERMISSIONS.get(DEFAULT_ROLE_KEY.get(account_type, ""), {})
    if perms == ALL:
        return MANAGE
    return perms.get(resource) if isinstance(perms, dict) else None


def has_access(user: Optional[Dict[str, Any]], resources: Union[str, Iterable[str]], level: str = VIEW) -> bool:
    """Whether the role grants `level` (manage implies view) on any of `resources`."""
    names = [resources] if isinstance(resources, str) else list(resources)
    for name in names:
        granted = level_for(user, name)
        if granted == MANAGE or (granted == VIEW and level == VIEW):
            return True
    return False


def require_access(
    user: Optional[Dict[str, Any]],
    resources: Union[str, Iterable[str]],
    level: str = VIEW,
    allow: Iterable[str] = (),
) -> None:
    """403 unless the user's role grants `level` on one of `resources`.
    `allow`: account types let through regardless -- the starter and
    marshal phone flows, which roles don't govern."""
    account_type = str((user or {}).get("account_type") or "").lower()
    if account_type in {a.lower() for a in allow}:
        return
    if not has_access(user, resources, level):
        raise Error("You don't have access to this. Ask an admin to update your role.", 403)


def require_admin(user: Optional[Dict[str, Any]]) -> None:
    """Role management itself is for admin accounts only."""
    if str((user or {}).get("account_type") or "").lower() != "admin":
        raise Error("Only admins can do this", 403)
