import json
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from src import Database
from src.core.manager import BaseManager
from src.utils.sanitizer import get_local_datetime, parse_datetime


class TeeTimeRepository(BaseManager):
    """
    Handles database operations for Tee Times and Bookings.
    """

    def __init__(self, db: Database):
        super().__init__(db)
        self._tee_time_filter_map = {
            "id": "id",
            "tee_date": "tee_date",
            "tee_time": "tee_time",
            "name": "name",
            "category": "category",
            "time_slot": "time_slot",
            "max_players": "max_players",
            "current_players": "current_players",
            "is_available": "is_available",
            "isAvailable": "is_available",
            "is_cancelled": "is_cancelled",
            "isCancelled": "is_cancelled",
            "is_system_generated": "is_system_generated",
            "isSystemGenerated": "is_system_generated",
            "is_manual_override": "is_manual_override",
            "isManualOverride": "is_manual_override",
            "duration_minutes": "duration_minutes",
        }
        self._booking_filter_map = {
            "id": "id",
            "account_id": "account_id",
            "accountId": "account_id",
            "tee_time_id": "tee_time_id",
            "teeTimeId": "tee_time_id",
            "payment_id": "payment_id",
            "paymentId": "payment_id",
            "booking_status": "booking_status",
            "status": "booking_status",
            "players_count": "players_count",
        }

    async def check_active_membership(self, account_id: str, on_date=None) -> bool:
        """
        Whether the account books at the member rate: a member on `on_date`
        (the tee date when pricing a booking) by the shared rule, or someone
        who was a member last year, hasn't paid this year yet and books before
        the renewal deadline the club has set in the admin (31 January by
        default). After the deadline they pay the non-member rate until they pay.
        """
        from src.modules.membership.active import _as_date, club_today, is_active_member
        from src.modules.membership.renewal_settings import deadline_of, get_renewal_settings

        if await is_active_member(self.db, account_id, on_date):
            return True
        today = club_today()
        deadline = deadline_of(await get_renewal_settings(self.db, today))
        if today > deadline:
            return False
        # Last year's members (the deadline's year - 1), and anyone still inside
        # the earlier "one year after lapsing" grace (this year - 1) until it runs out.
        years = sorted({deadline.year - 1, today.year - 1})
        rows = await self.db.select(
            """
            SELECT 1 FROM account_memberships
            WHERE account_id = $1
              AND LOWER(COALESCE(status, '')) IN ('active', 'new', 'paid', 'expired')
              AND EXTRACT(YEAR FROM end_date)::int = ANY($2::int[])
            LIMIT 1
            """,
            (str(account_id), years),
        )
        return bool(rows)

    async def fetch_bookings_for_reminders(
        self, 
        offset: int, 
        window_start: datetime, 
        window_end: datetime, 
        date_today: date, 
        date_tomorrow: date
    ) -> List[Dict[str, Any]]:
        query = """
            WITH upcoming AS (
                SELECT 
                    ttb.id AS booking_id,
                    ttb.account_id,
                    tt.id AS tee_time_id,
                    tt.tee_date,
                    tt.tee_time
                FROM tee_time_bookings ttb
                JOIN tee_times tt ON ttb.tee_time_id = tt.id
                WHERE 
                    ttb.booking_status IN ('success','confirmed')
                    AND tt.is_cancelled = false
                    AND (tt.tee_date BETWEEN $1 AND $2)
            )
            SELECT u.booking_id, u.account_id, u.tee_time_id, u.tee_date, u.tee_time
            FROM upcoming u
            WHERE (
                (u.tee_date::timestamp + u.tee_time - make_interval(mins => $3::int))
                BETWEEN ($4) AND ($5)
            )
        """
        return await self.db.select(
            query,
            (date_today, date_tomorrow, offset, window_start, window_end),
        )

    async def fetch_bookings_starting_soon(
        self,
        window_start: datetime,
        window_end: datetime,
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT
                ttb.id AS booking_id,
                ttb.account_id,
                tt.id AS tee_time_id,
                tt.tee_date,
                tt.tee_time,
                COALESCE(NULLIF(tt.name, ''), 'the golf course') AS course_name
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            WHERE
                ttb.booking_status IN ('success','confirmed')
                AND tt.is_cancelled = false
                AND (tt.tee_date::timestamp + tt.tee_time) BETWEEN $1 AND $2
        """
        return await self.db.select(query, (window_start, window_end))

    @staticmethod
    def _coerce_filter_value(column: str, value: Any) -> Any:
        """Coerce a query-string filter value into the type asyncpg expects.

        Query params arrive as strings, but asyncpg refuses to compare a str
        against a date/time column ("'str' object has no attribute
        'toordinal'"). Date/time columns are parsed here; booleans and ints
        are handled too since they come from the query string as well.
        """
        if not isinstance(value, str):
            return value

        lowered = column.lower()
        if lowered.endswith("_date") or lowered.endswith("_time"):
            try:
                return parse_datetime(value)
            except (ValueError, TypeError):
                return value
        if lowered.startswith("is_") or lowered.startswith("has_"):
            return value.lower() in ("true", "1", "yes", "on")
        if lowered in ("max_players", "current_players"):
            try:
                return int(value)
            except (TypeError, ValueError):
                return value
        return value

    async def get_filtered_tee_times(
        self, 
        filters: Dict[str, Any], 
        page: int, 
        page_size: int,
        columns: List[str] = None
    ) -> Dict[str, Any]:
        columns = columns or ["*"]
        offset = (page - 1) * page_size

        conditions, params = [], []
        filtered_items = [
            (key, value)
            for key, value in filters.items()
            if key not in {"page", "page_size", "sort_by", "order_by"}
        ]

        start_date_value = filters.get("start_date")
        start_time_value = filters.get("start_time")
        end_date_value = filters.get("end_date")
        end_time_value = filters.get("end_time")

        param_counter = 1
        
        # Helper to parse and increment
        def add_param(val):
            params.append(val)
            nonlocal param_counter
            param_counter += 1

        if start_date_value and start_time_value:
            conditions.append(
                f"(tee_date > ${param_counter} OR (tee_date = ${param_counter} AND tee_time >= ${param_counter + 1}))"
            )
            sd = parse_datetime(start_date_value)
            st = parse_datetime(start_time_value)
            add_param(sd.date() if isinstance(sd, datetime) else sd)
            add_param(st.time() if isinstance(st, datetime) else st)
        elif start_date_value:
            conditions.append(f"tee_date >= ${param_counter}")
            sd = parse_datetime(start_date_value)
            add_param(sd.date() if isinstance(sd, datetime) else sd)
        elif start_time_value:
            today = date.today()
            conditions.append(
                f"(tee_date > ${param_counter} OR (tee_date = ${param_counter} AND tee_time >= ${param_counter + 1}))"
            )
            st = parse_datetime(start_time_value)
            add_param(today)
            add_param(st.time() if isinstance(st, datetime) else st)

        if end_date_value:
            conditions.append(f"tee_date <= ${param_counter}")
            ed = parse_datetime(end_date_value)
            add_param(ed.date() if isinstance(ed, datetime) else ed)

        if end_time_value:
            conditions.append(f"tee_time <= ${param_counter}")
            et = parse_datetime(end_time_value)
            add_param(et.time() if isinstance(et, datetime) else et)

        for key, value in filtered_items:
            if key not in {"start_date", "end_date", "start_time", "end_time"}:
                column = self._tee_time_filter_map.get(key)
                if not column:
                    continue
                conditions.append(f"{column} = ${param_counter}")
                add_param(self._coerce_filter_value(column, value))

        # Closed weekdays (Postgres DOW 0=Sunday..6=Saturday) are filtered in
        # SQL so pagination and totals only count bookable days.
        excluded_dows = filters.get("_exclude_dows")
        if excluded_dows:
            conditions.append(
                f"NOT (EXTRACT(DOW FROM tee_date)::int = ANY(${param_counter}::int[]))"
            )
            add_param([int(d) for d in excluded_dows])

        schedule_status = filters.get("_schedule_status")
        if schedule_status is None:
            conditions.append("is_cancelled = false")
        elif filters.get("_schedule_course_closed"):
            if schedule_status != "all" and schedule_status != "closed":
                conditions.append("FALSE")
        elif schedule_status != "all":
            conditions.append(
                "CASE WHEN is_cancelled IS TRUE THEN 'closed' "
                "WHEN COALESCE(max_players, 0) > 0 AND COALESCE(current_players, 0) >= max_players THEN 'booked' "
                "WHEN is_available IS TRUE THEN 'open' ELSE 'closed' END "
                f"= ${param_counter}"
            )
            add_param(schedule_status)
        if search := filters.get("_schedule_search"):
            conditions.append(
                f"POSITION(lower(${param_counter}::text) IN "
                "lower(concat_ws(' ', tee_date::text, tee_time::text, name, notes, id::text))) > 0"
            )
            add_param(search)

        query_conditions = " AND ".join(conditions) if conditions else "1=1"

        count_query = f"SELECT COUNT(*) AS total FROM tee_times WHERE {query_conditions}"
        # We need to use self.db.select to execute count
        count_res = await self.db.select(count_query, tuple(params))
        total_count = count_res[0]["total"] if count_res else 0

        columns_str = ", ".join(columns)
        
        # Pagination params
        query_params = list(params)
        query_params.extend([page_size, offset])
        
        limit_ph = f"${len(query_params) - 1}"
        offset_ph = f"${len(query_params)}"
        
        query = f"""
            SELECT {columns_str}
            FROM tee_times
            WHERE {query_conditions}
            ORDER BY tee_date ASC NULLS LAST, tee_time ASC NULLS LAST
            LIMIT {limit_ph} OFFSET {offset_ph}
        """

        rows = await self.db.select(query, tuple(query_params))
        results = [dict(r) for r in (rows or [])]
        
        # Sort in python as well to safeguard against potential DB sort nuances if needed,
        # but the ORDER BY should handle it. The original code sorted again in python,
        # checking for nil date/time, but the query handles NULLS LAST.
        # We'll trust the DB sort here for efficiency.

        return {
            "data": results,
            "total": total_count
        }

    async def get_filtered_bookings(
        self, 
        filters: Dict[str, Any], 
        page: int, 
        page_size: int
    ) -> Dict[str, Any]:
        offset = (page - 1) * page_size
        
        conditions, params = [], []
        param_counter = 1
        
        def add_param(val):
            params.append(val)
            nonlocal param_counter
            param_counter += 1

        # Bookings on a slot the club cancelled stay visible once they are
        # cancelled themselves (with their refund), so golfers see why.
        conditions.append("(tt.is_cancelled = false OR ttb.booking_status = 'cancelled')")

        # Reuse similar date/time logic, but modifying conditions to use 'tt.' prefix
        start_date_value = filters.get("start_date")
        start_time_value = filters.get("start_time")
        end_date_value = filters.get("end_date")
        end_time_value = filters.get("end_time")
        booking_time_filter = str(filters.get("booking_time_filter") or "").strip().lower()

        if booking_time_filter in {"upcoming", "current"}:
            now = get_local_datetime()
            conditions.append(
                f"(tt.tee_date > ${param_counter} OR (tt.tee_date = ${param_counter} AND tt.tee_time >= ${param_counter + 1}))"
            )
            add_param(now.date())
            add_param(now.time())
        elif booking_time_filter == "past":
            now = get_local_datetime()
            conditions.append(
                f"(tt.tee_date < ${param_counter} OR (tt.tee_date = ${param_counter} AND tt.tee_time < ${param_counter + 1}))"
            )
            add_param(now.date())
            add_param(now.time())

        if start_date_value and start_time_value:
            conditions.append(
                f"(tt.tee_date > ${param_counter} OR (tt.tee_date = ${param_counter} AND tt.tee_time >= ${param_counter + 1}))"
            )
            sd = parse_datetime(start_date_value)
            st = parse_datetime(start_time_value)
            add_param(sd.date() if isinstance(sd, datetime) else sd)
            add_param(st.time() if isinstance(st, datetime) else st)
        elif start_date_value:
            conditions.append(f"tt.tee_date >= ${param_counter}")
            sd = parse_datetime(start_date_value)
            add_param(sd.date() if isinstance(sd, datetime) else sd)
        elif start_time_value:
            today = date.today()
            conditions.append(
                f"(tt.tee_date > ${param_counter} OR (tt.tee_date = ${param_counter} AND tt.tee_time >= ${param_counter + 1}))"
            )
            st = parse_datetime(start_time_value)
            add_param(today)
            add_param(st.time() if isinstance(st, datetime) else st)

        if end_date_value:
            conditions.append(f"tt.tee_date <= ${param_counter}")
            ed = parse_datetime(end_date_value)
            add_param(ed.date() if isinstance(ed, datetime) else ed)

        if end_time_value:
            conditions.append(f"tt.tee_time <= ${param_counter}")
            et = parse_datetime(end_time_value)
            add_param(et.time() if isinstance(et, datetime) else et)

        for key, value in filters.items():
            if key in {"page", "page_size", "start_date", "start_time", "end_date", "end_time", "booking_time_filter"}:
                continue
            column = self._booking_filter_map.get(key)
            if not column:
                continue
            column_ref = f"ttb.{column}"
            if column == "account_id":
                # A golfer's bookings include the ones another member added them to.
                conditions.append(
                    f"({column_ref} = ${param_counter} OR EXISTS (SELECT 1 FROM tee_time_booking_players bp "
                    f"WHERE bp.booking_id = ttb.id AND bp.account_id = ${param_counter}))"
                )
            else:
                conditions.append(f"{column_ref} = ${param_counter}")
            add_param(value)

        where_clause = " AND ".join(conditions)

        count_query = f"""
            SELECT COUNT(*) AS total
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            WHERE {where_clause}
        """
        count_res = await self.db.select(count_query, tuple(params))
        total_count = count_res[0]["total"] if count_res else 0

        query_params = list(params)
        query_params.extend([page_size, offset])
        limit_ph = f"${len(query_params) - 1}"
        offset_ph = f"${len(query_params)}"

        query = f"""
            SELECT 
                ttb.*, 
                COALESCE(ttb.qr_code, p.qr_code) as qr_code,
                p.status AS payment_status,
                tt.tee_date, tt.tee_time, tt.name, tt.category, tt.time_slot, tt.duration_minutes,
                tt.max_players, tt.current_players, tt.is_available, tt.is_cancelled,
                tt.is_system_generated, tt.is_manual_override,
                EXISTS (
                    SELECT 1 FROM rounds r JOIN tee_time_bookings rb ON rb.id = r.tee_time_booking_id
                    WHERE rb.tee_time_id = ttb.tee_time_id
                ) AS has_round,
                (
                    SELECT r.id FROM rounds r JOIN tee_time_bookings rb ON rb.id = r.tee_time_booking_id
                    WHERE rb.tee_time_id = ttb.tee_time_id AND r.is_complete = false
                    ORDER BY r.created_at DESC LIMIT 1
                ) AS open_round_id
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            LEFT JOIN payments p ON ttb.payment_id = p.id
            WHERE {where_clause}
            ORDER BY tt.tee_date ASC NULLS LAST, tt.tee_time ASC NULLS LAST
            LIMIT {limit_ph} OFFSET {offset_ph}
        """
        
        rows = await self.db.select(query, tuple(query_params))
        results = [dict(r) for r in (rows or [])]

        return {
            "data": results,
            "total": total_count
        }

    async def get_booking_with_payment(self, booking_id: str) -> Optional[Dict[str, Any]]:
        return await self.get_data("tee_time_bookings", filters={"id": booking_id})

    async def get_expired_pending_bookings(
        self, now: datetime, window_minutes: int
    ) -> List[Dict[str, Any]]:
        """
        Every pending booking whose payment window has closed -- not just the
        first page. Rows without payment_expires_at (legacy / starter rows)
        expire `window_minutes` after booking_date.
        """
        query = """
            SELECT id, account_id, tee_time_id, players_count, payment_id,
                   payment_expires_at, booking_date
            FROM tee_time_bookings
            WHERE booking_status = 'pending'
              AND COALESCE(
                    payment_expires_at,
                    booking_date + make_interval(mins => $2::int)
                  ) < $1
            ORDER BY COALESCE(payment_expires_at, booking_date) ASC
        """
        rows = await self.db.select(query, (now, int(window_minutes)))
        return [dict(r) for r in (rows or [])]

    async def lock_booking_for_update(
        self, booking_id: str
    ) -> Optional[Dict[str, Any]]:
        """Row-lock a booking for the rest of the current transaction."""
        rows = await self.db.select(
            "SELECT * FROM tee_time_bookings WHERE id = $1 FOR UPDATE",
            (booking_id,),
        )
        return dict(rows[0]) if rows else None

    async def lock_tee_time(self, tee_time_id: str) -> Optional[Dict[str, Any]]:
        """Row-lock a tee time, waiting for any concurrent holder (no NOWAIT)."""
        rows = await self.db.select(
            "SELECT * FROM tee_times WHERE id = $1 FOR UPDATE",
            (tee_time_id,),
        )
        return dict(rows[0]) if rows else None

    async def cancel_booking_if_active(
        self,
        booking_id: str,
        cancellation_reason: Optional[str] = None,
        only_if_pending: bool = False,
        cancellation_source: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Atomically flip a booking to cancelled. Returns the row (with
        tee_time_id/players_count) only when this call did the transition,
        so concurrent cancels release the seats exactly once.

        Records what cancelled it (`cancellation_source`) and the status it
        was cancelled from (SET reads the pre-update row), which decide what
        a payment landing later may do (see finalize_paid_booking).
        """
        status_guard = (
            "booking_status = 'pending'"
            if only_if_pending
            else "booking_status <> 'cancelled'"
        )
        query = f"""
            UPDATE tee_time_bookings
            SET booking_status = 'cancelled',
                cancellation_reason = $2,
                cancellation_source = $3,
                cancelled_from_status = booking_status,
                cancelled_at = NOW(),
                updated_at = NOW()
            WHERE id = $1 AND {status_guard}
            RETURNING id, tee_time_id, players_count, account_id, payment_id,
                      cancelled_from_status
        """
        rows = await self.db.select(
            query, (booking_id, cancellation_reason, cancellation_source)
        )
        return dict(rows[0]) if rows else None

    async def find_tee_time_at(
        self, tee_date: date, tee_time: time, exclude_id: str
    ) -> Optional[Dict[str, Any]]:
        """Another slot already occupying this date/time, if any."""
        rows = await self.db.select(
            """
            SELECT id FROM tee_times
            WHERE tee_date = $1 AND tee_time = $2 AND id <> $3
            LIMIT 1
            """,
            (tee_date, tee_time, exclude_id),
        )
        return dict(rows[0]) if rows else None

    async def get_active_booking_accounts_for_tee_time(
        self, tee_time_id: str
    ) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            """
            SELECT id AS booking_id, account_id
            FROM tee_time_bookings
            WHERE tee_time_id = $1 AND booking_status <> 'cancelled'
            """,
            (tee_time_id,),
        )
        return [dict(r) for r in (rows or [])]

    async def insert_tee_times_skip_existing(
        self, tee_times: List[Dict[str, Any]]
    ) -> int:
        """
        Insert generated slots, leaving any slot that already exists at the
        same date/time untouched (bookings, current_players, is_cancelled and
        admin edits survive a re-generate over the same range).
        Returns how many new rows were inserted.
        """
        columns = [
            "tee_date", "tee_time", "name", "category", "duration_minutes",
            "time_slot", "max_players", "current_players", "member_base_price",
            "non_member_base_price", "discount_percentage", "final_price",
            "is_available", "is_cancelled", "is_system_generated",
            "is_manual_override", "women_only", "band_label", "notes",
        ]
        inserted = 0
        batch_size = 100
        for start in range(0, len(tee_times), batch_size):
            batch = tee_times[start:start + batch_size]
            values: List[Any] = []
            placeholders = []
            for i, row in enumerate(batch):
                base = i * len(columns)
                placeholders.append(
                    "(" + ", ".join(f"${base + j + 1}" for j in range(len(columns))) + ")"
                )
                values.extend(
                bool(row.get(col)) if col == "women_only" else row.get(col)
                for col in columns
            )
            query = f"""
                INSERT INTO tee_times ({", ".join(columns)})
                VALUES {", ".join(placeholders)}
                ON CONFLICT (tee_date, tee_time) DO NOTHING
                RETURNING id
            """
            rows = await self.db.select(query, tuple(values))
            inserted += len(rows or [])
        return inserted

    async def bulk_update_pricing_for_weekday(
        self,
        pg_dow: int,
        member_price: Any,
        non_member_price: Any,
        from_date: date,
        bands: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """
        Re-price every unbooked, uncancelled, future, non-manually-overridden
        tee_times row on the given Postgres day-of-week (0=Sunday..6=Saturday):
        slots inside a band get the band's prices/women_only/label, the rest
        the weekday prices. Rows with any booking are left untouched.
        """
        base_conditions = """
            tee_date >= $1
              AND EXTRACT(DOW FROM tee_date) = $2
              AND is_cancelled = false
              AND COALESCE(is_manual_override, false) = false
              AND current_players = 0
              -- A cancelled/expired booking freed the slot; only live ones lock its price.
              AND id NOT IN (
                  SELECT tee_time_id FROM tee_time_bookings
                  WHERE LOWER(COALESCE(booking_status, '')) NOT IN ('cancelled', 'expired')
              )
        """
        band_ranges: List[Tuple[time, time]] = []

        async def apply_band(band: Dict[str, Any], only_last_week: bool) -> int:
            start = datetime.strptime(str(band["start"]), "%H:%M").time()
            end = datetime.strptime(str(band["end"]), "%H:%M").time().replace(
                second=59, microsecond=999999
            )
            if not only_last_week:
                band_ranges.append((start, end))
            last_week_sql = (
                "AND EXTRACT(MONTH FROM tee_date + 7) <> EXTRACT(MONTH FROM tee_date)"
                if only_last_week
                else ""
            )
            rows = await self.db.select(
                f"""
                UPDATE tee_times
                SET member_base_price = $3,
                    non_member_base_price = $4,
                    women_only = $5,
                    band_label = $6,
                    updated_at = NOW()
                WHERE {base_conditions}
                  AND tee_time BETWEEN $7 AND $8
                  {last_week_sql}
                RETURNING id
                """,
                (
                    from_date,
                    pg_dow,
                    Decimal(str(band["member_price"])),
                    Decimal(str(band["non_member_price"])),
                    bool(band.get("women_only")),
                    (band.get("label") or None),
                    start,
                    end,
                ),
            )
            return len(rows or [])

        # Weekly bands, then weekday prices for the rest, then last-of-month
        # bands last so they override both on the last <weekday> of the month.
        updated = 0
        for band in bands or []:
            if not band.get("last_of_month"):
                updated += await apply_band(band, only_last_week=False)

        params: List[Any] = [
            from_date,
            pg_dow,
            Decimal(str(member_price)),
            Decimal(str(non_member_price)),
        ]
        outside = []
        for start, end in band_ranges:
            params.extend([start, end])
            outside.append(
                f"NOT (tee_time BETWEEN ${len(params) - 1} AND ${len(params)})"
            )
        outside_sql = "".join(f"\n              AND {cond}" for cond in outside)
        rows = await self.db.select(
            f"""
            UPDATE tee_times
            SET member_base_price = $3,
                non_member_base_price = $4,
                women_only = false,
                band_label = NULL,
                updated_at = NOW()
            WHERE {base_conditions}{outside_sql}
            RETURNING id
            """,
            tuple(params),
        )
        updated += len(rows or [])
        for band in bands or []:
            if band.get("last_of_month"):
                updated += await apply_band(band, only_last_week=True)
        return updated

    async def find_tee_times_for_bulk_pricing(
        self,
        start_date: date,
        end_date: date,
        start_time: time,
        end_time: time,
        pg_dows: Optional[List[int]] = None,
    ) -> List[Dict[str, Any]]:
        """Non-cancelled tee times in the date and time ranges (inclusive),
        optionally limited to Postgres days-of-week, with whether each has
        an active booking."""
        params: List[Any] = [start_date, end_date, start_time, end_time]
        dow_sql = ""
        if pg_dows:
            params.append([int(d) for d in pg_dows])
            dow_sql = f"AND EXTRACT(DOW FROM t.tee_date)::int = ANY(${len(params)}::int[])"
        rows = await self.db.select(
            f"""
            SELECT t.id, t.tee_date, t.tee_time, t.member_base_price,
                   t.non_member_base_price, t.women_only, t.band_label,
                   t.is_manual_override,
                   (COALESCE(t.current_players, 0) > 0 OR EXISTS (
                       SELECT 1 FROM tee_time_bookings b
                       WHERE b.tee_time_id = t.id
                         AND LOWER(COALESCE(b.booking_status, '')) NOT IN ('cancelled', 'expired')
                   )) AS has_bookings
            FROM tee_times t
            WHERE t.tee_date BETWEEN $1 AND $2
              AND t.tee_time BETWEEN $3 AND $4
              AND t.is_cancelled = false
              {dow_sql}
            ORDER BY t.tee_date, t.tee_time
            """,
            tuple(params),
        )
        return [dict(r) for r in (rows or [])]

    async def apply_bulk_pricing(
        self, tee_time_ids: List[str], changes: Dict[str, Any]
    ) -> int:
        """Apply `changes` (member_base_price, non_member_base_price,
        women_only, band_label) to the given tee times and mark them as
        manual overrides so a settings pricing sync leaves them alone."""
        if not tee_time_ids:
            return 0
        params: List[Any] = [list(tee_time_ids)]
        sets = []
        for column in ("member_base_price", "non_member_base_price", "women_only", "band_label"):
            if column in changes:
                value = changes[column]
                if column.endswith("_price"):
                    value = Decimal(str(value))
                params.append(value)
                sets.append(f"{column} = ${len(params)}")
        sets.extend(["is_manual_override = true", "updated_at = NOW()"])
        rows = await self.db.select(
            f"""
            UPDATE tee_times
            SET {", ".join(sets)}
            WHERE id = ANY($1::uuid[])
            RETURNING id
            """,
            tuple(params),
        )
        return len(rows or [])

    async def log_bulk_pricing_audit(
        self, rows: List[Dict[str, Any]], changes: Dict[str, Any], actor_id: Optional[str]
    ) -> None:
        """One audit_logs row per re-priced tee time (old vs new values)."""
        def _plain(value: Any) -> Any:
            if isinstance(value, Decimal):
                return float(value)
            if isinstance(value, (date, time)):
                return value.isoformat()
            return value

        for row in rows:
            old = {
                key: _plain(row.get(key))
                for key in ("member_base_price", "non_member_base_price", "women_only", "band_label", "is_manual_override")
            }
            new = {**old, **{k: _plain(v) for k, v in changes.items()}, "is_manual_override": True}
            await self.db.commit(
                """
                INSERT INTO audit_logs (table_name, record_id, operation, old_data, new_data, changed_by)
                VALUES ('tee_times', $1, 'UPDATE', $2::jsonb, $3::jsonb, $4)
                """,
                (
                    str(row["id"]),
                    json.dumps({**old, "source": "bulk_pricing"}),
                    json.dumps({**new, "source": "bulk_pricing"}),
                    str(actor_id) if actor_id else None,
                ),
            )

    async def find_accounts_already_in_tee_time(
        self, tee_time_id: str, account_ids: List[str], booker_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Accounts (of `account_ids`) that already hold a place in a live
        booking on this tee time's date (any tee time that day), as the
        booker or a named player. Unpaid holds count only until their
        payment window lapses."""
        ids = [str(a) for a in account_ids if a]
        if not ids:
            return []
        rows = await self.db.select(
            """
            WITH live AS (
                SELECT b.id, b.account_id
                FROM tee_time_bookings b
                JOIN tee_times t ON t.id = b.tee_time_id
                WHERE t.tee_date = (SELECT tee_date FROM tee_times WHERE id = $1)
                  AND t.is_cancelled = false
                  AND b.booking_status IN ('pending', 'confirmed', 'success', 'paid')
                  AND (b.booking_status <> 'pending'
                       OR b.payment_expires_at IS NULL
                       OR b.payment_expires_at > NOW())
                  -- The booker's own unpaid attempts never block them: a new
                  -- booking replaces them (see TeeTimeService.book_tee_time).
                  AND NOT (b.booking_status = 'pending' AND b.account_id::text = COALESCE($3, ''))
            ),
            holders AS (
                SELECT account_id FROM live
                UNION
                SELECT p.account_id
                FROM tee_time_booking_players p
                JOIN live ON live.id = p.booking_id
                WHERE p.account_id IS NOT NULL
            )
            SELECT a.id, a.first_name, a.last_name
            FROM accounts a
            JOIN holders h ON h.account_id = a.id
            WHERE a.id = ANY($2::uuid[])
            """,
            (str(tee_time_id), ids, str(booker_id) if booker_id else None),
        )
        return [dict(r) for r in rows or []]

    async def get_own_pending_bookings_on_tee_date(self, account_id: str, tee_time_id: str) -> List[str]:
        """Ids of this account's unpaid (pending) bookings on the tee time's date."""
        rows = await self.db.select(
            """
            SELECT b.id FROM tee_time_bookings b
            JOIN tee_times t ON t.id = b.tee_time_id
            WHERE b.account_id = $1::uuid AND b.booking_status = 'pending'
              AND t.tee_date = (SELECT tee_date FROM tee_times WHERE id = $2::uuid)
            """,
            (str(account_id), str(tee_time_id)),
        )
        return [str(r["id"]) for r in rows or []]

    async def lock_accounts_for_tee_date(self, account_ids: List[str], tee_time_id: str) -> None:
        """Serialise bookings for these people on this tee time's date until
        the current transaction ends (two bookings sent at once)."""
        for account_id in sorted({str(a) for a in account_ids if a}):
            await self.db.select(
                "SELECT pg_advisory_xact_lock(hashtext($1::text || ':' || (SELECT tee_date::text FROM tee_times WHERE id = $2::uuid)))",
                (account_id, str(tee_time_id)),
            )

    async def get_accounts_for_gender_check(self, account_ids: List[str]) -> List[Dict[str, Any]]:
        if not account_ids:
            return []
        rows = await self.db.select(
            """
            SELECT id, first_name, last_name, gender
            FROM accounts
            WHERE id = ANY($1::uuid[])
            """,
            ([str(a) for a in account_ids],),
        )
        return [dict(r) for r in (rows or [])]

    async def get_existing_generation_dates(
        self, start_date: date, end_date: date
    ) -> List[date]:
        """
        Return the distinct tee_dates that already have tee times within a range.
        Used by the auto-generation cron to avoid clobbering existing slots.
        """
        query = """
            SELECT DISTINCT tee_date
            FROM tee_times
            WHERE tee_date BETWEEN $1 AND $2
        """
        rows = await self.db.select(query, (start_date, end_date))
        return [row["tee_date"] for row in (rows or [])]

    async def record_starter_check_in(
        self, booking_id: str, checked_in_by: str, checked_in_at: datetime, notes: Optional[str]
    ) -> None:
        await self.db.commit(
            """
            UPDATE tee_time_bookings
            SET starter_checked_in_at = $2, starter_checked_in_by = $3,
                starter_check_in_notes = $4, updated_at = $2
            WHERE id = $1 AND starter_checked_in_at IS NULL
                AND LOWER(booking_status::text) IN ('confirmed', 'success')
            """,
            (booking_id, checked_in_at, checked_in_by, notes),
        )

    async def lock_booking_cancellation_context(
        self, booking_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        A booking (row-locked for the rest of the current transaction) with
        what the cancel/refund rules need: its slot's date/time and the
        linked payment's status/amount.
        """
        rows = await self.db.select(
            """
            SELECT ttb.*,
                   tt.tee_date, tt.tee_time, tt.name AS tee_time_name,
                   tt.is_cancelled AS tee_time_is_cancelled,
                   tt.cancellation_reason AS tee_time_cancellation_reason,
                   p.status AS payment_status, p.amount AS payment_amount,
                   p.method AS payment_method, p.reference AS payment_reference
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON tt.id = ttb.tee_time_id
            LEFT JOIN payments p ON p.id = ttb.payment_id
            WHERE ttb.id = $1
            FOR UPDATE OF ttb
            """,
            (booking_id,),
        )
        return dict(rows[0]) if rows else None

    async def get_booking_cancellation_context(
        self, booking_id: str
    ) -> Optional[Dict[str, Any]]:
        """Same shape as lock_booking_cancellation_context, without a lock."""
        rows = await self.db.select(
            """
            SELECT ttb.*,
                   tt.tee_date, tt.tee_time, tt.name AS tee_time_name,
                   tt.is_cancelled AS tee_time_is_cancelled,
                   tt.cancellation_reason AS tee_time_cancellation_reason,
                   p.status AS payment_status, p.amount AS payment_amount,
                   p.method AS payment_method, p.reference AS payment_reference
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON tt.id = ttb.tee_time_id
            LEFT JOIN payments p ON p.id = ttb.payment_id
            WHERE ttb.id = $1
            """,
            (booking_id,),
        )
        return dict(rows[0]) if rows else None

    async def mark_booking_cancel_audit(
        self,
        booking_id: str,
        cancelled_by: Optional[str] = None,
        refund_amount: Optional[Decimal] = None,
    ) -> None:
        """Record who cancelled a booking and what was refunded."""
        await self.db.commit(
            """
            UPDATE tee_time_bookings
            SET cancelled_by = COALESCE($2::uuid, cancelled_by),
                refund_amount = COALESCE($3, refund_amount),
                refunded_at = CASE WHEN $3 IS NULL THEN refunded_at ELSE NOW() END,
                updated_at = NOW()
            WHERE id = $1
            """,
            (booking_id, cancelled_by, refund_amount),
        )

    async def get_future_tee_times_for_closure(
        self,
        start_date: date,
        end_date: Optional[date] = None,
        pg_dow: Optional[int] = None,
        tee_time_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Slots a closure applies to: on/after `start_date` (and up to
        `end_date` when given), optionally only one weekday (Postgres DOW,
        0=Sunday) or an explicit id list.
        """
        clauses = ["tee_date >= $1"]
        params: List[Any] = [start_date]
        if end_date is not None:
            params.append(end_date)
            clauses.append(f"tee_date <= ${len(params)}")
        if pg_dow is not None:
            params.append(int(pg_dow))
            clauses.append(f"EXTRACT(DOW FROM tee_date)::int = ${len(params)}")
        if tee_time_ids:
            params.append([str(i) for i in tee_time_ids])
            clauses.append(f"id = ANY(${len(params)}::uuid[])")
        rows = await self.db.select(
            f"""
            SELECT id, tee_date, tee_time, name, is_cancelled, cancellation_reason
            FROM tee_times
            WHERE {' AND '.join(clauses)}
            ORDER BY tee_date ASC, tee_time ASC
            """,
            tuple(params),
        )
        return [dict(r) for r in (rows or [])]

    async def mark_tee_times_cancelled(
        self, tee_time_ids: List[str], reason: Optional[str]
    ) -> int:
        if not tee_time_ids:
            return 0
        rows = await self.db.select(
            """
            UPDATE tee_times
            SET is_cancelled = true,
                is_available = false,
                cancellation_reason = COALESCE($2, cancellation_reason),
                updated_at = NOW()
            WHERE id = ANY($1::uuid[]) AND is_cancelled = false
            RETURNING id
            """,
            ([str(i) for i in tee_time_ids], reason),
        )
        return len(rows or [])

    async def get_active_bookings_for_tee_times(
        self, tee_time_ids: List[str]
    ) -> List[Dict[str, Any]]:
        if not tee_time_ids:
            return []
        rows = await self.db.select(
            """
            SELECT id, tee_time_id, account_id, booking_status, payment_id
            FROM tee_time_bookings
            WHERE tee_time_id = ANY($1::uuid[])
              AND booking_status <> 'cancelled'
            ORDER BY created_at ASC
            """,
            ([str(i) for i in tee_time_ids],),
        )
        return [dict(r) for r in (rows or [])]

    async def get_booking_co_player_accounts(
        self, booking_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """Named players on these bookings who have an account, other than
        the booker, with the booker's display name (for notifications)."""
        if not booking_ids:
            return []
        rows = await self.db.select(
            """
            SELECT DISTINCT p.booking_id, p.account_id,
                   b.account_id AS booker_account_id,
                   NULLIF(TRIM(CONCAT_WS(' ', a.first_name, a.last_name)), '') AS booker_name
            FROM tee_time_booking_players p
            JOIN tee_time_bookings b ON b.id = p.booking_id
            LEFT JOIN accounts a ON a.id = b.account_id
            WHERE p.booking_id = ANY($1::uuid[])
              AND p.account_id IS NOT NULL
              AND (b.account_id IS NULL OR p.account_id <> b.account_id)
            """,
            ([str(i) for i in booking_ids],),
        )
        return [dict(r) for r in (rows or [])]

    async def count_bookings_for_tee_time(self, tee_time_id: str) -> int:
        query = """
            SELECT COUNT(*) AS total
            FROM tee_time_bookings
            WHERE tee_time_id = $1
        """
        rows = await self.db.select(query, (tee_time_id,))
        if not rows:
            return 0
        return int(rows[0].get("total") or 0)

    async def count_active_bookings_for_account_on_date(
        self, account_id: str, tee_date
    ) -> int:
        """
        Count an account's non-cancelled bookings for a given tee date.
        Used to enforce the daily booking limit.
        """
        if isinstance(tee_date, str):
            try:
                tee_date = date.fromisoformat(tee_date.split("T")[0])
            except ValueError:
                pass
        query = """
            SELECT COUNT(*) AS total
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            WHERE ttb.account_id = $1
              AND tt.tee_date = $2
              AND tt.is_cancelled = false
              AND ttb.booking_status != 'cancelled'
        """
        rows = await self.db.select(query, (account_id, tee_date))
        if not rows:
            return 0
        return int(rows[0].get("total") or 0)

    async def get_active_booking(self, account_id: str, current_date: date, current_time: time) -> Optional[Dict[str, Any]]:
        query = """
            SELECT 
                tt.id,
                tt.tee_date,
                tt.tee_time,
                tt.name,
                tt.category,
                tt.duration_minutes,
                tt.time_slot,
                tt.max_players,
                tt.current_players,
                tt.member_base_price,
                tt.non_member_base_price,
                tt.discount_percentage,
                tt.final_price,
                tt.is_available,
                tt.is_cancelled,
                tt.is_system_generated,
                tt.is_manual_override,
                tt.cancellation_reason,
                tt.notes,
                tt.created_at,
                tt.updated_at,
                ttb.id as booking_id,
                ttb.booking_reference,
                ttb.booking_date,
                ttb.players_count,
                ttb.total_price,
                ttb.booking_status,
                ttb.starter_checked_in_at,
                COALESCE(ttb.qr_code, p.qr_code) as qr_code
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            LEFT JOIN payments p ON ttb.payment_id = p.id
            WHERE ttb.account_id = $1
                AND ttb.booking_status IN ('success', 'confirmed')
                AND tt.tee_date = $2
                AND tt.tee_time <= $3
                AND (tt.tee_time + INTERVAL '1 minute' * tt.duration_minutes) >= $3
            ORDER BY tt.tee_time ASC
            LIMIT 1
        """
        rows = await self.db.select(query, (account_id, current_date, current_time))
        return rows[0] if rows else None

    async def get_next_booking(self, account_id: str, current_date: date, current_time: time) -> Optional[Dict[str, Any]]:
        query = """
            SELECT 
                tt.id,
                tt.tee_date,
                tt.tee_time,
                tt.name,
                tt.category,
                tt.duration_minutes,
                tt.time_slot,
                tt.max_players,
                tt.current_players,
                tt.member_base_price,
                tt.non_member_base_price,
                tt.discount_percentage,
                tt.final_price,
                tt.is_available,
                tt.is_cancelled,
                tt.is_system_generated,
                tt.is_manual_override,
                tt.cancellation_reason,
                tt.notes,
                tt.created_at,
                tt.updated_at,
                ttb.id as booking_id,
                ttb.booking_reference,
                ttb.booking_date,
                ttb.players_count,
                ttb.total_price,
                ttb.booking_status,
                ttb.starter_checked_in_at,
                COALESCE(ttb.qr_code, p.qr_code) as qr_code
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON ttb.tee_time_id = tt.id
            LEFT JOIN payments p ON ttb.payment_id = p.id
            WHERE ttb.account_id = $1
                AND ttb.booking_status IN ('success', 'confirmed')
                AND (
                    (tt.tee_date = $2 AND tt.tee_time > $3) OR
                    (tt.tee_date > $2)
                )
            ORDER BY tt.tee_date ASC, tt.tee_time ASC
            LIMIT 1
        """
        rows = await self.db.select(query, (account_id, current_date, current_time))
        return rows[0] if rows else None

    async def get_tee_time_for_update(self, tee_time_id: str) -> Optional[Dict[str, Any]]:
        """
        Get tee time with row-level lock to prevent concurrent modifications.
        Uses FOR UPDATE NOWAIT to fail fast if lock is held by another transaction.
        """
        query = """
            SELECT * FROM tee_times 
            WHERE id = $1 
            FOR UPDATE NOWAIT
        """
        try:
            rows = await self.db.select(query, (tee_time_id,))
            return dict(rows[0]) if rows else None
        except Exception as e:
            error_str = str(e).lower()
            # Handle lock acquisition failure - PostgreSQL error for NOWAIT
            if "could not obtain lock" in error_str or "lock not available" in error_str:
                from oguild.response import Error
                raise Error("Tee time is currently being booked by another user. Please try again.", 409)
            raise

    async def atomic_reserve_slots(
        self, 
        tee_time_id: str, 
        players_count: int,
        expected_current_players: int
    ) -> bool:
        """
        Atomically reserve slots using optimistic locking pattern.
        Returns True if reservation succeeded, False if slots are no longer available.
        
        Uses a single UPDATE with conditions to ensure atomicity:
        - Only updates if current_players matches expected value (optimistic lock)
        - Only updates if tee time is still available and not cancelled
        - Only updates if there's enough capacity for the players
        """
        query = """
            UPDATE tee_times 
            SET 
                current_players = current_players + $2,
                is_available = CASE 
                    WHEN (current_players + $2) >= max_players THEN false 
                    ELSE true 
                END,
                updated_at = NOW()
            WHERE id = $1 
                AND is_available = true 
                AND is_cancelled = false
                AND current_players = $3
                AND (current_players + $2) <= max_players
            RETURNING id
        """
        result = await self.db.select(query, (tee_time_id, players_count, expected_current_players))
        return len(result) > 0

    async def release_slots(
        self, 
        tee_time_id: str, 
        players_count: int
    ) -> Optional[Dict[str, Any]]:
        """
        Release previously reserved slots (used for rollback on payment
        failure and on cancellation). Returns the updated counters, or None
        when the tee time no longer exists.
        """
        # Relative decrement only. is_available is reopened only when the slot
        # had been closed *because it was full* (what atomic_reserve_slots
        # does); a slot an admin blocked while it still had room stays
        # blocked, and cancelled slots never reopen.
        query = """
            UPDATE tee_times 
            SET 
                current_players = GREATEST(0, current_players - $2),
                is_available = CASE
                    WHEN is_available = false
                         AND is_cancelled = false
                         AND current_players >= max_players
                         AND GREATEST(0, current_players - $2) < max_players
                    THEN true
                    ELSE is_available
                END,
                updated_at = NOW()
            WHERE id = $1 
            RETURNING id, current_players, max_players, is_available
        """
        result = await self.db.select(query, (tee_time_id, players_count))
        return dict(result[0]) if result else None
