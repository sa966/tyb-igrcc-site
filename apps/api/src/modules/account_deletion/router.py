from uuid import UUID

from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.serializer import serialize_request, serialize_response
from src.utils.response import OkList
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .service import AccountDeletionService

account_deletion = APIRouter()


def _current_user(request: Request) -> dict:
    return serialize_request(request.state.current_user) or {}


def _account_id(request: Request) -> str:
    account_id = _current_user(request).get("sub")
    if not account_id:
        raise Error("Authentication required", 401)
    return str(account_id)


def _staff(request: Request) -> dict:
    user = _current_user(request)
    # The Accounts page shows (and can cancel) a member's pending deletion.
    require_access(user, ["account_deletions", "accounts"], VIEW if request.method == "GET" else MANAGE)
    return user


def _uuid(value: str, what: str = "Account") -> str:
    try:
        return str(UUID(str(value)))
    except ValueError:
        raise Error(f"{what} not found", 404)


async def _json(request: Request) -> dict:
    try:
        return serialize_request(await request.json()) or {}
    except Exception:
        return {}


# ------------------------------------------------------------------ member


@account_deletion.get("/status/")
async def get_status(request: Request, db: Database = Depends(get_db)):
    result = await AccountDeletionService(db).get_status(_account_id(request))
    return Ok(data=serialize_response(result))


@account_deletion.post("/request/")
async def request_deletion(request: Request, db: Database = Depends(get_db)):
    result = await AccountDeletionService(db).request_deletion(_account_id(request))
    return Ok(message=result.get("message"), data=serialize_response(result))


@account_deletion.post("/confirm/")
async def confirm_deletion(request: Request, db: Database = Depends(get_db)):
    result = await AccountDeletionService(db).confirm_deletion(
        _account_id(request), await _json(request)
    )
    return Ok(
        message="Your account has been deleted and you've been signed out.",
        data=serialize_response(result),
    )


# ------------------------------------------------------------------ public


@account_deletion.post("/public-requests/")
async def create_public_request(request: Request, db: Database = Depends(get_db)):
    ip = request.client.host if request.client else None
    result = await AccountDeletionService(db).create_public_request(await _json(request), ip)
    return Ok(
        message="We've received your request. Club staff will verify it and contact you.",
        data=serialize_response(result),
    )


# ------------------------------------------------------------------- staff


@account_deletion.get("/requests/")
async def list_requests(request: Request, db: Database = Depends(get_db)):
    _staff(request)
    result = await AccountDeletionService(db).list_requests(request.query_params.get("status"))
    return OkList(data=serialize_response(result))


@account_deletion.post("/requests/{request_id}/process/")
async def process_request(request_id: str, request: Request, db: Database = Depends(get_db)):
    staff = _staff(request)
    result = await AccountDeletionService(db).process_request(
        _uuid(request_id, "Request"), await _json(request), staff
    )
    return Ok(message="Account deactivated and scheduled for deletion", data=serialize_response(result))


@account_deletion.post("/requests/{request_id}/reject/")
async def reject_request(request_id: str, request: Request, db: Database = Depends(get_db)):
    staff = _staff(request)
    result = await AccountDeletionService(db).reject_request(
        _uuid(request_id, "Request"), await _json(request), str(staff.get("sub"))
    )
    return Ok(message="Request rejected", data=serialize_response(result))


@account_deletion.get("/accounts/{account_id}/")
async def get_account_status(account_id: str, request: Request, db: Database = Depends(get_db)):
    _staff(request)
    result = await AccountDeletionService(db).get_staff_status(_uuid(account_id))
    return Ok(data=serialize_response(result))


@account_deletion.post("/{account_id}/cancel/")
async def cancel_deletion(account_id: str, request: Request, db: Database = Depends(get_db)):
    staff = _staff(request)
    result = await AccountDeletionService(db).cancel_deletion(_uuid(account_id), str(staff.get("sub")))
    return Ok(message="Deletion cancelled — the account is active again", data=serialize_response(result))
