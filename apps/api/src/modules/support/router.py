from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .service import SupportService

support = APIRouter()


def _current_user(request: Request) -> dict:
    return serialize_request(request.state.current_user) or {}


def _account_id(request: Request) -> str:
    account_id = _current_user(request).get("sub")
    if not account_id:
        raise Error("Authentication required", 401)
    return str(account_id)


def _staff(request: Request) -> dict:
    user = _current_user(request)
    require_access(user, "support", VIEW if request.method == "GET" else MANAGE)
    return user


async def _json(request: Request) -> dict:
    try:
        body = serialize_request(await request.json())
    except Exception:
        return {}
    return body if isinstance(body, dict) else {}


# ------------------------------------------------------------------ golfer


@support.post("/requests/", status_code=201)
async def create_request(request: Request, db: Database = Depends(get_db)):
    result = await SupportService(db).create_request(_account_id(request), await _json(request))
    return Ok(
        message="Your request has been sent to the club.",
        data=serialize_response(result),
        status_code=201,
    )


@support.get("/requests/")
async def list_requests(request: Request, db: Database = Depends(get_db)):
    result = await SupportService(db).list_requests(_account_id(request))
    return OkList(data=serialize_response(result))


@support.get("/requests/{request_id}/")
async def get_request(request_id: str, request: Request, db: Database = Depends(get_db)):
    result = await SupportService(db).get_request(_account_id(request), request_id)
    return Ok(data=serialize_response(result))


@support.post("/requests/{request_id}/messages/")
async def add_message(request_id: str, request: Request, db: Database = Depends(get_db)):
    result = await SupportService(db).add_golfer_message(
        _account_id(request), request_id, await _json(request)
    )
    return Ok(message="Message sent", data=serialize_response(result))


# ------------------------------------------------------------------- staff


@support.get("/admin/requests/")
async def admin_list_requests(request: Request, db: Database = Depends(get_db)):
    _staff(request)
    result = await SupportService(db).admin_list(dict(request.query_params))
    return OkList(
        data=serialize_response(result["data"]), meta=result["meta"], counts=result["counts"]
    )


@support.get("/admin/requests/{request_id}/")
async def admin_get_request(request_id: str, request: Request, db: Database = Depends(get_db)):
    _staff(request)
    result = await SupportService(db).admin_get(request_id)
    return Ok(data=serialize_response(result))


@support.post("/admin/requests/{request_id}/messages/")
async def admin_reply(request_id: str, request: Request, db: Database = Depends(get_db)):
    staff = _staff(request)
    result = await SupportService(db).add_staff_message(
        str(staff.get("sub")), request_id, await _json(request)
    )
    return Ok(message="Reply sent", data=serialize_response(result))


@support.patch("/admin/requests/{request_id}/")
async def admin_update_request(request_id: str, request: Request, db: Database = Depends(get_db)):
    _staff(request)
    result = await SupportService(db).admin_update(request_id, await _json(request))
    return Ok(message="Request updated", data=serialize_response(result))
