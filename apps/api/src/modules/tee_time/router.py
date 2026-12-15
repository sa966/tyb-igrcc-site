import json
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from oguild.response import Error, Ok
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src import Database, get_db
from src.core import rate_limit
from src.core.auth import auth
from src.utils.response import OkList
from src.utils.sanitizer import get_local_datetime
from src.utils.serializer import serialize_request, serialize_response
from src.services.payment import Payment
from src.services.settings_service import WEEKDAY_SETTINGS_KEYS, settings_service
from src.core.access import MANAGE, VIEW, has_access, require_access, require_admin

from .manager import TeeTimeManager

# Roles that work other golfers' bookings (the role's permissions, not account type).
BOOKING_DESK = ("tee_times", "starter", "accounts")


# Enough for a week of tee sheets in one response.
TEE_TIMES_DEFAULT_PAGE_SIZE = 600
TEE_TIMES_MAX_PAGE_SIZE = 1000

tee_time = APIRouter()


def _extract_row(result):
    if not result:
        return None
    if isinstance(result, dict) and "data" in result:
        rows = result.get("data") or []
        return rows[0] if rows else None
    if isinstance(result, list):
        return result[0] if result else None
    return result if isinstance(result, dict) else None


def _same_account(a, b) -> bool:
    """True when two account ids refer to the same account. Ids read from the
    database come back as UUID objects while a token's 'sub' is a string, and
    a UUID never equals its own string form in Python -- so compare as text,
    which is why an owner's own cancel/pay/QR request must not 403."""
    return a is not None and b is not None and str(a) == str(b)


def _is_not_found_error(exc: Exception) -> bool:
    # "Not found" (404) and a non-UUID id (400 "Invalid ID format") both mean
    # "no such row by this id", so a by-reference fallback lookup can run
    # instead of the lookup hard-failing (e.g. confirm-payment by reference).
    if not isinstance(exc, HTTPException):
        return False
    if exc.status_code == 404:
        return True
    return exc.status_code == 400 and "Invalid ID format" in str(getattr(exc, "detail", ""))


async def _get_row_or_none(manager: TeeTimeManager, table: str, filters: dict):
    try:
        return _extract_row(await manager.get_data(table, filters=filters))
    except Exception as exc:
        if _is_not_found_error(exc):
            return None
        raise


def _to_tee_time_slot(item: dict) -> dict:
    """Map a raw `tee_times` row onto the app's `TeeTimeSlot` wire shape."""
    tee_date = item.get("tee_date")
    date_value = tee_date.isoformat() if isinstance(tee_date, (date, datetime)) else str(tee_date or "")
    tee_time = item.get("tee_time")
    if isinstance(tee_time, time):
        start_time = tee_time.strftime("%H:%M:%S")
    else:
        start_time = str(tee_time or "")
    return {
        "id": item.get("id"),
        "date": date_value,
        "start_time": start_time,
        "time_slot": item.get("time_slot"),
        "name": item.get("name"),
        "duration_minutes": item.get("duration_minutes"),
        "capacity": item.get("max_players"),
        "booked": item.get("current_players"),
        "price": item.get("final_price"),
        "member_base_price": item.get("member_base_price"),
        "non_member_base_price": item.get("non_member_base_price"),
        "is_available": bool(item.get("is_available")),
        "women_only": bool(item.get("women_only")),
        "band_label": item.get("band_label") or None,
    }


def _is_open_tee_date(tee_date, day_pricing: dict) -> bool:
    if isinstance(tee_date, datetime):
        tee_date = tee_date.date()
    elif isinstance(tee_date, str):
        try:
            tee_date = date.fromisoformat(tee_date[:10])
        except ValueError:
            return True
    if not isinstance(tee_date, date):
        return True
    return bool(day_pricing[WEEKDAY_SETTINGS_KEYS[tee_date.weekday()]]["is_open"])


async def _closed_pg_dows() -> list:
    """Postgres DOW numbers (0=Sunday..6=Saturday) of closed weekdays."""
    day_pricing = await settings_service.get_tee_time_day_pricing()
    closed = []
    for python_weekday, key in enumerate(WEEKDAY_SETTINGS_KEYS):
        if not bool((day_pricing.get(key) or {}).get("is_open", True)):
            closed.append((python_weekday + 1) % 7)
    return closed


