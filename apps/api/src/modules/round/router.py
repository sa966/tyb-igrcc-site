from typing import List, Optional, Union

from decouple import config
from fastapi import APIRouter, Body, Depends, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from oguild.response import Error, Ok

from src import Database, get_db, logger
from src.core.auth import auth
from src.services.settings_service import settings_service
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .follow_view import render_follow_page
from .manager import RoundManager

round = APIRouter()


async def _authorize(
    round_service: RoundManager,
    request: Request,
    round_id: Union[str, int],
    action: str,
    target_account_id: Optional[Union[str, int]] = None,
):
    """Who may mutate a round -- see RoundService.authorize_round_action."""
    current_user = serialize_request(request.state.current_user)
    return await round_service.authorize_round_action(
        round_id=str(round_id),
        actor_account_id=current_user.get("sub"),
        actor_account_type=current_user.get("account_type"),
        action=action,
        target_account_id=(
            str(target_account_id) if target_account_id is not None else None
        ),
    )


ROUND_STAFF_TYPES = ("admin", "staff", "marshal", "starter", "dev")

# What a golfer may set on their own round (everything the app sends); owner,
# type, completion and scorecard stay server-controlled.
PLAYER_CREATE_FIELDS = {
    "name", "hole_type", "starting_hole", "tee_time_booking_id", "participants",
    "round_settings", "game_format", "game_format_id", "notes",
}
PLAYER_UPDATE_FIELDS = {
    "name", "hole_type", "starting_hole", "notes", "game_format", "game_format_id",
    "round_settings", "roundSettings", "settings",
}


def _is_round_staff(current_user: dict) -> bool:
    return current_user.get("account_type") in ROUND_STAFF_TYPES


# Contact, ID and payment details of *other* players; staff and the player themself still see them.
PRIVATE_PLAYER_KEYS = {
    "phone_number", "email", "tybid", "membership_number", "qr_code", "payment_id",
    "payment_reference", "tee_time_payment_id", "tee_time_payment_reference",
    "booking_reference", "registration_number", "green_fee_amount",
}


def _scrub_other_players(value, viewer: dict):
    """Drop PRIVATE_PLAYER_KEYS from every record that isn't the viewer's own."""
    if _is_round_staff(viewer):
        return value
    me = str(viewer.get("sub") or "")

    def walk(node):
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        owner = str(node.get("account_id") or node.get("id") or "")
        mine = bool(me) and owner == me and ("account_id" in node or "email" in node)
        return {k: walk(v) for k, v in node.items() if mine or k not in PRIVATE_PLAYER_KEYS}

    return walk(value)


@round.post("/", status_code=status.HTTP_201_CREATED)
async def create_round(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Create a new round with participants.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)

    payload = serialize_request(await request.json())
    payload["hole_type"] = payload.get("hole_type", "full_18")

    if "created_by" not in payload:
        payload["created_by"] = current_user.get("sub")

    # Players start rounds on a confirmed tee-time booking; staff (admin
    # console, marshal-recorded rounds) aren't bound to one.
    is_staff = _is_round_staff(current_user)
    if not is_staff:
        payload = {k: v for k, v in payload.items() if k in PLAYER_CREATE_FIELDS}
        payload["created_by"] = current_user.get("sub")

    # Players normally start a round on a confirmed tee-time booking. On staging
    # they may start one without a booking (for testing); production still
    # requires one, and staff/tournament rounds are never bound to a booking.
    has_booking = bool(payload.get("tee_time_booking_id"))
    staging = config("ENV", default="prod") == "staging"
    require_booking = not is_staff and not (staging and not has_booking)

    result = await round_service.create_round(
        payload, require_booking=require_booking
    )

    return Ok(
        message="Round created successfully", data=serialize_response(result)
    )


