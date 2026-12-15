from http import HTTPStatus
from typing import Any, List, Optional

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


def OkList(
    data: Optional[List[Any]],
    message: Optional[str] = None,
    status_code: int = 200,
    **extra_fields: Any,
) -> JSONResponse:
    """
    Like oguild.response.Ok(), but always includes the `data` key in the
    response envelope, even when `data` is an empty list.

    oguild.response.Ok() omits the `data` key entirely whenever the value
    is falsy (None, {}, [], (), "") -- for list-returning endpoints this
    means a genuinely successful "no results" response is indistinguishable,
    on the wire, from a response with no data field at all. At least one
    client (golfng's list-unwrapping datasource helpers) got this wrong
    before being fixed to treat a missing `data` key as "empty list" --
    see tyb-platform/AUDIT.md B1.

    Use this instead of Ok() for any endpoint whose successful response is
    conceptually a list, regardless of whether the list happens to be
    empty on a given call. Mirrors Ok()'s envelope shape exactly
    (status_code, message, data, plus any extra top-level fields) so
    switching a router endpoint from Ok() to OkList() is a drop-in change.
    """
    if not message:
        try:
            message = HTTPStatus(status_code).phrase
        except Exception:
            message = "Success"

    payload = {
        "status_code": status_code,
        "message": message,
        "data": list(data) if data is not None else [],
    }
    payload.update(extra_fields)

    return JSONResponse(content=jsonable_encoder(payload), status_code=status_code)
