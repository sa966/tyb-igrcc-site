"""Roles for the admin console (see src/core/access.py)."""

import re

from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.access import ALL, LEVELS, RESOURCES, load_access, require_admin
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response

access = APIRouter()


def _user(request: Request) -> dict:
    return serialize_request(getattr(request.state, "current_user", None) or {})


def _catalog():
    return [{"key": k, "label": label, "path": path} for k, (label, path) in RESOURCES.items()]


def _clean_permissions(raw) -> dict:
    if not isinstance(raw, dict):
        raise Error("permissions must be an object of resource: level", 400)
    out = {}
    for resource, level in raw.items():
        if level in (None, "", "none"):
            continue
        if resource not in RESOURCES:
            raise Error(f"Unknown resource: {resource}", 400)
        if level not in LEVELS:
            raise Error(f"{resource}: level must be view or manage", 400)
        out[resource] = level
    return out


async def _role_rows(db: Database, role_id=None):
    rows = await db.select(
        f"""
        SELECT r.id, r.key, r.name, r.description, r.is_system,
               COALESCE((SELECT json_object_agg(rp.resource, rp.level) FROM role_permissions rp WHERE rp.role_id = r.id), '{{}}'::json) AS permissions,
               (SELECT COUNT(*) FROM accounts a WHERE a.role_id = r.id
                  OR (a.role_id IS NULL AND r.is_system AND r.key = CASE
                      WHEN a.account_type IN ('staff', 'dev') THEN 'staff'
                      WHEN a.account_type = 'marshal' THEN 'marshal' END)) AS account_count
        FROM roles r
        {"WHERE r.id = $1" if role_id else ""}
        ORDER BY r.is_system DESC, r.name
        """,
        (str(role_id),) if role_id else None,
    )
    return [dict(r) for r in rows or []]


async def _save_permissions(db: Database, role_id: str, permissions: dict) -> None:
    await db.commit("DELETE FROM role_permissions WHERE role_id = $1", (role_id,))
    for resource, level in permissions.items():
        await db.commit(
            "INSERT INTO role_permissions (role_id, resource, level) VALUES ($1, $2, $3)",
            (role_id, resource, level),
        )


@access.get("/me/")
async def my_access(request: Request):
    """What the signed-in user may open in the admin console."""
    user = _user(request)
    perms = user.get("permissions")
    return Ok(data={
        "account_type": user.get("account_type"),
        "role_id": user.get("role_id"),
        "role_name": user.get("role_name"),
        "is_admin": perms == ALL,
        "permissions": {k: "manage" for k in RESOURCES} if perms == ALL else (perms or {}),
        "resources": _catalog(),
    })


@access.get("/resources/")
async def list_resources(request: Request):
    require_admin(_user(request))
    return OkList(data=_catalog())


@access.get("/roles/")
async def list_roles(request: Request, db: Database = Depends(get_db)):
    require_admin(_user(request))
    return OkList(data=serialize_response(await _role_rows(db)))


@access.post("/roles/", status_code=201)
async def create_role(request: Request, db: Database = Depends(get_db)):
    require_admin(_user(request))
    body = serialize_request(await request.json())
    name = str(body.get("name") or "").strip()
    if not name:
        raise Error("Name is required", 400)
    permissions = _clean_permissions(body.get("permissions") or {})
    key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:50] or "role"
    if await db.select("SELECT 1 FROM roles WHERE key = $1 OR lower(name) = lower($2)", (key, name)):
        raise Error("A role with this name already exists", 409)
    async with db.transaction():
        rows = await db.select(
            "INSERT INTO roles (key, name, description) VALUES ($1, $2, $3) RETURNING id",
            (key, name, (body.get("description") or None)),
        )
        role_id = str(rows[0]["id"])
        await _save_permissions(db, role_id, permissions)
    return Ok(message="Role created", data=serialize_response((await _role_rows(db, role_id))[0]))


@access.put("/roles/{role_id}/")
async def update_role(role_id: str, request: Request, db: Database = Depends(get_db)):
    require_admin(_user(request))
    existing = await _role_rows(db, role_id)
    if not existing:
        raise Error("Role not found", 404)
    body = serialize_request(await request.json())
    name = str(body.get("name") or existing[0]["name"]).strip()
    async with db.transaction():
        await db.commit(
            "UPDATE roles SET name = $2, description = $3, updated_at = NOW() WHERE id = $1",
            (role_id, name, body.get("description", existing[0].get("description"))),
        )
        if "permissions" in body:
            await _save_permissions(db, role_id, _clean_permissions(body.get("permissions") or {}))
    return Ok(message="Role updated", data=serialize_response((await _role_rows(db, role_id))[0]))


@access.delete("/roles/{role_id}/")
async def delete_role(role_id: str, request: Request, db: Database = Depends(get_db)):
    """Accounts with this role go back to their account type's built-in role."""
    require_admin(_user(request))
    existing = await _role_rows(db, role_id)
    if not existing:
        raise Error("Role not found", 404)
    if existing[0]["is_system"]:
        raise Error("Built-in roles can't be deleted", 400)
    await db.commit("DELETE FROM roles WHERE id = $1", (role_id,))
    return Ok(message="Role deleted")


@access.get("/accounts/{account_id}/role/")
async def get_account_role(account_id: str, request: Request, db: Database = Depends(get_db)):
    """An account's own role (null = built-in) and the role it actually uses."""
    require_admin(_user(request))
    rows = await db.select("SELECT role_id FROM accounts WHERE id = $1::uuid", (account_id,))
    if not rows:
        raise Error("Account not found", 404)
    effective = await load_access(db, account_id)
    return Ok(data={
        "role_id": str(rows[0]["role_id"]) if rows[0].get("role_id") else None,
        "effective_role_name": (effective or {}).get("role_name"),
        "account_type": (effective or {}).get("account_type"),
    })


@access.put("/accounts/{account_id}/role/")
async def set_account_role(account_id: str, request: Request, db: Database = Depends(get_db)):
    """Give an account a role; null = the built-in role for its account type."""
    require_admin(_user(request))
    body = serialize_request(await request.json())
    role_id = body.get("role_id") or None
    if role_id and not await db.select("SELECT 1 FROM roles WHERE id = $1::uuid", (str(role_id),)):
        raise Error("Role not found", 404)
    rows = await db.select(
        "UPDATE accounts SET role_id = $2::uuid, updated_at = NOW() WHERE id = $1::uuid RETURNING id, account_type, role_id",
        (account_id, role_id),
    )
    if not rows:
        raise Error("Account not found", 404)
    if str(rows[0]["account_type"]).lower() == "admin" and role_id:
        # Harmless (admins always have everything) but confusing on screen.
        await db.commit("UPDATE accounts SET role_id = NULL WHERE id = $1::uuid", (account_id,))
        raise Error("Admins always have full access; they don't take a role", 400)
    return Ok(message="Role updated", data=serialize_response(dict(rows[0])))