@round.put("/{round_id}/")
async def update_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update round details (including round settings).
    """
    round_service = RoundManager(db)
    await _authorize(round_service, request, round_id, "update")

    payload = serialize_request(await request.json())
    if not _is_round_staff(serialize_request(request.state.current_user)):
        payload = {k: v for k, v in payload.items() if k in PLAYER_UPDATE_FIELDS}
    result = await round_service.update_round(str(round_id), payload)

    return Ok(
        message="Round updated successfully", data=serialize_response(result)
    )


@round.delete("/{round_id}/")
async def delete_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete a round and its related data. Returns a graceful response if already removed.
    """
    round_service = RoundManager(db)
    await _authorize(round_service, request, round_id, "delete")

    result = await round_service.delete_round(str(round_id))

    message = (
        "Round deleted successfully"
        if result.get("status") == "deleted"
        else "Round not found or already removed"
    )

    return Ok(message=message, data=serialize_response(result))


@round.get("/")
async def get_rounds(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get rounds associated with authenticated user or account_id passed.
    Only admin and staff can filter by account_id. Marshals and admin/staff
    may pass scope=all to see every round unscoped (course-wide monitoring),
    since a marshal is never a participant in the rounds they oversee.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)

    filters = {}
    query_params = serialize_request(dict(request.query_params))

    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    requested_account_id = query_params.get("account_id")
    requested_scope = filters.pop("scope", None)
    current_user_id = current_user.get("sub")

    if requested_account_id and str(requested_account_id) != str(current_user_id):
        # If querying for another account, must be admin or staff
        require_access(current_user, ['rounds', 'accounts'], VIEW)
        filters["account_id"] = requested_account_id
    elif requested_scope == "all":
        # Course-wide view: must be marshal, admin or staff. No account_id
        # filter is applied, so get_rounds_paginated returns every round.
        require_access(current_user, ['rounds', 'marshal', 'dashboard'], VIEW, allow=('marshal',))
    else:
        # Fallback to current authenticated user
        if not current_user_id:
            raise Error("Account ID is required", 400)
        filters["account_id"] = current_user_id

    result = await round_service.get_rounds_with_participants(filters=filters)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response({
            "total": result.get("total", 0),
            "page": result.get("page", 1),
            "pageSize": result.get("pageSize", 50)
        }),
    )


