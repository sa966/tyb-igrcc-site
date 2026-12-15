from fastapi import APIRouter, Depends, Request
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.serializer import serialize_request, serialize_response
from src.utils.response import OkList
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .service import LegalService

legal = APIRouter()


def _staff_id(request: Request) -> str:
    current_user = serialize_request(request.state.current_user) or {}
    require_access(current_user, "legal_pages", VIEW if request.method == "GET" else MANAGE)
    return str(current_user.get("sub"))


async def _json(request: Request) -> dict:
    try:
        return serialize_request(await request.json()) or {}
    except Exception:
        return {}


# Staff paths come first so "manage" is never read as a page slug. They live
# under /manage/ because the public read paths are auth-exempt by path.


@legal.get("/manage/")
async def manage_list(request: Request, db: Database = Depends(get_db)):
    _staff_id(request)
    result = await LegalService(db).list_documents(with_body=True)
    return OkList(data=serialize_response(result))


@legal.put("/manage/{slug}/")
async def manage_update(slug: str, request: Request, db: Database = Depends(get_db)):
    staff_id = _staff_id(request)
    result = await LegalService(db).update_document(slug, await _json(request), staff_id)
    return Ok(message="Page saved", data=serialize_response(result))


@legal.get("/")
async def public_list(db: Database = Depends(get_db)):
    result = await LegalService(db).list_documents(with_body=False)
    return OkList(data=serialize_response(result))


@legal.get("/{slug}/")
async def public_get(slug: str, db: Database = Depends(get_db)):
    result = await LegalService(db).get_document(slug)
    return Ok(data=serialize_response(result))
