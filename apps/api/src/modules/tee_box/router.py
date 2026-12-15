from typing import Union

from fastapi import APIRouter, Depends, Request, status
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .manager import TeeBoxManager

tee_box = APIRouter()


@tee_box.post("/", status_code=status.HTTP_201_CREATED)
async def create_tee_box(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new tee box with holes (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())

    result = await tee_box_service.create_tee_box(payload)

    return Ok(
        message="Tee box created successfully",
        data=serialize_response(result),
    )


@tee_box.put("/{tee_box_id}/", status_code=status.HTTP_200_OK)
async def update_tee_box(
    tee_box_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update a tee box and its holes (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())

    result = await tee_box_service.update_tee_box(str(tee_box_id), payload)

    return Ok(
        message="Tee box updated successfully",
        data=serialize_response(result),
    )


@tee_box.get("/")
async def get_tee_boxes(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all tee boxes with optional filtering.
    """
    tee_box_service = TeeBoxManager(db)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    result = await tee_box_service.get_tee_boxes(query_params)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@tee_box.get("/{tee_box_id}/")
async def get_tee_box(
    tee_box_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get a specific tee box with all its holes.
    """
    tee_box_service = TeeBoxManager(db)

    result = await tee_box_service.get_tee_box_with_holes(str(tee_box_id))

    return Ok(data=serialize_response(result))


@tee_box.delete("/{tee_box_id}/", status_code=status.HTTP_200_OK)
async def delete_tee_box(
    tee_box_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete a tee box and its holes (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    result = await tee_box_service.delete_tee_box(str(tee_box_id))

    return Ok(
        message="Tee box deleted successfully",
        data=serialize_response(result),
    )


@tee_box.post("/{tee_box_id}/holes/", status_code=status.HTTP_201_CREATED)
async def add_hole_to_tee_box(
    tee_box_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add a hole to a tee box with meters (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())
    hole_id = payload.get("hole_id")
    meters = payload.get("meters")

    if not hole_id:
        raise Error("hole_id is required", 400)

    if meters is None:
        raise Error("meters is required", 400)

    result = await tee_box_service.add_hole_to_tee_box(
        str(tee_box_id), hole_id, meters
    )

    return Ok(
        message="Hole added to tee box successfully",
        data=serialize_response(result),
    )


@tee_box.put("/{tee_box_id}/holes/{hole_id}/", status_code=status.HTTP_200_OK)
async def update_tee_box_hole(
    tee_box_id: Union[str, int],
    hole_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update meters for a specific hole in a tee box (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())
    meters = payload.get("meters")

    if meters is None:
        raise Error("meters is required", 400)

    result = await tee_box_service.update_tee_box_hole(
        str(tee_box_id), str(hole_id), meters
    )

    return Ok(
        message="Tee box hole updated successfully",
        data=serialize_response(result),
    )


@tee_box.delete(
    "/{tee_box_id}/holes/{hole_id}/", status_code=status.HTTP_200_OK
)
async def remove_hole_from_tee_box(
    tee_box_id: Union[str, int],
    hole_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Remove a hole from a tee box (Admin only).
    """
    tee_box_service = TeeBoxManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    result = await tee_box_service.remove_hole_from_tee_box(
        str(tee_box_id), str(hole_id)
    )

    return Ok(
        message="Hole removed from tee box successfully",
        data=serialize_response(result),
    )