@round.get("/invitations/")
async def get_invitations(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get all rounds a guest has been invited to, with payment status.
    For regular users, returns pending round invitations.
    For guests, returns invited rounds with payment status.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    if not account_id:
        raise Error("Authentication required", 401)

    # Check if user is a guest
    account = await round_service.get_data(
        "accounts", filters={"id": account_id}
    )
    account_data = None
    if account:
        if isinstance(account, dict) and "data" in account:
            if account["data"] and len(account["data"]) > 0:
                account_data = account["data"][0]
        elif isinstance(account, dict) and "id" in account:
            account_data = account

    # If guest, return guest invitations with payment status
    if account_data and account_data.get("is_guest"):
        status_filter = request.query_params.get("status")
        result = await round_service.get_invited_rounds_for_guest(
            account_id, status_filter=status_filter
        )
        if isinstance(result, dict) and "data" in result:
            return OkList(data=serialize_response(result.get("data", [])), meta=serialize_response(result.get("meta", {})))
        return OkList(data=serialize_response(result))

    # For regular users, return pending round invitations
    result = await round_service.get_data(
        "round_participants",
        filters={"account_id": account_id, "status": "invited"},
    )

    invites = result.get("data", []) if isinstance(result, dict) else []
    for invite in invites:
        try:
            invite_round_id = str(invite.get("round_id") or invite.get("roundId") or "")
            if not invite_round_id:
                continue
            is_member = await round_service.is_account_active_member_for_round(
                str(account_id), invite_round_id
            )
            if is_member:
                invite["green_fee_amount"] = 0
                invite["greenFeeAmount"] = 0
                invite["payment_required"] = False
                invite["paymentRequired"] = False
            else:
                invite["payment_required"] = True
                invite["paymentRequired"] = True
        except Exception:
            continue

    return OkList(
        data=serialize_response(invites),
        meta=serialize_response(result.get("meta", {})),
    )


@round.get("/{round_id}/")
async def get_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a single round by ID with participants and scorecard.
    Includes round_settings with score_entry_mode for frontend filtering.
    Settings are now stored directly on the round.
    Scorecard participants are filtered based on score_entry_mode.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    round_data = await round_service.get_data(
        "rounds", filters={"id": round_id}
    )

    if not round_data:
        return Ok(data=None, message="Round not found")

    # Handle different return formats from get_data
    if isinstance(round_data, dict) and "data" in round_data:
        if not round_data["data"] or len(round_data["data"]) == 0:
            return Ok(data=None, message="Round not found")
        round_data = round_data["data"][0]
    elif isinstance(round_data, list) and round_data:
        round_data = round_data[0]

    # Get round_settings from the round's settings column
    import json

    settings = {}
    if "settings" in round_data and round_data["settings"]:
        setting_value = round_data["settings"]
        if isinstance(setting_value, str):
            try:
                settings = json.loads(setting_value) or {}
            except (json.JSONDecodeError, TypeError):
                settings = {}
        elif isinstance(setting_value, dict):
            settings = setting_value

    settings.pop("players", None)

    if "score_entry_mode" not in settings:
        settings["score_entry_mode"] = "anyone"

    round_data["round_settings"] = settings
    round_data.pop("settings", None)

    participants_result = await round_service.get_round_participants(round_id)

    score_entry_mode = settings.get("score_entry_mode", "anyone")
    if account_id and score_entry_mode == "self_only":
        participants_result = [
            p
            for p in participants_result
            if str(p.get("account_id")) == str(account_id)
        ]
    elif account_id and score_entry_mode == "scattered":
        # Keep all participants visible on round/scorecard views.
        # Score entry restrictions for "scattered" are enforced in add_scores.
        pass

    round_data["participants"] = participants_result
    round_data["player_count"] = (
        len(participants_result) if participants_result else 0
    )

    scorecard_id = round_data.get("scorecard_id")
    if scorecard_id:
        try:
            scorecard_result = await round_service.get_round_scorecard(
                str(round_id), account_id=account_id
            )
            round_data["scorecard"] = scorecard_result
        except Exception:
            pass

    return Ok(data=serialize_response(_scrub_other_players(round_data, current_user)))


@round.get("/{round_id}/scores/")
async def get_round_with_scores(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a round with all participants and their scores.
    """
    round_service = RoundManager(db)

    result = await round_service.get_round_with_scores(round_id)
    viewer = serialize_request(getattr(request.state, "current_user", None) or {})

    return Ok(data=serialize_response(_scrub_other_players(result, viewer)))


def _public_follow_view(round_data: dict) -> dict:
    """
    Trims a `get_round_with_scores` payload down to what's safe to hand to an
    unauthenticated spectator via the "Follow my round" link. The full payload
    nests each score with a full account record (including email) and carries
    `round_settings` (which can hold fee/pricing data) — none of that belongs
    in a response reachable by anyone who has the link, not just the round's
    own players.
    """
    holes = (round_data.get("scorecard") or {}).get("holes") or []
    participants = []
    for p in round_data.get("participants") or []:
        participants.append(
            {
                "name": p.get("name"),
                "position": p.get("position"),
                "position_display": p.get("position_display"),
                "thru": p.get("thru"),
                "thru_display": p.get("thru_display"),
                "total_strokes": p.get("total_strokes"),
                "score_to_par": p.get("score_to_par"),
                "today_gross": p.get("today_gross"),
                "today_to_par": p.get("today_to_par"),
                "stableford_total": p.get("stableford_total"),
                "scores": [
                    {
                        "hole_number": s.get("hole_number"),
                        "strokes": s.get("strokes"),
                        "stableford_points": s.get("stableford_points"),
                    }
                    for s in p.get("scores") or []
                ],
            }
        )
    return {
        "id": round_data.get("id"),
        "name": round_data.get("name"),
        "type": round_data.get("type"),
        "hole_type": round_data.get("hole_type"),
        "hole_count": round_data.get("hole_count"),
        "start_date": round_data.get("start_date"),
        "is_complete": round_data.get("is_complete"),
        "scoring_mode": round_data.get("scoring_mode"),
        "scoring_format": round_data.get("scoring_format") or "stroke",
        "scorecard": {
            "holes": [
                {"hole_number": h.get("hole_number"), "par": h.get("par")}
                for h in holes
            ]
        },
        "participants": participants,
    }


def wants_html(request: Request) -> bool:
    """A browser opening the link (or a chat app building a preview) asks
    for HTML; the page's own data fetch and API clients ask for JSON / */*."""
    return "text/html" in (request.headers.get("accept") or "").lower()


@round.get("/{round_id}/follow/")
async def follow_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Public, read-only leaderboard view for spectators following a round via
    its share link — no auth. The round's own UUID is the link's secret (it's
    unguessable), mirroring how tournament scoreboards are already public by
    ID in this API. See `_public_follow_view` for why this isn't just
    `get_round_with_scores`'s raw payload.
    """
    # The share link is this same URL: production nginx only forwards /api
    # and /ws to the API (everything else goes to the web app), so the
    # API-root /follow/{id}/ page was unreachable from a shared link.
    if wants_html(request):
        return HTMLResponse(render_follow_page(str(round_id)))
    round_service = RoundManager(db)
    result = await round_service.get_round_with_scores(round_id)
    return Ok(data=serialize_response(_public_follow_view(result)))


def _public_player_card(card: dict, player_id: Optional[str]) -> Optional[dict]:
    """One player's scorecard for the public share page: names, handicaps and
    scores only (no email, phone or account ids). `player_id` picks the
    player from the shared link; without it, the first player."""
    participants = card.get("participants") or []
    chosen = next((p for p in participants if str(p.get("account_id")) == str(player_id)), None) if player_id else None
    chosen = chosen or (participants[0] if participants else None)
    if not chosen:
        return None
    name = (chosen.get("name") or " ".join(x for x in (chosen.get("first_name"), chosen.get("last_name")) if x)).strip()
    return {
        "competition": card.get("competition"),
        "date": card.get("date"),
        "hole_type": card.get("hole_type"),
        "scoring_format": card.get("scoring_format") or "stroke",
        "course_rating": card.get("course_rating"),
        "slope_rating": card.get("slope_rating"),
        "holes": [
            {"hole_number": h.get("hole_number"), "par": h.get("par"), "stroke_index": h.get("stroke_index")}
            for h in card.get("holes") or []
        ],
        "player": {
            "name": name or "Player",
            "avatar_url": chosen.get("profile_image_url") or chosen.get("avatar_url"),
            "handicap": chosen.get("handicap"),
            "playing_hcp": chosen.get("playing_hcp"),
            "tee_box_name": chosen.get("tee_box_name"),
            "gross": chosen.get("gross"),
            "net": chosen.get("net"),
            "stableford_total": chosen.get("stableford_total"),
            "scores": [
                {
                    "hole_number": s.get("hole_number"),
                    "strokes": s.get("strokes"),
                    "net": s.get("net"),
                    "stableford_points": s.get("stableford_points"),
                }
                for s in chosen.get("scores") or []
            ],
        },
    }


@round.get("/{round_id}/follow/scorecard/")
async def follow_round_scorecard(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Public scorecard for one player, for the share page and its preview
    image. Same public-by-round-id model as the follow board."""
    card = await RoundManager(db).get_round_scorecard(str(round_id))
    result = _public_player_card(card or {}, request.query_params.get("player"))
    if not result:
        from oguild.response import Error

        raise Error("Scorecard not found", 404)
    return Ok(data=serialize_response(result))


@round.get("/{round_id}/scorecard/")
async def get_round_scorecard(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get round scorecard formatted like physical scorecard.
    Returns scorecard with holes, participants, and their scores structured for scorecard display.
    Filters participants based on score_entry_mode:
    - "self_only": Only return the requesting user's participant data
    - "scattered": Return all participants except the requesting user
    - "anyone": Return all participants (default)
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    result = await round_service.get_round_scorecard(
        str(round_id), account_id=account_id
    )

    return Ok(data=serialize_response(result))


@round.get("/{round_id}/scorecard/export/")
async def export_round_scorecard(
    round_id: Union[str, int],
    request: Request,
    format: str = Query(default="csv"),
    db: Database = Depends(get_db),
):
    """
    Export round scorecard in csv/xlsx/pdf.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    exported = await round_service.export_round_scorecard(
        str(round_id),
        export_format=str(format),
        account_id=account_id,
    )
    return Response(
        content=exported["content"],
        media_type=exported["content_type"],
        headers={
            "Content-Disposition": f'attachment; filename="{exported["filename"]}"'
        },
    )


@round.post("/{round_id}/participants/", status_code=status.HTTP_201_CREATED)
async def add_participant(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add participants to a round.
    """
    round_service = RoundManager(db)

    payload = serialize_request(await request.json())
    participants = payload.get("participants", [])

    if not isinstance(participants, list):
        raise Error("participants must be an array", 400)

    if not participants:
        raise Error("participants array cannot be empty", 400)

    await _authorize(round_service, request, round_id, "add_participants")

    result = await round_service.add_participants(
        round_id=round_id, participants=participants
    )

    return Ok(
        message=f"{len(result)} participant(s) added successfully",
        data=serialize_response(result),
    )


@round.put("/{round_id}/participants/{account_id}/settings/")
async def update_participant_settings(
    round_id: Union[str, int],
    account_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update participant settings (tee_box_id, starting_hole) for a round participant.
    """
    round_service = RoundManager(db)
    await _authorize(
        round_service, request, round_id, "participant_settings", account_id
    )
    payload = serialize_request(await request.json())

    result = await round_service.update_participant_settings(
        round_id=str(round_id),
        account_id=str(account_id),
        tee_box_id=payload.get("tee_box_id"),
        starting_hole=payload.get("starting_hole"),
    )

    return Ok(
        message="Participant settings updated successfully",
        data=serialize_response(result),
    )


@round.delete("/{round_id}/participants/{account_id}/")
async def remove_participant(
    round_id: Union[str, int],
    account_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Remove a participant from a round and optionally clean up their scores.
    """
    round_service = RoundManager(db)
    await _authorize(
        round_service, request, round_id, "remove_participant", account_id
    )

    result = await round_service.remove_participant(
        round_id=str(round_id), account_id=str(account_id)
    )

    return Ok(
        message="Participant removed successfully",
        data=serialize_response(result),
    )


@round.get("/{round_id}/participants/")
async def get_participants(
    round_id: Union[str, int],
    request: Request,
    role: str = Query(default="player"),
    roles: Optional[str] = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Get all participants for a round.
    """
    round_service = RoundManager(db)

    parsed_roles: Optional[List[str]] = None
    if roles:
        role_values = [r.strip().lower() for r in str(roles).split(",") if r.strip()]
        if "all" not in role_values:
            parsed_roles = role_values or ["player"]
    else:
        role_value = str(role or "player").strip().lower()
        if role_value != "all":
            parsed_roles = [role_value]

    current_user = serialize_request(getattr(request.state, "current_user", {}))

    participants = await round_service.get_round_participants(
        str(round_id),
        roles=parsed_roles,
        requester_account_id=current_user.get("sub"),
        requester_account_type=current_user.get("account_type"),
    )
    return Ok(
        data=serialize_response(_scrub_other_players(participants or [], current_user)),
        meta=serialize_response({"total": len(participants or [])}),
    )


@round.get("/{round_id}/starter/participants/")
async def get_starter_participants(
    round_id: Union[str, int],
    request: Request,
    identifier: Optional[str] = Query(default=None),
    starting_hole: Optional[int] = Query(default=None),
    validated: Optional[bool] = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Starter/admin lookup for round participants by ID and starting hole.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'starter', VIEW, allow=('starter',))

    round_service = RoundManager(db)
    participants = await round_service.get_starter_participants(
        round_id=str(round_id),
        identifier=identifier,
        starting_hole=starting_hole,
        validated=validated,
    )
    return OkList(
        data=serialize_response(participants),
        meta=serialize_response({"total": len(participants)}),
    )


@round.post("/{round_id}/starter/participants/{account_id}/validate/")
async def validate_starter_participant(
    round_id: Union[str, int],
    account_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Mark a round participant as starter-validated at the assigned hole.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'starter', MANAGE, allow=('starter',))

    payload = serialize_request(await request.json())
    round_service = RoundManager(db)
    result = await round_service.validate_starter_participant(
        round_id=str(round_id),
        account_id=str(account_id),
        validated_by=str(current_user.get("sub")),
        starting_hole=payload.get("starting_hole"),
        notes=payload.get("notes"),
    )
    return Ok(
        message="Participant validated successfully",
        data=serialize_response(result),
    )


@round.post("/{round_id}/scores/", status_code=status.HTTP_201_CREATED)
async def add_score(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Add or update score(s) for a hole.
    Participants can enter scores for other participants (but not themselves).
    Admins can enter scores for anyone (even non-participants).
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    entered_by = current_user.get("sub")
    account_type = current_user.get("account_type")

    if not entered_by:
        raise Error("User authentication required", 401)

    payload = serialize_request(await request.json())

    scores = payload.get("scores")

    result = await round_service.add_scores(
        round_id=round_id,
        scores=scores,
        entered_by=entered_by,
        # Marshals find and score arbitrary rounds by code (see marshal/index.tsx)
        # rather than being designated as a round's `recorder` — they need the
        # same "score anyone, even non-participants" bypass admins get, same
        # course-wide privilege already granted on get_rounds (scope=all) and
        # get_round_with_scores.
        is_admin=(account_type in ("admin", "staff", "dev", "marshal")),
    )
    message = f"{len(result)} score(s) saved successfully"

    return Ok(message=message, data=serialize_response(result))


@round.delete("/{round_id}/scores/{account_id}/{hole_number}/")
async def delete_score(
    round_id: Union[str, int],
    account_id: Union[str, int],
    hole_number: int,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete a specific score for a participant on a hole in a round.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    deleted_by = current_user.get("sub")
    account_type = current_user.get("account_type")

    if not deleted_by:
        raise Error("User authentication required", 401)

    result = await round_service.delete_score(
        round_id=str(round_id),
        account_id=str(account_id),
        hole_number=int(hole_number),
        deleted_by=str(deleted_by),
        is_admin=(account_type in ("admin", "staff", "dev", "marshal")),
    )
    return Ok(message="Score deleted successfully", data=serialize_response(result))


@round.get("/{round_id}/score-events/")
async def get_round_score_events(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    round_service = RoundManager(db)
    params = serialize_request(dict(request.query_params))
    since_seq = int(params.get("since_seq", 0) or 0)
    limit = int(params.get("limit", 200) or 200)
    result = await round_service.get_round_score_events(
        round_id=str(round_id), since_seq=since_seq, limit=limit
    )
    return Ok(data=serialize_response(result))


@round.get("/{round_id}/scores/{account_id}/")
async def get_participant_scores(
    round_id: Union[str, int],
    account_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get all scores for a specific participant in a round.
    """
    round_service = RoundManager(db)

    result = await round_service.get_participant_scores(
        round_id=round_id, account_id=account_id
    )

    return Ok(data=serialize_response(result))


@round.post("/{round_id}/join/")
async def join_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """Join the round your tee-time flight is playing."""
    current_user = serialize_request(request.state.current_user)
    result = await RoundManager(db).join_round(str(round_id), current_user.get("sub"))
    return Ok(message="Joined the round", data=serialize_response(result))


@round.post("/{round_id}/accept/")
async def accept_invitation(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Accept a round invitation.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)

    account_id = current_user.get("sub")

    result = await round_service.accept_invitation(
        round_id=round_id, account_id=account_id
    )

    return Ok(message="Invitation accepted", data=serialize_response(result))


@round.post("/{round_id}/decline/")
async def decline_invitation(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Decline a round invitation.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)

    account_id = current_user.get("sub")

    result = await round_service.decline_invitation(
        round_id=round_id, account_id=account_id
    )

    return Ok(message="Invitation declined", data=serialize_response(result))


@round.post("/{round_id}/participants/{account_id}/withdraw/")
async def withdraw_participant(
    round_id: Union[str, int],
    account_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Mark a participant "withdrawn" mid-round — they're no longer required to
    have a score on remaining holes, but whatever they already scored stays.
    Callable by the participant themself, any other active participant of
    the same round (the "recorder" spotting someone who isn't around), or
    staff/admin.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)

    result = await round_service.withdraw_participant(
        round_id=round_id,
        account_id=account_id,
        requested_by=current_user.get("sub"),
        is_admin=auth.is_admin_or_staff(current_user),
    )

    return Ok(message="Player removed from round", data=serialize_response(result))


@round.post("/{round_id}/complete/")
async def complete_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Mark a round as complete.
    """
    round_service = RoundManager(db)
    await _authorize(round_service, request, round_id, "complete")

    result = await round_service.complete_round(round_id)

    return Ok(
        message="Round marked as complete", data=serialize_response(result)
    )


@round.post("/{round_id}/reset/")
async def reset_round(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Reset a round - clears all scores and resets round completion status.
    """
    round_service = RoundManager(db)
    await _authorize(round_service, request, round_id, "reset")
    current_user = serialize_request(request.state.current_user)

    result = await round_service.reset_round(
        round_id=str(round_id),
        is_staff=current_user.get("account_type") in ("admin", "staff", "dev", "marshal"),
    )

    return Ok(
        message="Round reset successfully", data=serialize_response(result)
    )


@round.post("/{round_id}/invite-guest/", status_code=status.HTTP_201_CREATED)
async def invite_guest(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Invite a guest to a round by email. Generates a 6-character alphanumeric invitation code
    that expires after 7 days. Only sends email to new guests (not existing accounts).

    The green fee isn't something the inviting player gets to set — it's the
    club's own configured rate, resolved here from payment settings rather
    than trusted from the request body. (Per-account overrides and any
    staleness are re-resolved against `resolve_guest_green_fee_amount` at
    acceptance/payment time anyway, so a plain default here is sufficient.)
    """
    round_service = RoundManager(db)
    payload = serialize_request(await request.json())

    email = payload.get("email")

    if not email:
        raise Error("Email is required", 400)

    await _authorize(round_service, request, round_id, "invite_guest")

    payment_settings = await settings_service.get_payment_settings()
    green_fee_amount = float(payment_settings.get("green_fee_amount") or 0)

    if green_fee_amount <= 0:
        raise Error("No green fee is configured for guest invites", 500)

    result = await round_service.invite_guest_to_round(
        round_id=str(round_id),
        email=email,
        green_fee_amount=float(green_fee_amount),
    )

    return Ok(
        message="Guest invitation sent successfully",
        data=serialize_response(result),
    )


@round.get("/{round_id}/guest-payment/")
async def get_guest_payment(
    round_id: Union[str, int],
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get guest payment status and QR code, or initialize payment if not paid.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")
    query_params = serialize_request(dict(request.query_params))
    provider = query_params.get("provider", "paystack")

    if not account_id:
        raise Error("Authentication required", 401)

    is_active_member = await round_service.is_account_active_member_for_round(
        account_id, str(round_id)
    )
    if is_active_member:
        participant_result = await round_service.get_data(
            "round_participants",
            filters={"round_id": str(round_id), "account_id": account_id},
        )
        participant_data = None
        if isinstance(participant_result, dict) and "data" in participant_result:
            if participant_result["data"]:
                participant_data = participant_result["data"][0]
        elif isinstance(participant_result, dict):
            participant_data = participant_result

        if participant_data and participant_data.get("status") == "invited":
            await round_service.accept_invitation(str(round_id), account_id)

        return Ok(
            data=serialize_response(
                {
                    "payment_required": False,
                    "payment_status": "not_required",
                    "green_fee_amount": 0,
                    "reason": "active_membership",
                }
            )
        )

    participant = await round_service.get_data(
        "round_participants",
        filters={"round_id": str(round_id), "account_id": account_id},
    )

    participant_data = None
    if participant:
        if isinstance(participant, dict) and "data" in participant:
            if participant["data"] and len(participant["data"]) > 0:
                participant_data = participant["data"][0]
        else:
            participant_data = participant

    effective_green_fee = await round_service.resolve_guest_green_fee_amount(
        round_id=str(round_id),
        account_id=account_id,
        participant=participant_data,
    )

    if participant_data and participant_data.get("green_fee_amount") is not None:
        try:
            green_fee_amount = float(participant_data.get("green_fee_amount") or 0)
        except (TypeError, ValueError):
            green_fee_amount = 0

        if float(green_fee_amount or 0) != float(effective_green_fee):
            green_fee_amount = float(effective_green_fee)
            participant_data["green_fee_amount"] = green_fee_amount
            try:
                await round_service.update_participant(
                    str(round_id),
                    account_id,
                    {"green_fee_amount": green_fee_amount},
                )
            except Exception:
                pass

        if green_fee_amount <= 0:
            if participant_data.get("status") == "invited":
                await round_service.accept_invitation(str(round_id), account_id)
            return Ok(
                data=serialize_response(
                    {
                        "payment_required": False,
                        "payment_status": "not_required",
                        "green_fee_amount": 0,
                        "reason": "green_fee_not_required",
                    }
                )
            )

    if participant_data and participant_data.get("payment_id"):
        payment_id = participant_data.get("payment_id")
        payment = await round_service.get_data(
            "payments", filters={"id": payment_id}
        )

        if isinstance(payment, dict) and "data" in payment:
            if not payment["data"] or len(payment["data"]) == 0:
                payment_data = None
            else:
                payment_data = payment["data"][0]
        else:
            payment_data = payment

        if payment_data:
            return Ok(
                data=serialize_response(
                    {
                        "payment_id": payment_id,
                        "payment_status": payment_data.get("status"),
                        "payment_reference": payment_data.get("reference"),
                        "qr_code": participant_data.get("qr_code")
                        or payment_data.get("qr_code"),
                        "green_fee_amount": participant_data.get(
                            "green_fee_amount"
                        ),
                    }
                )
            )

    # Check for pending payment for this round and account
    pending_payment = await round_service.get_pending_payment(str(round_id), account_id)

    if pending_payment:
        return Ok(
            data=serialize_response(
                    {
                        "payment_id": str(pending_payment["id"]),
                        "payment_status": pending_payment.get("status"),
                        "payment_reference": pending_payment.get("reference"),
                        "qr_code": pending_payment.get("qr_code"),
                        "green_fee_amount": float(
                            pending_payment.get("amount", 0)
                        ),
                    }
                )
            )

    # If no payment exists, initialize payment
    # This will get green_fee_amount from verification_tokens
    payment_response = await round_service.initialize_guest_payment(
        round_id=str(round_id),
        account_id=account_id,
        provider=provider,
    )

    # Get green_fee_amount from payment metadata or response
    green_fee_amount = payment_response.get("amount") or payment_response.get(
        "green_fee_amount"
    )

    return Ok(
        data=serialize_response(
            {
                "payment_initialized": True,
                "payment": payment_response,
                "green_fee_amount": green_fee_amount,
            }
        )
    )


@round.post("/guest-payments/{payment_id}/confirm/")
async def confirm_guest_payment(
    payment_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Confirm a green-fee payment by direct payment ID path. Only the
    paying account (or admin/staff) may confirm, and the payment is always
    verified with the provider first.
    """
    round_service = RoundManager(db)
    current_user = serialize_request(request.state.current_user)
    if not current_user.get("sub"):
        raise Error("Authentication required", 401)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}

    result = await round_service.confirm_guest_payment(
        payment_id=payment_id,
        provider=payload.get("provider", "paystack"),
        receipt_data=payload.get("receipt_data"),
        expected_bundle_id=payload.get("expected_bundle_id"),
        expected_product_id=payload.get("expected_product_id"),
        requester_account_id=current_user.get("sub"),
        is_staff=auth.is_admin_or_staff(current_user),
    )

    return Ok(data=serialize_response(result))


@round.get("/{round_id}/settings/")
async def get_round_settings(
    round_id: Union[str, int],
    db: Database = Depends(get_db),
):
    """
    Get round settings for a specific round.
    Returns the settings JSONB object stored on the round.
    """
    round_service = RoundManager(db)

    result = await round_service.get_round_settings(str(round_id))

    return Ok(data=serialize_response(result))
