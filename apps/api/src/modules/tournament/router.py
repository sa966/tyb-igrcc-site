from typing import Any, Dict, Optional, Union

from fastapi import APIRouter, Body, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin
from src.core.middleware import get_current_user
from src.modules.payment.router import _require_payment_owner_or_staff

from src.modules.membership.util import drop_member_ids

from .manager import TournamentManager

tournament = APIRouter()


def _with_snake_case_aliases(payload: Any) -> Any:
    """
    Add snake_case aliases alongside camelCase keys for compatibility.
    """
    if isinstance(payload, list):
        return [_with_snake_case_aliases(item) for item in payload]
    if not isinstance(payload, dict):
        return payload

    out: Dict[str, Any] = {}
    for key, value in payload.items():
        aliased_value = _with_snake_case_aliases(value)
        out[key] = aliased_value

        snake_key_chars = []
        for idx, ch in enumerate(str(key)):
            if ch.isupper() and idx > 0:
                snake_key_chars.append("_")
                snake_key_chars.append(ch.lower())
            else:
                snake_key_chars.append(ch.lower())
        snake_key = "".join(snake_key_chars)
        if snake_key != key and snake_key not in out:
            out[snake_key] = aliased_value

    return out


def _public_view(current_user: Optional[dict], data):
    """Membership IDs are for staff; everyone else (and the public) gets them stripped."""
    return data if auth.is_admin_staff_or_starter(current_user or {}) else drop_member_ids(data)


def _current_user_from_request(request: Request) -> Optional[dict]:
    if not isinstance(request, Request):
        return None
    try:
        user = serialize_request(request.state.current_user)
        return user if isinstance(user, dict) else None
    except Exception:
        return None


@tournament.post("/", status_code=status.HTTP_201_CREATED)
async def create_tournament(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new tournament.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)

    payload = serialize_request(await request.json())

    if "created_by" not in payload:
        payload["created_by"] = current_user.get("sub") if current_user else None

    result = await tournament_service.create_tournament(payload)

    return Ok(
        message="Tournament created successfully",
        data=serialize_response(result),
    )


