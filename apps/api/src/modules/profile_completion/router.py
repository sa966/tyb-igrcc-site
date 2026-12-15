from uuid import UUID

from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.serializer import serialize_request, serialize_response
from src.utils.response import OkList
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .service import ProfileCompletionService

profile_completion = APIRouter()
account_contacts = APIRouter()


def _account_id(request: Request) -> str:
    current_user = serialize_request(request.state.current_user) or {}
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)
    return str(account_id)


def _staff_id(request: Request, account_id: str, allow_starter: bool = False) -> str:
    current_user = serialize_request(request.state.current_user) or {}
    # Desk codes are also issued from the starter desk (and by starters).
    require_access(
        current_user,
        ["accounts", "starter"] if allow_starter else "accounts",
        VIEW if request.method == "GET" else MANAGE,
        allow=("starter",) if allow_starter else (),
    )
    try:
        valid = bool(UUID(str(account_id)))
    except ValueError:
        valid = False
    if not valid:
        raise Error("Account not found", 404)
    return str(current_user.get("sub"))


async def _json(request: Request) -> dict:
    try:
        return serialize_request(await request.json()) or {}
    except Exception:
        return {}


# ------------------------------------------------------------------ player


@profile_completion.get("/")
async def get_profile_completion(request: Request, db: Database = Depends(get_db)):
    result = await ProfileCompletionService(db).get_status(_account_id(request))
    return Ok(data=serialize_response(result))


@profile_completion.post("/email/start/")
async def start_email(request: Request, db: Database = Depends(get_db)):
    payload = await _json(request)
    result = await ProfileCompletionService(db).start_email(
        _account_id(request), payload.get("email")
    )
    return Ok(message=result.get("message"), data=serialize_response(result))


@profile_completion.post("/email/verify/")
async def verify_email(request: Request, db: Database = Depends(get_db)):
    payload = await _json(request)
    result = await ProfileCompletionService(db).verify_email(
        _account_id(request), payload.get("email"), payload.get("code")
    )
    return Ok(message="Email verified", data=serialize_response(result))


@profile_completion.post("/handicap/")
async def confirm_handicap(request: Request, db: Database = Depends(get_db)):
    payload = await _json(request)
    result = await ProfileCompletionService(db).confirm_handicap(
        _account_id(request), payload
    )
    return Ok(message="Handicap saved", data=serialize_response(result))


@profile_completion.post("/snooze/")
async def snooze(request: Request, db: Database = Depends(get_db)):
    result = await ProfileCompletionService(db).snooze(_account_id(request))
    return Ok(data=serialize_response(result))


# ------------------------------------------------------------------- staff


@account_contacts.get("/{account_id}/")
async def get_account_contact(account_id: str, request: Request, db: Database = Depends(get_db)):
    _staff_id(request, account_id)
    result = await ProfileCompletionService(db).get_contact(account_id)
    return Ok(data=serialize_response(result))


@account_contacts.post("/{account_id}/")
async def update_account_contact(account_id: str, request: Request, db: Database = Depends(get_db)):
    """Desk-assisted: staff set a member's email/phone (reason required,
    audited) and optionally send a first-time activation code."""
    staff_id = _staff_id(request, account_id)
    current_user = serialize_request(request.state.current_user) or {}
    payload = await _json(request)
    result = await ProfileCompletionService(db).update_contact_by_staff(
        staff_id, account_id, payload,
        staff_account_type=current_user.get("account_type"),
    )
    return Ok(message="Contact details updated", data=serialize_response(result))


@account_contacts.post("/{account_id}/desk-code/")
async def issue_desk_code(account_id: str, request: Request, db: Database = Depends(get_db)):
    """Desk-assisted sign-in for members with no email: returns a one-time
    code for staff or a starter to hand over in person."""
    staff_id = _staff_id(request, account_id, allow_starter=True)
    current_user = serialize_request(request.state.current_user) or {}
    result = await ProfileCompletionService(db).issue_desk_code(
        staff_id, account_id, staff_account_type=current_user.get("account_type")
    )
    return Ok(message="Sign-in code issued" if result.get("issued") else "No code issued", data=serialize_response(result))


@account_contacts.get("/{account_id}/audit/")
async def list_account_contact_audit(account_id: str, request: Request, db: Database = Depends(get_db)):
    _staff_id(request, account_id)
    result = await ProfileCompletionService(db).list_contact_audit(account_id)
    return OkList(data=serialize_response(result))
