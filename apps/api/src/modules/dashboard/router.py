from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .manager import DashboardManager

dashboard = APIRouter()


@dashboard.get("/overview/")
async def get_dashboard_overview(
    request: Request, db: Database = Depends(get_db)
):
    """
    Return aggregated analytics data for the dashboard UI.
    Optional query parameters:
      - paymentDays
      - paymentLimit
      - revenueMonths
      - performanceLimit
      - handicapLimit
      - teeTimeLimit
      - membershipLimit
      - tournamentLimit
      - roundLimit
      - leaderboardTop
      - leaderboardLimit
      - leaderboardRoundId
      - leaderboardTournamentId
      - roundScoresRoundId (or roundId) for including round scorecards
      - filter / filters (comma separated section list e.g. filter=payments,rounds)
    """

    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'dashboard', VIEW)

    dashboard_service = DashboardManager(db)

    query_params = dict(request.query_params)
    serialized_params = serialize_request(query_params)

    data = await dashboard_service.get_dashboard_data(serialized_params)

    return Ok(data=serialize_response(data))


@dashboard.get("/app-usage/")
async def get_app_usage(request: Request, db: Database = Depends(get_db)):
    """Who uses the mobile app. Optional `days` (7–365, default 30) for the daily chart."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'dashboard', VIEW)
    data = await DashboardManager(db).get_app_usage(serialize_request(dict(request.query_params)))
    return Ok(data=serialize_response(data))


@dashboard.get("/app-usage/export/")
async def export_app_usage(request: Request, db: Database = Depends(get_db)):
    """App statistics download: `format` xlsx (default) or pdf, `days` as for /app-usage/."""
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'dashboard', VIEW)
    exported = await DashboardManager(db).export_app_usage(serialize_request(dict(request.query_params)))
    return Response(
        content=exported["content"],
        media_type=exported["content_type"],
        headers={"Content-Disposition": f'attachment; filename="{exported["filename"]}"'},
    )


async def _is_round_participant(db: Database, round_id: str, account_id: str) -> bool:
    if not account_id:
        return False
    rows = await db.select(
        """
        SELECT 1 FROM round_participants
        WHERE round_id::text = $1 AND account_id::text = $2
        LIMIT 1
        """,
        (str(round_id), str(account_id)),
    )
    return bool(rows)


@dashboard.get("/rounds/{round_id}/standings/")
async def get_round_standings(
    round_id: str,
    request: Request,
    role: str = Query(default="player"),
    roles: str | None = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Return full round standings (scores + participants) for the given round.
    Admin/staff, marshals, or a participant of that round.
    """

    current_user = serialize_request(request.state.current_user) or {}
    # Marshals oversee rounds they don't play in, so they need standings too.
    is_marshal = str(current_user.get("account_type") or "").lower() == "marshal"
    if not auth.is_admin_or_staff(current_user) and not is_marshal and not await _is_round_participant(
        db, round_id, str(current_user.get("sub") or "")
    ):
        raise Error("Only staff, marshals or participants of this round can view its standings", 403)

    dashboard_service = DashboardManager(db)
    parsed_roles: list[str] | None = None
    if roles:
        role_values = [r.strip().lower() for r in str(roles).split(",") if r.strip()]
        if "all" not in role_values:
            parsed_roles = role_values or ["player"]
    else:
        role_value = str(role or "player").strip().lower()
        if role_value != "all":
            parsed_roles = [role_value]

    data = await dashboard_service.get_round_scores(round_id, roles=parsed_roles)

    return Ok(data=data)