@tee_time.get("/")
async def get_tee_times(
    request: Request,
    db: Database = Depends(get_db),
):
    tee_time_manager = TeeTimeManager(db)

    filters = {}

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    start_date = query_params.get("start_date") or date.today().isoformat()
    query_params["start_date"] = start_date
    if (
        not query_params.get("start_time")
        and start_date == date.today().isoformat()
    ):
        local_now = get_local_datetime()
        query_params["start_time"] = local_now.strftime("%H:%M:%S")
    for key, value in query_params.items():
        if key not in filters:
            # Handle boolean conversion for specific fields
            if key in ["isAvailable", "is_available", "is_active", "is_public", "is_booked"]:
                target_key = "is_available" if key == "isAvailable" else key
                if str(value).lower() in ("true", "1", "yes", "on"):
                    filters[target_key] = True
                elif str(value).lower() in ("false", "0", "no", "off"):
                    filters[target_key] = False
            else:
                filters[key] = value

    account_id = None
    is_member = False
    is_staff = False
    try:
        current_user = serialize_request(request.state.current_user)
        account_id = current_user.get("sub")
        is_staff = has_access(current_user, ["tee_times", "starter"], VIEW)
        if account_id:
            is_member = await tee_time_manager.is_member(account_id)
    except (AttributeError, KeyError):
        pass

    # Golfers never see tee times on a day the course is closed (set in admin
    # tee-time settings), including ones generated before the day was
    # closed. Staff still see them so they can tidy up. Filtered in SQL so
    # pages and totals only count open days.
    for internal_filter in ("_exclude_dows", "_schedule_status", "_schedule_search", "_schedule_course_closed"):
        filters.pop(internal_filter, None)
    if not is_staff:
        filters["_exclude_dows"] = await _closed_pg_dows()

    # A day's sheet is ~73 tee times (05:30-17:30 every 10 min). The app asks
    # for a day without a page size, and the generic default of 50 cut the
    # list off at ~13:40, so later afternoon and all evening tee times never
    # showed. Without a page size, return the whole range (capped).
    if not filters.get("page_size"):
        filters["page_size"] = TEE_TIMES_DEFAULT_PAGE_SIZE
    else:
        filters["page_size"] = min(int(filters["page_size"]), TEE_TIMES_MAX_PAGE_SIZE)

    # Free lapsed unpaid holds first so their slots show as available.
    await tee_time_manager.release_lapsed_holds_soon()
    result = await tee_time_manager.get_data("tee_times", filters=filters)

    tee_times_data = result.get("data", [])
    for tee_time_item in tee_times_data:
        member_base_price_raw = tee_time_item.get("member_base_price", 0)
        non_member_base_price_raw = tee_time_item.get(
            "non_member_base_price", 0
        )
        discount_percentage_raw = tee_time_item.get("discount_percentage", 0)

        member_base_price = (
            Decimal(str(member_base_price_raw))
            if member_base_price_raw
            else Decimal("0")
        )
        non_member_base_price = (
            Decimal(str(non_member_base_price_raw))
            if non_member_base_price_raw
            else Decimal("0")
        )
        discount_percentage = (
            Decimal(str(discount_percentage_raw))
            if discount_percentage_raw
            else Decimal("0")
        )

        base_price = member_base_price if is_member else non_member_base_price
        final_price = (
            base_price * (1 - discount_percentage / 100)
            if base_price > 0
            else Decimal("0")
        )

        tee_time_item.pop("base_price", None)

        tee_time_item["base_price"] = (
            float(base_price) if base_price > 0 else None
        )
        tee_time_item["final_price"] = (
            float(final_price) if final_price > 0 else None
        )
        tee_time_item["member_base_price"] = (
            float(member_base_price) if member_base_price > 0 else None
        )
        tee_time_item["non_member_base_price"] = (
            float(non_member_base_price) if non_member_base_price > 0 else None
        )

    tee_times_data = [_to_tee_time_slot(item) for item in tee_times_data]

    return OkList(
        data=serialize_response(tee_times_data),
        meta=serialize_response(result.get("meta", {})),
    )


