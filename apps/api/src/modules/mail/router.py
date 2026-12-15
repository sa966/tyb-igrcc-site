"""Staff email, mounted under /mail. All routes need Broadcasts access."""
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.access import MANAGE, VIEW, require_access
from src.modules.membership.util import clamp_page, clamp_page_size
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response

from .service import MailService, clean_audience

mail = APIRouter()


def _user(request: Request, level: str) -> dict:
    user = serialize_request(request.state.current_user)
    if not user or not user.get("sub"):
        raise Error("Authentication required", 401)
    require_access(user, "broadcasts", level)
    return user


async def _body(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        raise Error("A JSON body is required", 400)
    return body


def _list(value: Optional[str]) -> list:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


@mail.get("/audience/")
async def mail_audience(
    request: Request,
    account_types: Optional[str] = Query(None),
    plan_ids: Optional[str] = Query(None),
    membership_status: Optional[str] = Query(None),
    db: Database = Depends(get_db),
):
    """How many people an audience reaches (same filter the broadcast sends with)."""
    _user(request, VIEW)
    audience = clean_audience(
        {"account_types": _list(account_types), "plan_ids": _list(plan_ids), "membership_status": membership_status}
    )
    return Ok(data={"recipients": await MailService(db).audience_count(audience)})


@mail.post("/send/")
async def mail_send(request: Request, db: Database = Depends(get_db)):
    """Email chosen accounts or addresses. Body: {account_ids?, emails?, message}."""
    _user(request, MANAGE)
    body = await _body(request)
    account_ids = body.get("account_ids") or []
    emails = body.get("emails") or []
    if not isinstance(account_ids, list) or not isinstance(emails, list):
        raise Error("account_ids and emails must be lists", 400)
    result = await MailService(db).send(account_ids, emails, body.get("message"))
    return Ok(message=f"Sent {result['sent']}", data=serialize_response(result))


@mail.post("/broadcast/")
async def mail_broadcast(request: Request, db: Database = Depends(get_db)):
    """Email an audience in the background. Body: {audience, message, name?}."""
    user = _user(request, MANAGE)
    body = await _body(request)
    result = await MailService(db).start_broadcast(
        body.get("audience"), body.get("message"), body.get("name"), user["sub"]
    )
    return Ok(message="Sending", data=serialize_response(result))


@mail.get("/history/")
async def mail_history(
    request: Request,
    page: Optional[int] = Query(1),
    page_size: Optional[int] = Query(20),
    db: Database = Depends(get_db),
):
    _user(request, VIEW)
    result = await MailService(db).history(clamp_page(page), clamp_page_size(page_size, default=20, maximum=100))
    return OkList(data=serialize_response(result["data"]), meta=result["meta"])
