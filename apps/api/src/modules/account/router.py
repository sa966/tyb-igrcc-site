from typing import Union

from fastapi import (APIRouter, Depends, File, Form, Query, Request,
                     UploadFile, status)
from oguild.response import Error, Ok

from src import Database, get_db, logger
from src.core import rate_limit
from src.core.auth import auth
from src.services.achievement import achievement_service
from src.services.media import media_service
from src.services.notification import notification_service
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response

from src.modules.membership.util import scrub_public_pii
from src.core.access import MANAGE, VIEW, has_access, require_access, require_admin

from .manager import AccountManager

# Account types that sign in to the admin console.
CONSOLE_ACCOUNT_TYPES = ("staff", "marshal", "admin", "dev")


async def _send_set_password_if_promoted(db, before, payload, result) -> None:
    """Made staff/marshal/admin but never set a password (e.g. an imported
    member): email the set-password link, or they'd have no way to sign in."""
    new_type = str(payload.get("account_type") or "").strip().lower()
    if not (
        before
        and new_type in CONSOLE_ACCOUNT_TYPES
        and new_type != (before.get("account_type") or "").lower()
        and not before.get("password_hash")
        and (payload.get("email") or before.get("email"))
    ):
        return
    from src.modules.authentication.manager import AuthenticationManager

    sent = await AuthenticationManager(db).service.send_set_password_link({**before, **payload})
    if isinstance(result, dict):
        result["set_password_email_sent"] = sent

account = APIRouter()
notification = APIRouter()


def require_self_or_staff(current_user, account_id, level: str = VIEW) -> None:
    """Allow the account owner, or a role with `level` on Accounts, to act on `account_id`."""
    if not account_id:
        raise Error("Account ID is required", 400)
    current_user = current_user or {}
    if str(account_id) != str(current_user.get("sub")) and not has_access(current_user, "accounts", level):
        raise Error("Forbidden", 403)


def profile_for_viewer(profile, current_user, account_id):
    """Other members may see a profile, but not its contact details / DOB."""
    current_user = current_user or {}
    if str(account_id) == str(current_user.get("sub")) or has_access(current_user, "accounts", VIEW):
        return profile
    return scrub_public_pii(profile)


@account.post("/profile/upload/")
async def upload_profile_image(
    request: Request,
    files: list[UploadFile] = File(...),
    alt_text: str | None = Form(None),
    caption: str | None = Form(None),
    db: Database = Depends(get_db),
):
    """
    Upload a new profile image via media service and update the account's profile_image_url.
    """

    account_service = AccountManager(db)

    current_user = serialize_request(request.state.current_user)
    query_params = serialize_request(dict(request.query_params))
    account_id = query_params.get("account_id") or current_user.get("sub")
    if not account_id:
        raise Error("Account ID is required", 400)
    if str(account_id) != str(current_user.get("sub")) and not has_access(current_user, "accounts", MANAGE):
        raise Error("Only admin or staff can change another account's photo", 403)

    media_rows = await media_service.save_uploads(
        files=files,
        alt_text=alt_text,
        caption=caption,
        save_to_db=True,
        db=db,
        uploaded_by=account_id,
    )

    latest = media_rows[-1] if len(media_rows) else {}
    await account_service.update_data(
        "accounts",
        account_id,
        {"profile_image_url": latest.get("file_url")},
    )

    return Ok(
        message="Profile image updated",
        data=serialize_response(
            {
                "profile_image_url": latest.get("file_url"),
                "media": media_rows,
            }
        ),
    )


@account.post("/gallery/upload/")
async def upload_account_gallery_item(
    request: Request,
    files: list[UploadFile] = File(...),
    album_name: str | None = Form(None),
    alt_text: str | None = Form(None),
    caption: str | None = Form(None),
    db: Database = Depends(get_db),
):
    """
    Upload a media item and add it to the account's gallery.
    """
    current_user = serialize_request(request.state.current_user)
    query_params = serialize_request(dict(request.query_params))
    account_id = query_params.get("account_id") or current_user.get("sub")
    require_self_or_staff(current_user, account_id, MANAGE)
    if not account_id:
        raise Error("Account ID is required", 400)

    account_service = AccountManager(db)

    media_rows = await media_service.save_uploads(
        files=files,
        alt_text=alt_text,
        caption=caption,
        save_to_db=True,
        db=db,
        uploaded_by=account_id,
    )

    payloads = [
        {
            "account_id": account_id,
            "media_id": m.get("id"),
            "album_name": album_name,
        }
        for m in media_rows
    ]
    gallery_created = await account_service.create_data(
        "account_gallery", payloads
    )
    if isinstance(gallery_created, dict):
        gallery_rows = [gallery_created]
    else:
        gallery_rows = gallery_created or []

    return Ok(
        message="Gallery items added",
        data=serialize_response(media_rows),
    )