@tournament.get("/")
async def get_tournaments(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all tournaments with optional filters.
    """
    tournament_service = TournamentManager(db)

    filters = {}
    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)

    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    result = await tournament_service.get_tournaments(filters=filters)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@tournament.get("/my-registrations/")
async def get_my_tournament_registrations(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    List the current account's tournament registrations across all tournaments,
    optionally filtered by role (e.g. ?role=marshal,official).
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)

    role_param = request.query_params.get("role")
    roles = (
        [r.strip() for r in role_param.split(",") if r.strip()]
        if role_param
        else None
    )

    result = await tournament_service.get_my_tournament_registrations(
        account_id=str(current_user.get("sub")), roles=roles
    )
    return OkList(data=serialize_response(result))


@tournament.get("/account/{account_id}/registrations/")
async def get_account_tournament_registrations(
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    List any account's tournament registrations (Admin/Staff only) -- the
    admin-facing counterpart to GET /tournaments/my-registrations/. Powers
    the "tournaments" section of the account-detail view.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['tournaments', 'accounts'], VIEW)

    tournament_service = TournamentManager(db)
    role_param = request.query_params.get("role")
    roles = (
        [r.strip() for r in role_param.split(",") if r.strip()]
        if role_param
        else None
    )

    result = await tournament_service.get_my_tournament_registrations(
        account_id=account_id, roles=roles
    )
    return OkList(data=serialize_response(result))


@tournament.get("/joinable/")
async def get_joinable_tournaments(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    List tournaments with registration open that the current account is allowed
    to enter. Drives the "Join tournament" list on the home screen.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)

    result = await tournament_service.get_joinable_tournaments(
        account_id=str(current_user.get("sub"))
    )
    return OkList(data=serialize_response(result))


@tournament.get("/{tournament_id}/")
async def get_tournament(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a single tournament by ID with full details.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    account_type = (
        (current_user or {}).get("account_type")
        if isinstance(current_user, dict)
        else None
    )

    result = await tournament_service.get_tournament(str(tournament_id))
    if account_type not in {"admin", "staff", "dev"}:
        result.pop("registrations", None)
        result.pop("pending_registrations", None)
    viewer_id = (current_user or {}).get("sub") if isinstance(current_user, dict) else None
    # The fee this viewer would pay (member vs non-member on the start date).
    quote = await tournament_service.get_entry_fee_quote(
        result, str(viewer_id) if viewer_id else None
    )
    if isinstance(quote, dict):
        result.update(quote)

    return Ok(data=serialize_response(result))


@tournament.post(
    "/{tournament_id}/register/", status_code=status.HTTP_201_CREATED
)
async def register_for_tournament(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Register for a tournament.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    payload = serialize_request(await request.json())

    result = await tournament_service.register_for_tournament(
        tournament_id=str(tournament_id),
        account_id=account_id,
        data=payload,
    )

    return Ok(
        message="Registration successful",
        data=serialize_response(result),
    )


@tournament.get("/{tournament_id}/leaderboard/")
async def get_tournament_leaderboard(
    request: Request,
    tournament_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get tournament leaderboard.
    """
    tournament_service = TournamentManager(db)

    params = dict(request.query_params)
    params = serialize_request(params)

    round_number = params.get("round_number", None)
    group_by = params.get("group_by", None)

    result = await tournament_service.get_tournament_leaderboard(
        tournament_id=str(tournament_id),
        round_number=round_number,
        group_by=group_by,
    )

    return Ok(data=serialize_response(result))


@tournament.get("/scoreboards/all/")
async def get_public_scoreboards(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Public endpoint: list scoreboards for public tournaments.
    """
    tournament_service = TournamentManager(db)
    filters = serialize_request(dict(request.query_params))
    result = await tournament_service.get_public_scoreboards(filters=filters)
    return OkList(
        data=_public_view(_current_user_from_request(request), serialize_response(result.get("data", []))),
        meta=serialize_response(result.get("meta", {})),
    )


@tournament.get("/{tournament_id}/scoreboard/")
async def get_tournament_scoreboard(
    request: Request,
    tournament_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get structured live scoreboard data for big-screen display.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request) or {}
    anonymous_view = not bool(current_user.get("sub"))
    result = await tournament_service.get_tournament_scoreboard(
        str(tournament_id),
        anonymous_view=anonymous_view,
    )
    serialized = serialize_response(result)
    return Ok(data=_public_view(current_user, _with_snake_case_aliases(serialized)))


@tournament.get("/{tournament_id}/missing-scores/")
async def get_missing_scores(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Admin: holes with no recorded score, and the marshal responsible for each."""
    current_user = _current_user_from_request(request) or {}
    require_access(current_user, 'tournaments', MANAGE)
    result = await TournamentManager(db).get_missing_scores(str(tournament_id))
    return Ok(data=serialize_response(result))


@tournament.delete("/{tournament_id}/rounds/{round_id}/scores/{account_id}/{hole_number}/")
async def remove_player_score(
    tournament_id: Union[str, int],
    round_id: Union[str, int],
    account_id: Union[str, int],
    hole_number: int,
    request: Request,
    db: Database = Depends(get_db),
):
    """Admin only: remove one hole's score for a player (audited, live scoreboard updates)."""
    current_user = _current_user_from_request(request) or {}
    require_access(current_user, 'tournaments', MANAGE)
    reason = request.query_params.get("reason")
    result = await TournamentManager(db).remove_player_score(
        tournament_id=str(tournament_id),
        round_id=str(round_id),
        account_id=str(account_id),
        hole_number=int(hole_number),
        actor_account_id=str(current_user.get("sub")),
        reason=reason,
    )
    return Ok(message="Score removed", data=serialize_response(result))


@tournament.get("/{tournament_id}/scoreboard/players/{account_id}/")
async def get_scoreboard_player_scorecard(
    request: Request,
    tournament_id: Union[str, int],
    account_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """A player's hole-by-hole sheet (strokes, time, marshal) for the scoreboard dialog."""
    current_user = _current_user_from_request(request) or {}
    anonymous_view = not bool(current_user.get("sub"))
    result = await TournamentManager(db).get_player_scorecard(
        str(tournament_id), str(account_id), anonymous_view=anonymous_view
    )
    return Ok(data=serialize_response(result))


@tournament.get("/{tournament_id}/scoreboard/export/")
async def export_tournament_scoreboard(
    tournament_id: Union[str, int],
    request: Request,
    format: str = Query(default="csv"),
    db: Database = Depends(get_db),
):
    """
    Export tournament scoreboard in csv/xlsx/pdf.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request) or {}
    anonymous_view = not bool(current_user.get("sub"))
    exported = await tournament_service.export_tournament_scoreboard(
        str(tournament_id),
        export_format=str(format),
        anonymous_view=anonymous_view,
    )
    return Response(
        content=exported["content"],
        media_type=exported["content_type"],
        headers={
            "Content-Disposition": f'attachment; filename="{exported["filename"]}"'
        },
    )


@tournament.get("/{tournament_id}/scoreboard/schema/")
async def get_tournament_scoreboard_schema(
    request: Request,
    tournament_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get scoreboard websocket contract and live payload example for frontend integration.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request) or {}
    anonymous_view = not bool(current_user.get("sub"))
    result = await tournament_service.get_tournament_scoreboard_schema(
        str(tournament_id),
        anonymous_view=anonymous_view,
    )
    return Ok(data=_public_view(current_user, serialize_response(result)))


@tournament.post("/{tournament_id}/scoreboard/reset/")
async def reset_tournament_scoreboard(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Admin only: wipe every score, audit log and score event for a tournament."""
    current_user = _current_user_from_request(request) or {}
    require_access(current_user, 'tournaments', MANAGE)
    result = await TournamentManager(db).reset_tournament_scoreboard(
        tournament_id=str(tournament_id),
        actor_account_id=str(current_user.get("sub")),
    )
    return Ok(message="Scoreboard reset", data=serialize_response(result))


@tournament.get("/{tournament_id}/rounds/")
async def get_tournament_rounds(
    tournament_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get all rounds for a tournament.
    """
    tournament_service = TournamentManager(db)

    tournament = await tournament_service.get_tournament(str(tournament_id))

    rounds = tournament.get("rounds", [])

    return OkList(data=serialize_response(rounds))


@tournament.post(
    "/{tournament_id}/rounds/", status_code=status.HTTP_201_CREATED
)
async def create_tournament_round(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new round for a tournament.
    This creates the round and automatically links it to the tournament.
    """
    from oguild.response import Error

    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, ['tournaments', 'marshal'], VIEW)

    payload = serialize_request(await request.json())
    round_number = payload.get("round_number")

    if not round_number:
        raise Error("round_number is required", 400)

    round_id = payload.get("round_id")
    if round_id:
        result = await tournament_service.add_tournament_round(
            tournament_id=str(tournament_id),
            round_id=str(round_id),
            round_number=int(round_number),
            data=payload,
        )
        return Ok(
            message="Round linked to tournament successfully",
            data=serialize_response(result),
        )
    else:
        result = await tournament_service.create_tournament_round(
            tournament_id=str(tournament_id),
            round_number=int(round_number),
            round_data=payload,
        )
        return Ok(
            message="Tournament round created successfully",
            data=serialize_response(result),
        )


@tournament.patch("/{tournament_id}/")
async def update_tournament(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin update for tournament details.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await tournament_service.update_tournament(str(tournament_id), payload)
    return Ok(message="Tournament updated successfully", data=serialize_response(result))


@tournament.delete("/{tournament_id}/")
async def delete_tournament(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin delete for a tournament and all linked rounds/metadata.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    # Always enforced: a missing user must never skip the role check.
    require_access(current_user or {}, 'tournaments', MANAGE)
    result = await tournament_service.delete_tournament(str(tournament_id))
    return Ok(message="Tournament deleted successfully", data=serialize_response(result))


@tournament.post("/{tournament_id}/duplicate/", status_code=status.HTTP_201_CREATED)
async def duplicate_tournament(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin duplicate for a tournament including metadata, teams, participants, rounds and scores.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await tournament_service.duplicate_tournament(
        str(tournament_id),
        actor_account_id=str((current_user or {}).get("sub") or ""),
        overrides=payload,
    )
    return Ok(
        message="Tournament duplicated successfully",
        data=serialize_response(result),
    )


@tournament.get("/{tournament_id}/registrations/")
async def get_tournament_registrations(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all registrations for a tournament (with team and account details).
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', VIEW)

    result = await tournament_service.get_tournament_registrations_detailed(
        str(tournament_id)
    )

    payload = {
        "status_code": 200,
        "message": "OK",
        "data": serialize_response(result or []),
        "meta": serialize_response({"total": len(result or [])}),
    }
    return JSONResponse(status_code=200, content=payload)


@tournament.get("/{tournament_id}/participants/")
async def get_tournament_participants(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get confirmed player participants for a tournament.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, ['tournaments', 'marshal'], VIEW)

    result = await tournament_service.get_tournament_participants(
        str(tournament_id)
    )

    payload = {
        "status_code": 200,
        "message": "OK",
        "data": serialize_response(result or []),
        "meta": serialize_response({"total": len(result or [])}),
    }
    return JSONResponse(status_code=200, content=payload)


@tournament.post("/confirm-payment/")
async def confirm_tournament_payment(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Confirm tournament payment and create registration.
    Body: { "paymentReference": "PAY_..." }
    """
    tournament_service = TournamentManager(db)
    payload = serialize_request(await request.json())

    payment_reference = payload.get("payment_reference") or payload.get(
        "paymentReference"
    )
    if not payment_reference:
        payment_reference = request.query_params.get("payment_reference") or request.query_params.get(
            "paymentReference"
        ) or request.query_params.get("reference") or request.query_params.get("trxref")
    if not payment_reference:
        raise Error("paymentReference is required", 400)
    # It returns the full payment record: owner or staff only.
    await _require_payment_owner_or_staff(db, current_user, reference=str(payment_reference))
    provider = payload.get("provider", "paystack")

    result = await tournament_service.confirm_tournament_payment(
        payment_reference=payment_reference,
        provider=provider,
        receipt_data=payload.get("receipt_data"),
        expected_bundle_id=payload.get("expected_bundle_id"),
        expected_product_id=payload.get("expected_product_id"),
    )

    return Ok(
        message=result.get("message", "Payment confirmed"),
        data=serialize_response(result.get("payment", {})),
    )


@tournament.post("/payments/{payment_reference}/confirm/")
async def confirm_tournament_payment_by_reference(
    payment_reference: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Confirm tournament payment and create registration by direct payment reference path.
    """
    await _require_payment_owner_or_staff(db, current_user, reference=payment_reference)
    tournament_service = TournamentManager(db)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}

    provider = payload.get("provider", "paystack")

    result = await tournament_service.confirm_tournament_payment(
        payment_reference=payment_reference,
        provider=provider,
        receipt_data=payload.get("receipt_data"),
        expected_bundle_id=payload.get("expected_bundle_id"),
        expected_product_id=payload.get("expected_product_id"),
    )

    return Ok(
        message=result.get("message", "Payment confirmed"),
        data=serialize_response(result.get("payment", {})),
    )


@tournament.delete("/registrations/{registration_id}/")
async def remove_registration(
    registration_id: Union[str, int],
    request: Request,
    force: bool = False,
    db: Database = Depends(get_db),
):
    """Remove a person from a tournament (deletes the registration, unlike cancelling)."""
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    result = await TournamentManager(db).remove_registration(str(registration_id), force=force)
    return Ok(message="Registration removed", data=serialize_response(result))


@tournament.patch("/registrations/{registration_id}/role/")
async def update_registration_role(
    registration_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    roles = payload.get("roles") or ([payload["role"]] if payload.get("role") else [])
    result = await TournamentManager(db).update_registration_roles(str(registration_id), roles)
    return Ok(message="Registration role updated", data=serialize_response(result))


@tournament.patch("/registrations/{registration_id}/playing-handicap/")
async def update_registration_playing_handicap(
    registration_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Set a player's playing handicap by hand; send null to go back to index x allowance."""
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await TournamentManager(db).set_registration_playing_handicap(
        str(registration_id), payload.get("playing_handicap")
    )
    return Ok(message="Playing handicap updated", data=serialize_response(result))


@tournament.patch("/registrations/{registration_id}/details/")
async def update_registration_details(
    registration_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Edit a player's details (name, handicap index, playing handicap, tee time, position)."""
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await TournamentManager(db).admin_update_registration_details(
        str(registration_id), payload
    )
    return Ok(message="Player updated", data=serialize_response(result))


@tournament.get("/{tournament_id}/handicap-config/")
async def get_handicap_config(tournament_id: Union[str, int], request: Request, db: Database = Depends(get_db)):
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    return Ok(data=serialize_response(await TournamentManager(db).get_handicap_config(str(tournament_id))))


@tournament.put("/{tournament_id}/handicap-config/")
async def put_handicap_config(tournament_id: Union[str, int], request: Request, db: Database = Depends(get_db)):
    """Switch the chart on/off and the scoreboard display on/off; re-applies day handicaps at once."""
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await TournamentManager(db).update_handicap_settings(
        str(tournament_id),
        switches={k: v for k, v in payload.items() if isinstance(v, bool)},
    )
    return Ok(message="Handicap settings updated", data=serialize_response(result))


@tournament.post("/{tournament_id}/handicap-chart/")
async def upload_handicap_chart(tournament_id: Union[str, int], request: Request, db: Database = Depends(get_db)):
    """Upload the club handicap chart (PDF or CSV): read it and set every player's day handicap now."""
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        raise Error("A chart file is required", 400)
    content = await upload.read()
    manager = TournamentManager(db)
    chart = manager.parse_handicap_chart(content, getattr(upload, "filename", "") or "")
    chart["name"] = getattr(upload, "filename", None) or "Handicap chart"
    result = await manager.update_handicap_settings(str(tournament_id), chart=chart)
    return Ok(message="Handicap chart applied", data=serialize_response(result))


@tournament.patch("/registrations/{registration_id}/status/")
async def update_registration_status(
    registration_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update tournament registration status.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())

    status = payload.get("status")
    if not status:
        raise Error("status is required", 400)

    cancellation_reason = payload.get("cancellation_reason") or payload.get("cancellationReason")
    approval_note = payload.get("approval_note") or payload.get("approvalNote")

    result = await tournament_service.update_registration_status(
        str(registration_id),
        status,
        cancellation_reason,
        (current_user or {}).get("sub"),
        approval_note,
    )

    return Ok(
        message=f"Registration status updated to {status}",
        data=serialize_response(result),
    )


@tournament.get("/{tournament_id}/teams/")
async def get_tournament_teams(
    tournament_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get all teams for a tournament with their members.
    """
    tournament_service = TournamentManager(db)

    result = await tournament_service.get_tournament_teams(str(tournament_id))

    return Ok(data=serialize_response(result))


@tournament.post(
    "/{tournament_id}/teams/", status_code=status.HTTP_201_CREATED
)
async def create_tournament_teams(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create teams for an existing tournament.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', VIEW)

    payload = serialize_request(await request.json())
    teams = payload.get("teams", [])

    if not teams or not isinstance(teams, list):
        from oguild.response import Error

        raise Error("teams array is required", 400)

    result = await tournament_service.create_tournament_teams(
        tournament_id=str(tournament_id),
        teams=teams,
    )

    return Ok(
        message="Teams created successfully",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/teams/{team_id}/members/")
async def add_team_member(
    tournament_id: Union[str, int],
    team_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add team members.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())

    members = payload.get("members")
    for member_id in members:
        await tournament_service.add_team_member(
            str(tournament_id), str(team_id), str(member_id), "member"
        )

    teams = await tournament_service.get_tournament_teams(str(tournament_id))
    team = next((t for t in teams if str(t.get("id")) == str(team_id)), None)
    return Ok(message="Members added", data=serialize_response(team))


@tournament.delete("/{tournament_id}/teams/{team_id}/members/")
async def remove_team_members(
    tournament_id: Union[str, int],
    team_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Remove multiple members from a team.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    members = payload.get("members")

    for idx, member_id in enumerate(members):
        if not isinstance(member_id, str) or not member_id:
            raise Error(f"members[{idx}] must be a non-empty string UUID", 400)
        await tournament_service.remove_team_member(
            str(tournament_id), str(team_id), str(member_id)
        )

    return Ok(204)


@tournament.post("/{tournament_id}/participants/")
async def admin_add_tournament_participants(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin endpoint to add/register participants directly by account_id, tybid or guest details.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['tournaments', 'marshal'], MANAGE)

    payload = serialize_request(await request.json())
    participants = payload.get("participants", [])
    approve = bool(payload.get("approve", True))

    if not isinstance(participants, list) or not participants:
        raise Error("participants array is required", 400)

    result = await tournament_service.admin_add_participants(
        tournament_id=str(tournament_id),
        participants=participants,
        actor_account_id=str((current_user or {}).get("sub")),
        approve=approve,
    )

    return Ok(
        message="Participants processed successfully",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/notify-registrants/")
async def notify_tournament_registrants(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin endpoint to send each confirmed registrant their schedule notification:
    players get their tee-off time + tee, marshals get their assigned hole(s).
    Triggered on demand by the organiser when the draw is final.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['tournaments', 'marshal'], MANAGE)

    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    send_email = bool((payload or {}).get("send_email", False))

    result = await tournament_service.notify_registrants_schedule(
        tournament_id=str(tournament_id),
        actor_account_id=str((current_user or {}).get("sub")),
        send_email=send_email,
    )
    return Ok(
        message="Schedule notifications sent",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/participants/import/")
async def admin_import_tournament_participants(
    tournament_id: Union[str, int],
    request: Request,
    file: UploadFile = File(...),
    approve: bool = Form(True),
    db: Database = Depends(get_db),
):
    """
    Admin endpoint to bulk add/register participants from CSV/XLS/XLSX file.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tournaments', MANAGE)

    result = await tournament_service.admin_import_participants_from_file(
        tournament_id=str(tournament_id),
        file=file,
        actor_account_id=str((current_user or {}).get("sub")),
        approve=bool(approve),
    )
    return Ok(
        message="Participants imported successfully",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/invitations/")
async def create_tournament_invitation(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin endpoint to create tournament onboarding invitations (8-digit codes).
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    result = await tournament_service.create_tournament_invitation(
        tournament_id=str(tournament_id),
        actor_account_id=str((current_user or {}).get("sub")),
        payload=payload,
    )
    return Ok(
        message="Tournament invitation created successfully",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/rounds/{round_id}/scores/")
async def admin_submit_tournament_round_scores(
    tournament_id: Union[str, int],
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin endpoint to submit/update tournament round scores with live websocket updates.
    """
    tournament_service = TournamentManager(db)
    current_user = _current_user_from_request(request)
    require_access(current_user or {}, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    scores = payload.get("scores", [])
    if not isinstance(scores, list) or not scores:
        raise Error("scores array is required", 400)

    result = await tournament_service.admin_submit_tournament_round_scores(
        tournament_id=str(tournament_id),
        round_id=str(round_id),
        scores=scores,
        entered_by=str((current_user or {}).get("sub")),
    )
    return Ok(
        message="Tournament round scores saved",
        data=serialize_response(result),
    )


@tournament.post("/{tournament_id}/rounds/{round_id}/scores/entry/")
async def submit_tournament_round_scores(
    tournament_id: Union[str, int],
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Submit tournament round scores by admin/staff or approved scoped marshal/official.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    payload = serialize_request(await request.json())
    scores = payload.get("scores", [])
    if not isinstance(scores, list) or not scores:
        raise Error("scores array is required", 400)
    rate_limit_override = payload.get("rate_limit_override") or payload.get("rateLimitOverride")
    override_lock = payload.get("override_lock", payload.get("overrideLock", False))
    result = await tournament_service.submit_tournament_round_scores(
        tournament_id=str(tournament_id),
        round_id=str(round_id),
        scores=scores,
        entered_by=str(current_user.get("sub")),
        actor_account_type=str(current_user.get("account_type") or ""),
        override_lock=bool(override_lock),
        rate_limit_override=int(rate_limit_override) if rate_limit_override is not None else None,
    )
    return Ok(message="Tournament round scores saved", data=serialize_response(result))


@tournament.patch("/registrations/{registration_id}/scoring-permissions/")
async def admin_set_registration_scoring_permissions(
    registration_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Admin assigns scorer scopes to a confirmed marshal/official registration.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tournaments', MANAGE)
    payload = serialize_request(await request.json())
    scopes = payload.get("scopes", [])
    if not isinstance(scopes, list):
        raise Error("scopes array is required", 400)
    result = await tournament_service.admin_set_registration_scoring_permissions(
        registration_id=str(registration_id),
        scopes=scopes,
        approved_by=str(current_user.get("sub")),
    )
    return Ok(
        message="Scoring permissions updated successfully",
        data=serialize_response(result),
    )


@tournament.get("/{tournament_id}/my-scoring-permissions/")
async def get_my_tournament_scoring_permissions(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Return caller scoring role/scopes for tournament.
    """
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    result = await tournament_service.get_my_tournament_scoring_permissions(
        tournament_id=str(tournament_id),
        account_id=str(current_user.get("sub")),
    )
    return Ok(data=serialize_response(result))


@tournament.get("/{tournament_id}/score-events/")
async def get_tournament_score_events(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    tournament_service = TournamentManager(db)
    params = serialize_request(dict(request.query_params))
    since_seq = int(params.get("since_seq", 0) or 0)
    limit = int(params.get("limit", 200) or 200)
    result = await tournament_service.get_tournament_score_events(
        tournament_id=str(tournament_id),
        since_seq=since_seq,
        limit=limit,
    )
    return Ok(data=serialize_response(result))


@tournament.get("/{tournament_id}/rounds/{round_id}/scoring-sheet/")
async def get_my_scoring_sheet(
    tournament_id: Union[str, int],
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    result = await tournament_service.get_marshal_scoring_sheet(
        tournament_id=str(tournament_id),
        round_id=str(round_id),
        account_id=str(current_user.get("sub")),
    )
    return Ok(data=serialize_response(result))


@tournament.get("/{tournament_id}/scoring-dashboard/")
async def get_my_scoring_dashboard(
    tournament_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    tournament_service = TournamentManager(db)
    current_user = serialize_request(request.state.current_user)
    result = await tournament_service.get_marshal_scoring_dashboard(
        tournament_id=str(tournament_id),
        account_id=str(current_user.get("sub")),
    )
    return Ok(data=serialize_response(result))
