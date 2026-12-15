from typing import List, Union

from fastapi import APIRouter, Depends, Request, status
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .manager import ScorecardManager

scorecard = APIRouter()


@scorecard.post("/", status_code=status.HTTP_201_CREATED)
async def create_scorecard(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new scorecard (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())

    if "created_by" not in payload:
        payload["created_by"] = current_user.get("sub")

    result = await scorecard_service.create_scorecard(payload)

    return Ok(
        message="Scorecard created successfully",
        data=serialize_response(result),
    )


@scorecard.put("/{scorecard_id}/", status_code=status.HTTP_200_OK)
async def update_scorecard(
    scorecard_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update a scorecard (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())

    result = await scorecard_service.update_scorecard(
        str(scorecard_id), payload
    )

    return Ok(
        message="Scorecard updated successfully",
        data=serialize_response(result),
    )


@scorecard.get("/")
async def get_scorecards(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all scorecards with optional filtering (Admin/Marshal -- the admin
    frontend's sidebar shows Scorecards to marshal accounts too, even
    though creating/updating one is admin-only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, ['scorecards', 'dashboard', 'rounds', 'tournaments', 'marshal'], VIEW, allow=('marshal',))

    filters = {}
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    result = await scorecard_service.get_scorecards(filters=filters)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@scorecard.get("/{scorecard_id}/")
async def get_scorecard(
    scorecard_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a single scorecard by ID with all holes.
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    result = await scorecard_service.get_scorecard_with_holes(
        str(scorecard_id)
    )

    return Ok(data=serialize_response(result))


@scorecard.delete("/{scorecard_id}/")
async def delete_scorecard(
    scorecard_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete a scorecard (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    result = await scorecard_service.delete_scorecard(str(scorecard_id))

    return Ok(
        message="Scorecard deleted successfully",
        data=serialize_response(result),
    )


@scorecard.post("/{scorecard_id}/holes/", status_code=status.HTTP_201_CREATED)
async def add_hole_to_scorecard(
    scorecard_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add a hole to a scorecard with tee boxes (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())
    hole_id = payload.get("hole_id")
    tee_boxes = payload.get("tee_boxes", [])

    if not hole_id:
        raise Error("hole_id is required", 400)

    if not tee_boxes:
        raise Error("tee_boxes array is required", 400)

    result = await scorecard_service.add_hole_to_scorecard(
        str(scorecard_id), hole_id, tee_boxes
    )

    return Ok(
        message="Hole added to scorecard successfully",
        data=serialize_response(result),
    )


@scorecard.put("/{scorecard_id}/holes/{hole_id}/", status_code=status.HTTP_200_OK)
async def update_scorecard_hole(
    scorecard_id: Union[str, int],
    hole_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update tee boxes for a specific hole in a scorecard (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    payload = serialize_request(await request.json())
    tee_boxes = payload.get("tee_boxes", [])

    if not tee_boxes:
        raise Error("tee_boxes array is required", 400)

    result = await scorecard_service.update_scorecard_hole(
        str(scorecard_id), str(hole_id), tee_boxes
    )

    return Ok(
        message="Scorecard hole updated successfully",
        data=serialize_response(result),
    )


@scorecard.delete("/{scorecard_id}/holes/{hole_id}/", status_code=status.HTTP_200_OK)
async def remove_hole_from_scorecard(
    scorecard_id: Union[str, int],
    hole_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Remove a hole from a scorecard (Admin only).
    """
    scorecard_service = ScorecardManager(db)
    current_user = serialize_request(request.state.current_user)

    require_access(current_user, 'scorecards', MANAGE)

    result = await scorecard_service.remove_hole_from_scorecard(
        str(scorecard_id), str(hole_id)
    )

    return Ok(
        message="Hole removed from scorecard successfully",
        data=serialize_response(result),
    )
