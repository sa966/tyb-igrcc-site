from datetime import date, datetime, timedelta, timezone, time
from decimal import Decimal
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import json
import os
import secrets
import time as _time

from decouple import config
from oguild.logs import logger
from fastapi import HTTPException
from src.services.email import sender
from oguild.response import Error

from src import Database, database
from src.modules.account.manager import AccountManager
from src.modules.membership.active import active_membership_sql, club_today
from src.services.cache import cache
from src.services.notification import NotificationService
from src.services.payment import (
    CONFIRMED_BOOKING_STATUSES,
    Payment,
    is_payment_successful,
    run_after_commit,
)
from src.utils.qr_code import generate_payment_qr_code
from src.utils.sanitizer import get_local_datetime, parse_datetime

from .repository import TeeTimeRepository
from src.services.settings_service import WEEKDAY_SETTINGS_KEYS, match_price_band, settings_service

# Booking rules (booking settings section; read with these defaults).
DEFAULT_CANCELLATION_HOURS = 24
DEFAULT_CHECK_IN_OPENS_MINUTES_BEFORE = 60
DEFAULT_CHECK_IN_CLOSES_MINUTES_AFTER = 30
# How long an unpaid card booking holds its seats before the expiry sweep
# releases them. Sent to the app in quotes so its copy can't drift.
PAYMENT_HOLD_MINUTES = 2

LATE_PAYMENT_REFUND_REASON = (
    "Tee-time payment arrived after the booking was cancelled/expired "
    "and the seats could not be re-reserved"
)
DEFAULT_SLOT_CLOSURE_REASON = "This tee time was cancelled by the club"
CANCELLED_UNPAID_REFUND_REASON = (
    "Tee-time payment arrived after the unpaid booking was cancelled"
)
# Written by the expiry cleanup; with no actor it identifies an expiry cancel
# on rows from before cancellation_source existed.
PAYMENT_EXPIRY_CANCELLATION_REASON = "Payment not completed within time limit"
# tee_time_bookings.cancellation_source values.
CANCELLATION_SOURCE_PAYMENT_EXPIRY = "payment_expiry"
CANCELLATION_SOURCE_GOLFER = "golfer"
CANCELLATION_SOURCE_STAFF = "staff"
CANCELLATION_SOURCE_CLOSURE = "closure"
ABANDONED_CHECKOUT_REASON = "Payment not completed (golfer left checkout)"
# Lapsed holds are also released on reads, at most this often per worker, so
# a slot frees right when its hold runs out instead of at the next cron run.
LAPSED_HOLD_SWEEP_SECONDS = 15
_last_lapsed_hold_sweep = 0.0


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"true", "1", "yes", "on"}


def _naira(amount: Any) -> str:
    try:
        return f"₦{Decimal(str(amount or 0)):,.2f}"
    except Exception:
        return f"₦{amount}"


def _club_now() -> datetime:
    """Current wall-clock time at the club (Africa/Lagos), naive.

    tee_times.tee_date/tee_time are naive club-local values, while the DB
    session and datetime.utcnow() are UTC -- compare like with like. Uses
    CLUB_TIMEZONE, then TZ, and falls back to Africa/Lagos (not UTC).
    """
    tz_name = os.getenv("CLUB_TIMEZONE") or os.getenv("TZ") or "Africa/Lagos"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Africa/Lagos")
    return datetime.now(timezone.utc).astimezone(tz).replace(tzinfo=None)