@account.get("/gallery/")
async def list_account_gallery(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    List the account's gallery items with media details (file_name, file_url, alt_text).
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    filters = {}
    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    filters["account_id"] = filters.get("account_id") or current_user.get(
        "sub"
    )
    if not filters["account_id"]:
        raise Error("Account ID is required", 400)
    # Someone else's gallery: public items only.
    if str(filters["account_id"]) != str(current_user.get("sub")) and not has_access(current_user, "accounts", VIEW):
        filters["is_public"] = True

    result = await account_service.get_account_gallery(filters=filters)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@account.post("/profile/set-gallery-image/")
async def set_gallery_image_as_profile(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Set a gallery image (from account_gallery) as the profile picture.
    Requires media_id in the request body.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = serialize_request(dict(request.query_params))
    account_id = query_params.get("account_id") or current_user.get("sub")
    require_self_or_staff(current_user, account_id, MANAGE)

    if not account_id:
        raise Error("Account ID is required", 400)

    payload = serialize_request(await request.json())
    media_id = payload.get("media_id")

    if not media_id:
        raise Error("media_id is required", 400)

    result = await account_service.set_gallery_image_as_profile(
        account_id, media_id
    )

    return Ok(
        message="Profile image updated from gallery",
        data=serialize_response(result),
    )


@account.get("/me/")
async def get_current_account(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get the authenticated user's profile (alias for GET /accounts/profile/).
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    if not account_id:
        raise Error(
            "Account ID is required",
            400,
        )

    result = await account_service.get_account_profile(account_id)

    return Ok(data=serialize_response(result))


@account.patch("/me/")
async def update_current_account(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Edit your own profile: first_name, last_name, username, phone_number,
    gender (female|male).
    Email, account type, status and handicap can't be changed here (handicap
    goes through POST /accounts/me/handicap-requests/). Returns the profile
    in the same shape as GET /accounts/me/.
    """
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Account ID is required", 400)

    payload = serialize_request(await request.json())
    result = await AccountManager(db).update_my_profile(account_id, payload)
    return Ok(message="Profile updated", data=serialize_response(result))


AVATAR_MAX_BYTES = 5 * 1024 * 1024
AVATAR_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/heic", "image/heif", "image/webp"}


@account.post("/me/avatar/")
async def upload_my_avatar(
    request: Request,
    file: UploadFile = File(...),
    db: Database = Depends(get_db),
):
    """
    Upload your own profile photo (JPEG/PNG/HEIC/WebP, max 5MB) and set it
    as your profile image. Returns the new profile_image_url.
    """
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Account ID is required", 400)

    content_type = (file.content_type or "").lower()
    if content_type not in AVATAR_CONTENT_TYPES:
        raise Error("Profile photo must be a JPEG, PNG, HEIC or WebP image", 400)
    size = getattr(file, "size", None)
    if size is None:
        data = await file.read()
        size = len(data)
        await file.seek(0)
    if size > AVATAR_MAX_BYTES:
        raise Error("Profile photo must be 5MB or smaller", 413)
    if size == 0:
        raise Error("That photo is empty", 400)

    media_rows = await media_service.save_uploads(
        files=[file], save_to_db=True, db=db, uploaded_by=account_id, alt_text="Profile photo"
    )
    url = (media_rows[-1] if media_rows else {}).get("file_url")
    if not url:
        raise Error("Couldn't save the photo, please try again", 500)

    await AccountManager(db).update_account_profile(account_id, {"profile_image_url": url})
    return Ok(message="Profile photo updated", data={"profile_image_url": url})


@account.post("/me/handicap-requests/", status_code=status.HTTP_201_CREATED)
async def request_handicap_change(
    request: Request,
    db: Database = Depends(get_db),
):
    """Ask staff to change your handicap index. One pending request at a time."""
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Account ID is required", 400)
    payload = serialize_request(await request.json())
    result = await AccountManager(db).request_handicap_change(
        account_id, payload.get("requested_handicap"), payload.get("reason")
    )
    return Ok(message="Handicap change requested", data=serialize_response(result))


@account.get("/me/handicap-requests/")
async def list_my_handicap_requests(
    request: Request,
    db: Database = Depends(get_db),
):
    """Your handicap change requests, newest first."""
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Account ID is required", 400)
    result = await AccountManager(db).list_my_handicap_requests(account_id)
    return OkList(data=serialize_response(result))


@account.get("/handicap-requests/")
async def list_handicap_requests(
    request: Request,
    status_filter: str | None = Query(None, alias="status"),
    db: Database = Depends(get_db),
):
    """Staff: handicap change requests (pending first). Filter with ?status=."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'handicap_requests', VIEW)
    result = await AccountManager(db).list_handicap_requests(status_filter)
    return OkList(data=serialize_response(result))


@account.post("/handicap-requests/{request_id}/approve/")
async def approve_handicap_request(
    request_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """Staff: approve — sets the player's handicap index and notifies them."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'handicap_requests', MANAGE)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    result = await AccountManager(db).review_handicap_request(
        request_id, current_user.get("sub"), approve=True, note=payload.get("note")
    )
    return Ok(message="Handicap updated", data=serialize_response(result))


@account.post("/handicap-requests/{request_id}/reject/")
async def reject_handicap_request(
    request_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """Staff: reject with a note the player will see."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'handicap_requests', MANAGE)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    result = await AccountManager(db).review_handicap_request(
        request_id, current_user.get("sub"), approve=False, note=payload.get("note")
    )
    return Ok(message="Request rejected", data=serialize_response(result))


@account.get("/profile/")
async def get_account_profile(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get current user's account profile, or a specific account if Account ID is provided.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")

    account_id = account_id or current_user.get("sub")

    if not account_id:
        raise Error(
            "Account ID is required",
            400,
        )

    result = await account_service.get_account_profile(account_id)
    if result and has_access(current_user, "accounts", VIEW):
        from src.modules.tee_time.manager import TeeTimeManager

        from src.modules.membership.change_requests import MemberChangeRequests

        result = {
            **result,
            "booking_rate": await TeeTimeManager(db).service.booking_rate_for(account_id),
            "repository_locked": await MemberChangeRequests(db).repository_locked(account_id),
        }

    return Ok(
        data=serialize_response(
            profile_for_viewer(result, current_user, account_id)
        )
    )


@account.get("/{account_id}/sessions/")
async def list_account_sessions(account_id: str, request: Request, db: Database = Depends(get_db)):
    """Sign-in log for an account: device, app version, when. Admin only."""
    require_access(serialize_request(request.state.current_user), 'accounts', VIEW)
    rows = await db.select(
        """
        SELECT id, status, device_name, device_id, app_version, platform, user_agent, ip_address,
               created_at, last_seen_at, expires_at, revoked_at,
               (status = 'active' AND expires_at > NOW()) AS is_active
        FROM sessions WHERE account_id = $1
        ORDER BY created_at DESC LIMIT 50
        """,
        (account_id,),
    )
    return OkList(data=serialize_response([dict(r) for r in rows or []]))


@account.post("/{account_id}/sessions/{session_id}/revoke/")
async def revoke_account_session(account_id: str, session_id: str, request: Request, db: Database = Depends(get_db)):
    """Sign this device out (frees the phone for another account). Admin only."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'accounts', MANAGE)
    await _require_staff_target_access(db, current_user, account_id)
    from src.modules.authentication.repository import AuthenticationRepository

    rows = await db.select(
        "UPDATE sessions SET status = 'revoked', revoked_at = NOW() WHERE id = $1 AND account_id = $2 RETURNING id",
        (session_id, account_id),
    )
    if not rows:
        raise Error("Session not found", 404)
    await AuthenticationRepository(db).revoke_session_device_tokens(session_id)
    return Ok(message="Device signed out")


async def _require_staff_target_access(db: Database, current_user: dict, account_id: str) -> None:
    """Only admins can administer other staff accounts."""
    if auth.check_permission(current_user, ["admin"]) or str(account_id) == str(current_user.get("sub")):
        return
    rows = await db.select("SELECT account_type FROM accounts WHERE id = $1", (account_id,))
    if rows and auth.is_admin_or_staff(dict(rows[0])):
        raise Error("Only an admin can manage an admin or staff account", 403)


@account.post("/{account_id}/reset-password/")
async def reset_account_password(account_id: str, request: Request, db: Database = Depends(get_db)):
    """Set a new random password and sign the person out everywhere. Body
    {"mode": "email" | "manual"}: "email" sends it to the account's address,
    "manual" returns it once so staff can pass it on. Admin or Accounts manage;
    never your own account, nor one more privileged than you."""
    from src.modules.authentication.manager import AuthenticationManager

    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'accounts', MANAGE)
    if str(account_id) == str(current_user.get("sub")):
        raise Error("Change your own password from your profile", 403)
    payload = serialize_request(await request.json())
    mode = str(payload.get("mode") or "").strip().lower()
    if mode not in ("email", "manual"):
        raise Error("mode must be 'email' or 'manual'", 400)
    await rate_limit.enforce_identifier("admin-reset-password", current_user.get("sub"), 20, 3600)

    auth_manager = AuthenticationManager(db)
    target = await auth_manager.repository.get_account_by_id(account_id)
    if not target:
        raise Error("Account not found", 404)
    if not auth.check_permission(current_user, ["admin"]) and auth.is_admin_or_staff(target):
        raise Error("Only an admin can reset the password of an admin or staff account", 403)

    result = await auth_manager.service.admin_reset_password(target, mode)
    logger.info(f"Password reset for account {account_id} by {current_user.get('sub')} ({mode})")
    return Ok(message="Password reset", data=serialize_response(result))


@account.get("/{account_id}/profile/")
async def get_account_profile_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get account profile by account ID in path. Contact details and DOB are
    only included for the owner or staff.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    result = await account_service.get_account_profile(account_id)
    return Ok(
        data=serialize_response(
            profile_for_viewer(result, current_user, account_id)
        )
    )


@account.put("/")
async def update_account_profile(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update current user's account profile, or a specific account if Account ID is provided.
    Handicap can only be updated by admins.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")

    if not account_id:
        raise Error(
            "Account ID is required ",
            400,
        )

    payload = serialize_request(await request.json())
    is_admin = auth.check_permission(current_user, roles=["admin"])
    is_privileged = has_access(current_user, "accounts", MANAGE)

    # Only admin/staff can update another user's profile.
    if str(account_id) != str(current_user.get("sub")) and not is_privileged:
        raise Error("Only admin or staff can perform this action", 403)
    if "is_active" in payload and str(account_id) == str(current_user.get("sub")):
        raise Error("You cannot change your own account status", 400)
    # The docstring always said handicap was admin-only, but nothing enforced
    # it; players now go through a handicap change request instead.
    if payload.get("handicap") not in (None, "") and not is_privileged:
        raise Error("Request a handicap change instead; staff approve it.", 403)

    await _require_staff_target_access(db, current_user, account_id)
    before = await account_service.service.get_account(account_id) if is_admin else None
    result = await account_service.update_account_profile(
        account_id,
        payload,
        allow_account_type_change=is_admin,
        allow_status_change=is_admin,
    )
    await _send_set_password_if_promoted(db, before, payload, result)

    return Ok(
        message="Profile updated successfully",
        data=serialize_response(result),
    )


@account.put("/{account_id}/")
async def update_account_profile_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update account profile by account ID in path.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    payload = serialize_request(await request.json())
    is_admin = auth.check_permission(current_user, roles=["admin"])
    is_privileged = has_access(current_user, "accounts", MANAGE)

    # Only admin/staff can update another user's profile via path route.
    if str(account_id) != str(current_user.get("sub")) and not is_privileged:
        raise Error("Only admin or staff can perform this action", 403)
    if "is_active" in payload and str(account_id) == str(current_user.get("sub")):
        raise Error("You cannot change your own account status", 400)
    if payload.get("handicap") not in (None, "") and not is_privileged:
        raise Error("Request a handicap change instead; staff approve it.", 403)

    await _require_staff_target_access(db, current_user, account_id)
    before = await account_service.service.get_account(account_id) if is_admin else None
    result = await account_service.update_account_profile(
        account_id,
        payload,
        allow_account_type_change=is_admin,
        allow_status_change=is_admin,
    )
    await _send_set_password_if_promoted(db, before, payload, result)

    return Ok(
        message="Profile updated successfully",
        data=serialize_response(result),
    )


@account.post("/create/", status_code=status.HTTP_201_CREATED)
async def create_account(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create an account with an explicit account type.
    Admin only.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'marshal'], MANAGE)

    payload = serialize_request(await request.json())
    account_type = str(payload.get("account_type") or "golfer").strip().lower()
    if auth.is_admin_or_staff({"account_type": account_type}) or payload.get("role_id"):
        require_admin(current_user)  # no one can grant more than an admin can
    if account_type != "marshal" and not has_access(current_user, "accounts", MANAGE):
        raise Error("You can only add marshals", 403)  # the Marshal page adds marshals
    result = await account_service.create_account(payload)
    from src.modules.authentication.manager import AuthenticationManager

    account_row = result.get("account") or {}
    result["set_password_email_sent"] = bool(
        account_row.get("email")
        and await AuthenticationManager(db).service.send_set_password_link(account_row)
    )

    return Ok(
        message="Account created successfully",
        data=serialize_response(result),
    )


@account.get("/statistics/")
async def get_account_statistics(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get current user's golf statistics, or a specific account if Account ID is provided.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    if not account_id:
        raise Error(
            "Account ID is required",
            400,
        )

    result = await account_service.get_account_statistics(account_id)

    return Ok(data=serialize_response(result))


@account.get("/achievements/")
async def get_account_achievements(
    request: Request,
):
    """
    Every achievement definition, flagged earned/locked for the current
    user (or `?account_id=` for another account, same convention as
    `/accounts/statistics/` above).
    """
    current_user = serialize_request(request.state.current_user)
    query_params = serialize_request(dict(request.query_params))
    account_id = query_params.get("account_id") or current_user.get("sub")

    if not account_id:
        raise Error("Account ID is required", 400)

    result = await achievement_service.get_account_achievements(account_id)
    return Ok(data=serialize_response(result))


@account.get("/{account_id}/statistics/")
async def get_account_statistics_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get account statistics by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    result = await account_service.get_account_statistics(account_id)
    return Ok(data=serialize_response(result))


@account.get("/connections/")
async def get_connections(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get current user's connections (friends).
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_my_connections(account_id)

    return OkList(data=serialize_response(result.get("connections", [])))


@account.get("/{account_id}/connections/")
async def get_connections_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get account connections by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    result = await account_service.get_my_connections(account_id)
    return OkList(data=serialize_response(result.get("connections", [])))


@account.post("/connections/")
async def add_connection(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Send a connection request.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    payload = serialize_request(await request.json())
    friend_id = payload.get("friend_id")

    if not friend_id:
        raise Error("friend_id is required", 400)

    result = await account_service.add_connection(account_id, friend_id)

    return Ok(
        message="Connection request sent",
        data=serialize_response(result),
    )


@account.get("/connection-requests/")
async def get_connection_requests(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get pending connection requests for current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_connection_requests(account_id)
    data = serialize_response(result.get("requests", []))
    return Ok(data=data)


@account.post("/connection-requests/{connection_id}/accept/")
async def accept_connection_request(
    connection_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Accept a connection request.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id, MANAGE)

    result = await account_service.accept_connection(account_id, connection_id)

    return Ok(
        message="Connection request accepted",
        data=serialize_response(result),
    )


@account.post("/connection-requests/{connection_id}/decline/")
async def decline_connection_request(
    connection_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Decline a connection request.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id, MANAGE)

    result = await account_service.decline_connection(
        account_id, connection_id
    )

    return Ok(
        message="Connection request declined",
        data=serialize_response(result),
    )


@account.delete("/connections/{friend_id}/")
async def remove_connection(
    friend_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Remove an existing connection (unfriend).
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    if not account_id:
        raise Error("Authentication required", 401)

    result = await account_service.remove_connection(account_id, friend_id)

    return Ok(
        message="Connection removed successfully",
    )


@account.get("/round-invites/")
async def get_round_invites(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get round invitations for current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_round_invites(account_id)

    return OkList(data=serialize_response(result.get("invites", [])))


@account.get("/rounds/")
async def get_rounds(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all rounds for current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_my_rounds(account_id)

    return OkList(data=serialize_response(result.get("rounds", [])))


@account.get("/{account_id}/rounds/")
async def get_rounds_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all rounds by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    result = await account_service.get_my_rounds(account_id)
    return OkList(data=serialize_response(result.get("rounds", [])))


@account.get("/equipments/")
async def get_equipment(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get equipment for current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_my_equipment(account_id)

    return OkList(data=serialize_response(result.get("equipment", [])))


@account.get("/{account_id}/equipments/")
async def get_equipment_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get equipment by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    result = await account_service.get_my_equipment(account_id)
    return OkList(data=serialize_response(result.get("equipment", [])))


@account.post("/equipments/", status_code=status.HTTP_201_CREATED)
async def add_equipment(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add new equipment for current user or specified account.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id, MANAGE)

    if not account_id:
        raise Error("Account ID is required", 400)

    payload = serialize_request(await request.json())
    result = await account_service.add_equipment(account_id, payload)

    return Ok(
        message="Equipment added successfully",
        data=serialize_response(result),
    )


@account.get("/bookings/")
async def get_my_bookings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get booking history for current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")
    account_id = account_id or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    result = await account_service.get_my_bookings(account_id)

    return OkList(data=serialize_response(result.get("bookings", [])))


@account.get("/{account_id}/bookings/")
async def get_my_bookings_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get booking history by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    result = await account_service.get_my_bookings(account_id)
    return OkList(data=serialize_response(result.get("bookings", [])))


@account.get("/")
async def get_accounts(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all accounts with membership information (Admin/Staff only).
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships', 'starter', 'tee_times', 'wallet', 'payments', 'tournaments', 'marshal', 'broadcasts', 'support', 'handicap_requests', 'account_deletions', 'club_news'], VIEW)

    account_service = AccountManager(db)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    filters = {}
    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value
    
    if filters.get("query"):
        filters["search"] = filters["query"]

    result = await account_service.get_accounts_with_membership(
        filters=filters
    )

    return Ok(
        data=serialize_response(result.get("accounts", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@account.get("/memberships/")
async def get_membership_history(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get membership history for current user or specified account.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    filters = {}
    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    account_id = filters.get("account_id") or current_user.get("sub")
    require_self_or_staff(current_user, account_id)

    filters["account_id"] = account_id

    page = int(filters.get("page", 1))
    page_size = int(filters.get("page_size", 10))
    limit = page_size
    offset = (page - 1) * page_size
    year = int(filters.get("year")) if filters.get("year") else None

    result = await account_service.get_membership_history(
        account_id, year=year, limit=limit, offset=offset
    )

    return Ok(
        data=serialize_response(result.get("memberships", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@account.get("/{account_id}/memberships/")
async def get_membership_history_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get membership history by account ID in path. Self or staff only.
    """
    require_self_or_staff(
        serialize_request(request.state.current_user), account_id
    )
    account_service = AccountManager(db)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    page = int(query_params.get("page", 1))
    page_size = int(query_params.get("page_size", 10))
    limit = page_size
    offset = (page - 1) * page_size
    year = int(query_params.get("year")) if query_params.get("year") else None

    result = await account_service.get_membership_history(
        account_id, year=year, limit=limit, offset=offset
    )

    return Ok(
        data=serialize_response(result.get("memberships", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@account.delete("/")
async def delete_account(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete an account. Requires account_id query parameter. Admin only.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'accounts', MANAGE)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    account_id = query_params.get("account_id")

    if not account_id:
        raise Error("Account ID is required", 400)
    if str(account_id) == str(current_user.get("sub")):
        raise Error("You cannot delete your own account", 400)

    await _require_staff_target_access(db, current_user, str(account_id))
    return Ok(message=await _delete_or_anonymise_account(db, str(account_id)))


# Records the club must keep (money, bookings, memberships) or that can't
# lose their author. An account with any of these is anonymised instead of
# hard-deleted, the same way a golfer's own deletion request is completed.
_KEEP_HISTORY_SQL = """
    SELECT EXISTS (SELECT 1 FROM payments WHERE created_by = $1)
        OR EXISTS (SELECT 1 FROM tee_time_bookings WHERE account_id = $1)
        OR EXISTS (SELECT 1 FROM account_memberships WHERE account_id = $1)
        OR EXISTS (SELECT 1 FROM conversations WHERE created_by = $1)
        OR EXISTS (SELECT 1 FROM media WHERE uploaded_by = $1)
        OR EXISTS (SELECT 1 FROM payment_accounts WHERE created_by = $1)
        OR EXISTS (SELECT 1 FROM broadcasts WHERE created_by = $1) AS keep
"""


async def _delete_or_anonymise_account(db: Database, account_id: str) -> str:
    from src.modules.account_deletion.repository import AccountDeletionRepository

    rows = await db.select("SELECT anonymized_at FROM accounts WHERE id = $1", (account_id,))
    if not rows:
        raise Error("Account not found", 404)
    if rows[0].get("anonymized_at"):
        return "Account was already deleted"
    keep = await db.select(_KEEP_HISTORY_SQL, (account_id,))
    if not (keep and keep[0].get("keep")):
        await db.commit("DELETE FROM accounts WHERE id = $1", (account_id,))
        return "Account deleted successfully"
    await db.commit(
        "UPDATE accounts SET deletion_requested_at = COALESCE(deletion_requested_at, CURRENT_TIMESTAMP) WHERE id = $1",
        (account_id,),
    )
    await AccountDeletionRepository(db).anonymise_account(account_id)
    return (
        "Account deleted. It had payment or booking history, so its personal details were "
        "removed and that history is kept under 'Deleted user'."
    )


@account.delete("/{account_id}/")
async def delete_account_by_path(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete an account by account ID in path. Admin only.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'accounts', MANAGE)

    if str(account_id) == str(current_user.get("sub")):
        raise Error("You cannot delete your own account", 400)

    await _require_staff_target_access(db, current_user, str(account_id))
    return Ok(message=await _delete_or_anonymise_account(db, str(account_id)))


@account.post("/invite-guest/", status_code=status.HTTP_201_CREATED)
async def invite_guest(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Invite a guest by email. Generates a 6-character alphanumeric invitation code
    that expires after 7 days. Sends invitation email to the guest.
    This is a general invitation, not tied to any specific round.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user) or {}
    inviter_id = current_user.get("sub")
    if not inviter_id:
        raise Error("Authentication required", 401)
    if str(current_user.get("account_type") or "").lower() == "guest":
        raise Error("Guests cannot send invitations", 403)

    payload = serialize_request(await request.json())

    email = payload.get("email")

    if not email:
        raise Error("Email is required", 400)

    # Scoped to the caller: the invite records who sent it and counts
    # against that caller's daily invite budget.
    result = await account_service.invite_guest(email, invited_by=inviter_id)
    
    return Ok(
        message="Guest invitation sent successfully",
        data=serialize_response(result),
    )


@notification.get("/")
async def get_user_notifications(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get notifications for the current user.
    Query parameters:
    - page: Page number (default: 1)
    - page_size: Number of notifications per page (default: 50, max: 100)
    - is_read: Filter by read status (true/false, optional)
    - type: Filter by notification type (optional)
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    result = await account_service.get_user_notifications(
        account_id, filters=query_params
    )

    result = serialize_response(result)
    return OkList(data=result.get("data", []), meta=result.get("meta", {}))


@notification.get("/unread-count/")
async def get_unread_notification_count(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get the count of unread notifications for the current user.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    result = await account_service.get_unread_notification_count(account_id)

    return Ok(data=serialize_response(result))


@notification.post("/{notification_id}/read/")
async def mark_notification_read(
    notification_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Mark a single notification as read for the current user. 404s if the
    notification doesn't exist or doesn't belong to the caller.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)

    result = await account_service.mark_notification_read(notification_id, account_id)

    return Ok(data=serialize_response(result))


@notification.post("/device-tokens/register/", status_code=status.HTTP_201_CREATED)
async def register_device_token(
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    session_id = current_user.get("session_id")

    if not account_id or not session_id:
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    result = await account_service.register_device_token(
        account_id=account_id,
        session_id=session_id,
        payload=payload,
    )

    return Ok(
        message="Device token registered successfully",
        data=serialize_response(result),
    )


@notification.post("/device-tokens/unregister/")
async def unregister_device_token(
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    session_id = current_user.get("session_id")

    if not account_id or not session_id:
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    result = await account_service.unregister_device_token(
        account_id=account_id,
        session_id=session_id,
        payload=payload,
    )
    return Ok(
        message="Device token unregistered successfully",
        data=serialize_response(result),
    )


@notification.get("/broadcast/audience/")
async def get_broadcast_audience(
    request: Request,
):
    """
    Staff/admin-only: accurate recipient count for a given targeting, before
    sending. ?account_types=golfer,staff -- omit for every active,
    non-guest account.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, "broadcasts", VIEW)

    account_types_param = request.query_params.get("account_types")
    account_types = (
        [t.strip() for t in account_types_param.split(",") if t.strip()]
        if account_types_param
        else None
    )
    count = await notification_service.get_broadcast_audience(account_types=account_types)
    return Ok(data={"recipients": count})


@notification.get("/broadcast/")
async def list_broadcasts(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    """
    Staff/admin-only: broadcast send history, newest first -- what was sent,
    to how many, by whom, and when.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, "broadcasts", VIEW)

    result = await notification_service.list_broadcasts(page, page_size)
    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@notification.post("/broadcast/")
async def broadcast_notification(
    request: Request,
):
    """
    Staff/admin-only: send a "club news & offers" notification to every
    active member, or a targeted subset of account types -- in-app
    (persisted, respects each user's own toggle), push, and optionally
    email. Body: {title, message, data?, accountTypes?, actionUrl?,
    sendPush?, sendEmail?}.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, "broadcasts", MANAGE)

    payload = serialize_request(await request.json())
    title = payload.get("title")
    message = payload.get("message")
    if not title or not message:
        raise Error("title and message are required", 400)

    broadcast = await notification_service.broadcast_club_news(
        title=title,
        message=message,
        data=payload.get("data"),
        account_types=payload.get("account_types"),
        action_url=payload.get("action_url"),
        send_push=payload.get("send_push", True),
        send_email=payload.get("send_email", False),
        created_by=current_user.get("sub"),
    )
    return Ok(
        message="Broadcast sent",
        data={"recipients": broadcast["recipient_count"], "broadcast": serialize_response(broadcast)},
    )


@account.post("/profile/membership-sync/request-otp/")
async def request_membership_sync_otp(
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)

    if not current_user or not current_user.get("sub"):
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    tybid = payload.get("tybid")
    result = await account_service.request_membership_sync_otp(
        current_user["sub"], tybid
    )
    return Ok(data=serialize_response(result))


@account.post("/profile/membership-sync/resend-otp/")
async def resend_membership_sync_otp(
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    if not current_user or not current_user.get("sub"):
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    tybid = payload.get("tybid")
    result = await account_service.resend_membership_sync_otp(
        current_user["sub"], tybid
    )
    return Ok(data=serialize_response(result))


@account.post("/profile/membership-sync/verify-otp/")
async def verify_membership_sync_otp(
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    if not current_user or not current_user.get("sub"):
        raise Error("Authentication required", 401)

    payload = serialize_request(await request.json())
    tybid = payload.get("tybid")
    otp = payload.get("otp")
    result = await account_service.verify_membership_sync_otp(
        current_user["sub"], tybid, otp
    )
    return Ok(data=serialize_response(result))


@account.get("/profile/membership-sync/requests/")
async def list_membership_sync_requests(
    request: Request,
    status: Union[str, None] = Query(default=None),
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], VIEW)
    result = await account_service.list_membership_sync_requests(
        status=status, page=page, page_size=page_size
    )
    return OkList(data=serialize_response(result.get("data", [])), meta=serialize_response(result.get("meta", {})))


@account.get("/profile/membership-sync/requests/{request_id}/")
async def get_membership_sync_request(
    request_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], VIEW)
    result = await account_service.get_membership_sync_request(request_id)
    return Ok(data=serialize_response(result))


@account.post("/profile/membership-sync/requests/{request_id}/review/")
async def review_membership_sync_request(
    request_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], MANAGE)
    payload = serialize_request(await request.json())
    action = payload.get("action")
    review_note = payload.get("review_note")
    result = await account_service.review_membership_sync_request(
        request_id=request_id,
        reviewer_account_id=current_user.get("sub"),
        action=action,
        review_note=review_note,
    )
    return Ok(data=serialize_response(result))


@account.post("/membership-sync/link-by-staff/")
async def link_membership_by_staff(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Staff/admin-only: link a legacy membership record to an account directly.

    The self-service OTP flow cannot serve membership records that have no
    email on file (nowhere to send a code, and the email-match guard rejects
    the claim), so staff can vouch for the match instead. Body:
    {account_id, tybid, review_note?}.

    Runs the same non-destructive merge as the self-service path: membership
    rows and the club TYBID move to the live account, the legacy record is
    deactivated rather than deleted, and the live account's wallet, bookings
    and history are left untouched.
    """
    account_service = AccountManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], MANAGE)

    payload = serialize_request(await request.json())
    account_id = payload.get("account_id")
    tybid = payload.get("tybid")
    review_note = payload.get("review_note")

    if not account_id:
        raise Error("account_id is required", 400)
    if not tybid:
        raise Error("tybid is required", 400)

    result = await account_service.link_membership_by_staff(
        staff_account_id=current_user.get("sub"),
        account_id=account_id,
        tybid=tybid,
        review_note=review_note,
    )
    return Ok(data=serialize_response(result))


@account.get("/membership-sync/record/")
async def membership_record_preview(
    request: Request,
    tybid: str = Query(...),
    db: Database = Depends(get_db),
):
    """Staff: whose club-register record a Membership ID points at."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], VIEW)
    result = await AccountManager(db).membership_record_preview(tybid)
    return Ok(data=serialize_response(result))


@account.get("/membership-sync/candidates/")
async def list_membership_link_candidates(
    request: Request,
    account_id: Union[str, None] = Query(default=None),
    db: Database = Depends(get_db),
):
    """Staff: sign-ups that are probably an unclaimed club-register member."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], VIEW)
    rows = await AccountManager(db).list_membership_link_candidates(account_id)
    return OkList(data=serialize_response(rows), meta={"total": len(rows)})


@account.post("/membership-sync/candidates/dismiss/")
async def dismiss_membership_link_candidate(
    request: Request,
    db: Database = Depends(get_db),
):
    """Staff: "not the same person" -- hide a suggested pair. Body: {account_id, tybid}."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['accounts', 'memberships'], MANAGE)
    payload = serialize_request(await request.json())
    result = await AccountManager(db).dismiss_membership_link_candidate(
        current_user.get("sub"), payload.get("account_id"), payload.get("tybid")
    )
    return Ok(data=serialize_response(result))