class ScheduleTeeTimeInput(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    tee_date: date
    tee_time: time
    duration_minutes: int = Field(default=15, gt=0)
    max_players: int = Field(default=4, gt=0)
    member_base_price: Decimal = Field(ge=0, max_digits=8, decimal_places=2)
    non_member_base_price: Decimal = Field(ge=0, max_digits=8, decimal_places=2)
    discount_percentage: Optional[Decimal] = Field(default=None, ge=0, le=100, decimal_places=2)
    final_price: Optional[Decimal] = Field(default=None, ge=0, max_digits=8, decimal_places=2)
    time_slot: Optional[Literal["morning", "afternoon", "evening"]] = None
    is_available: bool = True
    notes: Optional[str] = None
    women_only: bool = False
    band_label: Optional[str] = Field(default=None, max_length=60)


@tee_time.get("/schedule/")
async def get_tee_sheet(
    request: Request,
    on: date,
    status: Literal["all", "open", "booked", "closed"] = "all",
    time_slot: Optional[Literal["morning", "afternoon", "evening"]] = None,
    q: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Database = Depends(get_db),
):
    require_access(serialize_request(request.state.current_user), "tee_times", VIEW)
    manager = TeeTimeManager(db)
    await manager.release_lapsed_holds_soon()
    course_closed = not _is_open_tee_date(on, await settings_service.get_tee_time_day_pricing())
    filters = {
        "start_date": on.isoformat(), "end_date": on.isoformat(),
        "page": page, "page_size": page_size,
        "_schedule_status": status, "_schedule_search": q.strip(),
        "_schedule_course_closed": course_closed,
    }
    if time_slot:
        filters["time_slot"] = time_slot
    result = await manager.get_data("tee_times", filters=filters, enrich=False)
    records = [
        {
            **_to_tee_time_slot(row),
            "member_base_price": row.get("member_base_price") or 0,
            "non_member_base_price": row.get("non_member_base_price") or 0,
            "is_cancelled": bool(row.get("is_cancelled")),
            "course_closed": course_closed,
            "discount_percentage": row.get("discount_percentage"),
            "notes": row.get("notes"),
        }
        for row in result.get("data", [])
    ]
    return OkList(data=serialize_response(records), meta=serialize_response(result.get("meta", {})))


@tee_time.post("/schedule/", status_code=status.HTTP_201_CREATED)
async def create_schedule_slot(
    request: Request,
    payload: ScheduleTeeTimeInput,
    db: Database = Depends(get_db),
):
    require_access(serialize_request(request.state.current_user), "tee_times", MANAGE)
    manager = TeeTimeManager(db)
    values = payload.model_dump(exclude_none=True)
    if not values.get("time_slot"):
        values["time_slot"] = manager.service._derive_time_slot(payload.tee_time)
    result = await manager.create_data("tee_times", values, on_conflict=True)
    row = _extract_row(result)
    if not row:
        raise Error("A tee time already exists at this date and time", 409)
    return Ok(data=serialize_response(row))


@tee_time.get("/public/availability/")
async def public_tee_availability(request: Request, db: Database = Depends(get_db)):
    """Public, read-only tee-sheet availability for the marketing website.
    No auth, no PII -- just open/taken times. ?date=YYYY-MM-DD for one day,
    otherwise a summary of today + the next open time."""
    tee_time_manager = TeeTimeManager(db)
    date_str = dict(request.query_params).get("date")
    result = await tee_time_manager.service.public_availability(date_str)
    if result is None:
        raise Error("Invalid date", 400)
    return Ok(data=serialize_response(result))


@tee_time.post("/generate/", status_code=status.HTTP_201_CREATED)
async def generate_tee_times(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Generate tee times based on provided parameters.
    Restricted to admin/staff users.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tee_times', MANAGE)

    tee_time_manager = TeeTimeManager(db)

    payload = serialize_request(await request.json())

    result = await tee_time_manager.generate_tee_times(payload)

    return Ok(data=serialize_response(result))


@tee_time.post("/cleanup-expired/")
async def cleanup_expired_bookings(
    db: Database = Depends(get_db),
    request: Request = None,
):
    """
    Clean up expired bookings that haven't completed payment.
    Restricted to admin/staff users.
    """
    # Note: access control might be needed if exposed publicly, 
    # but often this is hit by cron/system. 
    # If hit by user, safer to restrict.
    # Assuming this might be called by an authenticated cron job context or admin.
    
    tee_time_manager = TeeTimeManager(db)
    if request is not None:
        current_user = serialize_request(request.state.current_user)
        if isinstance(current_user, dict):
            require_access(current_user, 'tee_times', MANAGE)

    result = await tee_time_manager.cleanup_expired_bookings()

    return Ok(data=serialize_response(result))


@tee_time.put("/sync-pricing/")
async def sync_tee_time_pricing(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Push current settings pricing (per weekday) onto already-generated,
    unbooked, future tee_times rows. Restricted to admin/staff users.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['tee_times', 'settings'], MANAGE)

    tee_time_manager = TeeTimeManager(db)

    result = await tee_time_manager.sync_pricing_to_settings()

    return Ok(data=serialize_response(result))


@tee_time.post("/bulk-pricing/")
async def bulk_update_tee_time_pricing(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Re-price existing tee times by date range + time range (inclusive):
    {start_date, end_date, start_time, end_time, weekdays?, member_price?,
    non_member_price?, women_only?, band_label?, dry_run?}. Updated slots are
    marked manual overrides. Returns {matched, updated, with_bookings,
    dry_run}. Restricted to admin/staff users.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tee_times', MANAGE)
    try:
        payload = serialize_request(await request.json()) or {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        raise Error("Request body must be an object", 400)

    result = await TeeTimeManager(db).bulk_update_pricing(
        payload, actor_id=current_user.get("sub")
    )
    return Ok(data=serialize_response(result))


@tee_time.put("/{tee_time_id}/")
async def update_tee_time(
    tee_time_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update a tee time by deleting and recreating with the same ID in a transaction.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tee_times', MANAGE)

    tee_time_manager = TeeTimeManager(db)

    payload = serialize_request(await request.json())

    result = await tee_time_manager.update_tee_time(
        tee_time_id, payload, actor_id=current_user.get("sub")
    )

    return Ok(data=serialize_response(result))


@tee_time.delete("/{tee_time_id}/")
async def delete_tee_time(
    tee_time_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Delete an unbooked tee time.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tee_times', MANAGE)

    tee_time_manager = TeeTimeManager(db)
    result = await tee_time_manager.delete_tee_time(tee_time_id)
    return Ok(message="Tee time deleted successfully", data=serialize_response(result))


def _split_ids(values) -> list:
    ids = []
    for value in values or []:
        for part in str(value or "").split(","):
            part = part.strip()
            if part and part not in ids:
                ids.append(part)
    return ids


@tee_time.get("/{tee_time_id}/quote/")
async def quote_tee_time(
    tee_time_id: str,
    request: Request,
    players: Optional[int] = Query(default=None),
    players_count: Optional[int] = Query(default=None),
    player_ids: Optional[list[str]] = Query(default=None),
    account_id: Optional[str] = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Price quote for booking this tee time: per-seat breakdown (booker,
    named players by account id, unnamed/guest seats) and the total, computed
    exactly as POST /{id}/book/ will charge it. `player_ids` may repeat or be
    comma-separated (other players beyond the booker).
    """
    current_user = serialize_request(request.state.current_user)
    booker_id = current_user.get("sub")
    if account_id and account_id != booker_id:
        require_access(current_user, ["tee_times", "starter"], MANAGE, allow=("starter",))
        booker_id = account_id

    count = players if players is not None else players_count
    tee_time_manager = TeeTimeManager(db)
    result = await tee_time_manager.quote_tee_time(
        tee_time_id,
        booker_id,
        count or 1,
        [{"account_id": pid} for pid in _split_ids(player_ids)],
    )
    return Ok(data=serialize_response(result))


@tee_time.get("/{tee_time_id}/flight/")
async def get_tee_time_flight(
    tee_time_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """Who is already booked on this tee time (confirmed/paid bookings): each
    player's name and current membership status — so a golfer
    sees the flight they'd be joining before they book."""
    serialize_request(request.state.current_user)  # authenticated members only
    tee_time_manager = TeeTimeManager(db)
    flight = await tee_time_manager.service.get_slot_flight(tee_time_id)
    return OkList(data=serialize_response(flight))


@tee_time.post("/closures/apply/")
async def apply_closure_to_bookings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Apply a club closure to existing bookings: every active booking on the
    affected future tee times is cancelled, paid ones are refunded in full to
    the golfer's wallet, and golfers are notified with the closure reason.

    Body: {"weekday": "monday"} (a weekday already closed in tee-time
    settings; optional start_date/end_date bound it), or
    {"start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD"} (date-range
    closure -- the slots are cancelled too), plus an optional "reason".
    Restricted to admin/staff.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'tee_times', MANAGE)
    try:
        payload = serialize_request(await request.json()) or {}
    except json.JSONDecodeError:
        payload = {}

    tee_time_manager = TeeTimeManager(db)
    result = await tee_time_manager.apply_closure(
        weekday=payload.get("weekday"),
        start_date=payload.get("start_date"),
        end_date=payload.get("end_date"),
        reason=(str(payload.get("reason") or "").strip() or None),
        actor_id=current_user.get("sub"),
    )
    return Ok(
        message=(
            f"Closure applied: {result.get('bookings_cancelled', 0)} booking(s) cancelled, "
            f"{result.get('bookings_refunded', 0)} refunded to wallet"
        ),
        data=serialize_response(result),
    )


@tee_time.post("/{tee_time_id}/book/", status_code=status.HTTP_201_CREATED)
async def book_tee_time(
    tee_time_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Book a tee time with payment processing.
    """
    tee_time_manager = TeeTimeManager(db)

    payload = serialize_request(await request.json())
    current_user = serialize_request(request.state.current_user)
    requested_account_id = payload.get("account_id")
    if (
        requested_account_id
        and requested_account_id != current_user.get("sub")
        and not has_access(current_user, ["tee_times", "starter"], MANAGE)
    ):
        raise Error("Forbidden", 403)
    account_id = requested_account_id or current_user.get("sub")

    # Each attempt holds seats for a few minutes, so cap players (not the
    # desk) per account and per IP: nobody can keep a tee sheet locked.
    if not has_access(current_user, ["tee_times", "starter"], MANAGE):
        await rate_limit.enforce_identifier("book", current_user.get("sub"), 6, 600)
        await rate_limit.enforce_identifier("book_day", current_user.get("sub"), 15, 86400)
        await rate_limit.enforce_identifier("book_ip", request.client.host if request.client else "", 30, 3600)

    # Revenue split is a server decision: golfers can't steer it.
    if not has_access(current_user, "tee_times", MANAGE):
        payload.pop("account_allocations", None)

    payload.update({"account_id": account_id, "tee_time_id": tee_time_id})

    result = await tee_time_manager.book_tee_time(payload)

    return Ok(
        message="Booking created successfully. Please complete payment to confirm your tee time.",
        data=serialize_response(result),
    )


@tee_time.post("/{tee_time_id}/starter/book/", status_code=status.HTTP_201_CREATED)
async def starter_book_tee_time(
    tee_time_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Starter/admin creates a tee-time booking and records manual payment immediately.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'starter', MANAGE, allow=('starter',))

    tee_time_manager = TeeTimeManager(db)
    payload = serialize_request(await request.json())
    result = await tee_time_manager.starter_book_tee_time(
        tee_time_id=str(tee_time_id),
        payload=payload,
        created_by=str(current_user.get("sub")),
    )

    return Ok(
        message="Starter booking created successfully",
        data=serialize_response(result),
    )


@tee_time.get("/bookings/")
async def get_user_bookings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get tee time bookings for the current user or specified account.
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    requested_account_id = query_params.get("account_id")
    if (
        requested_account_id
        and requested_account_id != current_user.get("sub")
        and not has_access(current_user, BOOKING_DESK, VIEW)
    ):
        raise Error("Forbidden", 403)
    account_id = requested_account_id or current_user.get("sub")

    # Map common aliases or convenience filters
    booking_status = query_params.get("status") or query_params.get("booking_status")

    # Date scope for bookings:
    # - upcoming/current: from "now" onward (default)
    # - past: strictly before now
    # - all: no time-scope filter
    booking_time_filter = (
        query_params.get("booking_time_filter")
        or query_params.get("date_filter")
        or query_params.get("scope")
        or ("upcoming" if str(query_params.get("upcoming")).lower() in ("true", "1", "yes", "on") else None)
        or "upcoming"
    )
    query_params["booking_time_filter"] = booking_time_filter

    filters = {"account_id": account_id} if account_id else {}
    
    if booking_status:
        filters["booking_status"] = booking_status
        
    for key, value in query_params.items():
        if key not in filters and key not in ["status", "upcoming", "date_filter", "scope"]:
            filters[key] = value

    result = await tee_time_manager.get_account_bookings(filters)

    return OkList(
        data=serialize_response(result.get("data", [])),
        meta=serialize_response(result.get("meta", {})),
    )


@tee_time.get("/bookings/active/")
async def get_active_tee_time_bookings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get user's tee time by mode:
    - when=active (default): current active tee time (within slot)
    - when=next: next upcoming tee time strictly after now
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    when = (query_params.get("when") or "next").lower()
    requested_account_id = query_params.get("account_id") or query_params.get(
        "accountId"
    )
    if (
        requested_account_id
        and requested_account_id != current_user.get("sub")
        and not has_access(current_user, BOOKING_DESK, VIEW)
    ):
        raise Error("Forbidden", 403)
    account_id = requested_account_id or current_user.get("sub")

    if when == "next":
        result = await tee_time_manager.get_next_tee_time_booking(account_id)
    else:
        result = await tee_time_manager.get_active_tee_time_bookings(
            account_id
        )

    if isinstance(result, dict) and "message" in result:
        return result

    return Ok(
        data=serialize_response(result),
    )


@tee_time.get("/starter/bookings/")
async def get_starter_bookings(
    request: Request,
    identifier: Optional[str] = Query(default=None),
    tee_date: Optional[str] = Query(default=None),
    checked_in: Optional[bool] = Query(default=None),
    db: Database = Depends(get_db),
):
    """
    Starter/admin lookup for tee-time bookings and payment state.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['starter', 'tee_times'], VIEW, allow=('starter',))

    tee_time_manager = TeeTimeManager(db)
    result = await tee_time_manager.get_starter_bookings(
        identifier=identifier,
        tee_date=tee_date,
        checked_in=checked_in,
    )
    return OkList(
        data=serialize_response(result),
        meta=serialize_response({"total": len(result)}),
    )


@tee_time.post("/bookings/{booking_id}/starter/verify-payment/")
async def starter_verify_booking_payment(
    booking_id: UUID,
    request: Request,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, "starter", MANAGE, allow=("starter",))

    bookings = await db.select(
        """
        SELECT p.reference
        FROM tee_time_bookings b
        JOIN payments p ON p.id = b.payment_id
        JOIN payment_gateways g ON g.id = p.gateway_id
        WHERE b.id = $1 AND g.name = 'paystack' AND NOT COALESCE(p.is_manual, false)
        """,
        (booking_id,),
    )
    if not bookings:
        raise Error("This booking has no Paystack payment to verify", 404)
    payment = await Payment(db).verify_payment(bookings[0]["reference"])
    return Ok(data={"status": payment["status"]})


@tee_time.post("/bookings/{booking_id}/starter/check-in/")
async def starter_check_in_booking(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Starter/admin validates a settled tee-time booking at arrival. Allowed
    from 60 minutes before to 30 minutes after the tee time on the tee date
    (club time). Staff/admin may override with {"force": true, "reason": ...};
    the override is recorded in starter_check_in_notes.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'starter', MANAGE, allow=('starter',))

    tee_time_manager = TeeTimeManager(db)
    payload = serialize_request(await request.json())
    force = payload.get("force") is True or str(payload.get("force")).lower() == "true"
    result = await tee_time_manager.starter_check_in_booking(
        booking_id=str(booking_id),
        checked_in_by=str(current_user.get("sub")),
        notes=payload.get("notes"),
        force=force,
        force_reason=payload.get("reason") or payload.get("force_reason"),
        can_force=has_access(current_user, ["starter", "tee_times"], MANAGE),
    )
    return Ok(
        message="Booking checked in successfully",
        data=serialize_response(result),
    )


@tee_time.post("/bookings/{booking_id}/starter/collect-difference/")
async def starter_collect_member_difference(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Someone other than the named member is playing a member-priced seat:
    the difference (non-member minus member price for that seat) is charged
    to the booker's TYB wallet. Body: {"position": 2, "note"?}. Re-marks the
    seat as non-member in the booking's price breakdown.
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, 'starter', MANAGE, allow=('starter',))

    payload = serialize_request(await request.json())
    result = await TeeTimeManager(db).starter_collect_member_difference(
        booking_id=str(booking_id),
        position=payload.get("position"),
        collected_by=str(current_user.get("sub")),
        method=payload.get("method"),
        note=payload.get("note"),
    )
    return Ok(
        message="Difference collected",
        data=serialize_response(result),
    )


@tee_time.get("/bookings/{booking_id}/")
async def get_booking(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get a single tee time booking by ID.
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)

    result = await tee_time_manager.get_data(
        "tee_time_bookings",
        filters={"id": booking_id},
    )
    booking_row = _extract_row(result)
    if not booking_row:
        raise Error("Booking not found", 404)
    # get_data drops a non-id filter when an id is given, so ownership has to
    # be enforced here: a booking id alone must not expose another golfer's
    # booking (name, payment, QR).
    if not _same_account(booking_row.get("account_id"), current_user.get("sub")) and not has_access(
        current_user, BOOKING_DESK, VIEW
    ):
        raise Error("Forbidden", 403)

    return Ok(
        data=serialize_response(result),
    )


@tee_time.get("/bookings/{booking_id}/players/")
async def get_booking_players(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    List the named/identified players on a booking — the booker plus
    whoever they attached by member search or guest name/email — so the
    starter can identify guests who aren't the one who paid.
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)

    booking = await tee_time_manager.get_data(
        "tee_time_bookings", filters={"id": booking_id}
    )
    booking_row = _extract_row(booking)
    if not booking_row:
        raise Error("Booking not found", 404)
    flight = await tee_time_manager.service.get_flight_players(booking_id)
    me = str(current_user.get("sub") or "")
    owner_id = booking_row.get("account_id")
    on_flight = me == str(owner_id) or any(str(p.get("account_id") or "") == me for p in flight)
    if owner_id and not on_flight:
        require_access(current_user, BOOKING_DESK, VIEW, allow=('starter',))

    # ?flight=true: everyone booked on this tee time, for setting up a round.
    if str(request.query_params.get("flight") or "").lower() in {"1", "true"}:
        return OkList(data=serialize_response(flight))
    result = await tee_time_manager.get_booking_players(booking_id)

    return OkList(data=serialize_response(result))


@tee_time.get("/bookings/{booking_id}/cancellation/")
async def get_booking_cancellation_quote(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    What cancelling this booking now would do: whether it can be cancelled,
    whether (and how much) would be refunded to the wallet, and the policy.
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)
    result = await tee_time_manager.get_cancellation_quote(booking_id)
    if not _same_account(result.get("account_id"), current_user.get("sub")) and not has_access(current_user, BOOKING_DESK, VIEW):
        raise Error("Forbidden", 403)
    return Ok(data=serialize_response(result))


@tee_time.post("/bookings/{booking_id}/cancel/")
async def cancel_booking(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Cancel a tee time booking.

    Golfer (owner): a paid booking cancelled at least 24h (setting
    booking.booking_cancellation_hours) before tee time is refunded in full
    to their wallet. Inside that window there is no refund; the request must
    carry {"accept_no_refund": true} to cancel anyway (409 otherwise). Never
    after check-in or once the tee time has started.

    Staff/admin: {"reason": ..., "refund_to_wallet": true|false,
    "override": true} -- refund_to_wallet grants a refund at any time
    (omitted = golfer policy), override allows cancelling after check-in /
    after the tee time. A reason is required.
    """
    tee_time_manager = TeeTimeManager(db)

    try:
        payload = serialize_request(await request.json()) or {}
    except json.JSONDecodeError:
        payload = {}
    current_user = serialize_request(request.state.current_user)
    booking = await tee_time_manager.get_data(
        "tee_time_bookings", filters={"id": booking_id}
    )
    booking_row = _extract_row(booking)
    if not booking_row:
        raise Error("Booking not found", 404)
    owner_id = booking_row.get("account_id")
    is_staff = has_access(current_user, ["tee_times", "starter"], MANAGE)
    if owner_id and not _same_account(owner_id, current_user.get("sub")) and not is_staff:
        raise Error("Forbidden", 403)

    def _flag(key):
        value = payload.get(key)
        if value is None:
            return None
        return value is True or str(value).strip().lower() in ("true", "1", "yes")

    reason = payload.get("reason") or payload.get("cancellation_reason")
    if is_staff:
        result = await tee_time_manager.cancel_booking_with_policy(
            booking_id,
            actor_id=current_user.get("sub"),
            is_staff=True,
            reason=reason,
            refund_to_wallet=_flag("refund_to_wallet"),
            override=bool(_flag("override")),
        )
    else:
        result = await tee_time_manager.cancel_booking_with_policy(
            booking_id,
            actor_id=current_user.get("sub"),
            is_staff=False,
            reason=reason,
            accept_no_refund=bool(_flag("accept_no_refund")),
        )

    message = "Booking cancelled successfully"
    if result.get("refunded"):
        message = "Booking cancelled and refunded to your wallet"
    return Ok(message=message, data=serialize_response({"message": message, **result}))


@tee_time.post("/bookings/{booking_id}/release/")
async def release_unpaid_booking(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """The golfer left the payment screen without paying: release the held
    seats now (confirms instead if the payment did go through)."""
    current_user = serialize_request(getattr(request.state, "current_user", {}) or {})
    account_id = current_user.get("sub")
    if not account_id:
        raise Error("Authentication required", 401)
    result = await TeeTimeManager(db).release_unpaid_hold(booking_id, account_id)
    return Ok(data=serialize_response(result))


@tee_time.post("/bookings/{booking_id}/confirm-payment/")
async def confirm_payment_and_booking(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Confirm payment and activate booking after successful payment.
    """
    tee_time_manager = TeeTimeManager(db)

    payload = {}
    try:
        payload = serialize_request(await request.json())
    except json.JSONDecodeError:
        payload = {}

    current_user = serialize_request(getattr(request.state, "current_user", {}) or {})
    query_params = getattr(request, "query_params", {}) or {}
    booking_row = await _get_row_or_none(
        tee_time_manager,
        "tee_time_bookings",
        {"id": booking_id},
    )
    payment_row = None
    owner_id = booking_row.get("account_id") if booking_row else None

    is_owner = _same_account(owner_id, current_user.get("sub"))
    is_privileged = has_access(current_user, ["tee_times", "payments"], MANAGE)

    supplied_reference = (
        payload.get("payment_reference")
        or payload.get("paymentReference")
        or payload.get("reference")
        or query_params.get("payment_reference")
        or query_params.get("paymentReference")
        or query_params.get("reference")
        or query_params.get("trxref")
    )

    if not booking_row:
        payment_row = await _get_row_or_none(
            tee_time_manager,
            "payments",
            {"id": booking_id},
        )
        if not payment_row:
            payment_row = await _get_row_or_none(
                tee_time_manager,
                "payments",
                {"reference": booking_id},
            )
        if not payment_row and supplied_reference:
            payment_row = await _get_row_or_none(
                tee_time_manager,
                "payments",
                {"reference": supplied_reference},
            )

        payment_id = payment_row.get("id") if payment_row else None
        if payment_id:
            booking_row = await _get_row_or_none(
                tee_time_manager,
                "tee_time_bookings",
                {"payment_id": payment_id},
            )
            if booking_row:
                booking_id = booking_row.get("id") or booking_id
                owner_id = booking_row.get("account_id")
                is_owner = _same_account(owner_id, current_user.get("sub"))

    # Signed-in owner or tee-time/payments staff only. Paystack returns the
    # golfer through /payments/deeplink/resolve/, never straight here.
    if not (is_owner or is_privileged):
        raise Error("Forbidden", 403)

    result = await tee_time_manager.confirm_payment_and_booking(
        booking_id=booking_id,
        provider=payload.get("provider", "paystack"),
        receipt_data=payload.get("receipt_data"),
        expected_bundle_id=payload.get("expected_bundle_id"),
        expected_product_id=payload.get("expected_product_id"),
    )

    return Ok(data=serialize_response(result))


@tee_time.get("/bookings/{booking_id}/qr-code/")
async def get_booking_qr_code(
    booking_id: str,
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get QR code for a verified tee time booking.
    """
    tee_time_manager = TeeTimeManager(db)
    current_user = serialize_request(request.state.current_user)
    account_id = current_user.get("sub")

    booking = await tee_time_manager.get_data(
        "tee_time_bookings", filters={"id": booking_id}
    )
    
    if not booking:
        raise Error("Booking not found", 404)
    
    booking_data = (
        booking["data"][0]
        if isinstance(booking, dict) and "data" in booking
        else booking
    )
    
    # Check if user owns the booking or is admin
    if not _same_account(booking_data.get("account_id"), account_id):
        require_access(current_user, ['starter', 'tee_times', 'accounts'], VIEW)
    
    qr_code = booking_data.get("qr_code")
    if not qr_code:
        raise Error("QR code not available for this booking", 404)
    
    return Ok(
        data=serialize_response({
            "booking_id": booking_id,
            "qr_code": qr_code,
            "payment_reference": booking_data.get("payment_id"),
        })
    )


@tee_time.get("/settings/schedule/")
async def get_weekly_schedule(request: Request):
    """
    Which weekdays the course is open, and the reason shown for closed ones
    (e.g. "Course maintenance"). Available to any authenticated user so the
    app can mark closed days on its booking calendar.
    """
    day_pricing = await settings_service.get_tee_time_day_pricing()
    return Ok(
        data={
            day_key: {
                "is_open": day["is_open"],
                "closed_reason": None if day["is_open"] else day["closed_reason"],
            }
            for day_key, day in day_pricing.items()
        }
    )


@tee_time.get("/settings/booking/")
async def get_booking_settings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Get tee-time booking settings (e.g. daily booking limit).
    Available to any authenticated user.
    """
    tee_time_manager = TeeTimeManager(db)
    result = await tee_time_manager.get_booking_settings()
    return Ok(data=serialize_response(result))


@tee_time.put("/settings/booking/")
async def update_booking_settings(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Update tee-time booking settings. Restricted to admin/staff.
    Supports: max_bookings_per_account_per_day (>= 0; 0 disables the limit),
    booking_cancellation_hours (free-cancellation window, default 24),
    check_in_opens_minutes_before (default 60) and
    check_in_closes_minutes_after (default 30).
    """
    current_user = serialize_request(request.state.current_user)
    require_access(current_user, ['tee_times', 'settings'], MANAGE)

    tee_time_manager = TeeTimeManager(db)
    payload = serialize_request(await request.json())

    updates = {}
    if "max_bookings_per_account_per_day" in payload:
        raw_limit = payload.get("max_bookings_per_account_per_day")
        if raw_limit is None:
            raise Error("max_bookings_per_account_per_day cannot be null", 400)
        try:
            limit_value = int(raw_limit)
        except (TypeError, ValueError):
            raise Error("max_bookings_per_account_per_day must be an integer", 400)
        if limit_value < 0:
            raise Error("max_bookings_per_account_per_day must be >= 0", 400)
        updates["max_bookings_per_account_per_day"] = limit_value

    for key, minimum, maximum in (
        ("booking_cancellation_hours", 0, 24 * 14),
        ("check_in_opens_minutes_before", 0, 24 * 60),
        ("check_in_closes_minutes_after", 0, 24 * 60),
    ):
        if key not in payload:
            continue
        try:
            value = int(payload.get(key))
        except (TypeError, ValueError):
            raise Error(f"{key} must be an integer", 400)
        if not (minimum <= value <= maximum):
            raise Error(f"{key} must be between {minimum} and {maximum}", 400)
        updates[key] = value

    if not updates:
        raise Error("No updatable booking settings provided", 400)

    result = await tee_time_manager.set_booking_settings(updates)
    return Ok(data=serialize_response(result))