class TeeTimeService:
    def __init__(self, db: Database = database):
        self.db = db
        self.repository = TeeTimeRepository(db)
        self.account_manager = AccountManager(db)
        self.notification_service = NotificationService()
        self.payment_manager = Payment(db)
        self.payment_expiry_minutes = PAYMENT_HOLD_MINUTES

    def _parse_offsets(self, csv: str) -> List[int]:
        try:
            values = [int(x.strip()) for x in csv.split(",") if x.strip()]
            return sorted(set([v for v in values if v > 0]), reverse=True)
        except Exception:
            return [1440, 60, 15]

    @staticmethod
    def _status_lower(value: Any) -> str:
        return str(value or "").strip().lower()

    @staticmethod
    def _parse_generation_time(value: Any) -> time:
        if isinstance(value, time):
            return value
        if isinstance(value, datetime):
            return value.time()
        value_str = str(value or "").strip()
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(value_str, fmt).time()
            except ValueError:
                continue
        raise Error(f"Invalid time format: {value_str}", 400)

    @staticmethod
    def _parse_generation_date(value: Any) -> date:
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, datetime):
            return value.date()
        value_str = str(value or "").strip()
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(value_str, fmt).date()
            except ValueError:
                continue
        raise Error(f"Invalid date format: {value_str}", 400)

    def _resolve_generation_schedule(
        self,
        tee_date: date,
        payload: Dict[str, Any],
        defaults: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        has_explicit_schedule = any(
            payload.get(key) is not None
            for key in (
                "start_time",
                "end_time",
                "time_interval_minutes",
                "interval_minutes",
            )
        )

        if has_explicit_schedule:
            start_time = self._parse_generation_time(
                payload.get("start_time", "05:30")
            )
            end_time = self._parse_generation_time(
                payload.get("end_time", "17:30")
            )
            interval_minutes = int(
                payload.get(
                    "time_interval_minutes",
                    payload.get("interval_minutes", 10),
                )
            )
            return {
                "start_time": start_time,
                "end_time": end_time,
                "interval_minutes": interval_minutes,
                "special_label": None,
            }

        # Every open day runs the configured window (tee_time_generation
        # start/end/interval); price bands decide price and women-only.
        defaults = defaults or {}
        try:
            start_time = self._parse_generation_time(defaults.get("start_time") or "05:30")
            end_time = self._parse_generation_time(defaults.get("end_time") or "17:30")
            interval_minutes = int(defaults.get("time_interval_minutes") or 10)
        except (Error, TypeError, ValueError):
            start_time, end_time, interval_minutes = time(5, 30), time(17, 30), 10
        special_label = "Kitty 3:00" if tee_date.weekday() == 5 else None

        return {
            "start_time": start_time,
            "end_time": end_time,
            "interval_minutes": interval_minutes,
            "special_label": special_label,
        }

    @staticmethod
    def _derive_time_slot(tee_time_value: time) -> str:
        # The tee sheet runs to 17:30, so evening starts at 16:00 (from 18:00
        # there were never any evening tee times to show).
        hour = tee_time_value.hour
        if 5 <= hour < 12:
            return "morning"
        if 12 <= hour < 16:
            return "afternoon"
        return "evening"

    @staticmethod
    def _derive_generated_slot_identity(
        slot_time: time, special_label: Optional[str] = None
    ) -> Dict[str, str]:
        if special_label == "Kitty 3:00" and slot_time == time(15, 0):
            return {"name": "Kitty 3:00", "category": "kitty"}
        return {
            "name": f"Tee Time {slot_time.strftime('%H:%M')}",
            "category": "regular",
        }

    def _normalize_tee_time_record_fields(
        self, record: Dict[str, Any]
    ) -> Dict[str, Any]:
        if not isinstance(record, dict):
            return record

        tee_time_value = record.get("tee_time")
        if isinstance(tee_time_value, str):
            try:
                tee_time_value = self._parse_generation_time(tee_time_value)
            except Error:
                tee_time_value = None

        if not record.get("name") and isinstance(tee_time_value, time):
            identity = self._derive_generated_slot_identity(
                tee_time_value,
                "Kitty 3:00" if str(record.get("category") or "").lower() == "kitty" else None,
            )
            record["name"] = identity["name"]

        record["category"] = str(record.get("category") or "regular").strip().lower()
        record["is_system_generated"] = bool(record.get("is_system_generated", False))
        record["is_manual_override"] = bool(record.get("is_manual_override", False))
        return record

    @staticmethod
    def _generate_booking_reference(account: Dict[str, Any]) -> str:
        first_name = str(
            account.get("first_name") or account.get("firstName") or ""
        ).strip()
        last_name = str(
            account.get("last_name") or account.get("lastName") or ""
        ).strip()
        tybid = str(account.get("tybid") or "").strip()
        prefix_source = tybid or f"{first_name[:1]}{last_name[:1]}".strip()
        prefix = "".join(ch for ch in prefix_source.upper() if ch.isalnum())[:3]
        if len(prefix) < 3:
            prefix = (prefix + "GUE")[:3]
        date_part = datetime.now(timezone.utc).strftime("%y%m%d")
        suffix = secrets.token_hex(4).upper()
        return f"{prefix}{date_part}{suffix}"

    @staticmethod
    def _identifier_matches_booking(
        booking: Dict[str, Any], identifier: str
    ) -> bool:
        needle = str(identifier or "").strip().lower()
        if not needle:
            return True

        values = [
            booking.get("id"),
            booking.get("booking_reference"),
            booking.get("payment_reference"),
            booking.get("account_id"),
            booking.get("tybid"),
            booking.get("username"),
            booking.get("phone_number"),
        ]
        for value in values:
            if str(value or "").strip().lower() == needle:
                return True

        full_name = " ".join(
            [
                str(booking.get("first_name") or "").strip(),
                str(booking.get("last_name") or "").strip(),
            ]
        ).strip()
        return needle in full_name.lower() if full_name else False

    def _build_starter_booking_state(
        self,
        booking: Dict[str, Any],
    ) -> Dict[str, Any]:
        booking_status = self._status_lower(booking.get("booking_status"))
        payment_status = self._status_lower(booking.get("payment_status"))
        is_manual = bool(booking.get("is_manual"))

        reasons: List[str] = []
        if booking_status not in {"success", "confirmed"}:
            reasons.append("booking_not_confirmed")
        if not booking.get("payment_id"):
            reasons.append("payment_not_recorded")
        elif not is_payment_successful(payment_status):
            reasons.append("payment_not_settled")

        return {
            **booking,
            # Aliased under an `account_` prefix (-> camelCased `accountFirstName`
            # etc. by serialize_response) to match what the starter web portal's
            # booking schema already expects -- the bare first_name/last_name/etc
            # keys above are kept too since _identifier_matches_booking reads them.
            "account_first_name": booking.get("first_name"),
            "account_last_name": booking.get("last_name"),
            "account_email": booking.get("email"),
            "account_username": booking.get("username"),
            "account_tybid": booking.get("tybid"),
            "account_phone_number": booking.get("phone_number"),
            "is_payment_valid": len(
                [r for r in reasons if r.startswith("payment_")]
            )
            == 0,
            "is_eligible_for_check_in": len(reasons) == 0,
            "eligibility_reasons": reasons,
            "is_manual_payment": is_manual,
            "is_starter_checked_in": bool(booking.get("starter_checked_in_at")),
        }

    @classmethod
    def _tee_datetime(cls, tee_date: Any, tee_time_value: Any) -> Optional[datetime]:
        """Naive club-local datetime of a slot, or None if unparseable."""
        if tee_date is None or tee_time_value is None:
            return None
        try:
            d = cls._parse_generation_date(tee_date)
            t = cls._parse_generation_time(tee_time_value)
        except Exception:
            return None
        return datetime.combine(d, t)

    # The starter desk books golfers who turn up for a slot that has just
    # gone off; golfers booking in the app can't.
    WALK_IN_GRACE_MINUTES = 60

    def _ensure_tee_time_not_past(self, tee_time_row: Dict[str, Any], grace_minutes: int = 0) -> None:
        tee_dt = self._tee_datetime(
            tee_time_row.get("tee_date"), tee_time_row.get("tee_time")
        )
        if tee_dt is not None and tee_dt + timedelta(minutes=grace_minutes) <= _club_now():
            raise Error("This tee time has already passed and can no longer be booked", 400)

    async def _booking_opens_at(self, tee_row: Dict[str, Any]) -> Optional[datetime]:
        """Club-local time golfers may start booking this tee time:
        booking.booking_window_days before it (0 = no limit)."""
        tee_dt = self._tee_datetime(tee_row.get("tee_date"), tee_row.get("tee_time"))
        window = self._int_setting(await settings_service.get_booking_settings() or {}, "booking_window_days", 0)
        return tee_dt - timedelta(days=window) if tee_dt is not None and window > 0 else None

    async def _booking_closes_at(self, tee_row: Dict[str, Any]) -> Optional[datetime]:
        """Club-local time golfers stop booking this tee date: the day's
        "booking closes at" setting on the tee date itself (None = no cut-off)."""
        tee_dt = self._tee_datetime(tee_row.get("tee_date"), tee_row.get("tee_time"))
        if tee_dt is None:
            return None
        day = (await settings_service.get_tee_time_day_pricing()).get(
            WEEKDAY_SETTINGS_KEYS[tee_dt.weekday()], {}
        )
        cutoff = str(day.get("booking_closes_at") or "").strip()
        try:
            hh, mm = (int(x) for x in cutoff.split(":"))
        except ValueError:
            return None
        return tee_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)

    async def _ensure_booking_open(self, tee_row: Dict[str, Any]) -> None:
        opens_at = await self._booking_opens_at(tee_row)
        if opens_at is not None and _club_now() < opens_at:
            raise Error(f"This tee time opens for booking on {opens_at.strftime('%a %d %b at %H:%M')}.", 400)
        closes_at = await self._booking_closes_at(tee_row)
        if closes_at is not None and _club_now() >= closes_at:
            raise Error(
                f"Booking for {closes_at.strftime('%a %d %b')} closed at {closes_at.strftime('%H:%M')}. "
                "Please see the starter at the course.",
                400,
            )

    async def _enforce_daily_booking_limit(
        self, account_id: str, tee_date
    ) -> None:
        """
        Raise a 400 error when the account has already reached the daily
        booking limit for the given tee date. A limit of 0 disables the check.
        """
        booking_settings = await settings_service.get_booking_settings()
        try:
            daily_limit = int(
                booking_settings.get("max_bookings_per_account_per_day", 4)
            )
        except (TypeError, ValueError):
            daily_limit = 4
        if daily_limit <= 0:
            return

        current_count = (
            await self.repository.count_active_bookings_for_account_on_date(
                account_id, tee_date
            )
        )
        if current_count >= daily_limit:
            raise Error(
                f"You have reached the daily booking limit of {daily_limit} tee times for this day. "
                "Please try a different day.",
                400,
            )

    # ------------------------------------------------------------------
    # Booking rules read from settings (booking section), with defaults.
    # ------------------------------------------------------------------

    @staticmethod
    def _int_setting(settings: Dict[str, Any], key: str, default: int) -> int:
        try:
            value = int(settings.get(key, default))
        except (TypeError, ValueError, AttributeError):
            return default
        return value if value >= 0 else default

    async def _booking_rules(self) -> Dict[str, int]:
        try:
            booking_settings = await settings_service.get_booking_settings() or {}
        except Exception as e:
            logger.error(f"Failed to load booking settings, using defaults: {e}")
            booking_settings = {}
        return {
            "cancellation_hours": self._int_setting(
                booking_settings, "booking_cancellation_hours", DEFAULT_CANCELLATION_HOURS
            ),
            "check_in_opens_minutes_before": self._int_setting(
                booking_settings,
                "check_in_opens_minutes_before",
                DEFAULT_CHECK_IN_OPENS_MINUTES_BEFORE,
            ),
            "check_in_closes_minutes_after": self._int_setting(
                booking_settings,
                "check_in_closes_minutes_after",
                DEFAULT_CHECK_IN_CLOSES_MINUTES_AFTER,
            ),
        }

    @staticmethod
    def cancellation_policy_text(hours: int) -> str:
        return (
            f"Free cancellation up to {hours}h before tee time — refunded to your wallet. "
            f"Within {hours}h of tee time bookings are non-refundable unless the club grants a refund."
        )

    # ------------------------------------------------------------------
    # Per-seat pricing
    # ------------------------------------------------------------------

    async def _tee_time_override_for(self, account_id: Optional[str]) -> Optional[Decimal]:
        """Admin-set per-golfer tee-time price (payment.tee_time_account_overrides),
        applied to that golfer's own seat only."""
        if not account_id:
            return None
        try:
            value = await settings_service.get_payment_tee_time_override(str(account_id))
        except Exception:
            return None
        if value is None:
            return None
        try:
            amount = Decimal(str(value)).quantize(Decimal("0.01"))
        except Exception:
            return None
        return amount if amount >= 0 else None

    async def booking_rate_for(self, account_id: str) -> Dict[str, Any]:
        """The rate this golfer's own seat is priced at for a booking today
        (same rules as compute_seat_pricing)."""
        override = await self._tee_time_override_for(account_id)
        if override is not None:
            return {"tier": "override", "price": float(override)}
        is_member = await self.repository.check_active_membership(str(account_id))
        return {"tier": "member" if is_member else "non_member", "price": None}

    async def compute_seat_pricing(
        self,
        tee_time_row: Dict[str, Any],
        booker_account_id: Optional[str],
        players_count: int,
        players_input: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """
        Price every seat of a booking (server-side; client totals are never
        trusted):
          * the booker's seat uses the booker's own membership on the tee date;
          * a named player (account_id) who is an active member on the tee
            date pays the member price, otherwise the non-member price;
          * guests (name only) and unnamed seats pay the non-member price;
          * an account with an admin-set tee-time override pays that amount
            for its own seat only.
        The booker pays the total. Raises Error(400) when a needed price is
        not configured.
        """
        players_count = int(players_count or 1)
        tee_date = tee_time_row.get("tee_date")
        discount = Decimal(str(tee_time_row.get("discount_percentage") or 0))

        def _final(raw: Any) -> Optional[Decimal]:
            if raw in (None, ""):
                return None
            try:
                base = Decimal(str(raw))
            except Exception:
                return None
            if base <= 0:
                return None
            return (base * (1 - discount / 100)).quantize(Decimal("0.01"))

        member_price = _final(tee_time_row.get("member_base_price"))
        non_member_price = _final(tee_time_row.get("non_member_base_price"))

        async def _price_account_seat(account_id: Optional[str]) -> Dict[str, Any]:
            override = await self._tee_time_override_for(account_id)
            if override is not None:
                return {"is_member": None, "price_tier": "override", "price": override}
            is_member = False
            if account_id:
                is_member = bool(
                    await self.repository.check_active_membership(str(account_id), tee_date)
                )
            return {
                "is_member": is_member,
                "price_tier": "member" if is_member else "non_member",
                "price": member_price if is_member else non_member_price,
            }

        seats: List[Dict[str, Any]] = []
        booker_seat = await _price_account_seat(booker_account_id)
        seats.append(
            {
                "position": 1,
                "kind": "booker",
                "account_id": str(booker_account_id) if booker_account_id else None,
                "name": None,
                **booker_seat,
            }
        )

        seen_accounts = {str(booker_account_id)} if booker_account_id else set()
        for entry in players_input or []:
            if len(seats) >= players_count:
                break
            if isinstance(entry, str):
                entry = {"account_id": entry}
            if not isinstance(entry, dict):
                continue
            entry_account_id = entry.get("account_id") or entry.get("accountId")
            name = str(entry.get("name") or "").strip() or None
            if entry_account_id:
                entry_account_id = str(entry_account_id)
                if entry_account_id in seen_accounts:
                    continue
                seen_accounts.add(entry_account_id)
                priced = await _price_account_seat(entry_account_id)
                seats.append(
                    {
                        "position": len(seats) + 1,
                        "kind": "player",
                        "account_id": entry_account_id,
                        "name": name,
                        **priced,
                    }
                )
            elif name:
                seats.append(
                    {
                        "position": len(seats) + 1,
                        "kind": "guest",
                        "account_id": None,
                        "name": name,
                        "is_member": False,
                        "price_tier": "non_member",
                        "price": non_member_price,
                    }
                )

        while len(seats) < players_count:
            seats.append(
                {
                    "position": len(seats) + 1,
                    "kind": "unnamed",
                    "account_id": None,
                    "name": None,
                    "is_member": False,
                    "price_tier": "non_member",
                    "price": non_member_price,
                }
            )

        for seat in seats:
            if seat["price"] is None:
                raise Error("Invalid tee time pricing. Please contact support.", 400)

        total = sum((seat["price"] for seat in seats), Decimal("0")).quantize(Decimal("0.01"))
        per_player = (total / Decimal(str(players_count))).quantize(Decimal("0.01"))
        return {
            "tee_time_id": str(tee_time_row.get("id")) if tee_time_row.get("id") else None,
            "tee_date": tee_date.isoformat() if hasattr(tee_date, "isoformat") else tee_date,
            "players_count": players_count,
            "currency": "NGN",
            "member_price": float(member_price) if member_price is not None else None,
            "non_member_price": float(non_member_price) if non_member_price is not None else None,
            "discount_percentage": float(discount),
            "seats": [{**seat, "price": float(seat["price"])} for seat in seats],
            "member_seats": sum(1 for s in seats if s["price_tier"] == "member"),
            "non_member_seats": sum(1 for s in seats if s["price_tier"] == "non_member"),
            "override_seats": sum(1 for s in seats if s["price_tier"] == "override"),
            "total": float(total),
            "price_per_player": float(per_player),
            "_total_decimal": total,
            "_per_player_decimal": per_player,
        }

    @staticmethod
    def _public_pricing(pricing: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in pricing.items() if not k.startswith("_")}

    async def quote_tee_time(
        self,
        tee_time_id: str,
        account_id: Optional[str],
        players_count: int,
        players_input: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """Price quote (per-seat breakdown + total) computed exactly as
        book_tee_time will charge it."""
        tee_time_row = await self.repository.get_data(
            "tee_times", filters={"id": str(tee_time_id)}, enrich=False
        )
        if isinstance(tee_time_row, dict) and "data" in tee_time_row:
            tee_time_row = tee_time_row["data"][0] if tee_time_row["data"] else None
        elif isinstance(tee_time_row, list):
            tee_time_row = tee_time_row[0] if tee_time_row else None
        if not tee_time_row:
            raise Error("Tee time not found", 404)

        booking_settings = await settings_service.get_booking_settings()
        max_players_allowed = booking_settings.get("max_players_per_tee_time", 4)
        try:
            players_count = int(players_count or 1)
        except (TypeError, ValueError):
            raise Error("players must be a number", 400)
        if not (1 <= players_count <= max_players_allowed):
            raise Error(f"Players count must be between 1 and {max_players_allowed}", 400)

        pricing = await self.compute_seat_pricing(
            tee_time_row, account_id, players_count, players_input
        )
        already_booked = await self._players_already_booked(
            str(tee_time_id), account_id, players_input
        )
        rules = await self._booking_rules()
        current_players = int(tee_time_row.get("current_players") or 0)
        max_players = int(tee_time_row.get("max_players") or 4)
        opens_at = await self._booking_opens_at(tee_time_row)
        not_open_yet = opens_at is not None and _club_now() < opens_at
        closes_at = await self._booking_closes_at(tee_time_row)
        closed_for_day = closes_at is not None and _club_now() >= closes_at
        return {
            **self._public_pricing(pricing),
            "available_spots": max(0, max_players - current_players),
            "is_bookable": bool(tee_time_row.get("is_available", True))
            and not bool(tee_time_row.get("is_cancelled"))
            and current_players + players_count <= max_players
            and not already_booked
            and not not_open_yet
            and not closed_for_day,
            "already_booked": already_booked,
            # Set while this tee date isn't open for booking yet (club time).
            "booking_opens_at": opens_at.isoformat(timespec="minutes") if not_open_yet else None,
            # The day's booking cut-off (club time), when one is set.
            "booking_closes_at": closes_at.isoformat(timespec="minutes") if closes_at else None,
            "cancellation_policy": {
                "free_cancellation_hours": rules["cancellation_hours"],
                "refund_method": "wallet",
                "text": self.cancellation_policy_text(rules["cancellation_hours"]),
            },
            "payment_hold_minutes": self.payment_expiry_minutes,
            "women_only": bool(tee_time_row.get("women_only")),
            "band_label": tee_time_row.get("band_label") or None,
        }

    async def send_upcoming_tee_time_reminders(self) -> Dict[str, Any]:
        """
        Send reminders to users for upcoming tee times based on configured offsets.
        """
        cron_settings = await settings_service.get_cronjob_settings()
        configured_offsets = cron_settings.get("tee_time_reminder_offsets_minutes")
        if isinstance(configured_offsets, list) and configured_offsets:
            reminder_offsets = sorted(
                {
                    int(v)
                    for v in configured_offsets
                    if str(v).strip().isdigit() and int(v) > 0
                },
                reverse=True,
            )
        else:
            reminder_offsets = self._parse_offsets(
                config("TEE_TIME_REMINDER_OFFSETS", default="1440,60,15")
            )

        # Tee times are naive club-local (Lagos) values; compare them with
        # club-local "now", not UTC (which fired every reminder an hour late).
        now = _club_now()
        sent_counts: Dict[int, int] = {
            offset: 0 for offset in reminder_offsets
        }

        date_today = now.date()
        date_tomorrow = date_today + timedelta(days=1)
        
        window_minutes = int(
            cron_settings.get(
                "tee_time_reminder_dispatch_window_minutes",
                config("REMINDER_DISPATCH_WINDOW_MINUTES", default="5"),
            )
        )
        results_total = 0
        window_start = now - timedelta(minutes=window_minutes)
        window_end = now + timedelta(minutes=window_minutes)

        for offset in reminder_offsets:
            rows = await self.repository.fetch_bookings_for_reminders(
                offset, window_start, window_end, date_today, date_tomorrow
            )

            if not rows:
                continue

            for row in rows:
                booking_id = str(row["booking_id"])
                account_id = str(row["account_id"])
                tee_date = row["tee_date"]
                tee_time_value = row["tee_time"]

                # Redis-based deduplication
                dedup_ttl = int(config("REMINDER_DEDUP_TTL_MINUTES", default="15")) * 60
                cache_key = f"tee-time-reminder:{booking_id}:{offset}"
                try:
                    if getattr(cache, "client", None) is not None:
                        was_set = await cache.client.set(cache_key, "1", ex=dedup_ttl, nx=True)
                        if not was_set:
                            continue
                except Exception as e:
                    logger.error(f"Redis dedupe failed for {cache_key}: {e}")

                account = await self.repository.get_data("accounts", filters={"id": account_id})

                tee_date_str = tee_date.isoformat() if hasattr(tee_date, "isoformat") else str(tee_date)
                tee_time_str = tee_time_value.strftime("%H:%M") if hasattr(tee_time_value, "strftime") else str(tee_time_value)

                try:
                    await self.notification_service.publish_user_notification(
                        user_id=account_id,
                        notification_type="tee_time_reminder",
                        title="Tee Time Reminder",
                        message=f"Reminder: Your tee time is at {tee_time_str} on {tee_date_str}",
                        data={
                            "booking_id": booking_id,
                            "tee_date": tee_date_str,
                            "tee_time": tee_time_str,
                            "offset_minutes": offset,
                        },
                        send_email=True,
                        idempotency_key=f"tee_time_reminder:{booking_id}:{offset}",
                    )
                except Exception as e:
                    logger.error(f"Failed to send notification for booking {booking_id}: {e}")

                sent_counts[offset] += 1
                results_total += 1

        # Tee-off pass: notify the booked account the moment the tee time
        # actually arrives (offset 0). Same dispatch window as the offsets
        # above, so a booking that just came due is caught on the next sweep.
        due_counts = 0
        try:
            due_rows = await self.repository.fetch_bookings_starting_soon(
                window_start, window_end
            )
        except Exception as e:
            logger.error(f"Failed to fetch tee-off-now bookings: {e}")
            due_rows = []

        for row in due_rows:
            booking_id = str(row["booking_id"])
            account_id = str(row["account_id"])
            course_name = str(row.get("course_name") or "the golf course")
            tee_date = row["tee_date"]
            tee_time_value = row["tee_time"]

            due_dedup_ttl = int(config("TEE_OFF_DEDUP_TTL_MINUTES", default="30")) * 60
            due_key = f"tee-time-off:{booking_id}"
            try:
                if getattr(cache, "client", None) is not None:
                    was_set = await cache.client.set(
                        due_key, "1", ex=due_dedup_ttl, nx=True
                    )
                    if not was_set:
                        continue
            except Exception as e:
                logger.error(f"Redis dedupe failed for {due_key}: {e}")

            tee_date_str = tee_date.isoformat() if hasattr(tee_date, "isoformat") else str(tee_date)
            tee_time_str = tee_time_value.strftime("%H:%M") if hasattr(tee_time_value, "strftime") else str(tee_time_value)

            try:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="round_started",
                    title="Time to Tee Off",
                    message=f"Your tee time at {course_name} is now ({tee_date_str} {tee_time_str}) — time to tee off!",
                    data={
                        "booking_id": booking_id,
                        "tee_time_id": str(row["tee_time_id"]),
                        "course_name": course_name,
                        "tee_date": tee_date_str,
                        "tee_time": tee_time_str,
                    },
                    action_url="/player/bookings",
                    idempotency_key=f"tee_offset_now:{booking_id}",
                )
            except Exception as e:
                logger.error(f"Failed to send tee-off notification for booking {booking_id}: {e}")

            due_counts += 1
            results_total += 1

        if due_counts:
            sent_counts[0] = due_counts

        return {"total": results_total, "by_offset": sent_counts}

    async def get_tee_times(self, filters: Dict[str, Any] = None) -> Dict[str, Any]:
        filters = filters or {}
        page = int(filters.get("page", 1))
        page_size = min(int(filters.get("page_size", 50)), 100)
        if page_size <= 0: page_size = 10
        if page <= 0: page = 1 # repo also handles this but good to sanitize here

        # Passing filters directly to repo
        response = await self.repository.get_filtered_tee_times(filters, page, page_size)
        
        # Enrich logic can stay in manager or be here. 
        # Since BaseManager.get_data enrichment is generic (fetching FKs), we might miss it if we use raw SQL in Repo.
        # But `get_filtered_tee_times` returns raw dicts. 
        # TeeTimes generally don't have FKs to fetch EXCEPT maybe created_by/updated_by or if bookings attached?
        # The manager `get_data` override called `enrich_references`.
        # For tee_times table, references might be minimal.
        # Let's assume enrichment is not heavily used for tee_times list OR implement manual enrichment if needed.
        # Looking at manager, it calls `self.enrich_references(response["data"])`.
        
        # If enrich ensures IDs are converted or related objects fetched, we might skip it for now unless critical.
        # Given complexity, let's return raw data first.
        
        resp = {
             "data": [
                 self._normalize_tee_time_record_fields(dict(row))
                 for row in response["data"]
             ],
             "meta": {
                 "total": response["total"],
                 "page": page,
                 "page_size": page_size,
                 "pages": (response["total"] + page_size - 1) // page_size if page_size > 0 else 0
             }
        }
        # To be safe, re-implement basic enrichment if we had access to BaseManager.enrich_references logic context.
        # But we don't easily. Assuming standard use case is fine.
        return resp

    async def get_account_bookings(self, filters: Dict[str, Any] = None) -> Dict[str, Any]:
        filters = filters or {}
        page = int(filters.get("page", 1))
        page_size = min(int(filters.get("page_size", 50)), 100)
        if page_size <= 0: page_size = 10
        if page <= 0: page = 1

        response = await self.repository.get_filtered_bookings(filters, page, page_size)
        
        return {
            "data": [
                self._normalize_tee_time_record_fields(dict(row))
                for row in response["data"]
            ],
            "meta": {
                "total": response["total"],
                "page": page,
                "page_size": page_size,
                "pages": (response["total"] + page_size - 1) // page_size if page_size > 0 else 0
            }
        }

    async def get_starter_bookings(
        self,
        identifier: Optional[str] = None,
        tee_date: Optional[str] = None,
        checked_in: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT
                ttb.id,
                ttb.tee_time_id,
                ttb.account_id,
                ttb.booking_reference,
                ttb.booking_date,
                ttb.players_count,
                ttb.total_price,
                ttb.price_per_player,
                ttb.booking_status,
                ttb.payment_id,
                ttb.starter_checked_in_at,
                ttb.starter_checked_in_by,
                ttb.starter_check_in_notes,
                ttb.price_breakdown,
                tt.tee_date,
                tt.tee_time,
                tt.name,
                tt.category,
                tt.time_slot,
                tt.is_system_generated,
                tt.is_manual_override,
                tt.is_cancelled AS tee_time_is_cancelled,
                a.first_name,
                a.last_name,
                a.username,
                a.email,
                a.tybid,
                a.phone_number,
                p.reference AS payment_reference,
                p.status AS payment_status,
                p.is_manual,
                pg.name AS payment_provider
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON tt.id = ttb.tee_time_id
            JOIN accounts a ON a.id = ttb.account_id
            LEFT JOIN payments p ON p.id = ttb.payment_id
            LEFT JOIN payment_gateways pg ON pg.id = p.gateway_id
        """
        params = ()
        if tee_date:
            try:
                selected_date = date.fromisoformat(str(tee_date))
            except ValueError:
                return []
            query += " WHERE tt.tee_date = $1"
            params = (selected_date,)
        query += " ORDER BY tt.tee_date DESC, tt.tee_time DESC, ttb.created_at DESC"
        rows = (await self.db.select(query, params)) or []

        result: List[Dict[str, Any]] = []
        for row in rows:
            state = self._build_starter_booking_state(dict(row))
            if identifier and not self._identifier_matches_booking(
                state, str(identifier)
            ):
                continue
            if checked_in is not None and bool(
                state.get("is_starter_checked_in")
            ) != bool(checked_in):
                continue
            result.append(self._normalize_tee_time_record_fields(state))
        if result:
            rules = await self._booking_rules()
            now = _club_now()
            for booking in result:
                window_error = self._describe_check_in_window(
                    booking.get("tee_date"), booking.get("tee_time"), rules, now
                )
                booking["is_check_in_window_open"] = window_error is None
                booking["check_in_window_error"] = window_error
        await self._attach_member_priced_seats(result)
        return result

    async def starter_check_in_booking(
        self,
        booking_id: str,
        checked_in_by: str,
        notes: Optional[str] = None,
        force: bool = False,
        force_reason: Optional[str] = None,
        can_force: bool = False,
    ) -> Dict[str, Any]:
        """
        Check a settled booking in at the starter desk. Allowed from
        `check_in_opens_minutes_before` (default 60) before to
        `check_in_closes_minutes_after` (default 30) after the tee time, on
        the tee date (club time, Africa/Lagos). Staff/admin (`can_force`) may
        override the window with force=True and a reason, which is recorded
        on the booking's starter_check_in_notes.
        """
        query = """
            SELECT
                ttb.id,
                ttb.tee_time_id,
                ttb.account_id,
                ttb.booking_reference,
                ttb.booking_date,
                ttb.players_count,
                ttb.total_price,
                ttb.price_per_player,
                ttb.booking_status,
                ttb.payment_id,
                ttb.starter_checked_in_at,
                ttb.starter_checked_in_by,
                ttb.starter_check_in_notes,
                ttb.price_breakdown,
                tt.tee_date,
                tt.tee_time,
                tt.name,
                tt.category,
                tt.time_slot,
                tt.is_system_generated,
                tt.is_manual_override,
                tt.is_cancelled AS tee_time_is_cancelled,
                a.first_name,
                a.last_name,
                a.username,
                a.email,
                a.tybid,
                a.phone_number,
                p.reference AS payment_reference,
                p.status AS payment_status,
                p.is_manual
            FROM tee_time_bookings ttb
            JOIN tee_times tt ON tt.id = ttb.tee_time_id
            JOIN accounts a ON a.id = ttb.account_id
            LEFT JOIN payments p ON p.id = ttb.payment_id
            WHERE ttb.id = $1
            LIMIT 1
        """
        rows = await self.db.select(query, (booking_id,))
        if not rows:
            raise Error("Tee time booking not found", 404)

        booking = self._build_starter_booking_state(dict(rows[0]))
        if not booking.get("is_eligible_for_check_in"):
            reasons = ", ".join(booking.get("eligibility_reasons") or [])
            raise Error(f"Booking is not eligible for starter check-in: {reasons}", 400)
        if bool(booking.get("tee_time_is_cancelled")):
            raise Error("This tee time has been cancelled; the booking cannot be checked in", 400)
        if booking["is_starter_checked_in"]:
            checked_in = self._normalize_tee_time_record_fields(booking)
            await self._attach_member_priced_seats([checked_in])
            return checked_in

        window_error = await self._check_in_window_error(
            booking.get("tee_date"), booking.get("tee_time")
        )
        if window_error:
            if not force:
                # Coded so the admin can offer a staff override for this
                # error only (not for eligibility errors).
                raise HTTPException(
                    status_code=400,
                    detail={"code": "CHECK_IN_WINDOW", "message": window_error},
                )
            if not can_force:
                raise Error("Only staff or admin can override the check-in window", 403)
            force_reason = str(force_reason or "").strip()
            if not force_reason:
                raise Error("A reason is required to override the check-in window", 400)
            override_note = (
                f"[Check-in window override by {checked_in_by} at "
                f"{_club_now().strftime('%Y-%m-%d %H:%M')} (club time): {force_reason}]"
            )
            notes = f"{override_note} {notes}".strip() if notes else override_note

        await self.repository.record_starter_check_in(
            booking_id, str(checked_in_by), datetime.now(timezone.utc), notes
        )

        refreshed = await self.db.select(query, (booking_id,))
        if not refreshed:
            raise Error("Tee time booking not found", 404)
        checked_in = self._build_starter_booking_state(dict(refreshed[0]))
        if not checked_in["is_starter_checked_in"]:
            raise Error("The booking changed before check-in. Refresh and try again", 409)
        checked_in = self._normalize_tee_time_record_fields(checked_in)
        await self._attach_member_priced_seats([checked_in])
        return checked_in

    # ------------------------------------------------------------------
    # Member-rate seats for named co-players (starter check-in)
    # ------------------------------------------------------------------
    # A named co-player who is an active member is priced at the member
    # rate (price_breakdown.seats[].price_tier == "member"). If that member
    # doesn't turn up, the starter collects the difference (non-member
    # price minus the member price for that seat) as a manual payment
    # linked to the booking, and the seat is re-marked non-member.


    @staticmethod
    def _parse_breakdown(value: Any) -> Optional[Dict[str, Any]]:
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return None
        return dict(value) if isinstance(value, dict) else None

    @staticmethod
    def _seat_difference(breakdown: Dict[str, Any], seat: Dict[str, Any]) -> Decimal:
        try:
            non_member = Decimal(str(breakdown.get("non_member_price")))
            seat_price = Decimal(str(seat.get("price")))
        except Exception:
            return Decimal("0")
        return max(Decimal("0"), (non_member - seat_price).quantize(Decimal("0.01")))

    @classmethod
    def member_priced_seats(
        cls, breakdown: Any, names: Optional[Dict[str, str]] = None
    ) -> List[Dict[str, Any]]:
        """Named co-player seats priced at the member rate (and ones whose
        difference has since been collected), for the starter's check-in
        view. The booker's own seat isn't listed -- they're the one
        checking in."""
        breakdown = cls._parse_breakdown(breakdown)
        if not breakdown:
            return []
        names = names or {}
        out: List[Dict[str, Any]] = []
        for seat in breakdown.get("seats") or []:
            if not isinstance(seat, dict) or seat.get("kind") != "player" or not seat.get("account_id"):
                continue
            collected = seat.get("member_difference")
            if seat.get("price_tier") != "member" and not collected:
                continue
            account_id = str(seat["account_id"])
            if collected:
                member_price = collected.get("member_price")
                difference = collected.get("amount")
            else:
                member_price = seat.get("price")
                difference = float(cls._seat_difference(breakdown, seat))
            out.append(
                {
                    "position": seat.get("position"),
                    "account_id": account_id,
                    "member_name": names.get(account_id) or seat.get("name") or "Member",
                    "member_price": member_price,
                    "non_member_price": breakdown.get("non_member_price"),
                    "difference": difference,
                    "difference_collected": bool(collected),
                    "collection": collected or None,
                }
            )
        return out

    async def _attach_member_priced_seats(self, bookings: List[Dict[str, Any]]) -> None:
        """Add `member_priced_seats` to each starter booking row (one name
        lookup for the lot)."""
        account_ids = set()
        for booking in bookings:
            for seat in self.member_priced_seats(booking.get("price_breakdown")):
                account_ids.add(seat["account_id"])
        names: Dict[str, str] = {}
        if account_ids:
            rows = await self.db.select(
                "SELECT id, first_name, last_name FROM accounts WHERE id = ANY($1::uuid[])",
                (list(account_ids),),
            )
            for row in rows or []:
                row = dict(row)
                full = " ".join(
                    p for p in (row.get("first_name"), row.get("last_name")) if p
                ).strip()
                if full:
                    names[str(row.get("id"))] = full
        for booking in bookings:
            booking["member_priced_seats"] = self.member_priced_seats(
                booking.get("price_breakdown"), names
            )

    async def _ladies_thursday_payment_type_id(
        self, tee_time: Any
    ) -> Optional[str]:
        """The ladies-kitty payment type when the tee slot is a women-only
        (Ladies' morning) slot and an active 'ladies_thursday' split is set up.
        Whether a slot is women-only is driven entirely by the configurable
        women_only tee-time pricing bands (Thursday mornings, 05:30-12:00 by
        default), so a slot outside that window -- e.g. once the course opens
        to everyone from noon -- is not women-only and routes normally, with
        the wallet allowed again. The booker is already guaranteed female here
        because _enforce_women_only rejects anyone else before payment.
        Otherwise None (the normal tee_time routing applies)."""
        if not isinstance(tee_time, dict) or not bool(tee_time.get("women_only")):
            return None
        rows = await self.db.select(
            """
            SELECT pt.id FROM payment_types pt
            WHERE pt.code = 'ladies_thursday' AND COALESCE(pt.is_active, true)
              AND EXISTS (
                  SELECT 1 FROM payment_account_split_rules r
                  WHERE r.payment_type_id = pt.id AND r.is_active
                    AND r.paystack_split_code IS NOT NULL
              )
            LIMIT 1
            """,
            (),
        )
        return str(rows[0]["id"]) if rows else None

    async def _tee_time_payment_type_id(self) -> Optional[str]:
        payment_type = await self.repository.get_data(
            "payment_types", filters={"code": "tee_time"}, enrich=False
        )
        if isinstance(payment_type, dict) and payment_type.get("data"):
            return payment_type["data"][0].get("id")
        if isinstance(payment_type, dict) and payment_type.get("id"):
            return payment_type["id"]
        if isinstance(payment_type, list) and payment_type:
            return payment_type[0].get("id")
        return None

    async def starter_collect_member_difference(
        self,
        booking_id: str,
        position: Any,
        collected_by: str,
        method: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Someone other than the named member is playing a member-priced
        seat: charge the difference (non-member minus member price for that
        seat) to the booker's TYB wallet -- every payment goes through the
        wallet, there is no cash/POS at the desk -- and re-mark the seat as
        non-member in the booking's price_breakdown. `method` is ignored
        (kept so older clients still work)."""
        try:
            position = int(position)
        except (TypeError, ValueError):
            raise Error("Choose the seat to collect for", 400)
        method = "wallet"
        note = (str(note).strip()[:500] or None) if note else None

        async with self.db.transaction():
            rows = await self.db.select(
                """
                SELECT b.id, b.account_id, b.tee_time_id, b.booking_reference, b.booking_status,
                       b.price_breakdown, tt.tee_date
                FROM tee_time_bookings b LEFT JOIN tee_times tt ON tt.id = b.tee_time_id
                WHERE b.id = $1 FOR UPDATE OF b
                """,
                (booking_id,),
            )
            if not rows:
                raise Error("Tee time booking not found", 404)
            booking = dict(rows[0])
            # Only at the desk on the day: an old round can't be charged later.
            if booking.get("tee_date") != _club_now().date():
                raise Error("The difference can only be charged on the tee date", 400)
            if self._status_lower(booking.get("booking_status")) not in CONFIRMED_BOOKING_STATUSES:
                raise Error("Only confirmed bookings can take a seat difference", 400)
            breakdown = self._parse_breakdown(booking.get("price_breakdown"))
            seats = [dict(s) for s in (breakdown or {}).get("seats") or [] if isinstance(s, dict)]
            index = next(
                (i for i, s in enumerate(seats) if int(s.get("position") or 0) == position),
                None,
            )
            if breakdown is None or index is None:
                raise Error("That seat isn't on this booking", 404)
            seat = seats[index]
            if seat.get("member_difference"):
                raise Error("The difference for this seat has already been collected", 409)
            if seat.get("kind") != "player" or seat.get("price_tier") != "member":
                raise Error("That seat wasn't priced at the member rate for a named member", 400)
            difference = self._seat_difference(breakdown, seat)
            if difference <= 0:
                raise Error("There's no difference to collect for this seat", 400)

            payment_type_id = await self._tee_time_payment_type_id()
            if not payment_type_id:
                raise Error("The tee time payment type isn't configured", 500)

            booker_id = str(booking.get("account_id") or "")
            if not booker_id:
                raise Error("This booking has no booker to charge", 400)
            wallet = await self.db.select("SELECT balance FROM wallets WHERE account_id = $1", (booker_id,))
            balance = Decimal(str(wallet[0]["balance"])) if wallet else Decimal("0")
            if balance < difference:
                raise Error(
                    f"The booker's wallet has ₦{balance:,.0f} but ₦{difference:,.0f} is needed. "
                    "Ask them to top up their TYB wallet in the app, then try again.",
                    400,
                )
            # Debit + payment + seat change commit or roll back together.
            payment = await self.payment_manager.pay_from_wallet(
                account_id=booker_id,
                amount=float(difference),
                payment_type_id=str(payment_type_id),
                refund_on_failure=False,
                metadata={
                    "booking_id": str(booking["id"]),
                    "tee_time_id": str(booking.get("tee_time_id")),
                    "booking_type": "tee_time",
                    "entry_mode": "member_rate_difference",
                    "seat_position": position,
                    "member_account_id": seat.get("account_id"),
                    "collected_by": str(collected_by),
                },
                notes=note
                or f"Member rate difference, seat {position} ({booking.get('booking_reference') or booking['id']})",
            )

            member_price = seat.get("price")
            collection = {
                "amount": float(difference),
                "member_price": member_price,
                "payment_id": str(payment.get("payment_id")) if payment.get("payment_id") else None,
                "payment_reference": payment.get("payment_reference"),
                "method": method,
                "note": note,
                "collected_by": str(collected_by),
                "collected_at": datetime.now(timezone.utc).isoformat(),
            }
            seats[index] = {
                **seat,
                "is_member": False,
                "price_tier": "non_member",
                "price": breakdown.get("non_member_price"),
                "member_difference": collection,
            }
            breakdown["seats"] = seats
            breakdown["member_seats"] = sum(1 for s in seats if s.get("price_tier") == "member")
            breakdown["non_member_seats"] = sum(1 for s in seats if s.get("price_tier") == "non_member")
            breakdown["collected_differences_total"] = float(
                Decimal(str(breakdown.get("collected_differences_total") or 0)) + difference
            )
            await self.repository.update_data(
                "tee_time_bookings", str(booking["id"]), {"price_breakdown": breakdown}
            )

        try:
            await self.notification_service.publish_user_notification(
                user_id=booker_id,
                notification_type="tee_time_booking",
                title="Seat difference charged to your wallet",
                message=(
                    f"₦{difference:,.0f} was charged to your TYB wallet: seat {position} on booking "
                    f"{booking.get('booking_reference') or ''} was booked at the member rate but played by a non-member."
                ),
                data={"booking_id": str(booking["id"]), "amount": float(difference), "seat_position": position},
                action_url="/player/bookings",
            )
        except Exception as e:
            logger.error(f"Seat difference notice failed for booking {booking['id']}: {e}")

        return {
            "booking_id": str(booking["id"]),
            "position": position,
            "amount": float(difference),
            "payment_id": collection["payment_id"],
            "payment_reference": collection["payment_reference"],
            "price_breakdown": breakdown,
            "member_priced_seats": self.member_priced_seats(breakdown),
        }

    async def _check_in_window_error(
        self, tee_date: Any, tee_time_value: Any
    ) -> Optional[str]:
        rules = await self._booking_rules()
        return self._describe_check_in_window(tee_date, tee_time_value, rules, _club_now())

    @classmethod
    def _describe_check_in_window(
        cls, tee_date: Any, tee_time_value: Any, rules: Dict[str, int], now: datetime
    ) -> Optional[str]:
        tee_dt = cls._tee_datetime(tee_date, tee_time_value)
        if tee_dt is None:
            return "Booking has no valid tee date/time"
        opens_at = tee_dt - timedelta(minutes=rules["check_in_opens_minutes_before"])
        closes_at = tee_dt + timedelta(minutes=rules["check_in_closes_minutes_after"])
        if now.date() != tee_dt.date():
            return (
                f"Check-in is only allowed on the tee date ({tee_dt.date()}); "
                f"today is {now.date()}"
            )
        if now < opens_at:
            return (
                f"Check-in opens at {opens_at.strftime('%H:%M')} "
                f"({rules['check_in_opens_minutes_before']} minutes before the {tee_dt.strftime('%H:%M')} tee time)"
            )
        if now > closes_at:
            return (
                f"Check-in closed at {closes_at.strftime('%H:%M')} "
                f"({rules['check_in_closes_minutes_after']} minutes after the {tee_dt.strftime('%H:%M')} tee time)"
            )
        return None

    async def _resolve_starter_booking_account(
        self, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        def _single(result: Any) -> Optional[Dict[str, Any]]:
            if isinstance(result, dict) and result.get("data"):
                return result["data"][0]
            if isinstance(result, dict) and result.get("id"):
                return result
            if isinstance(result, list):
                return result[0] if result else None
            return None

        account_id = payload.get("account_id") or payload.get("accountId")
        if account_id:
            account = _single(await self.repository.get_data(
                "accounts", filters={"id": account_id}
            ))
            if account:
                return account
            raise Error("Account not found", 404)

        tybid = payload.get("tybid") or payload.get("tybId")
        if tybid:
            from src.modules.authentication.identity import tybid_from_membership_no

            account = _single(await self.repository.get_data(
                "accounts", filters={"tybid": tybid_from_membership_no(tybid)}
            ))
            if account:
                return account
            raise Error("No member found with that Membership ID", 404)

        email = str(payload.get("email") or "").strip().lower()
        if email:
            account = await self.account_manager.get_account_by_email(email)
            if account:
                return account

        phone_number = payload.get("phone_number") or payload.get("phoneNumber")
        if phone_number:
            account = await self.account_manager.get_account_by_phone(
                str(phone_number)
            )
            if account:
                return account

        if (
            payload.get("first_name")
            and payload.get("last_name")
            and (phone_number or email)
        ):
            guest_account = await self.account_manager.create_guest_account(
                {
                    **payload,
                    "email": email or None,
                    "send_welcome_email": bool(email),
                }
            )
            account = await self.account_manager.get_account(
                str(guest_account["id"])
            )
            if account:
                return account

        raise Error(
            "Provide account_id, TYBID, email, or phone_number. Guest booking also requires first_name and last_name.",
            400,
        )

    async def _ensure_course_open(self, tee_date: Any) -> None:
        """
        Reject booking a tee time on a weekday the course is closed (set in
        admin tee-time settings). Covers tee times generated before the day
        was closed, which generation alone can't retract.
        """
        if not tee_date:
            return
        tee_date = self._parse_generation_date(tee_date)
        closed_reason = await settings_service.get_tee_time_closure(tee_date)
        if closed_reason:
            raise Error(
                f"The course is closed on {tee_date.strftime('%A')}s ({closed_reason}). "
                "Pick another day.",
                400,
            )

    async def starter_book_tee_time(
        self,
        tee_time_id: str,
        payload: Dict[str, Any],
        created_by: str,
    ) -> Dict[str, Any]:
        account = await self._resolve_starter_booking_account(payload)
        account_id = str(account.get("id"))
        players_count = int(payload.get("players_count") or 1)
        special_requests = payload.get("special_requests")
        notes = payload.get("notes")
        auto_check_in = bool(
            payload.get("auto_check_in", payload.get("autoCheckIn", False))
        )

        booking_request = {
            "tee_time_id": str(tee_time_id),
            "account_id": account_id,
            "players_count": players_count,
            "special_requests": special_requests,
        }

        tee_time = await self.repository.get_data(
            "tee_times", filters={"id": str(tee_time_id)}
        )
        if isinstance(tee_time, dict) and tee_time.get("data"):
            tee_time = tee_time["data"][0]
        if not tee_time:
            raise Error("Tee time not found", 404)

        # Walk-ins pay from the golfer's TYB wallet like every other booking
        # (there is no cash/POS at the desk); seats are reserved here, then
        # debit + confirmed booking commit together below.
        booking_settings = await settings_service.get_booking_settings()
        max_players_allowed = booking_settings.get("max_players_per_tee_time", 4)
        if not (1 <= players_count <= max_players_allowed):
            raise Error(
                f"Players count must be between 1 and {max_players_allowed}", 400
            )

        async with self.db.transaction():
            locked_tee_time = await self.repository.get_tee_time_for_update(
                str(tee_time_id)
            )
            if not locked_tee_time:
                raise Error("Tee time not found", 404)
            if not bool(locked_tee_time.get("is_available", True)):
                raise Error("Tee time is not available", 400)
            if bool(locked_tee_time.get("is_cancelled", False)):
                raise Error("Tee time has been cancelled", 400)
            self._ensure_tee_time_not_past(locked_tee_time, grace_minutes=self.WALK_IN_GRACE_MINUTES)
            await self._ensure_course_open(locked_tee_time.get("tee_date"))

            current_players = int(locked_tee_time.get("current_players") or 0)
            max_players = int(locked_tee_time.get("max_players") or 4)
            if current_players + players_count > max_players:
                available_spots = max_players - current_players
                if available_spots <= 0:
                    raise Error("Tee time is fully booked", 400)
                raise Error(
                    f"Not enough space. Available spots: {available_spots}", 400
                )

            await self._enforce_daily_booking_limit(
                account_id, locked_tee_time.get("tee_date")
            )

            reservation_success = await self.repository.atomic_reserve_slots(
                tee_time_id=str(tee_time_id),
                players_count=players_count,
                expected_current_players=current_players,
            )
            if not reservation_success:
                raise Error(
                    "Booking failed - slots were just taken by another user. Please try again.",
                    409,
                )

        # Same per-seat pricing as the golfer path (member / non-member /
        # per-golfer override seats).
        try:
            pricing = await self.compute_seat_pricing(
                locked_tee_time, account_id, players_count, payload.get("players")
            )
        except Exception:
            await self.repository.release_slots(str(tee_time_id), players_count)
            raise
        total_decimal = pricing["_total_decimal"]
        per_player_decimal = pricing["_per_player_decimal"]

        total_decimal = pricing["_total_decimal"]
        per_player_decimal = pricing["_per_player_decimal"]
        golfer_name = " ".join(
            x for x in [account.get("first_name"), account.get("last_name")] if x
        ) or "The golfer"

        payment_type_id = await self._tee_time_payment_type_id()
        if not payment_type_id:
            await self.repository.release_slots(str(tee_time_id), players_count)
            raise Error("The tee time payment type isn't configured", 500)
        wallet = await self.db.select("SELECT balance FROM wallets WHERE account_id = $1", (account_id,))
        balance = Decimal(str(wallet[0]["balance"])) if wallet else Decimal("0")
        if balance < total_decimal:
            await self.repository.release_slots(str(tee_time_id), players_count)
            raise Error(
                f"{golfer_name}'s wallet has ₦{balance:,.0f} but ₦{total_decimal:,.0f} is needed. "
                "Ask them to top up their TYB wallet in the app, then try again.",
                400,
            )

        try:
            async with self.db.transaction():
                await self._reject_if_already_booked(str(tee_time_id), str(account_id), payload.get("players"), lock=True)
                payment = await self.payment_manager.pay_from_wallet(
                    account_id=account_id,
                    amount=float(total_decimal),
                    payment_type_id=str(payment_type_id),
                    metadata={
                        "account_id": account_id,
                        "tee_time_id": str(tee_time_id),
                        "booking_type": "tee_time",
                        "entry_mode": "starter_booking",
                        "collected_by": str(created_by),
                    },
                    notes=notes or "Walk-in tee time paid from wallet",
                    refund_on_failure=False,
                )
                booking_result = await self.repository.create_data(
                    "tee_time_bookings",
                    {
                        "tee_time_id": str(tee_time_id),
                        "account_id": account_id,
                        "players_count": players_count,
                        "total_price": total_decimal,
                        "price_per_player": per_player_decimal,
                        "booking_status": "confirmed",
                        "payment_id": payment["payment_id"],
                        "special_requests": special_requests,
                        "booking_reference": self._generate_booking_reference(account),
                        "price_breakdown": self._public_pricing(pricing),
                    },
                )
                if not booking_result:
                    raise Error("Failed to create booking", 500)
                booking_id = (
                    booking_result.get("id")
                    if isinstance(booking_result, dict)
                    else booking_result[0].get("id")
                )
        except (Error, HTTPException):
            await self.repository.release_slots(str(tee_time_id), players_count)
            raise
        except Exception as e:
            logger.error(f"Walk-in wallet booking failed for tee time {tee_time_id}: {e}")
            await self.repository.release_slots(str(tee_time_id), players_count)
            raise Error("Wallet payment failed. The wallet was not charged.", 500)

        starter_players = payload.get("players")
        if isinstance(starter_players, list) and starter_players:
            await self._persist_booking_players(
                str(booking_id), account_id, starter_players, players_count
            )
        try:
            # QR code + confirmation notice, as for a golfer's wallet booking.
            await self.confirm_payment_and_booking(str(booking_id), provider="manual")
        except Exception as e:
            logger.error(f"Failed to finalize walk-in booking {booking_id}: {e}")
        rows = await self.db.select("SELECT * FROM tee_time_bookings WHERE id = $1", (str(booking_id),))
        final_booking = dict(rows[0]) if rows else {"id": str(booking_id)}

        auto_check_in_skipped = None
        if auto_check_in:
            # Only inside the check-in window; outside it the booking
            # still stands and the golfer is checked in later.
            window_error = await self._check_in_window_error(
                locked_tee_time.get("tee_date"), locked_tee_time.get("tee_time")
            )
            if window_error:
                auto_check_in_skipped = window_error
            else:
                final_booking = await self.starter_check_in_booking(
                    str(booking_id),
                    checked_in_by=str(created_by),
                    notes=payload.get("check_in_notes") or notes,
                )
        return {
            "booking": self._normalize_tee_time_record_fields(final_booking),
            "payment": payment,
            "account": {
                "id": account.get("id"),
                "first_name": account.get("first_name"),
                "last_name": account.get("last_name"),
                "username": account.get("username"),
                "tybid": account.get("tybid"),
            },
            "is_manual_payment": False,
            "paid_from_wallet": True,
            "price_breakdown": self._public_pricing(pricing),
            "auto_check_in_skipped": auto_check_in_skipped,
        }

    async def get_existing_generation_dates(
        self, start_date: date, end_date: date
    ) -> List[date]:
        """Return distinct tee_dates that already have slots within the range."""
        return await self.repository.get_existing_generation_dates(
            start_date, end_date
        )

    async def generate_tee_times(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        start_date = payload.get("start_date")
        end_date = payload.get("end_date")
        has_explicit_pricing = (
            payload.get("member_base_price") is not None
            or payload.get("non_member_base_price") is not None
        )
        explicit_member_base_price = payload.get("member_base_price", 1000.0)
        explicit_non_member_base_price = payload.get("non_member_base_price", 10000.0)
        discount_percentage = payload.get("discount_percentage", 0.0)
        notes = payload.get("notes")

        if explicit_member_base_price < 0:
            raise Error("Member base price cannot be negative", 400)
        if explicit_non_member_base_price < 0:
            raise Error("Non-member base price cannot be negative", 400)
        if not (0 <= discount_percentage <= 100):
            raise Error("Discount percentage must be between 0 and 100", 400)
        if not all([start_date, end_date]):
            raise Error("start_date and end_date are required", 400)

        # Closed weekdays are skipped whether prices come from the request or
        # from the per-day settings.
        day_pricing = await settings_service.get_tee_time_day_pricing()
        weekday_settings_keys = (
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        )
        try:
            generation_defaults = await settings_service.get_tee_time_generation_settings()
        except Exception:
            generation_defaults = {}

        try:
            start_date_value = self._parse_generation_date(start_date)
            end_date_value = self._parse_generation_date(end_date)
        except Error:
            raise
        except Exception as e:
            raise Error(f"Invalid date/time format: {str(e)}", 400)

        if start_date_value > end_date_value:
            raise Error("start_date must be before or equal to end_date", 400)

        tee_times = []

        current_date_value = start_date_value
        while current_date_value <= end_date_value:
            day_key = weekday_settings_keys[current_date_value.weekday()]
            day_settings = day_pricing[day_key]
            if not day_settings["is_open"]:
                # e.g. Monday course maintenance -- generate nothing for this date.
                current_date_value += timedelta(days=1)
                continue
            if not has_explicit_pricing:
                member_base_price = day_settings["member_price"]
                non_member_base_price = day_settings["non_member_price"]
            else:
                member_base_price = explicit_member_base_price
                non_member_base_price = explicit_non_member_base_price

            schedule = self._resolve_generation_schedule(
                current_date_value, payload, generation_defaults
            )
            bands = day_settings.get("bands") or []
            start_time_value = schedule["start_time"]
            end_time_value = schedule["end_time"]
            interval_minutes = int(schedule["interval_minutes"])
            special_label = schedule.get("special_label")

            if interval_minutes <= 0:
                raise Error("Time interval must be greater than 0", 400)
            if start_time_value > end_time_value:
                raise Error(
                    "Start time must be before or equal to end time", 400
                )

            current_time_value = datetime.combine(
                current_date_value, start_time_value
            )
            end_time_boundary = datetime.combine(
                current_date_value, end_time_value
            )

            while current_time_value <= end_time_boundary:
                slot_time = current_time_value.time()
                slot_notes = notes
                slot_identity = self._derive_generated_slot_identity(
                    slot_time, special_label
                )
                if (
                    special_label == "Kitty 3:00"
                    and slot_time == time(15, 0)
                ):
                    slot_notes = (
                        f"{notes} | Kitty 3:00" if notes else "Kitty 3:00"
                    )
                band = match_price_band(bands, slot_time, current_date_value)
                slot_member_price = member_base_price
                slot_non_member_price = non_member_base_price
                if band:
                    slot_member_price = band["member_price"]
                    slot_non_member_price = band["non_member_price"]

                tee_time_data = {
                    "tee_date": current_date_value,
                    "tee_time": slot_time,
                    "name": slot_identity["name"],
                    "category": slot_identity["category"],
                    "duration_minutes": interval_minutes,
                    "time_slot": self._derive_time_slot(slot_time),
                    "max_players": 4,
                    "current_players": 0,
                    "member_base_price": Decimal(str(slot_member_price)),
                    "non_member_base_price": Decimal(
                        str(slot_non_member_price)
                    ),
                    "discount_percentage": Decimal(
                        str(discount_percentage)
                    ),
                    "final_price": None,
                    "is_available": True,
                    "is_cancelled": False,
                    "is_system_generated": True,
                    "is_manual_override": False,
                    "women_only": bool(band and band.get("women_only")),
                    "band_label": (band.get("label") or None) if band else None,
                    "notes": slot_notes,
                }
                tee_times.append(tee_time_data)
                current_time_value += timedelta(minutes=interval_minutes)

            current_date_value += timedelta(days=1)

        if not tee_times:
            raise Error("No tee times could be generated with the given parameters", 400)

        # Existing slots in the range are left exactly as they are (bookings,
        # current_players, is_cancelled, admin edits) -- only gaps are filled.
        async with self.db.transaction():
            created = await self.repository.insert_tee_times_skip_existing(tee_times)

        return {
            "count": len(tee_times),
            "created": created,
            "skipped_existing": max(0, len(tee_times) - created),
        }

    async def sync_pricing_to_settings(self) -> Dict[str, Any]:
        """
        Push the current per-weekday pricing from settings onto already-generated
        future tee_times rows. generate_tee_times() only snapshots pricing at
        creation time, so a later settings change never reaches rows created
        earlier -- this brings existing, unbooked, future slots back in line.
        """
        weekday_settings_keys = (
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        )
        day_pricing = await settings_service.get_tee_time_day_pricing()
        today = date.today()

        updated_by_day: Dict[str, int] = {}
        total_updated = 0
        for python_weekday, day_key in enumerate(weekday_settings_keys):
            day_settings = day_pricing[day_key]
            # Postgres EXTRACT(DOW): 0=Sunday..6=Saturday. Python weekday(): 0=Monday..6=Sunday.
            pg_dow = (python_weekday + 1) % 7
            updated = await self.repository.bulk_update_pricing_for_weekday(
                pg_dow,
                day_settings["member_price"],
                day_settings["non_member_price"],
                today,
                day_settings.get("bands") or [],
            )
            updated_by_day[day_key] = updated
            total_updated += updated

        return {"updated_by_day": updated_by_day, "total_updated": total_updated}

    async def bulk_update_pricing(
        self, payload: Dict[str, Any], actor_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Re-price existing (non-cancelled) tee times by date range + time
        range (inclusive), optionally on some weekdays only. Changed slots
        become manual overrides so a settings pricing sync won't undo them.
        Bookings keep what they paid (they store their own price).
        """
        payload = payload or {}
        try:
            start_date = self._parse_generation_date(payload.get("start_date"))
            end_date = self._parse_generation_date(payload.get("end_date"))
        except Error:
            raise Error("start_date and end_date must be dates (YYYY-MM-DD)", 400)
        if start_date > end_date:
            raise Error("start_date must be before or equal to end_date", 400)
        try:
            start_time = datetime.strptime(str(payload.get("start_time") or ""), "%H:%M").time()
            end_time = datetime.strptime(str(payload.get("end_time") or ""), "%H:%M").time()
        except ValueError:
            raise Error("start_time and end_time must be times (HH:MM)", 400)
        if start_time > end_time:
            raise Error("start_time must be before or equal to end_time", 400)

        weekday_keys = (
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        )
        pg_dows = None
        weekdays = payload.get("weekdays")
        if weekdays is not None:
            if not isinstance(weekdays, list) or not weekdays:
                raise Error("weekdays must be a non-empty list of weekday names", 400)
            pg_dows = []
            for day in weekdays:
                key = str(day or "").strip().lower()
                if key not in weekday_keys:
                    raise Error(f"Unknown weekday: {day}", 400)
                pg_dows.append((weekday_keys.index(key) + 1) % 7)

        changes: Dict[str, Any] = {}
        for field, column in (
            ("member_price", "member_base_price"),
            ("non_member_price", "non_member_base_price"),
        ):
            if payload.get(field) is None:
                continue
            value = payload.get(field)
            if isinstance(value, bool):
                raise Error(f"{field} must be a number", 400)
            try:
                price = Decimal(str(value))
            except Exception:
                raise Error(f"{field} must be a number", 400)
            if not price.is_finite() or price < 0:
                raise Error(f"{field} must be 0 or more", 400)
            changes[column] = price
        if payload.get("women_only") is not None:
            value = payload.get("women_only")
            if isinstance(value, bool):
                changes["women_only"] = value
            elif str(value).strip().lower() in ("true", "false"):
                changes["women_only"] = str(value).strip().lower() == "true"
            else:
                raise Error("women_only must be true or false", 400)
        if "band_label" in payload:
            label = payload.get("band_label")
            if label is not None and not isinstance(label, str):
                raise Error("band_label must be text or null", 400)
            label = (label or "").strip() or None
            if label and len(label) > 60:
                raise Error("band_label must be 60 characters or fewer", 400)
            changes["band_label"] = label
        if not changes:
            raise Error(
                "Provide at least one change: member_price, non_member_price, women_only or band_label",
                400,
            )
        dry_run = _truthy(payload.get("dry_run"))

        async with self.db.transaction():
            rows = await self.repository.find_tee_times_for_bulk_pricing(
                start_date, end_date, start_time,
                end_time.replace(second=59, microsecond=999999), pg_dows,
            )
            with_bookings = sum(1 for row in rows if row.get("has_bookings"))
            updated = 0
            if rows and not dry_run:
                updated = await self.repository.apply_bulk_pricing(
                    [str(row["id"]) for row in rows], changes
                )
                try:
                    await self.repository.log_bulk_pricing_audit(rows, changes, actor_id)
                except Exception as e:
                    logger.error(f"Bulk pricing audit log failed: {e}")
                    raise

        return {
            "matched": len(rows),
            "updated": updated,
            "with_bookings": with_bookings,
            "dry_run": dry_run,
        }

    @staticmethod
    def _single_account(account: Any) -> Optional[Dict[str, Any]]:
        if isinstance(account, list):
            account = account[0] if account else None
        if isinstance(account, dict) and isinstance(account.get("data"), list):
            account = account["data"][0] if account["data"] else None
        return account if isinstance(account, dict) else None

    @staticmethod
    def _ladies_error(status_code: int, code: str, message: str, **extra: Any) -> HTTPException:
        return HTTPException(
            status_code=status_code, detail={"code": code, "message": message, **extra}
        )

    async def _reject_if_already_booked(
        self, tee_time_id: str, booker_id: Optional[str], players_input: Optional[List[Any]], lock: bool = False
    ) -> None:
        """One live booking per person per day (booker or named player).
        With lock=True, call inside the transaction that inserts the booking,
        so two bookings sent at the same moment can't both pass."""
        if lock:
            ids = [booker_id] + [
                (p.get("account_id") or p.get("accountId")) if isinstance(p, dict) else p
                for p in (players_input or [])
            ]
            await self.repository.lock_accounts_for_tee_date(ids, tee_time_id)
        already_booked = await self._players_already_booked(tee_time_id, booker_id, players_input)
        if already_booked:
            names = [p["name"] for p in already_booked]
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "player_already_booked",
                    "message": "Already booked on this day: " + ", ".join(names) + ". One booking per player per day.",
                    "player_names": names,
                    "account_ids": [p["account_id"] for p in already_booked],
                },
            )

    async def _players_already_booked(
        self, tee_time_id: str, booker_id: Optional[str], players_input: Optional[List[Any]]
    ) -> List[Dict[str, str]]:
        """Booker / named players who already have a place in a booking on
        this tee time's date (one booking per person per day)."""
        ids: List[str] = []
        for entry in [booker_id, *(players_input or [])]:
            if isinstance(entry, dict):
                entry = entry.get("account_id") or entry.get("accountId")
            if entry and str(entry) not in ids:
                ids.append(str(entry))
        rows = await self.repository.find_accounts_already_in_tee_time(tee_time_id, ids, booker_id)
        return [
            {
                "account_id": str(r.get("id")),
                "name": f"{r.get('first_name') or ''} {r.get('last_name') or ''}".strip() or "A player",
            }
            for r in rows
        ]

    async def _enforce_women_only(
        self,
        tee_time_row: Dict[str, Any],
        booker: Optional[Dict[str, Any]],
        players_input: Optional[List[Any]],
        players_count: int,
        guests_confirmed_women: bool,
    ) -> None:
        """Women-only (Ladies' morning) slots: the booker and every named
        member must be female; guests and unnamed seats need the booker to
        confirm they're women. Staff/starter bookings don't come through here."""
        if not bool(tee_time_row.get("women_only")):
            return
        gender = str((booker or {}).get("gender") or "").strip().lower()
        if not gender:
            raise self._ladies_error(
                403,
                "gender_required",
                "Ladies' morning is for women. Add your gender in your profile to book.",
            )
        if gender != "female":
            raise self._ladies_error(
                403, "ladies_only", "This tee time is reserved for Ladies' morning."
            )

        booker_id = str((booker or {}).get("id") or "")
        seen = {booker_id} if booker_id else set()
        account_ids: List[str] = []
        guest_seats = 0
        named_seats = 1
        for entry in players_input or []:
            if named_seats >= players_count:
                break
            if isinstance(entry, str):
                entry = {"account_id": entry}
            if not isinstance(entry, dict):
                continue
            entry_account_id = entry.get("account_id") or entry.get("accountId")
            if entry_account_id:
                entry_account_id = str(entry_account_id)
                if entry_account_id in seen:
                    continue
                seen.add(entry_account_id)
                account_ids.append(entry_account_id)
                named_seats += 1
            elif str(entry.get("name") or "").strip():
                guest_seats += 1
                named_seats += 1
        guest_seats += max(0, players_count - named_seats)

        if account_ids:
            accounts = await self.repository.get_accounts_for_gender_check(account_ids)
            by_id = {str(a.get("id")): a for a in accounts}
            offending = []
            for player_id in account_ids:
                account = by_id.get(player_id) or {}
                if str(account.get("gender") or "").strip().lower() != "female":
                    name = (
                        f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip()
                        or "A player"
                    )
                    offending.append(name)
            if offending:
                raise self._ladies_error(
                    400,
                    "ladies_only_players",
                    "Ladies' morning is for women only. Remove: " + ", ".join(offending) + ".",
                    player_names=offending,
                )
        if guest_seats and not guests_confirmed_women:
            raise self._ladies_error(
                400,
                "ladies_only_guests",
                "Ladies' morning is for women only. Confirm your guests are women to book.",
            )

    async def book_tee_time(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Book a tee time with proper concurrency handling.
        
        Uses a two-phase approach:
        1. Acquire row-level lock and validate availability
        2. Atomically reserve slots with optimistic locking
        3. Initialize payment (with rollback on failure)
        4. Create booking record
        """
        # Set only for card bookings, which hold seats until paid.
        payment_expires_at: Optional[str] = None
        tee_time_id = data.get("tee_time_id")
        account_id = data.get("account_id")
        players_count = data.get("players_count", 1)
        special_requests = data.get("special_requests")
        provider = str(data.get("provider") or "paystack").strip().lower()

        # Get max players from settings
        booking_settings = await settings_service.get_booking_settings()
        max_players_allowed = booking_settings.get("max_players_per_tee_time", 4)
        
        if not (1 <= players_count <= max_players_allowed):
            raise Error(f"Players count must be between 1 and {max_players_allowed}", 400)
        if not account_id:
            raise Error("Account ID is required", 400)

        from src.utils.email_gate import require_verified_email

        account = await self.repository.get_data("accounts", filters={"id": account_id})
        email = require_verified_email(account if isinstance(account, dict) else None)

        # A golfer retrying after an abandoned payment: their earlier unpaid
        # attempt(s) that day are replaced by this one, and the seats freed.
        for stale_id in await self.repository.get_own_pending_bookings_on_tee_date(account_id, tee_time_id):
            try:
                await self.cancel_tee_time_booking(
                    stale_id,
                    "Replaced by a new booking",
                    only_if_pending=True,
                    cancellation_source=CANCELLATION_SOURCE_GOLFER,
                )
            except Exception as e:
                logger.warning(f"Couldn't release pending booking {stale_id}: {e}")

        # Start transaction for atomic operations
        async with self.db.transaction():
            # Phase 1: Get tee time with row-level lock to prevent concurrent modifications
            try:
                tee_time = await self.repository.get_tee_time_for_update(tee_time_id)
            except Error:
                # Re-raise concurrency errors (409)
                raise
            except Exception as e:
                logger.error(f"Error acquiring lock for tee time {tee_time_id}: {e}")
                raise Error("Failed to process booking. Please try again.", 500)
            
            if not tee_time:
                raise Error("Tee time not found", 404)

            if not bool(tee_time.get("is_available", True)):
                raise Error("Tee time is not available", 400)
            if bool(tee_time.get("is_cancelled", False)):
                raise Error("Tee time has been cancelled", 400)
            self._ensure_tee_time_not_past(tee_time)
            await self._ensure_booking_open(tee_time)
            await self._ensure_course_open(tee_time.get("tee_date"))
            await self._reject_if_already_booked(str(tee_time_id), str(account_id), data.get("players"))
            await self._enforce_women_only(
                tee_time,
                self._single_account(account),
                data.get("players"),
                players_count,
                _truthy(data.get("guests_confirmed_women")),
            )

            current_players = tee_time.get("current_players", 0)
            max_players = tee_time.get("max_players", 4)

            if current_players + players_count > max_players:
                available_spots = max_players - current_players
                if available_spots <= 0:
                    raise Error("Tee time is fully booked", 400)
                raise Error(f"Not enough space. Available spots: {available_spots}", 400)

            await self._enforce_daily_booking_limit(
                account_id, tee_time.get("tee_date")
            )

            # Phase 2: Atomically reserve slots using optimistic locking
            reservation_success = await self.repository.atomic_reserve_slots(
                tee_time_id=tee_time_id,
                players_count=players_count,
                expected_current_players=current_players
            )
            
            if not reservation_success:
                # Another request beat us to it - slots were taken
                raise Error(
                    "Booking failed - slots were just taken by another user. Please try again.",
                    409
                )

        # Note: Outside the transaction - we've committed the slot reservation
        # If payment fails, we need to release the slots
        
        # Per-seat pricing, computed server-side (client totals are never
        # trusted): members' seats at the member price, guests/unnamed seats
        # at the non-member price, per-golfer overrides on that golfer's seat.
        try:
            pricing = await self.compute_seat_pricing(
                tee_time, account_id, players_count, data.get("players")
            )
        except Exception as e:
            await self.repository.release_slots(tee_time_id, players_count)
            if isinstance(e, Error):
                raise
            logger.error(f"Pricing failed for tee time {tee_time_id}: {e}")
            raise Error("Invalid tee time pricing. Please contact support.", 400)

        total_decimal = pricing["_total_decimal"]
        per_player_decimal = pricing["_per_player_decimal"]
        if total_decimal <= 0:
            await self.repository.release_slots(tee_time_id, players_count)
            raise Error("Invalid booking amount computed.", 400)

        price_breakdown = self._public_pricing(pricing)
        price_per_player = float(per_player_decimal)
        total_price = float(total_decimal)

        payment_metadata = {
            "tee_time_id": tee_time_id,
            "account_id": account_id,
            "players_count": players_count,
            "booking_type": "tee_time",
            "seat_pricing": [
                {"position": seat["position"], "price_tier": seat["price_tier"], "price": seat["price"]}
                for seat in price_breakdown["seats"]
            ],
        }

        payment_type = await self.repository.get_data("payment_types", filters={"code": "tee_time"}, enrich=False)
        payment_type_id = None
        if payment_type:
            if isinstance(payment_type, dict) and "data" in payment_type and payment_type["data"]:
                payment_type_id = payment_type["data"][0].get("id")
            elif isinstance(payment_type, dict) and payment_type.get("id"):
                payment_type_id = payment_type["id"]
            elif isinstance(payment_type, list) and payment_type:
                payment_type_id = payment_type[0].get("id")

        if not payment_type_id:
            logger.warning("Could not find payment_type_id for 'tee_time'. Split rules will not be applied.")

        # Women-only (Ladies' morning) slots settle to the ladies kitty (its
        # own Paystack split) and must be paid directly, never from the wallet
        # (a wallet top-up was already split to the club account). Slots open
        # to everyone -- e.g. from noon once the morning band ends -- fall
        # through to normal tee_time routing with the wallet allowed.
        ladies_payment_type_id = await self._ladies_thursday_payment_type_id(
            tee_time
        )
        if ladies_payment_type_id:
            if provider == "wallet":
                raise Error(
                    "Ladies' Thursday tee times are paid by card, bank transfer or USSD, not from the wallet.",
                    400,
                )
            payment_type_id = ladies_payment_type_id

        if provider == "wallet":
            # Wallet debit, payment record and the booking (inserted straight
            # as confirmed -- no pending window the expiry cleanup could
            # cancel after the money left the wallet) commit or roll back as
            # one unit. On any failure the rollback undoes the debit and the
            # reserved seats are released.
            try:
                async with self.db.transaction():
                    await self._reject_if_already_booked(str(tee_time_id), str(account_id), data.get("players"), lock=True)
                    payment_init = await self.payment_manager.pay_from_wallet(
                        account_id=account_id,
                        amount=total_price,
                        payment_type_id=payment_type_id,
                        metadata=payment_metadata,
                        account_allocations=data.get("account_allocations"),
                        notes="Tee time booking paid from wallet",
                        refund_on_failure=False,
                    )
                    booking_result = await self.repository.create_data(
                        "tee_time_bookings",
                        {
                            "tee_time_id": tee_time_id,
                            "account_id": account_id,
                            "players_count": players_count,
                            "total_price": Decimal(str(total_price)),
                            "price_per_player": Decimal(str(price_per_player)),
                            "booking_status": "confirmed",
                            "payment_id": payment_init["payment_id"],
                            "special_requests": special_requests,
                            "price_breakdown": price_breakdown,
                        },
                    )
                    if not booking_result:
                        raise Error("Failed to create booking", 500)
            except (Error, HTTPException):
                # e.g. insufficient wallet balance -- surface the real message.
                await self.repository.release_slots(tee_time_id, players_count)
                raise
            except Exception as e:
                logger.error(f"Wallet booking failed for tee time {tee_time_id}: {e}")
                await self.repository.release_slots(tee_time_id, players_count)
                raise Error("Wallet payment failed. Your wallet was not charged.", 500)
        else:
            # Phase 3: Initialize payment - rollback slots on failure
            try:
                if provider == "apple_iap":
                    payment_init = await self.payment_manager.create_external_payment(
                        amount=total_price,
                        email=email,
                        currency="NGN",
                        gateway_name="apple_iap",
                        method="apple_iap",
                        metadata=payment_metadata,
                        payment_type_id=payment_type_id,
                        account_allocations=data.get("account_allocations"),
                    )
                else:
                    payment_init = await self.payment_manager.initialize_payment(
                        amount=total_price,
                        email=email,
                        currency="NGN",
                        gateway_name="paystack",
                        metadata=payment_metadata,
                        callback_url=data.get("callback_url"),
                        payment_type_id=payment_type_id,
                        account_allocations=data.get("account_allocations"),
                    )
            except Error:
                # A real, meaningful error -- release the slots but let the
                # original message/status through rather than mask it as a
                # generic 500.
                await self.repository.release_slots(tee_time_id, players_count)
                raise
            except Exception as e:
                # Payment initialization failed - release the reserved slots
                logger.error(f"Payment initialization failed for tee time {tee_time_id}: {e}")
                await self.repository.release_slots(tee_time_id, players_count)
                raise Error("Payment initialization failed. Please try again.", 500)

            payment_expires_at = (datetime.now(timezone.utc) + timedelta(minutes=self.payment_expiry_minutes)).isoformat()

            booking_data = {
                "tee_time_id": tee_time_id,
                "account_id": account_id,
                "players_count": players_count,
                "total_price": Decimal(str(total_price)),
                "price_per_player": Decimal(str(price_per_player)),
                "booking_status": "pending",
                "payment_id": payment_init["payment_id"],
                "payment_expires_at": payment_expires_at,
                "special_requests": special_requests,
                "price_breakdown": price_breakdown,
            }

            # Phase 4: Create booking record
            try:
                async with self.db.transaction():
                    await self._reject_if_already_booked(str(tee_time_id), str(account_id), data.get("players"), lock=True)
                    booking_result = await self.repository.create_data("tee_time_bookings", booking_data)
                if not booking_result:
                    # Shouldn't happen, but handle gracefully
                    await self.repository.release_slots(tee_time_id, players_count)
                    raise Error("Failed to create booking", 500)
            except Exception as e:
                logger.error(f"Failed to create booking record: {e}")
                await self.repository.release_slots(tee_time_id, players_count)
                raise

        booking_id = booking_result.get("id") if isinstance(booking_result, dict) else booking_result[0].get("id")

        players_input = data.get("players")
        if isinstance(players_input, list) and players_input:
            await self._persist_booking_players(
                booking_id, account_id, players_input, players_count
            )

        if provider == "wallet":
            # The booking is already confirmed; this only attaches the QR
            # code and sends the confirmation notifications. verify_payment()
            # branches on the payment's is_manual flag, so "manual" is right.
            try:
                await self.confirm_payment_and_booking(booking_id, provider="manual")
            except Exception as e:
                logger.error(f"Failed to finalize wallet-paid booking {booking_id}: {e}")

        # Wallet bookings are already paid -- no "complete payment" nudge.
        if provider != "wallet":
            try:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="tee_time_booking",
                    title="Tee Time Booking Created",
                    message=(
                        "Your tee time booking has been created. Please complete payment "
                        f"within the next {self.payment_expiry_minutes} minutes."
                    ),
                    data={
                        "booking_id": booking_id,
                        "tee_time_id": tee_time_id,
                        "payment_reference": payment_init["payment_reference"],
                        "total_amount": total_price,
                        "action_required": True,
                    },
                    is_action_required=True,
                    action_url=f"/api/v1/tee_times/bookings/{booking_id}/confirm-payment/",
                    send_email=False,
                    idempotency_key=f"tee_time_booking_created:{booking_id}",
                )
            except Exception as e:
                logger.error(f"Failed to send booking notification: {e}")

        # Broadcast tee time update to all connected clients
        try:
            new_current = current_players + players_count
            new_available = new_current < max_players
            await self.notification_service.notify_tee_time_update(
                tee_time_id=tee_time_id,
                current_players=new_current,
                max_players=max_players,
                is_available=new_available
            )
        except Exception as e:
            logger.error(f"Failed to broadcast tee time update: {e}")

        return {
            "booking_id": booking_id,
            "payment_id": payment_init["payment_id"],
            "payment_reference": payment_init["payment_reference"],
            "authorization_url": payment_init.get("authorization_url"),
            "access_code": payment_init.get("access_code"),
            "total_amount": total_price,
            "currency": "NGN",
            "status": payment_init["status"],
            "split_code": payment_init.get("split_code"),
            "provider": provider,
            "price_breakdown": price_breakdown,
            # When the unpaid seat hold lapses, so the app can say so.
            # (wallet bookings are confirmed immediately and have none).
            "payment_expires_at": payment_expires_at,
        }

    async def _persist_booking_players(
        self,
        booking_id: str,
        primary_account_id: str,
        players_input: List[Any],
        players_count: int,
    ) -> None:
        """
        Best-effort: record who's actually coming on a booking (existing
        members by account_id, or guests by name/email), on top of the
        booker's own account. Purely identification metadata for the
        starter/front desk — never blocks or rolls back the booking itself.
        """
        rows: List[Dict[str, Any]] = [
            {
                "booking_id": booking_id,
                "account_id": primary_account_id,
                "is_primary": True,
                "position": 1,
            }
        ]
        position = 2
        for entry in players_input:
            if not isinstance(entry, dict) or len(rows) >= players_count:
                continue
            entry_account_id = entry.get("account_id")
            if entry_account_id and str(entry_account_id) == str(primary_account_id):
                continue  # already recorded as the primary row
            name = (entry.get("name") or "").strip() or None
            email = (entry.get("email") or "").strip() or None
            if not entry_account_id and not name:
                continue  # nothing identifiable to store
            rows.append(
                {
                    "booking_id": booking_id,
                    "account_id": entry_account_id,
                    "is_primary": False,
                    "guest_name": None if entry_account_id else name,
                    "guest_email": None if entry_account_id else email,
                    "position": position,
                }
            )
            position += 1

        if len(rows) <= 1:
            return
        # One insert per row, not a single bulk call — create_data derives
        # each batch's column set from filter_null_fields, which strips None
        # fields per-record independently; a mixed batch (rows with vs.
        # without guest_name/guest_email) ends up with inconsistent column
        # counts across rows and asyncpg rejects the query.
        for row in rows:
            try:
                await self.repository.create_data("tee_time_booking_players", row)
            except Exception as e:
                logger.error(f"Failed to persist booking player (position {row.get('position')}) for booking {booking_id}: {e}")

    async def _wallet_note(self, account_id: str, payment: Dict[str, Any]) -> Optional[str]:
        """'Paid from your TYB wallet: ₦X · Balance: ₦Y' for wallet payments."""
        if str(payment.get("method") or "").lower() != "wallet":
            return None
        rows = await self.db.select("SELECT balance FROM wallets WHERE account_id = $1", (str(account_id),))
        balance = Decimal(str(rows[0]["balance"])) if rows else Decimal("0")
        amount = Decimal(str(payment.get("amount") or 0))
        return f"Paid from your TYB wallet: ₦{amount:,.2f} · Balance: ₦{balance:,.2f}"

    async def notify_booking_players(self, booking_id: str) -> None:
        """Tell everyone the booker added that they're on the tee time:
        members get an in-app notice, push and email; a guest whose email
        belongs to an account is told as that member, other guests with an
        email get an email. Safe to call twice (idempotency keys)."""
        rows = await self.db.select(
            """
            SELECT b.account_id, t.tee_date, t.tee_time, a.first_name, a.last_name
            FROM tee_time_bookings b
            JOIN tee_times t ON t.id = b.tee_time_id
            LEFT JOIN accounts a ON a.id = b.account_id
            WHERE b.id = $1
            """,
            (str(booking_id),),
        )
        if not rows:
            return
        b = dict(rows[0])
        booker_id = str(b.get("account_id") or "")
        booker = f"{b.get('first_name') or ''} {b.get('last_name') or ''}".strip() or "A golfer"
        tee_date, tee_time = b.get("tee_date"), b.get("tee_time")
        when = " at ".join(
            x for x in [
                tee_date.strftime("%a %d %b") if hasattr(tee_date, "strftime") else str(tee_date or ""),
                tee_time.strftime("%H:%M") if hasattr(tee_time, "strftime") else str(tee_time or "")[:5],
            ] if x
        )
        title = "You've been added to a tee time"
        message = f"{booker} booked you on {when}."
        for p in await self.get_booking_players(str(booking_id)):
            try:
                player_id = p.get("account_id")
                if not player_id and p.get("guest_email"):
                    match = await self.db.select(
                        "SELECT id FROM accounts WHERE lower(email) = lower($1) AND is_active LIMIT 1",
                        (p["guest_email"].strip(),),
                    )
                    player_id = match[0]["id"] if match else None
                if player_id:
                    if str(player_id) == booker_id:
                        continue
                    # About their own booking, so it ignores muted categories.
                    await self.notification_service.publish_user_notification(
                        user_id=str(player_id),
                        notification_type="tee_time_booking",
                        title=title,
                        message=message,
                        data={"booking_id": str(booking_id), "tee_date": str(tee_date or ""), "tee_time": str(tee_time or "")},
                        action_url="/player/bookings",
                        send_email=True,
                        force_in_app=True,
                        idempotency_key=f"tee_time_player_added:{booking_id}:{player_id}",
                    )
                elif p.get("guest_email"):
                    await sender.send_notification_email(
                        recipient_email=p["guest_email"],
                        recipient_name=p.get("guest_name") or "",
                        subject=title,
                        message=message + " See you at the course.",
                    )
            except Exception as e:
                logger.error(f"Failed to notify booking player for {booking_id}: {e}")

    async def public_availability(
        self, date_str: Optional[str] = None, window_days: int = 7
    ) -> Optional[Dict[str, Any]]:
        """Read-only tee-sheet availability for the public website.

        Without a date: a summary of today's open slots and the next open time.
        With ?date=YYYY-MM-DD: every slot that day as open/taken. Returns None
        for a malformed date so the caller can answer 400. No PII -- just
        times and whether each is still bookable (free seats, not past,
        available, not cancelled)."""
        now = _club_now()
        today = now.date()
        cutoff = now.time()
        days = [today + timedelta(days=i) for i in range(max(1, window_days) + 1)]

        rows = await self.db.select(
            """
            SELECT tee_date, tee_time, current_players, max_players
            FROM tee_times
            WHERE tee_date = ANY($1) AND is_available = true AND is_cancelled = false
            ORDER BY tee_date, tee_time
            """,
            (days,),
        ) or []

        def hhmm(t: Any) -> str:
            return t.strftime("%H:%M") if hasattr(t, "strftime") else str(t)[:5]

        def is_open(d: date, t: Any, cur: Optional[int], mx: Optional[int]) -> bool:
            if cur is not None and mx is not None and cur >= mx:
                return False
            if d < today:
                return False
            if d == today and t <= cutoff:
                return False
            return True

        by_day: Dict[date, List[Dict[str, str]]] = {}
        for r in rows:
            d, t = r["tee_date"], r["tee_time"]
            by_day.setdefault(d, []).append(
                {"time": hhmm(t), "state": "open" if is_open(d, t, r.get("current_players"), r.get("max_players")) else "taken"}
            )

        if date_str:
            try:
                d = date.fromisoformat(date_str)
            except (ValueError, TypeError):
                return None
            return {"date": date_str, "slots": by_day.get(d, [])}

        today_slots = by_day.get(today, [])
        open_today = sum(1 for s in today_slots if s["state"] == "open")
        nxt: Optional[Dict[str, str]] = None
        for d in days:
            o = next((s for s in by_day.get(d, []) if s["state"] == "open"), None)
            if o:
                nxt = {"date": d.isoformat(), "time": o["time"]}
                break
        return {
            "date": today.isoformat(),
            "openToday": open_today,
            "totalToday": len(today_slots),
            "next": nxt,
            "days": [d.isoformat() for d in days],
        }

    async def get_flight_players(self, booking_id: str) -> List[Dict[str, Any]]:
        """Everyone on a confirmed booking for this booking's tee time
        (bookers, named members and guests), deduplicated, booking order."""
        rows = await self.db.select(
            """
            WITH flight AS (
                SELECT fb.id, fb.account_id, fb.created_at
                FROM tee_time_bookings fb
                WHERE fb.tee_time_id = (SELECT tee_time_id FROM tee_time_bookings WHERE id = $1)
                  AND (fb.id = $1 OR fb.booking_status IN ('success', 'confirmed'))
            )
            SELECT p.account_id, p.guest_name, p.guest_email, a.first_name, a.last_name,
                   a.profile_image_url, f.created_at, COALESCE(p.position, 0) AS position
            FROM flight f
            JOIN tee_time_booking_players p ON p.booking_id = f.id
            LEFT JOIN accounts a ON a.id = p.account_id
            UNION ALL
            SELECT f.account_id, NULL, NULL, a.first_name, a.last_name,
                   a.profile_image_url, f.created_at, 0
            FROM flight f
            JOIN accounts a ON a.id = f.account_id
            ORDER BY created_at, position
            """,
            (str(booking_id),),
        )
        out, seen = [], set()
        for r in rows or []:
            r = dict(r)
            key = str(r["account_id"]) if r.get("account_id") else f"guest:{r.get('guest_name')}:{r.get('guest_email')}"
            if key in seen:
                continue
            seen.add(key)
            r["position"] = len(out) + 1
            r.pop("created_at", None)
            out.append(r)
        return out

    async def get_slot_flight(self, tee_time_id: str) -> List[Dict[str, Any]]:
        """Show current membership for players on confirmed bookings."""
        rows = await self.db.select(
            f"""
            WITH flight AS (
                SELECT fb.id, fb.account_id, fb.created_at
                FROM tee_time_bookings fb
                WHERE fb.tee_time_id = $1
                  AND fb.booking_status IN ('success', 'confirmed')
            ), players AS (
                SELECT p.account_id, p.guest_name, a.first_name, a.last_name,
                       a.membership_number, a.profile_image_url, f.created_at,
                       COALESCE(p.position, 0) AS position
                FROM flight f
                JOIN tee_time_booking_players p ON p.booking_id = f.id
                LEFT JOIN accounts a ON a.id = p.account_id
                UNION ALL
                SELECT f.account_id, NULL, a.first_name, a.last_name,
                       a.membership_number, a.profile_image_url, f.created_at, 0
                FROM flight f
                JOIN accounts a ON a.id = f.account_id
            )
            SELECT players.*, EXISTS (
                SELECT 1 FROM account_memberships am
                WHERE am.account_id = players.account_id
                  AND {active_membership_sql("am", "$2")}
            ) AS is_member
            FROM players
            ORDER BY created_at, position
            """,
            (str(tee_time_id), club_today()),
        )
        out, seen = [], set()
        for row in rows or []:
            account_id = str(row["account_id"]) if row.get("account_id") else None
            key = account_id or f"guest:{row.get('guest_name')}"
            if key in seen:
                continue
            seen.add(key)
            name = (
                " ".join(x for x in (row.get("first_name"), row.get("last_name")) if x)
                if account_id else row.get("guest_name")
            ) or "Player"
            is_member = bool(row.get("is_member"))
            out.append({
                "account_id": account_id,
                "name": name,
                "membership_number": row.get("membership_number") if is_member else None,
                "is_member": is_member,
                # Older app builds use is_guest for the non-member badge.
                "is_guest": not is_member,
                "avatar_url": row.get("profile_image_url"),
            })
        return out

    async def get_booking_players(self, booking_id: str) -> List[Dict[str, Any]]:
        query = """
            SELECT
                bp.id, bp.account_id, bp.is_primary, bp.guest_name, bp.guest_email, bp.position,
                a.first_name, a.last_name, a.email AS account_email, a.profile_image_url
            FROM tee_time_booking_players bp
            LEFT JOIN accounts a ON a.id = bp.account_id
            WHERE bp.booking_id = $1
            ORDER BY bp.position ASC
        """
        rows = await self.db.select(query, (booking_id,))
        players = [dict(r) for r in rows] if rows else []
        if players:
            booking = await self.db.select(
                "SELECT price_breakdown FROM tee_time_bookings WHERE id = $1", (booking_id,)
            )
            self._attach_seat_rates(players, booking[0].get("price_breakdown") if booking else None)
        return players

    @classmethod
    def _attach_seat_rates(cls, players: List[Dict[str, Any]], breakdown: Any) -> None:
        """Give each player the rate their seat was charged (price_tier +
        price) so the starter sees who paid member vs non-member. Account
        players match their seat by account_id, guests by position; a seat
        whose member difference was collected now counts as non-member."""
        breakdown = cls._parse_breakdown(breakdown)
        seats = [s for s in (breakdown or {}).get("seats") or [] if isinstance(s, dict)]
        by_account = {str(s["account_id"]): s for s in seats if s.get("account_id")}
        by_position = {s.get("position"): s for s in seats}
        for p in players:
            seat = by_account.get(str(p.get("account_id"))) if p.get("account_id") else by_position.get(p.get("position"))
            if not seat:
                continue
            if seat.get("member_difference"):
                p["price_tier"], p["price"] = "non_member", breakdown.get("non_member_price")
            else:
                p["price_tier"], p["price"] = seat.get("price_tier"), seat.get("price")

    async def confirm_payment_and_booking(
        self,
        booking_id: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        booking_data = await self.repository.get_data("tee_time_bookings", filters={"id": booking_id})
        # Simplify dict/list check
        if isinstance(booking_data, dict) and "data" in booking_data and booking_data["data"]:
             booking_data = booking_data["data"][0]
        elif isinstance(booking_data, list) and booking_data:
             booking_data = booking_data[0]
        
        if not booking_data:
            raise Error("Booking not found", 404)

        payment_id = booking_data.get("payment_id")
        if not payment_id:
            raise Error("No payment associated with this booking", 400)

        payment_data = await self.repository.get_data("payments", filters={"id": payment_id})
        if not payment_data: # Assume similar simplification done by repo or BaseManager or handled implicitly, but safe to assume it might return dict/list structure
             raise Error("Payment not found", 404)
        
        # BaseManager often returns just the dict if filters implies one? Or paginated struct?
        # Standardize: check if 'data' key exists when using base manager
        if isinstance(payment_data, dict) and "data" in payment_data: payment_data = payment_data["data"][0] if payment_data["data"] else None
        elif isinstance(payment_data, list) and payment_data: payment_data = payment_data[0]
        if not payment_data: raise Error("Payment not found", 404)

        provider = (provider or "paystack").strip().lower()
        try:
            payment_data = await self.payment_manager.verify_payment(
                payment_data["reference"],
                provider=provider,
                receipt_data=receipt_data,
                expected_bundle_id=expected_bundle_id,
                expected_product_id=expected_product_id,
            )
            if not is_payment_successful(payment_data.get("status")):
                logger.warning(f"Payment not completed for booking {booking_id}")
                status_value = str(payment_data.get("status") or "").strip().lower()
                if status_value in {"refunded", "partially_refunded"}:
                    # e.g. a late payment already refunded to the wallet by
                    # the verify/webhook path.
                    return {
                        "status": "refunded",
                        "refund_method": "wallet",
                        "booking": booking_data,
                        "payment": payment_data,
                        "message": "This payment has been refunded to your wallet.",
                    }
                return {"status": payment_data.get("status"), "booking": booking_data, "payment": payment_data}
        except Exception as e:
            logger.error(f"Error verifying payment: {e}")
            if not is_payment_successful(payment_data.get("status")):
                return {"status": payment_data.get("status"), "booking": booking_data, "payment": payment_data}

        qr_code = None
        try:
            qr_code = generate_payment_qr_code(
                payment_id=payment_id,
                payment_reference=payment_data.get("reference"),
                payment_type="tee_time",
                related_id=booking_id,
                amount=float(payment_data.get("amount", 0)),
                metadata={
                    "booking_id": booking_id,
                    "tee_time_id": booking_data.get("tee_time_id"),
                    "account_id": booking_data.get("account_id"),
                },
            )
        except Exception as e:
            logger.error(f"Failed to generate QR code for booking {booking_id}: {e}")

        # pending -> confirmed only, under a row lock. A booking that expired
        # meanwhile is re-reserved if the seats are still free; otherwise it
        # stays cancelled and the payment is flagged refund_pending.
        finalize = await self.finalize_paid_booking(
            str(booking_id), payment_id=str(payment_id), qr_code=qr_code
        )
        outcome = finalize.get("outcome")
        if outcome not in {"confirmed", "reinstated", "already_confirmed"}:
            if outcome == "refunded_to_wallet":
                refund = finalize.get("refund") or {}
                return {
                    "status": "refunded",
                    "refund_method": "wallet",
                    "refund_amount": refund.get("refund_amount"),
                    "booking": finalize.get("booking") or booking_data,
                    "payment": {**payment_data, "status": "refunded"},
                    "message": (
                        "Payment received but the tee time is no longer available. "
                        f"{_naira(refund.get('refund_amount'))} has been refunded to your wallet."
                    ),
                }
            if outcome == "refund_pending":
                message = (
                    "Payment received but the tee time is no longer available. "
                    "The club has been notified to refund you."
                )
            elif outcome == "already_handled":
                message = "This booking was cancelled and has already been settled."
            else:
                message = "Payment does not match this booking."
            return {
                "status": str(outcome),
                "booking": finalize.get("booking") or booking_data,
                "payment": payment_data,
                "message": message,
            }

        if qr_code:
            await self.repository.update_data("payments", payment_id, {"qr_code": qr_code})

        updated_booking = await self.repository.get_data("tee_time_bookings", filters={"id": booking_id})
        if isinstance(updated_booking, dict) and "data" in updated_booking and updated_booking["data"]:
             updated_booking = updated_booking["data"][0]

        tee_time_record = await self.repository.get_data(
            "tee_times", filters={"id": booking_data.get("tee_time_id")}
        )
        tee_date = tee_time_record.get("tee_date") if isinstance(tee_time_record, dict) else None
        tee_time_value = tee_time_record.get("tee_time") if isinstance(tee_time_record, dict) else None
        tee_slot = tee_time_record.get("time_slot") if isinstance(tee_time_record, dict) else None

        try:
            account_id = booking_data.get("account_id")
            if account_id:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="payment_confirmed",
                    title="Payment Confirmed",
                    message=f"Your tee time booking payment has been confirmed successfully!",
                    data={
                        "payment_amount": f"{payment_data.get('amount')}",
                        "payment_reference": payment_data.get("reference"),
                        "payment_status": "Confirmed",
                        "payment_date": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
                        "tee_date": tee_date.isoformat() if tee_date else None,
                        "tee_time": tee_time_value.strftime("%H:%M") if tee_time_value else None,
                        "time_slot": tee_slot,
                        "qr_code": qr_code,
                        "wallet_note": await self._wallet_note(account_id, payment_data),
                    },
                    send_email=True,
                    idempotency_key=f"tee_time_payment_confirmed:{booking_id}:{payment_id}",
                )

                # A golfer with a paid, upcoming tee time is exactly who wants
                # to hear about the watch companion — surfaced once ever per
                # account via a long idempotency TTL, not tied to this booking.
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="watch_companion_awareness",
                    title="Play with the TYB Watch app",
                    message="Track your live score, hole-by-hole distances, and tee-time countdown right from your wrist. Install the TYB Watch companion from the Watch app store.",
                    data={"booking_id": booking_id},
                    send_email=False,
                    idempotency_key=f"watch_companion_awareness:{account_id}",
                    idempotency_ttl_seconds=60 * 60 * 24 * 365 * 5,
                )
        except Exception as e:
            logger.error(f"Failed to send payment confirmation notification: {e}")
        await self.notify_booking_players(str(booking_id))

        result = {"status": "success", "booking": updated_booking or booking_data, "payment": payment_data}
        if qr_code:
            result["qr_code"] = qr_code
        return result

    async def _try_re_reserve_seats(self, booking: Dict[str, Any]) -> bool:
        """Re-take the seats of a booking that was cancelled/expired before
        its payment landed. Must run inside the caller's transaction."""
        tee_time_id = booking.get("tee_time_id")
        players_count = int(booking.get("players_count") or 0)
        if not tee_time_id or players_count <= 0:
            return False
        tee_time_row = await self.repository.lock_tee_time(str(tee_time_id))
        if not tee_time_row or bool(tee_time_row.get("is_cancelled")):
            return False
        tee_dt = self._tee_datetime(
            tee_time_row.get("tee_date"), tee_time_row.get("tee_time")
        )
        if tee_dt is not None and tee_dt <= _club_now():
            return False
        # Never re-take seats on a day the course is closed (a weekday closed
        # in settings after the slot was generated) -- same check as
        # _ensure_course_open, without raising.
        tee_date = tee_time_row.get("tee_date")
        if tee_date and await settings_service.get_tee_time_closure(
            self._parse_generation_date(tee_date)
        ):
            return False
        return bool(
            await self.repository.atomic_reserve_slots(
                tee_time_id=str(tee_time_id),
                players_count=players_count,
                expected_current_players=int(tee_time_row.get("current_players") or 0),
            )
        )

    @staticmethod
    def _late_payment_case(booking: Dict[str, Any]) -> Optional[str]:
        """What a payment settling on a no-longer-active booking may do:

        * "payment_expiry": the expiry cleanup cancelled it while still
          pending (never confirmed) -> re-reserve the seats, else refund.
        * "cancelled_unpaid": someone cancelled it while still pending
          (golfer, staff or a closure) and the payment landed afterwards ->
          refund to the wallet; never reinstate a booking they cancelled.
        * None: anything else (cancelled after it was confirmed -- with or
          without a refund -- or a cancel recorded before the source was
          tracked): already handled, the payment does nothing more.
        """
        source = str(booking.get("cancellation_source") or "").strip().lower()
        from_status = str(booking.get("cancelled_from_status") or "").strip().lower()
        if from_status and from_status != "pending":
            return None
        if source == CANCELLATION_SOURCE_PAYMENT_EXPIRY:
            return "payment_expiry"
        if (
            not source
            and not from_status
            and not booking.get("cancelled_by")
            and str(booking.get("cancellation_reason") or "").strip()
            == PAYMENT_EXPIRY_CANCELLATION_REASON
        ):
            # Cancelled by the cleanup before cancellation_source existed.
            return "payment_expiry"
        if from_status == "pending":
            return "cancelled_unpaid"
        return None

    async def finalize_paid_booking(
        self,
        booking_id: str,
        payment_id: Optional[str] = None,
        qr_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        The single confirm path for a booking whose payment has settled
        (Paystack webhook/verify, client confirm, manual/starter, wallet).

        Under a row lock on the booking:
          pending              -> confirmed                 ("confirmed")
          confirmed/success    -> unchanged (QR filled in)  ("already_confirmed")
          cancelled by the payment-expiry cleanup, never confirmed
                               -> seats re-reserved atomically and confirmed
                                  ("reinstated"), or left cancelled with the
                                  full amount refunded to the golfer's wallet
                                  and golfer + staff notified
                                  ("refunded_to_wallet"); if that wallet
                                  refund fails the payment is flagged
                                  refund_pending for staff ("refund_pending").
          cancelled by the golfer/staff/closure while unpaid
                               -> stays cancelled, payment refunded to the
                                  wallet (same fallbacks), never reinstated.
          any other cancellation (e.g. after confirmation, refunded or not)
                               -> nothing happens ("already_handled").
        A payment that isn't the one linked to the booking never confirms it
        ("payment_mismatch"). Notifications go out after the caller's
        transaction commits (see run_after_commit).
        """
        outcome = "not_found"
        late_case: Optional[str] = None
        booking: Optional[Dict[str, Any]] = None
        async with self.db.transaction():
            booking = await self.repository.lock_booking_for_update(str(booking_id))
            if not booking:
                return {"outcome": "not_found", "booking": None}

            linked_payment_id = booking.get("payment_id")
            if payment_id and linked_payment_id and str(linked_payment_id) != str(payment_id):
                return {"outcome": "payment_mismatch", "booking": booking}

            status = self._status_lower(booking.get("booking_status"))
            fill_qr = qr_code if qr_code and not booking.get("qr_code") else None

            if status in CONFIRMED_BOOKING_STATUSES:
                outcome = "already_confirmed"
                if fill_qr:
                    await self.repository.update_data(
                        "tee_time_bookings", str(booking_id), {"qr_code": fill_qr}
                    )
                    booking["qr_code"] = fill_qr
            elif status == "pending":
                outcome = "confirmed"
            else:
                late_case = self._late_payment_case(booking)
                if late_case is None:
                    outcome = "already_handled"
                elif late_case == "payment_expiry" and await self._try_re_reserve_seats(booking):
                    outcome = "reinstated"
                else:
                    outcome = "refund_pending"

            if outcome in {"confirmed", "reinstated"}:
                await self.db.commit(
                    """
                    UPDATE tee_time_bookings
                    SET booking_status = 'confirmed',
                        qr_code = COALESCE(qr_code, $2),
                        cancellation_reason = CASE WHEN $3 THEN NULL ELSE cancellation_reason END,
                        cancelled_at = CASE WHEN $3 THEN NULL ELSE cancelled_at END,
                        cancellation_source = CASE WHEN $3 THEN NULL ELSE cancellation_source END,
                        cancelled_from_status = CASE WHEN $3 THEN NULL ELSE cancelled_from_status END,
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    (str(booking_id), qr_code, outcome == "reinstated"),
                )
                booking["booking_status"] = "confirmed"
                if fill_qr:
                    booking["qr_code"] = fill_qr

        if outcome == "already_handled":
            logger.info(
                f"Payment {payment_id or linked_payment_id} settled on booking {booking_id} "
                f"cancelled by {booking.get('cancellation_source') or 'unknown'} "
                f"from {booking.get('cancelled_from_status') or 'unknown'}: already handled"
            )

        refund_info: Optional[Dict[str, Any]] = None
        if outcome == "refund_pending":
            refund_payment_id = payment_id or linked_payment_id
            cancelled_unpaid = late_case == "cancelled_unpaid"
            refund_reason = (
                CANCELLED_UNPAID_REFUND_REASON if cancelled_unpaid else LATE_PAYMENT_REFUND_REASON
            )
            if cancelled_unpaid:
                why_text = "but this booking had already been cancelled"
            else:
                why_text = (
                    "but your booking had already expired and the tee time is no "
                    "longer available"
                )
            refund_context = {
                "booking_id": str(booking_id),
                "tee_time_id": str(booking.get("tee_time_id")),
                "account_id": str(booking.get("account_id")),
            }
            # Late payment for a booking that can't be honoured: give the
            # money straight back to the golfer's wallet. Only if that fails
            # is the payment left refund_pending for staff.
            try:
                if not refund_payment_id or not booking.get("account_id"):
                    raise Error("Missing payment/account for wallet refund", 400)
                refund_info = await self.payment_manager.refund_payment_to_wallet(
                    str(refund_payment_id),
                    str(booking["account_id"]),
                    reason=refund_reason,
                    context={
                        **refund_context,
                        "refund_trigger": (
                            "payment_after_cancellation" if cancelled_unpaid else "late_payment"
                        ),
                    },
                )
                outcome = "refunded_to_wallet"
                try:
                    await self.repository.mark_booking_cancel_audit(
                        str(booking_id),
                        refund_amount=Decimal(str(refund_info.get("refund_amount") or 0)),
                    )
                except Exception as e:
                    logger.error(f"Failed to record refund on booking {booking_id}: {e}")
            except Exception as e:
                logger.error(
                    f"Wallet refund failed for late payment {refund_payment_id} (booking {booking_id}): {e}"
                )

            if outcome == "refunded_to_wallet":
                amount_text = _naira(refund_info.get("refund_amount"))
                try:
                    await run_after_commit(
                        self.notification_service.publish_user_notification,
                        user_id=str(booking["account_id"]),
                        notification_type="tee_time_payment_refunded",
                        title="Payment refunded to your wallet",
                        message=(
                            f"We received your payment, {why_text}. {amount_text} has been "
                            "refunded to your wallet."
                        ),
                        data={
                            "booking_id": str(booking_id),
                            "refund_amount": refund_info.get("refund_amount"),
                            "refund_method": "wallet",
                        },
                        send_email=True,
                        idempotency_key=f"tee_time_late_payment_refunded:{booking_id}",
                    )
                except Exception as e:
                    logger.error(f"Failed to notify golfer about wallet refund for booking {booking_id}: {e}")
                try:
                    await self.payment_manager._notify_staff(
                        notification_type="tee_time_late_payment_refunded",
                        title="Late tee-time payment refunded to wallet",
                        message=(
                            f"{refund_reason}. {amount_text} was refunded "
                            f"to the golfer's wallet (payment {refund_payment_id})."
                        ),
                        data={**refund_context, "payment_id": str(refund_payment_id)},
                        idempotency_key=f"tee_time_late_payment_refunded:{refund_payment_id}",
                    )
                except Exception as e:
                    logger.error(f"Failed to notify staff about wallet refund for booking {booking_id}: {e}")
            else:
                try:
                    await self.payment_manager.flag_payment_for_refund(
                        str(refund_payment_id) if refund_payment_id else None,
                        reason=refund_reason,
                        context=refund_context,
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to flag payment {refund_payment_id} for refund (booking {booking_id}): {e}"
                    )
                try:
                    if booking.get("account_id"):
                        await run_after_commit(
                            self.notification_service.publish_user_notification,
                            user_id=str(booking["account_id"]),
                            notification_type="tee_time_payment_refund_pending",
                            title="Tee time no longer available",
                            message=f"We received your payment, {why_text}. The club will refund you.",
                            data={"booking_id": str(booking_id)},
                            send_email=True,
                            idempotency_key=f"tee_time_refund_pending:{booking_id}",
                        )
                except Exception as e:
                    logger.error(f"Failed to notify golfer about refund for booking {booking_id}: {e}")
        elif outcome == "reinstated":
            try:
                await run_after_commit(
                    self._broadcast_tee_time_counts, str(booking.get("tee_time_id"))
                )
            except Exception as e:
                logger.error(f"Failed to broadcast reinstated booking {booking_id}: {e}")

        result = {"outcome": outcome, "booking": booking}
        if refund_info:
            result["refund"] = refund_info
        return result

    async def _broadcast_tee_time_counts(
        self, tee_time_id: str, counts: Optional[Dict[str, Any]] = None
    ) -> None:
        if counts is None:
            rows = await self.db.select(
                "SELECT current_players, max_players, is_available FROM tee_times WHERE id = $1",
                (tee_time_id,),
            )
            counts = dict(rows[0]) if rows else None
        if not counts:
            return
        await self.notification_service.notify_tee_time_update(
            tee_time_id=tee_time_id,
            current_players=int(counts.get("current_players") or 0),
            max_players=int(counts.get("max_players") or 4),
            is_available=bool(counts.get("is_available")),
        )

    async def cancel_tee_time_booking(
        self,
        booking_id: str,
        cancellation_reason: Optional[str] = None,
        only_if_pending: bool = False,
        cancellation_source: Optional[str] = None,
    ) -> bool:
        """
        Cancel a booking and give its seats back exactly once, even when two
        cancels (user + expiry cleanup, or two workers) race: the status flip
        is a single conditional UPDATE and seats are released relatively only
        when that UPDATE actually changed a row.
        """
        async with self.db.transaction():
            cancel_kwargs: Dict[str, Any] = {"only_if_pending": only_if_pending}
            if cancellation_source:
                cancel_kwargs["cancellation_source"] = cancellation_source
            cancelled = await self.repository.cancel_booking_if_active(
                str(booking_id),
                cancellation_reason,
                **cancel_kwargs,
            )
            if not cancelled:
                existing = await self.repository.get_data(
                    "tee_time_bookings", filters={"id": booking_id}
                )
                if isinstance(existing, dict) and "data" in existing:
                    existing = existing["data"][0] if existing["data"] else None
                elif isinstance(existing, list):
                    existing = existing[0] if existing else None
                if not existing:
                    return False
                if only_if_pending:
                    # Paid (or otherwise moved on) since it was listed.
                    return False
                raise Error("Booking is already cancelled", 400)

            tee_time_id = str(cancelled["tee_time_id"])
            players_count = int(cancelled.get("players_count") or 0)
            counts = None
            if players_count > 0:
                counts = await self.repository.release_slots(tee_time_id, players_count)

        if counts:
            try:
                await self._broadcast_tee_time_counts(tee_time_id, counts)
            except Exception as e:
                logger.error(f"Failed to broadcast tee time update cancellation: {e}")

        return True

    # ------------------------------------------------------------------
    # Cancellation & refund policy
    # ------------------------------------------------------------------

    def _evaluate_cancellation(
        self, ctx: Dict[str, Any], window_hours: int
    ) -> Dict[str, Any]:
        """
        Pure policy decision for one booking (club time, Africa/Lagos):
          * no cancelling a cancelled booking, after check-in, or once the
            tee time has started (staff may override the last two);
          * a paid booking cancelled >= window_hours before the tee time is
            refunded in full to the wallet; within the window there is no
            refund unless staff grant one.
        """
        status = self._status_lower(ctx.get("booking_status"))
        tee_dt = self._tee_datetime(ctx.get("tee_date"), ctx.get("tee_time"))
        now = _club_now()
        hours_until = (
            round((tee_dt - now).total_seconds() / 3600, 2) if tee_dt is not None else None
        )
        is_paid = status in CONFIRMED_BOOKING_STATUSES and is_payment_successful(
            ctx.get("payment_status")
        )
        paid_amount = ctx.get("payment_amount")
        if paid_amount is None:
            paid_amount = ctx.get("total_price")
        refundable_amount = float(Decimal(str(paid_amount or 0))) if is_paid else 0.0

        blocked_reason = None
        overridable = False
        if status == "cancelled":
            blocked_reason = "already_cancelled"
        elif ctx.get("starter_checked_in_at"):
            blocked_reason, overridable = "checked_in", True
        elif tee_dt is not None and tee_dt <= now:
            blocked_reason, overridable = "tee_time_passed", True

        within_window = hours_until is not None and hours_until < window_hours
        refund_eligible = bool(is_paid and not within_window and blocked_reason is None)
        deadline = tee_dt - timedelta(hours=window_hours) if tee_dt is not None else None
        return {
            "booking_id": str(ctx.get("id")),
            "booking_status": status,
            "can_cancel": blocked_reason is None,
            "blocked_reason": blocked_reason,
            "staff_override_possible": overridable,
            "is_paid": is_paid,
            "refund_eligible": refund_eligible,
            "refundable_amount": refundable_amount if refund_eligible else 0.0,
            "paid_amount": refundable_amount,
            "within_no_refund_window": bool(within_window),
            "hours_until_tee_time": hours_until,
            "free_cancellation_hours": window_hours,
            "free_cancellation_deadline": deadline.isoformat() if deadline else None,
            "refund_method": "wallet",
            "policy_text": self.cancellation_policy_text(window_hours),
        }

    async def get_cancellation_quote(self, booking_id: str) -> Dict[str, Any]:
        """What cancelling this booking now would do (for the app/admin UI)."""
        ctx = await self.repository.get_booking_cancellation_context(str(booking_id))
        if not ctx:
            raise Error("Booking not found", 404)
        rules = await self._booking_rules()
        result = self._evaluate_cancellation(ctx, rules["cancellation_hours"])
        result["account_id"] = str(ctx.get("account_id"))
        return result

    async def cancel_booking_with_policy(
        self,
        booking_id: str,
        actor_id: Optional[str],
        is_staff: bool = False,
        reason: Optional[str] = None,
        refund_to_wallet: Optional[bool] = None,
        override: bool = False,
        accept_no_refund: bool = False,
        notify: bool = True,
        notification_reason: Optional[str] = None,
        refund_if_paid: bool = False,
        cancellation_source: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cancel a booking under the cancellation/refund rules.

        Golfer: a paid booking cancelled at least `booking_cancellation_hours`
        (default 24) before tee time is refunded in full to their wallet,
        instantly. Inside that window there is no refund -- the golfer must
        pass accept_no_refund=True to cancel anyway. Never after check-in or
        once the tee time has started.

        Staff/admin: `refund_to_wallet` True grants a refund at any time (a
        reason is required); False cancels without refund; None follows the
        golfer policy. `override` lets staff cancel after check-in / after the
        tee time. `refund_if_paid` (staff; club closures) refunds in full
        exactly when the booking is paid, decided from the row-locked state
        so a payment settling concurrently is never missed.

        Seat release, cancellation and the wallet refund commit together.
        """
        reason = (str(reason).strip() or None) if reason is not None else None
        if is_staff and not reason:
            raise Error("A reason is required when staff cancel a booking", 400)
        rules = await self._booking_rules()
        window_hours = rules["cancellation_hours"]

        refund_info: Optional[Dict[str, Any]] = None
        counts = None
        async with self.db.transaction():
            ctx = await self.repository.lock_booking_cancellation_context(str(booking_id))
            if not ctx:
                raise Error("Booking not found", 404)
            evaluation = self._evaluate_cancellation(ctx, window_hours)

            blocked = evaluation["blocked_reason"]
            if blocked == "already_cancelled":
                raise Error("Booking is already cancelled", 400)
            if blocked == "checked_in" and not (is_staff and override):
                raise Error("This booking has already been checked in and can no longer be cancelled", 400)
            if blocked == "tee_time_passed" and not (is_staff and override):
                raise Error("This tee time has already started and can no longer be cancelled", 400)

            if is_staff and refund_if_paid:
                do_refund = bool(evaluation["is_paid"])
            elif is_staff and refund_to_wallet is not None:
                do_refund = bool(refund_to_wallet) and evaluation["is_paid"]
                if refund_to_wallet and not evaluation["is_paid"]:
                    raise Error("This booking has no settled payment to refund", 400)
            else:
                do_refund = evaluation["refund_eligible"]
                if (
                    not is_staff
                    and evaluation["is_paid"]
                    and not do_refund
                    and not accept_no_refund
                ):
                    raise Error(
                        f"This tee time is less than {window_hours} hours away, so cancelling "
                        "now is not refundable. Confirm to cancel without a refund, or contact "
                        "the club.",
                        409,
                    )

            cancellation_reason = reason or (
                "Cancelled by golfer" if not is_staff else "Cancelled by staff"
            )
            cancelled = await self.repository.cancel_booking_if_active(
                str(booking_id),
                cancellation_reason,
                cancellation_source=cancellation_source
                or (CANCELLATION_SOURCE_STAFF if is_staff else CANCELLATION_SOURCE_GOLFER),
            )
            if not cancelled:
                raise Error("Booking is already cancelled", 400)

            players_count = int(cancelled.get("players_count") or 0)
            if players_count > 0:
                counts = await self.repository.release_slots(
                    str(cancelled["tee_time_id"]), players_count
                )

            if do_refund:
                refund_info = await self.payment_manager.refund_payment_to_wallet(
                    str(ctx["payment_id"]),
                    str(ctx["account_id"]),
                    reason=cancellation_reason,
                    context={
                        "booking_id": str(booking_id),
                        "tee_time_id": str(ctx.get("tee_time_id")),
                        "refund_trigger": "staff_cancel" if is_staff else "golfer_cancel",
                        "within_no_refund_window": evaluation["within_no_refund_window"],
                    },
                    refunded_by=actor_id,
                )
            await self.repository.mark_booking_cancel_audit(
                str(booking_id),
                cancelled_by=str(actor_id) if actor_id else None,
                refund_amount=(
                    Decimal(str(refund_info["refund_amount"])) if refund_info else None
                ),
            )

        if counts:
            try:
                await self._broadcast_tee_time_counts(str(ctx["tee_time_id"]), counts)
            except Exception as e:
                logger.error(f"Failed to broadcast tee time update after cancellation: {e}")

        refund_amount = float(refund_info["refund_amount"]) if refund_info else 0.0
        if notify and ctx.get("account_id"):
            tee_label = self._format_tee_label(ctx)
            if refund_info:
                outcome_text = f"{_naira(refund_amount)} has been refunded to your wallet."
            elif evaluation["is_paid"]:
                outcome_text = "No refund applies to this cancellation."
            else:
                outcome_text = ""
            why = notification_reason or (reason if is_staff else None)
            message = f"Your tee time booking for {tee_label} has been cancelled"
            message += f" by the club: {why}." if why and is_staff else "."
            if outcome_text:
                message += f" {outcome_text}"
            try:
                await self.notification_service.publish_user_notification(
                    user_id=str(ctx["account_id"]),
                    notification_type="tee_time_booking_cancelled",
                    title="Tee time booking cancelled",
                    message=message,
                    data={
                        "booking_id": str(booking_id),
                        "tee_time_id": str(ctx.get("tee_time_id")),
                        "refund_amount": refund_amount,
                        "refund_method": "wallet" if refund_info else None,
                        "reason": why,
                    },
                    send_email=True,
                    idempotency_key=f"tee_time_booking_cancelled:{booking_id}",
                )
            except Exception as e:
                logger.error(f"Failed to notify golfer of cancellation {booking_id}: {e}")

        if notify:
            # Every other named player with an account hears about it too;
            # refund details stay with the payer (the booker).
            why = notification_reason or (reason if is_staff else None)
            tee_label = self._format_tee_label(ctx)
            for player in await self._co_player_recipients([str(booking_id)]):
                booker = player.get("booker_name") or "your playing partner"
                message = f"Your tee time on {tee_label} with {booker} was cancelled"
                if is_staff:
                    message += f" by the club — {why}." if why else " by the club."
                else:
                    message += f" by {booker}" + (f" — {reason}." if reason else ".")
                try:
                    await self.notification_service.publish_user_notification(
                        user_id=str(player["account_id"]),
                        notification_type="tee_time_booking_cancelled",
                        title="Tee time cancelled",
                        message=message,
                        data={
                            "booking_id": str(booking_id),
                            "tee_time_id": str(ctx.get("tee_time_id")),
                            "reason": why,
                            "is_booker": False,
                        },
                        send_email=True,
                        idempotency_key=(
                            f"tee_time_booking_cancelled:{booking_id}:{player['account_id']}"
                        ),
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to notify player {player.get('account_id')} of cancellation {booking_id}: {e}"
                    )

        return {
            "booking_id": str(booking_id),
            "status": "cancelled",
            "refunded": bool(refund_info),
            "refund_amount": refund_amount,
            "refund_method": "wallet" if refund_info else None,
            "wallet_balance": refund_info.get("wallet_balance") if refund_info else None,
            "payment_status": refund_info.get("status") if refund_info else ctx.get("payment_status"),
            "within_no_refund_window": evaluation["within_no_refund_window"],
            "cancelled_by_staff": bool(is_staff),
            "cancellation_reason": cancellation_reason,
        }

    async def _co_player_recipients(self, booking_ids: List[str]) -> List[Dict[str, Any]]:
        """Named players (with an account) on these bookings other than the
        booker. Lookup failures never block the booker's notification."""
        try:
            rows = await self.repository.get_booking_co_player_accounts(booking_ids)
        except Exception as e:
            logger.error(f"Failed to load named players for bookings {booking_ids}: {e}")
            return []
        return [r for r in (rows or []) if isinstance(r, dict) and r.get("account_id")]

    def _format_tee_label(self, ctx: Dict[str, Any]) -> str:
        tee_dt = self._tee_datetime(ctx.get("tee_date"), ctx.get("tee_time"))
        if tee_dt is None:
            return "your tee time"
        return tee_dt.strftime("%a %d %b %Y at %H:%M")

    # ------------------------------------------------------------------
    # Club closures (slot cancelled / weekday or date range closed)
    # ------------------------------------------------------------------

    async def apply_closure(
        self,
        *,
        tee_time_ids: Optional[List[str]] = None,
        weekday: Optional[str] = None,
        start_date: Any = None,
        end_date: Any = None,
        reason: Optional[str] = None,
        actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cancel every active booking on the affected future slots and refund
        paid ones in full to the golfer's wallet, notifying each golfer with
        the closure reason.

        * tee_time_ids: specific slots (used when staff cancel a tee time).
        * weekday: every future slot on that weekday (from start_date or
          today, up to end_date if given); the weekday must be closed in
          tee-time settings, whose closed_reason is used by default.
        * start_date/end_date without weekday: a date-range closure; the
          slots themselves are also marked cancelled so they can't be booked.
        Each booking is processed in its own transaction; failures are
        reported, not fatal.
        """
        from src.services.settings_service import WEEKDAY_SETTINGS_KEYS

        today = _club_now().date()
        pg_dow = None
        mark_slots_cancelled = False
        parsed_start = self._parse_generation_date(start_date) if start_date else None
        parsed_end = self._parse_generation_date(end_date) if end_date else None
        if parsed_start and parsed_end and parsed_end < parsed_start:
            raise Error("end_date must be on or after start_date", 400)

        if tee_time_ids:
            range_start = parsed_start or date.min
        elif weekday:
            key = str(weekday).strip().lower()
            if key not in WEEKDAY_SETTINGS_KEYS:
                raise Error(f"Unknown weekday: {weekday}", 400)
            day_pricing = await settings_service.get_tee_time_day_pricing(force_refresh=True)
            day_settings = day_pricing.get(key) or {}
            if day_settings.get("is_open", True) and not parsed_start:
                raise Error(
                    f"{key.capitalize()} is open in tee-time settings. Close the day first, "
                    "or pass a date range.",
                    400,
                )
            # The affected slots themselves stop being bookable (and can't be
            # re-taken by a late payment), whether the weekday is closed in
            # settings or only for a date range.
            mark_slots_cancelled = True
            if day_settings.get("is_open", True):
                # An open weekday closed only for a date range.
                parsed_end = parsed_end or parsed_start
                reason = reason or "Course closed"
            reason = reason or day_settings.get("closed_reason") or "Course closed"
            pg_dow = (WEEKDAY_SETTINGS_KEYS.index(key) + 1) % 7
            range_start = max(parsed_start or today, today)
        elif parsed_start:
            range_start = max(parsed_start, today)
            parsed_end = parsed_end or parsed_start
            mark_slots_cancelled = True
            reason = reason or "Course closed"
        else:
            raise Error("Provide a weekday or a start_date/end_date range", 400)

        slots = await self.repository.get_future_tee_times_for_closure(
            range_start, parsed_end, pg_dow, tee_time_ids
        )
        now = _club_now()
        future_slots = []
        for slot in slots:
            tee_dt = self._tee_datetime(slot.get("tee_date"), slot.get("tee_time"))
            if tee_dt is None or tee_dt > now:
                future_slots.append(slot)
        slot_ids = [str(s["id"]) for s in future_slots]

        if not reason and tee_time_ids:
            reasons = {s.get("cancellation_reason") for s in future_slots if s.get("cancellation_reason")}
            reason = reasons.pop() if len(reasons) == 1 else DEFAULT_SLOT_CLOSURE_REASON
        reason = reason or DEFAULT_SLOT_CLOSURE_REASON

        slots_cancelled = 0
        if mark_slots_cancelled and slot_ids:
            slots_cancelled = await self.repository.mark_tee_times_cancelled(slot_ids, reason)

        bookings = await self.repository.get_active_bookings_for_tee_times(slot_ids)
        summary: Dict[str, Any] = {
            "reason": reason,
            "tee_times_affected": len(slot_ids),
            "tee_times_cancelled": slots_cancelled,
            "bookings_cancelled": 0,
            "bookings_refunded": 0,
            "refunded_total": 0.0,
            "failures": [],
        }
        for b in bookings:
            try:
                result = await self._cancel_for_closure(str(b["id"]), reason, actor_id)
                summary["bookings_cancelled"] += 1
                if result.get("refunded"):
                    summary["bookings_refunded"] += 1
                    summary["refunded_total"] += float(result.get("refund_amount") or 0)
            except Exception as e:
                logger.error(f"Closure: failed to cancel/refund booking {b.get('id')}: {e}")
                summary["failures"].append(
                    {"booking_id": str(b.get("id")), "error": getattr(e, "detail", None) or str(e)}
                )
        summary["refunded_total"] = round(summary["refunded_total"], 2)

        if summary["failures"]:
            try:
                await self.payment_manager._notify_staff(
                    notification_type="tee_time_closure_refund_failed",
                    title="Closure refunds need attention",
                    message=(
                        f"{len(summary['failures'])} booking(s) could not be cancelled/refunded "
                        f"automatically for the closure ({reason})."
                    ),
                    data={"failures": summary["failures"], "reason": reason},
                )
            except Exception as e:
                logger.error(f"Failed to notify staff about closure failures: {e}")
        return summary

    async def _cancel_for_closure(
        self, booking_id: str, reason: str, actor_id: Optional[str]
    ) -> Dict[str, Any]:
        """The club closed the slot: cancel and refund any paid booking in
        full to the wallet regardless of the 24h window."""
        return await self.cancel_booking_with_policy(
            booking_id,
            actor_id=actor_id,
            is_staff=True,
            reason=f"Club closure: {reason}",
            # Decided under the booking row lock (a payment may settle
            # between listing the bookings and cancelling this one).
            refund_if_paid=True,
            override=True,
            notification_reason=reason,
            cancellation_source=CANCELLATION_SOURCE_CLOSURE,
        )

    async def _booking_is_paid(self, booking_id: str) -> bool:
        ctx = await self.repository.get_booking_cancellation_context(str(booking_id))
        if not ctx:
            return False
        return self._status_lower(ctx.get("booking_status")) in CONFIRMED_BOOKING_STATUSES and (
            is_payment_successful(ctx.get("payment_status"))
        )

    async def release_lapsed_holds_soon(self) -> None:
        """Run the expiry sweep if this worker hasn't in the last few seconds
        (called from tee time list / quote / book). Never raises."""
        global _last_lapsed_hold_sweep
        now = _time.monotonic()
        if now - _last_lapsed_hold_sweep < LAPSED_HOLD_SWEEP_SECONDS:
            return
        _last_lapsed_hold_sweep = now
        try:
            await self.cleanup_expired_bookings()
        except Exception as exc:
            logger.warning(f"Lapsed hold sweep failed: {exc}")

    async def release_unpaid_hold(self, booking_id: str, account_id: str) -> Dict[str, Any]:
        """The golfer left checkout without paying: give the seats back now.
        Paystack is checked first in case they paid just before leaving; then
        the booking is confirmed instead. Released like an expiry, so a payment
        that still lands later reinstates the booking if the seats are free."""
        rows = await self.db.select(
            "SELECT id, account_id, booking_status, payment_id FROM tee_time_bookings WHERE id = $1",
            (str(booking_id),),
        )
        booking = dict(rows[0]) if rows else None
        if not booking or str(booking.get("account_id")) != str(account_id):
            raise Error("Booking not found", 404)
        status = str(booking.get("booking_status") or "").lower()
        if status != "pending":
            return {"released": False, "booking_status": status}
        if booking.get("payment_id"):
            try:
                result = await self.confirm_payment_and_booking(booking_id=str(booking_id), provider="paystack")
                if is_payment_successful(str((result or {}).get("status") or "")) or str(
                    ((result or {}).get("booking") or {}).get("booking_status") or ""
                ).lower() in {"confirmed", "success", "paid"}:
                    return {"released": False, "booking_status": "confirmed"}
            except Exception as exc:
                logger.info(f"Checkout left for booking {booking_id}; payment not confirmed ({exc})")
        released = await self.cancel_tee_time_booking(
            str(booking_id),
            cancellation_reason=ABANDONED_CHECKOUT_REASON,
            only_if_pending=True,
            cancellation_source=CANCELLATION_SOURCE_PAYMENT_EXPIRY,
        )
        return {"released": bool(released), "booking_status": "cancelled" if released else status}

    async def cleanup_expired_bookings(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        # Every expired pending row in one pass (no 50-row page cap). Rows with
        # no payment_expires_at expire payment_expiry_minutes after booking_date.
        expired_bookings = await self.repository.get_expired_pending_bookings(
            now, self.payment_expiry_minutes
        )

        if not expired_bookings:
            return {"cleaned": 0, "message": "No expired bookings found"}

        cleaned_count = 0

        for booking in expired_bookings:
            try:
                # Only a still-pending booking is cancelled; one confirmed
                # since it was listed is left alone.
                if await self.cancel_tee_time_booking(
                    booking["id"],
                    PAYMENT_EXPIRY_CANCELLATION_REASON,
                    only_if_pending=True,
                    cancellation_source=CANCELLATION_SOURCE_PAYMENT_EXPIRY,
                ):
                    try:
                        if booking.get("account_id"):
                            await self.notification_service.publish_user_notification(
                                user_id=booking["account_id"],
                                notification_type="tee_time_booking_expired",
                                title="Tee Time Booking Expired",
                                message="Your pending tee time booking expired because payment was not completed in time.",
                                data={"booking_id": booking["id"]},
                                send_email=True,
                                idempotency_key=f"tee_time_booking_expired:{booking['id']}",
                            )
                    except Exception as notify_err:
                        logger.error(
                            f"Failed to send expiry notification for booking {booking['id']}: {notify_err}"
                        )
                    cleaned_count += 1
            except Exception as e:
                logger.error(f"Error processing expired booking {booking['id']}: {e}")

        return {"cleaned": cleaned_count, "message": f"Cleaned up {cleaned_count} expired bookings"}

    async def update_tee_time(
        self, tee_time_id: str, data: Dict[str, Any], actor_id: Optional[str] = None
    ) -> Dict[str, Any]:
        logger.info(f"Updating tee time {tee_time_id} with data: {data}")
        data = dict(data or {})
        # Seat counters are owned by booking/cancel; never write them from a
        # (possibly stale) client payload.
        data.pop("current_players", None)
        data.pop("id", None)

        move_notice = None
        newly_cancelled = False
        async with self.db.transaction():
            current_data = await self.repository.lock_tee_time(str(tee_time_id))
            if not current_data:
                raise Error("Tee time not found", 404)
            newly_cancelled = _truthy(data.get("is_cancelled")) and not bool(
                current_data.get("is_cancelled")
            )

            merged_data = {**current_data, **data}
            merged_data.pop("current_players", None)
            merged_data.pop("created_at", None)
            merged_data.pop("id", None)

            if "name" in merged_data and merged_data.get("name") is not None:
                merged_data["name"] = str(merged_data["name"]).strip() or None
            if "category" in merged_data:
                category = str(merged_data.get("category") or "").strip().lower()
                merged_data["category"] = category or "regular"
            if "women_only" in data:
                women_only = data.get("women_only")
                if isinstance(women_only, str) and women_only.strip().lower() in ("true", "false"):
                    women_only = women_only.strip().lower() == "true"
                if not isinstance(women_only, bool):
                    raise Error("women_only must be true or false", 400)
                merged_data["women_only"] = women_only
            if "band_label" in data:
                label = data.get("band_label")
                if label is not None and not isinstance(label, str):
                    raise Error("band_label must be text or null", 400)
                label = (label or "").strip() or None
                if label and len(label) > 60:
                    raise Error("band_label must be 60 characters or fewer", 400)
                merged_data["band_label"] = label

            if data:
                merged_data["is_manual_override"] = bool(
                    data.get("is_manual_override", True)
                )

            current_players = int(current_data.get("current_players") or 0)
            if "max_players" in data and data.get("max_players") is not None:
                try:
                    new_max = int(data["max_players"])
                except (TypeError, ValueError):
                    raise Error("max_players must be a number", 400)
                if new_max < current_players:
                    raise Error(
                        f"max_players cannot be below the {current_players} players already booked",
                        400,
                    )
                merged_data["max_players"] = new_max

            if "is_available" not in data:
                # Don't re-write availability from the read above unless the
                # capacity change itself decides it.
                merged_data.pop("is_available", None)
                old_max = int(current_data.get("max_players") or 0)
                new_max = int(merged_data.get("max_players") or old_max)
                if new_max != old_max:
                    if current_players >= new_max:
                        merged_data["is_available"] = False
                    elif current_data.get("is_available") is False and current_players >= old_max:
                        # It was closed only because it was full.
                        merged_data["is_available"] = True

            date_time_changed = False
            if "tee_date" in data or "tee_time" in data:
                tee_date = self._parse_generation_date(merged_data["tee_date"])
                tee_time_value = self._parse_generation_time(merged_data["tee_time"])
                merged_data["tee_date"] = tee_date
                merged_data["tee_time"] = tee_time_value

                # Another slot at the target date/time is a conflict, never
                # something to delete (it may hold other golfers' bookings).
                clash = await self.repository.find_tee_time_at(
                    tee_date, tee_time_value, str(tee_time_id)
                )
                if clash:
                    raise Error(
                        f"Another tee time already exists on {tee_date} at {tee_time_value}",
                        409,
                    )
                date_time_changed = (
                    tee_date != current_data.get("tee_date")
                    or tee_time_value != current_data.get("tee_time")
                )

            result = await self.repository.update_data("tee_times", tee_time_id, merged_data)

            if date_time_changed:
                move_notice = {
                    "old_date": current_data.get("tee_date"),
                    "old_time": current_data.get("tee_time"),
                    "new_date": merged_data["tee_date"],
                    "new_time": merged_data["tee_time"],
                }

        if move_notice:
            await self._notify_booked_players_of_move(str(tee_time_id), move_notice)

        if newly_cancelled:
            # The club closed this slot: cancel every booking on it and
            # refund paid ones in full to the golfers' wallets.
            try:
                closure = await self.apply_closure(
                    tee_time_ids=[str(tee_time_id)],
                    reason=str(data.get("cancellation_reason") or "").strip() or None,
                    actor_id=actor_id,
                )
            except Exception as e:
                logger.error(f"Failed to apply closure to cancelled tee time {tee_time_id}: {e}")
                closure = {"error": str(getattr(e, "detail", None) or e)}
            if isinstance(result, dict):
                result = {**result, "closure": closure}
        return result

    async def _notify_booked_players_of_move(
        self, tee_time_id: str, notice: Dict[str, Any]
    ) -> None:
        def _fmt_date(v):
            return v.isoformat() if hasattr(v, "isoformat") else str(v)

        def _fmt_time(v):
            return v.strftime("%H:%M") if hasattr(v, "strftime") else str(v)

        try:
            bookings = await self.repository.get_active_booking_accounts_for_tee_time(tee_time_id)
        except Exception as e:
            logger.error(f"Failed to load bookings for moved tee time {tee_time_id}: {e}")
            return
        new_date, new_time = _fmt_date(notice["new_date"]), _fmt_time(notice["new_time"])
        old_date, old_time = _fmt_date(notice["old_date"]), _fmt_time(notice["old_time"])
        for b in bookings:
            try:
                await self.notification_service.publish_user_notification(
                    user_id=str(b["account_id"]),
                    notification_type="tee_time_rescheduled",
                    title="Your tee time has moved",
                    message=(
                        f"Your tee time on {old_date} at {old_time} has been moved by the club "
                        f"to {new_date} at {new_time}."
                    ),
                    data={
                        "booking_id": str(b["booking_id"]),
                        "tee_time_id": tee_time_id,
                        "old_date": old_date,
                        "old_time": old_time,
                        "tee_date": new_date,
                        "tee_time": new_time,
                    },
                    send_email=True,
                    idempotency_key=f"tee_time_rescheduled:{b['booking_id']}:{new_date}:{new_time}",
                )
            except Exception as e:
                logger.error(f"Failed to notify booking {b.get('booking_id')} of tee time move: {e}")

        booker_ids = {str(b.get("account_id")) for b in bookings if b.get("account_id")}
        notified = set()
        for player in await self._co_player_recipients([str(b["booking_id"]) for b in bookings]):
            pid = str(player["account_id"])
            key = (str(player["booking_id"]), pid)
            if pid in booker_ids or key in notified:
                continue  # already told as a booker
            notified.add(key)
            booker = player.get("booker_name") or "your playing partner"
            try:
                await self.notification_service.publish_user_notification(
                    user_id=pid,
                    notification_type="tee_time_rescheduled",
                    title="Your tee time has moved",
                    message=(
                        f"Your tee time on {old_date} at {old_time} with {booker} has been moved "
                        f"by the club to {new_date} at {new_time}."
                    ),
                    data={
                        "booking_id": str(player["booking_id"]),
                        "tee_time_id": tee_time_id,
                        "old_date": old_date,
                        "old_time": old_time,
                        "tee_date": new_date,
                        "tee_time": new_time,
                        "is_booker": False,
                    },
                    send_email=True,
                    idempotency_key=(
                        f"tee_time_rescheduled:{player['booking_id']}:{pid}:{new_date}:{new_time}"
                    ),
                )
            except Exception as e:
                logger.error(f"Failed to notify player {pid} of tee time move: {e}")

    async def delete_tee_time(self, tee_time_id: str) -> Dict[str, Any]:
        tee_time = await self.repository.get_data(
            "tee_times", filters={"id": tee_time_id}
        )
        if isinstance(tee_time, dict) and "data" in tee_time:
            tee_time = tee_time["data"][0] if tee_time["data"] else None
        elif isinstance(tee_time, list):
            tee_time = tee_time[0] if tee_time else None

        if not tee_time:
            raise Error("Tee time not found", 404)

        booking_count = await self.repository.count_bookings_for_tee_time(
            tee_time_id
        )
        if booking_count > 0 or int(tee_time.get("current_players") or 0) > 0:
            raise Error(
                "Cannot delete a tee time that already has bookings. Update or cancel it instead.",
                400,
            )

        await self.repository.delete_data("tee_times", [tee_time_id])
        return {"id": tee_time_id, "status": "deleted"}

    async def get_active_tee_time_bookings(self, account_id: str) -> Dict[str, Any]:
        try:
            now = get_local_datetime()
            result = await self.repository.get_active_booking(account_id, now.date(), now.time())
            if result:
                return self._normalize_tee_time_record_fields(dict(result))
            return {"message": "No active tee time - user is not currently playing", "status_code": 200}
        except Exception as e:
            if isinstance(e, Error): raise e
            logger.error(f"Error getting active tee time for user {account_id}: {e}")
            raise Error(f"Failed to get active tee time: {str(e)}", 500)

    async def get_next_tee_time_booking(self, account_id: str) -> Dict[str, Any]:
        try:
            now = get_local_datetime()
            result = await self.repository.get_next_booking(account_id, now.date(), now.time())
            if result:
                return self._normalize_tee_time_record_fields(dict(result))
            return {"message": "No upcoming tee time bookings found", "status_code": 200}
        except Exception as e:
            if isinstance(e, Error): raise e
            logger.error(f"Error getting next tee time for user {account_id}: {e}")
            raise Error(f"Failed to get next tee time: {str(e)}", 500)

    async def get_booking_settings(self) -> Dict[str, Any]:
        stored = dict(await settings_service.get_booking_settings() or {})
        rules = await self._booking_rules()
        stored["booking_cancellation_hours"] = rules["cancellation_hours"]
        stored["check_in_opens_minutes_before"] = rules["check_in_opens_minutes_before"]
        stored["check_in_closes_minutes_after"] = rules["check_in_closes_minutes_after"]
        stored["cancellation_policy_text"] = self.cancellation_policy_text(
            rules["cancellation_hours"]
        )
        # Per-weekday golfer booking cut-offs ("HH:MM", club time), for the app.
        day_pricing = await settings_service.get_tee_time_day_pricing()
        stored["booking_closes_at"] = {
            day: (cfg or {}).get("booking_closes_at")
            for day, cfg in day_pricing.items()
            if (cfg or {}).get("booking_closes_at")
        }
        return stored

    async def set_booking_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        return await settings_service.set_booking_settings(updates)
