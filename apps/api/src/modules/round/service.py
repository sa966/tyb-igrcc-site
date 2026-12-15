"""
Round Service
"""
import json
import csv
import io
import re
import secrets
import string
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Union, Tuple
from uuid import uuid4, UUID

from decouple import config
from oguild.logs import logger
from oguild.response import Error

from src import Database
from src.core.auth import Auth
from src.modules.account.manager import AccountManager
from src.modules.messaging.manager import MessagingManager
from src.modules.round.repository import RoundRepository
from src.modules.round.util import (
    assign_tied_positions,
    countback_key,
    normalize_scoring_format,
    round_half_away_from_zero,
    round_scoring_format,
    stableford_countback_key,
    stableford_points,
)
from src.modules.membership.active import club_today
from src.modules.scorecard.utils import infer_tee_box_category
from src.services.achievement import AchievementService
from src.services.email import sender
from src.services.notification import NotificationService
from src.services.realtime import dashboard_realtime_service
from src.services.settings_service import settings_service
from src.utils.qr_code import generate_payment_qr_code
from src.services.payment import Payment


class RoundService:
    def __init__(self, db: Database):
        self.db = db
        self.repository = RoundRepository(db)
        self.notification_service = NotificationService()
        self.achievement_service = AchievementService()
        self.account_manager = AccountManager(db)
        self.messaging_manager = MessagingManager(db)
        self.dashboard_realtime = dashboard_realtime_service
        self.auth = Auth()

    # ... Helper methods ...
    async def _push_dashboard_refresh(
        self, sections: Optional[Sequence[str]] = None
    ) -> None:
        try:
            await self.dashboard_realtime.publish_update(sections)
        except Exception as exc:
            logger.error(f"Failed to publish dashboard refresh: {exc}")

    @staticmethod
    def _status_lower(value: Any) -> str:
        return str(value or "").strip().lower()

    @staticmethod
    def _is_settled_payment_status(value: Any) -> bool:
        return RoundService._status_lower(value) in {
            "completed",
            "success",
            "paid",
            "confirmed",
        }

    @staticmethod
    def _identifier_matches_participant(
        participant: Dict[str, Any], identifier: str
    ) -> bool:
        needle = str(identifier or "").strip().lower()
        if not needle:
            return True

        candidate_values = [
            participant.get("id"),
            participant.get("account_id"),
            participant.get("tybid"),
            participant.get("membership_number"),
            participant.get("username"),
            participant.get("phone_number"),
            participant.get("payment_reference"),
            participant.get("tee_time_payment_reference"),
            participant.get("booking_reference"),
            participant.get("registration_number"),
        ]
        for value in candidate_values:
            if str(value or "").strip().lower() == needle:
                return True

        full_name = " ".join(
            [
                str(participant.get("first_name") or "").strip(),
                str(participant.get("last_name") or "").strip(),
            ]
        ).strip()
        return needle in full_name.lower() if full_name else False

    # Human-readable phrasing for each eligibility_reasons code from
    # _build_starter_participant_state -- surfaced directly in API error
    # messages shown to starters on both mobile and web, so these need to
    # read as plain sentences, not internal reason codes.
    _VALIDATION_REASON_PHRASES: Dict[str, str] = {
        "participant_not_active": "their registration isn't active yet",
        "tee_time_booking_not_confirmed": "their tee-time booking hasn't been confirmed",
        "tournament_registration_not_confirmed": "their tournament registration hasn't been confirmed",
        "tournament_payment_not_confirmed": "their tournament payment hasn't been confirmed",
        "payment_not_confirmed": "their payment hasn't been confirmed",
    }

    @classmethod
    def _describe_validation_reasons(cls, reasons: List[str]) -> str:
        phrases = [
            cls._VALIDATION_REASON_PHRASES.get(reason, reason.replace("_", " "))
            for reason in reasons
        ] or ["their booking isn't ready for check-in"]
        if len(phrases) == 1:
            return phrases[0]
        return ", ".join(phrases[:-1]) + f", and {phrases[-1]}"

    async def _get_round_record(self, round_id: str) -> Dict[str, Any]:
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        return round_data

    _CONFIRMED_BOOKING_STATUSES = {"success", "confirmed"}

    async def _resolve_round_booking(
        self,
        booking_id: Any,
        created_by: Optional[str],
        require_party_member: bool = True,
    ) -> Dict[str, Any]:
        """
        Load the tee-time booking a round is being created on, and check it
        can host one: confirmed, tee time not cancelled, and (for players)
        the creator is the booker or one of the players named on it.
        """
        booking_id = str(booking_id or "").strip()
        if not booking_id:
            raise Error(
                "A confirmed tee-time booking is required to create a round",
                400,
            )
        try:
            UUID(booking_id)
        except ValueError:
            raise Error("tee_time_booking_id must be a valid booking id", 400)

        booking = await self.repository.get_tee_time_booking(booking_id)
        if not booking:
            raise Error("Tee-time booking not found", 404)

        if (
            self._status_lower(booking.get("booking_status"))
            not in self._CONFIRMED_BOOKING_STATUSES
        ):
            raise Error(
                "This tee-time booking isn't confirmed yet. Complete payment before starting a round.",
                400,
            )
        if booking.get("tee_time_cancelled"):
            raise Error("This tee time has been cancelled", 400)

        allowed_accounts = {str(booking.get("account_id"))} | {
            str(a) for a in (booking.get("player_account_ids") or [])
        }
        if require_party_member and (
            not created_by or str(created_by) not in allowed_accounts
        ):
            raise Error("You can only start a round on a booking you're part of", 403)

        return booking

    @staticmethod
    def _assert_on_booking(booking: Dict[str, Any], account_ids: Any) -> None:
        """A round played on a tee-time booking only holds the golfers named
        on it (the booker and the members added at checkout); guests use the
        booking's guest seats instead."""
        allowed = {str(booking.get("account_id"))} | {
            str(a) for a in (booking.get("player_account_ids") or [])
        }
        outsiders = [str(a) for a in account_ids if a and str(a) not in allowed]
        if outsiders:
            raise Error(
                "Only the players on this tee-time booking can be on the round.",
                400,
            )

    OPEN_ROUND_INDEX = "idx_rounds_one_open_per_booking"
    OPEN_ROUND_CONFLICT_MESSAGE = (
        "A round is already in progress on this tee-time booking. "
        "Join or finish that round instead of starting a new one."
    )

    @staticmethod
    def _booking_tee_date(booking: Dict[str, Any]) -> Optional[date]:
        value = booking.get("tee_date")
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value)[:10]) if value else None
        except ValueError:
            return None

    ROUND_START_GRACE_HOURS = 2

    @staticmethod
    def _as_time(value: Any):
        if isinstance(value, time):
            return value
        if isinstance(value, datetime):
            return value.time()
        return datetime.strptime(str(value)[:5], "%H:%M").time()

    def _assert_booking_is_today(self, booking: Dict[str, Any]) -> None:
        """
        A booking-linked round can only be started on the booking's tee
        date, judged in club time (Lagos) -- not early, not after.
        """
        tee_date = self._booking_tee_date(booking)
        if tee_date is None:
            return
        today = club_today()
        if tee_date == today and booking.get("tee_time"):
            # Rounds start at tee-off; allow a 2-hour grace, not later.
            from src.modules.tee_time.service import _club_now

            tee_dt = datetime.combine(tee_date, self._as_time(booking.get("tee_time")))
            if _club_now() > tee_dt + timedelta(hours=self.ROUND_START_GRACE_HOURS):
                raise Error(
                    f"This tee time ({tee_dt.strftime('%H:%M')}) has passed; a round can no longer be started on it.",
                    400,
                )
        if tee_date != today:
            when = tee_date.strftime("%a %d %b %Y")
            if tee_date > today:
                raise Error(
                    f"This booking is for {when}. You can start the round on that day.",
                    400,
                )
            raise Error(
                f"This booking was for {when}; a round can no longer be started on it.",
                400,
            )

    @classmethod
    def _is_open_round_conflict(cls, exc: BaseException) -> bool:
        """True when an insert lost the race on idx_rounds_one_open_per_booking."""
        current: Optional[BaseException] = exc
        while current is not None:
            text = f"{current} {getattr(current, 'detail', '')}"
            if cls.OPEN_ROUND_INDEX in text:
                return True
            current = current.__cause__ or current.__context__
        return False

    async def _get_round_booking(
        self, round_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        The tee-time booking a round is played on, after checking it's still
        confirmed. None for rounds with no booking (tournament/staff rounds,
        and rounds created before bookings were required) -- those aren't
        gated.
        """
        booking_id = round_data.get("tee_time_booking_id")
        if not booking_id:
            return None
        booking = await self.repository.get_tee_time_booking(str(booking_id))
        if (
            not booking
            or self._status_lower(booking.get("booking_status"))
            not in self._CONFIRMED_BOOKING_STATUSES
            or booking.get("tee_time_cancelled")
        ):
            raise Error(
                "This round's tee-time booking is no longer confirmed",
                400,
            )
        return booking

    async def _assert_booking_seats_available(
        self, round_data: Dict[str, Any], needed: int = 1
    ) -> None:
        """
        A booking-linked round can't hold more players (joined, invited, or
        holding an outstanding guest invite) than the booking paid for.
        """
        booking = await self._get_round_booking(round_data)
        if not booking or needed <= 0:
            return
        seats = int(booking.get("players_count") or 0)
        taken = await self.repository.count_round_seats_taken(str(round_data["id"]))
        if taken + needed > seats:
            remaining = max(seats - taken, 0)
            raise Error(
                f"Your booking covers {seats} player{'s' if seats != 1 else ''} "
                f"and {remaining} seat{'s are' if remaining != 1 else ' is'} left. "
                "Remove someone or book more seats to invite more players.",
                400,
            )

    # Account types that oversee rounds course-wide and may manage any round
    # (including tournament-linked ones).
    STAFF_ACCOUNT_TYPES = frozenset({"admin", "staff", "dev", "marshal"})
    # Participant statuses that count as actually playing the round.
    PLAYING_STATUSES = frozenset({"active", "completed"})

    async def _get_round_tournament_id(self, round_id: str) -> Optional[str]:
        """The tournament a round belongs to, or None for a casual round."""
        rows = await self.db.select(
            """
            SELECT tournament_id
            FROM tournament_rounds
            WHERE round_id = $1
            LIMIT 1
            """,
            (str(round_id),),
        )
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            tournament_id = rows[0].get("tournament_id")
            if tournament_id:
                return str(tournament_id)
        return None

    async def authorize_round_action(
        self,
        round_id: str,
        actor_account_id: Optional[str],
        actor_account_type: Optional[str],
        action: str,
        target_account_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Gate a round mutation by who is asking. Returns the round (None only
        for `delete` of a round that no longer exists, so delete stays
        idempotent).

        - admin / staff / marshal: anything.
        - Tournament-linked rounds: players may only `complete` (as active
          participants) -- everything else is staff-only.
        - Casual rounds: the creator may update / delete / reset / complete /
          add / remove / change participant settings; active participants
          may complete and invite guests; a participant may remove (or
          change the settings of) themselves.
        """
        round_data = await self.repository.get_round(str(round_id))
        if not round_data:
            if action == "delete":
                return None
            raise Error("Round not found", 404)

        account_type = str(actor_account_type or "").strip().lower()
        if account_type in self.STAFF_ACCOUNT_TYPES:
            return round_data
        if not actor_account_id:
            raise Error("Authentication required", 401)

        actor_id = str(actor_account_id)
        is_creator = str(round_data.get("created_by") or "") == actor_id
        is_self = target_account_id is not None and str(target_account_id) == actor_id
        tournament_id = await self._get_round_tournament_id(str(round_id))

        participant = await self.repository.get_participant(str(round_id), actor_id)
        is_playing = bool(participant) and self._status_lower(
            participant.get("status")
        ) in self.PLAYING_STATUSES

        allowed = False
        if action == "complete":
            allowed = is_playing or (is_creator and not tournament_id)
        elif tournament_id:
            allowed = False
        elif action in {"update", "delete", "reset", "add_participants"}:
            allowed = is_creator
        elif action in {"remove_participant", "participant_settings"}:
            allowed = is_creator or is_self
        elif action == "invite_guest":
            allowed = is_creator or is_playing

        if not allowed:
            if tournament_id and action != "complete":
                raise Error("Only staff can change a tournament round", 403)
            raise Error("You don't have permission to change this round", 403)
        return round_data

    async def _get_round_hole_numbers(self, round_data: Dict[str, Any]) -> List[int]:
        """
        The hole numbers a round is actually played over, as stored on its
        scorecard (so scores join to `holes.hole_number`). A back-9 round is
        holes 10..18, not 1..9. If the scorecard lists more holes than the
        round plays, a back-9 round takes the last `hole_count` of them and
        any other round the first. Without a scorecard, falls back to
        1..hole_count (10..18 for back_9).
        """
        hole_count = int(round_data.get("hole_count") or 18)
        hole_type = str(round_data.get("hole_type") or "").strip().lower()
        numbers: List[int] = []
        scorecard_id = round_data.get("scorecard_id")
        if scorecard_id:
            rows = await self.db.select(
                """
                SELECT h.hole_number
                FROM scorecard_holes sh
                JOIN holes h ON h.id = sh.hole_id
                WHERE sh.scorecard_id = $1
                ORDER BY h.hole_number ASC
                """,
                (str(scorecard_id),),
            )
            numbers = sorted(
                {
                    int(r["hole_number"])
                    for r in (rows if isinstance(rows, list) else [])
                    if isinstance(r, dict) and r.get("hole_number") is not None
                }
            )
        if numbers:
            if len(numbers) > hole_count:
                numbers = numbers[-hole_count:] if hole_type == "back_9" else numbers[:hole_count]
            return numbers
        if hole_type == "back_9" and hole_count == 9:
            return list(range(10, 19))
        return list(range(1, hole_count + 1))

    @staticmethod
    def _normalize_hole_number(
        hole_number: int, valid_holes: Sequence[int], hole_type: Optional[str]
    ) -> int:
        """
        Map a submitted hole number onto the round's real hole numbers.

        Clients index a 9-hole round's holes either by their course number
        (10..18 on the back nine) or by position (1..9) -- the mobile app
        slices the back half of the scorecard and numbers it from 1. Both are
        accepted: for a back_9 round whose holes don't include 1..9, a
        submitted 1..9 is shifted to 10..18.
        """
        valid = set(valid_holes)
        if hole_number in valid:
            return hole_number
        if (
            str(hole_type or "").strip().lower() == "back_9"
            and 1 <= hole_number <= 9
            and (hole_number + 9) in valid
            and not any(1 <= h <= 9 for h in valid)
        ):
            return hole_number + 9
        lo, hi = (min(valid), max(valid)) if valid else (1, 18)
        raise Error(f"hole_number must be between {lo} and {hi}", 400)

    async def _build_starter_participant_state(
        self,
        round_data: Dict[str, Any],
        participant: Dict[str, Any],
    ) -> Dict[str, Any]:
        expected_hole = int(
            participant.get("starting_hole")
            or round_data.get("starting_hole")
            or 1
        )
        reasons: List[str] = []

        participant_status = self._status_lower(participant.get("status"))
        if participant_status not in {"active", "completed"}:
            reasons.append("participant_not_active")

        booking_status = self._status_lower(participant.get("booking_status"))
        tournament_registration_status = self._status_lower(
            participant.get("tournament_registration_status")
        )
        tournament_payment_status = self._status_lower(
            participant.get("tournament_payment_status")
        )
        payment_status = self._status_lower(participant.get("payment_status"))
        tee_time_payment_status = self._status_lower(
            participant.get("tee_time_payment_status")
        )

        if participant.get("tee_time_booking_id"):
            if booking_status not in {"success", "confirmed"}:
                reasons.append("tee_time_booking_not_confirmed")
        elif participant.get("tournament_registration_id"):
            if tournament_registration_status != "confirmed":
                reasons.append("tournament_registration_not_confirmed")
            if (
                tournament_payment_status
                and tournament_payment_status not in {"paid", "not_required"}
                and not self._is_settled_payment_status(payment_status)
            ):
                reasons.append("tournament_payment_not_confirmed")
        elif participant.get("payment_id"):
            if not self._is_settled_payment_status(payment_status):
                reasons.append("payment_not_confirmed")
        elif participant.get("tee_time_payment_id"):
            if not self._is_settled_payment_status(tee_time_payment_status):
                reasons.append("payment_not_confirmed")

        return {
            **participant,
            "expected_starting_hole": expected_hole,
            "is_eligible_for_validation": len(reasons) == 0,
            "eligibility_reasons": reasons,
            "is_starter_validated": bool(participant.get("starter_validated_at")),
        }

    async def _process_participants(
        self, participants: List[Any]
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        account_ids = []
        guest_invitations = []

        for participant in participants:
            if isinstance(participant, str):
                account_ids.append(participant)
            elif isinstance(participant, UUID):
                account_ids.append(str(participant))
            elif isinstance(participant, dict):
                if "account_id" in participant:
                    account_id_value = participant["account_id"]
                    account_ids.append(str(account_id_value))
                elif "email" in participant:
                    guest_inv = {
                        "email": participant.get("email"),
                        "green_fee_amount": participant.get(
                            "green_fee_amount", 0.0
                        ),
                    }
                    if not guest_inv["email"]:
                        raise Error(
                            "Email is required for guest invitations", 400
                        )
                    guest_invitations.append(guest_inv)
                elif (
                    "first_name" in participant and "last_name" in participant
                ):
                    try:
                        guest_account = (
                            await self.account_manager.create_guest_account(
                                participant
                            )
                        )
                        account_ids.append(guest_account["id"])
                    except Exception as e:
                        logger.error(
                            f"Failed to create/update guest account: {e}"
                        )
                        raise Error(
                            f"Failed to create/update guest account: {str(e)}",
                            400,
                        )
                else:
                    raise Error(
                        "Participant must be an account_id (string), a guest invitation object with email, or a guest object with first_name and last_name",
                        400,
                    )
            else:
                raise Error(
                    "Invalid participant format. Must be an account_id (string) or a guest object",
                    400,
                )

        return account_ids, guest_invitations

    async def _get_default_tee_box_for_gender(self, gender: Optional[str]) -> Optional[str]:
        if not gender:
            return None
        
        color_preference = "Yellow"
        
        tee_box_query = """
            SELECT id
            FROM tee_boxes
            WHERE LOWER(color) = LOWER($1)
                AND is_active = true
            ORDER BY is_default DESC, created_at ASC
            LIMIT 1
        """
        result = await self.db.select(tee_box_query, (color_preference,))
        if result:
            return str(result[0]["id"])

        result = await self.db.select(tee_box_query, ("White",))
        if result:
            return str(result[0]["id"])
            
        result = await self.db.select(tee_box_query, ("Blue",))
        if result:
             return str(result[0]["id"])

        return None

    # ... Create Round ...
    async def _resolve_tee_box_id(self, value: Any) -> Optional[str]:
        """
        Resolve a tee box ID from a value that could be a UUID string or a color name.
        """
        if not value:
            return None
        
        value_str = str(value).strip()
        
        # Check if it's a valid UUID
        try:
            UUID(value_str)
            return value_str
        except ValueError:
            # Not a UUID, try to resolve as name or color
            return await self.repository.get_tee_box_id_by_name_or_color(value_str)

    async def create_round(
        self,
        data: Dict[str, Any],
        require_booking: bool = False,
    ) -> Dict[str, Any]:
        hole_type = data.get("hole_type", "full_18")
        created_by = data.get("created_by")
        participants_raw = data.get("participants", [])
        skip_invitations = data.get("skip_invitations", False)
        round_settings = data.pop("round_settings", None) or {}

        # Player-created rounds are played on a confirmed tee-time booking:
        # the booking fixes the date/tee time and caps how many can play.
        # Tournament and staff-created rounds aren't tied to one.
        booking: Optional[Dict[str, Any]] = None
        if require_booking:
            booking = await self._resolve_round_booking(
                data.get("tee_time_booking_id"), created_by
            )
            data["tee_time_booking_id"] = str(booking["id"])
            data["start_date"] = booking["tee_date"]
            data["start_time"] = booking["tee_time"]
        elif data.get("tee_time_booking_id"):
            booking = await self._resolve_round_booking(
                data.get("tee_time_booking_id"),
                created_by,
                require_party_member=False,
            )
            data["tee_time_booking_id"] = str(booking["id"])
        else:
            data.pop("tee_time_booking_id", None)

        if booking:
            self._assert_booking_is_today(booking)
            # One round per flight, ever (deleting a round frees it).
            existing = await self.repository.get_open_round_for_booking(str(booking["id"]))
            if existing and existing.get("is_complete"):
                raise Error("A round has already been played on this booking.", 409)
            if existing:
                if not (require_booking and created_by):
                    raise Error(self.OPEN_ROUND_CONFLICT_MESSAGE, 409)
                # Someone on this tee time already started it: join that round.
                await self.join_round(str(existing["id"]), str(created_by))
                joined = await self.repository.get_round(str(existing["id"]))
                return {**(joined or {"id": str(existing["id"])}), "joined_existing": True}

        # Parse dates/times
        if "start_date" in data and isinstance(data["start_date"], str):
             try:
                 data["start_date"] = datetime.strptime(data["start_date"], "%Y-%m-%d").date()
             except ValueError:
                 pass # Let db fail or it might be isoformat?
        
        if "end_date" in data and isinstance(data["end_date"], str):
             try:
                 data["end_date"] = datetime.strptime(data["end_date"], "%Y-%m-%d").date()
             except ValueError:
                 pass

        if "start_time" in data and isinstance(data["start_time"], str):
             # Try simple HH:MM or HH:MM:SS
             try:
                 if len(data["start_time"]) == 5:
                      data["start_time"] = datetime.strptime(data["start_time"], "%H:%M").time()
                 elif len(data["start_time"]) == 8:
                      data["start_time"] = datetime.strptime(data["start_time"], "%H:%M:%S").time()
             except ValueError:
                 pass

        participants, guest_invitations = await self._process_participants(
            participants_raw
        )
        if booking and require_booking:
            # Golfers booked on this tee time are already in the flight:
            # they play straight away instead of having to accept an invite.
            skip_invitations = True

        if booking:
            party = {str(p.get("account_id") if isinstance(p, dict) else p) for p in participants}
            if created_by:
                party.add(str(created_by))
            party_size = len(party) + len(guest_invitations)
            seats = int(booking.get("players_count") or 0)
            if party_size > seats:
                raise Error(
                    f"Your booking covers {seats} player{'s' if seats != 1 else ''}, "
                    f"but this round has {party_size}.",
                    400,
                )
            if require_booking:
                self._assert_on_booking(booking, party)

        game_format_id = data.get("game_format_id")
        game_format_name = data.pop("game_format", None)
        scoring_format = self._requested_scoring_format(round_settings)
        if scoring_format is None and game_format_name:
            scoring_format = normalize_scoring_format(game_format_name)
        scoring_format = scoring_format or "stroke"
        if not game_format_id and not game_format_name and scoring_format == "stableford":
            # Link the round to the seeded "Stableford" game format when
            # there is one; the scoring itself reads round_settings.
            fmt = await self.repository.get_game_format("Stableford")
            if fmt:
                data["game_format_id"] = fmt["id"]
        elif not game_format_id and game_format_name:
            fmt = await self.repository.get_game_format(game_format_name)
            if fmt:
                data["game_format_id"] = fmt["id"]
            else:
                norm = "".join(
                    [
                        c if c.isalnum() else "_"
                        for c in game_format_name.lower()
                    ]
                )
                norm = "_".join([p for p in norm.split("_") if p])
                fmt2 = await self.repository.get_game_format_fuzzy(norm)
                if fmt2:
                    data["game_format_id"] = fmt2["id"]

        if not data.get("game_format_id"):
            default_format = await self.repository.get_default_game_format()
            if default_format:
                data["game_format_id"] = default_format["id"]

        if not data.get("game_format_id"):
            raise Error(
                "game_format_id is required. Provide game_format_id or game_format, and ensure at least one active game format exists.",
                400,
            )

        if hole_type == "full_18":
            data["hole_count"] = 18
        elif hole_type in ["front_9", "back_9"]:
            data["hole_count"] = 9
        else:
            raise Error(
                "Invalid hole_type. Must be 'front_9', 'back_9', or 'full_18'",
                400,
            )

        scorecard_id = data.get("scorecard_id")
        if not scorecard_id:
            scorecard_id = await self.repository.find_matching_scorecard(hole_type, data["hole_count"])
            if scorecard_id:
                data["scorecard_id"] = scorecard_id

        if scorecard_id:
            scorecard_data = await self.db.select(
                "SELECT * FROM scorecards WHERE id = $1", (scorecard_id,)
            )
            if not scorecard_data:
                raise Error("Scorecard not found", 404)
            scorecard_data = scorecard_data[0]

            scorecard_hole_type = scorecard_data.get("hole_type")
            scorecard_hole_count = scorecard_data.get("hole_count")

            if scorecard_hole_type != hole_type:
                raise Error(
                    f"Scorecard hole_type ({scorecard_hole_type}) does not match round hole_type ({hole_type})",
                    400,
                )

            if scorecard_hole_count != data["hole_count"]:
                raise Error(
                    f"Scorecard hole_count ({scorecard_hole_count}) does not match round hole_count ({data['hole_count']})",
                    400,
                )

        invited_participant_ids: List[str] = []
        flight_player_ids: List[str] = []
        queued_guest_invitations: List[Dict[str, Any]] = []
        round_id: Optional[str] = None
        round_name = data.get("name", "Round")

        async with self.db.transaction():
            # Use repository._insert conceptually, or direct commit. Repository creates round.
            # repository.create_round handles insertion.
            open_round_conflict = False
            try:
                result = await self.repository.create_round(data)
            except Exception as exc:
                # Two players starting a round on the same booking at once:
                # the partial unique index lets only one through.
                if not (
                    data.get("tee_time_booking_id")
                    and self._is_open_round_conflict(exc)
                ):
                    raise
                open_round_conflict = True
            if open_round_conflict:
                # Raised outside the except block: oguild's Error adopts the
                # in-flight exception's 500 otherwise.
                raise Error(self.OPEN_ROUND_CONFLICT_MESSAGE, 409)
            if not result:
                raise Error("Failed to create round", 500)
            
            round_id = result["id"]

            participants_data = []

            # Detect a marshal recorder. A marshal records scores for the selected
            # golfers; they are never a player in the round they start.
            recorder = (
                round_settings.get("recorder")
                if isinstance(round_settings, dict)
                else None
            )
            recorder_account_id = ""
            is_marshal_recorder = False
            if isinstance(recorder, dict):
                recorder_role = str(recorder.get("role") or "").strip().lower()
                recorder_account_id = str(
                    recorder.get("accountId") or recorder.get("account_id") or ""
                ).strip()
                is_marshal_recorder = recorder_role == "marshal"

            if created_by and not is_marshal_recorder:
                account_data = await self.account_manager.get_account(created_by)
                creator_tee_box_id = None
                if account_data:
                    creator_tee_box_id = await self._get_default_tee_box_for_gender(
                        account_data.get("gender")
                    )

                participants_data.append(
                    {
                        "round_id": round_id,
                        "account_id": created_by,
                        "status": "active",
                        "starting_hole": 1,
                        "tee_box_id": await self._resolve_tee_box_id(creator_tee_box_id),
                    }
                )
                participants = [p for p in participants if str(p) != str(created_by)]

            # Defensive: never allow the marshal recorder into the player list.
            if is_marshal_recorder and recorder_account_id:
                participants = [
                    p for p in participants if str(p) != recorder_account_id
                ]

            if participants:
                participant_status = (
                    "active" if skip_invitations else "invited"
                )
                seen_accounts = (
                    {str(created_by)}
                    if created_by and not is_marshal_recorder
                    else set()
                )

                for participant in participants:
                    if isinstance(participant, str):
                        account_id = participant
                        tee_box_id = None
                        starting_hole = None
                    elif isinstance(participant, dict):
                        account_id = participant.get("account_id")
                        tee_box_id = participant.get("tee_box_id")
                        starting_hole = participant.get("starting_hole")
                    else:
                        continue

                    if not account_id:
                        continue
                    account_id = str(account_id)
                    if account_id in seen_accounts:
                        continue
                    seen_accounts.add(account_id)

                    if not tee_box_id:
                         account_data = await self.account_manager.get_account(account_id)
                         if account_data:
                            default_tee_box_id = await self._get_default_tee_box_for_gender(
                                account_data.get("gender")
                            )
                            if default_tee_box_id:
                                tee_box_id = default_tee_box_id

                    participant_entry = {
                        "round_id": round_id,
                        "account_id": account_id,
                        "status": participant_status,
                        "starting_hole": starting_hole or 1,
                    }

                    if tee_box_id:
                        participant_entry["tee_box_id"] = await self._resolve_tee_box_id(tee_box_id)
                    
                    participants_data.append(participant_entry)

            if participants_data:
                await self.repository.create_round_participants(participants_data)

            if guest_invitations:
                queued_guest_invitations = list(guest_invitations)

            await self._create_round_chat(
                round_id,
                data.get("name", "Round Chat"),
                created_by,
                participants_data,
            )

            invited_participant_ids = [
                str(participant["account_id"])
                for participant in participants_data
                if participant.get("status") == "invited"
                and participant.get("account_id")
            ]
            flight_player_ids = [
                str(participant["account_id"])
                for participant in participants_data
                if booking and require_booking
                and participant.get("status") == "active"
                and participant.get("account_id")
                and str(participant["account_id"]) != str(created_by)
            ]

            settings = {
                "name": data.get("name"),
                "round_type": data.get("type", "regular"),
                "format": data.get("game_format_id"),
                "scorecard_id": data.get("scorecard_id"),
                "course": data.get("club_id"),
                "hole_type": data.get("hole_type", "full_18"),
                "hole_count": data.get("hole_count", 18),
                "starting_hole": data.get("starting_hole", 1),
                "start_date": data.get("start_date"),
                "start_time": data.get("start_time"),
                "end_date": data.get("end_date"),
                "notes": data.get("notes"),
                "score_entry_mode": round_settings.get("score_entry_mode", "anyone"),
                "handicaps": round_settings.get("handicaps", True),
                "handicap_allowance": round_settings.get("handicap_allowance", 100),
                "net_scoring": round_settings.get("net_scoring", False),
                "scoring_format": scoring_format,
                "max_per_hole": round_settings.get("max_per_hole"),
                "tie_breaking": round_settings.get("tie_breaking"),
                "scorecard_view": round_settings.get("scorecard_view", "standard"),
                "reset_zone": round_settings.get("reset_zone"),
                "end_game": round_settings.get("end_game"),
                "recorder": round_settings.get("recorder"),
            }

            settings = {k: v for k, v in settings.items() if v is not None}
            if "score_entry_mode" not in settings:
                settings["score_entry_mode"] = "anyone"
            if "handicaps" not in settings:
                settings["handicaps"] = True
            if "handicap_allowance" not in settings:
                settings["handicap_allowance"] = 100
            if "net_scoring" not in settings:
                settings["net_scoring"] = False

            await self.repository.upsert_round_settings(round_id, settings)

            data["id"] = round_id
            data["participants"] = participants
            data["round_settings"] = settings

        if invited_participant_ids:
            try:
                creator_name = await self.repository.get_creator_name(created_by)

                for account_id in invited_participant_ids:
                    await self.notification_service.notify_round_invitation(
                        user_id=account_id,
                        round_id=round_id,
                        round_name=round_name,
                        inviter_name=creator_name,
                    )
            except Exception as e:
                logger.error(f"Failed to send round invitations: {e}")

        if flight_player_ids:
            try:
                creator_name = await self.repository.get_creator_name(created_by)
                for account_id in flight_player_ids:
                    await self.notification_service.publish_user_notification(
                        user_id=account_id,
                        notification_type="round_invitation",
                        title="Your round has started",
                        message=f"{creator_name} started '{round_name}' for your tee time. Open it to score.",
                        data={"round_id": str(round_id), "round_name": round_name},
                        action_url="/player/live-scoring",
                        force_in_app=True,
                        idempotency_key=f"round_flight_started:{round_id}:{account_id}",
                    )
            except Exception as e:
                logger.error(f"Failed to notify flight players of round {round_id}: {e}")

        if queued_guest_invitations:
            for guest_inv in queued_guest_invitations:
                try:
                    await self.invite_guest_to_round(
                        round_id=str(round_id),
                        email=guest_inv["email"],
                        green_fee_amount=float(
                            guest_inv.get("green_fee_amount", 0.0)
                        ),
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to invite guest {guest_inv.get('email')} to round {round_id}: {e}"
                    )
        
        await self._push_dashboard_refresh(["rounds", "leaderboards", "overview"])
        return data

    async def _create_round_chat(
        self,
        round_id: str,
        round_name: str,
        created_by: str,
        participants_data: List[Dict[str, Any]],
    ):
        try:
            active_participants = []
            for participant in participants_data:
                if participant["status"] == "active":
                    active_participants.append(participant["account_id"])

            if len(active_participants) >= 2:
                await self.messaging_manager.create_conversation(
                    conversation_type="round",
                    created_by=created_by,
                    participants=active_participants,
                    name=f"{round_name} Chat",
                    description=f"Chat for {round_name}",
                    type_id=round_id,
                )
        except Exception as e:
            logger.error(f"Failed to create round chat for round {round_id}: {e}")

    async def _add_participant_to_round_chat(self, round_id: str, account_id: str):
         try:
            conversation_id = await self.repository.get_active_round_chat(round_id)
            if conversation_id:
                is_participant = await self.repository.is_participant_in_conversation(conversation_id, account_id)
                if not is_participant:
                     await self.repository.add_conversation_participant({
                         "conversation_id": conversation_id,
                         "user_id": account_id,
                         "role": "member"
                     })
         except Exception as e:
            logger.error(f"Failed to add participant to round chat: {e}")

    async def _notify_participants_of_join(self, round_id: str, account_id: str):
        """
        Push a round_update to the other active participants when someone
        accepts their invitation, so the rest of the group knows the lineup
        just grew. Never notifies the joiner themself.
        """
        try:
            round_info = await self.repository.get_round(round_id)
            if not round_info:
                return
            round_name = round_info.get("name", "Round")
            joiner_name = await self.repository.get_creator_name(account_id)
            participants = await self.repository.get_round_participants_enriched(round_id)
            for p in participants:
                other_id = str(p.get("account_id") or "")
                if not other_id or other_id == str(account_id):
                    continue
                if p.get("status") != "active":
                    continue
                try:
                    await self.notification_service.publish_user_notification(
                        user_id=other_id,
                        notification_type="round_update",
                        title="New Player Joined",
                        message=f"{joiner_name} accepted the invitation and joined '{round_name}'",
                        data={
                            "round_id": round_id,
                            "round_name": round_name,
                            "player_name": joiner_name,
                        },
                        idempotency_key=f"round_join:{round_id}:{account_id}",
                    )
                except Exception as e:
                    logger.error(f"Failed to notify participant {other_id} of join: {e}")
        except Exception as e:
            logger.error(f"Failed to notify round participants of join for round {round_id}: {e}")

    # ... Invite Logic ...
    async def invite_guest_to_round(
        self, round_id: str, email: str, green_fee_amount: float
    ) -> Dict[str, Any]:
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)

        email = (email or "").strip().lower()
        if not email:
            raise Error("Email is required", 400)

        account_result = await self.account_manager.get_account_by_email(email)
        account_exists = bool(account_result)
        account_id = account_result.get("id") if account_result else None

        if account_id:
             existing_participant = await self.repository.get_participant(round_id, account_id)
             if existing_participant:
                 return {
                     "round_id": round_id,
                     "email": email,
                     "account_id": account_id,
                     "green_fee_amount": existing_participant.get("green_fee_amount") or green_fee_amount,
                     "status": existing_participant.get("status", "invited"),
                     "is_new_guest": False,
                     "idempotent": True,
                 }
        else:
            # Idempotency for email-only guest invites (no account yet)
            existing_token_query = """
                SELECT metadata
                FROM verification_tokens
                WHERE token_type = 'guest_invitation'
                  AND is_used = false
                  AND (expires_at IS NULL OR expires_at > NOW())
                  AND (
                    (
                      jsonb_typeof(metadata) = 'object'
                      AND metadata @> jsonb_build_object('round_id', $1::text)
                      AND LOWER(COALESCE(metadata->>'email', '')) = LOWER($2)
                    )
                    OR
                    (
                      jsonb_typeof(metadata) = 'string'
                      AND LOWER(metadata::text) LIKE ('%' || LOWER($1) || '%')
                      AND LOWER(metadata::text) LIKE ('%' || LOWER($2) || '%')
                    )
                  )
                ORDER BY created_at DESC
                LIMIT 1
            """
            existing_token = await self.db.select(existing_token_query, (str(round_id), email))
            if existing_token:
                md = existing_token[0].get("metadata") or {}
                if isinstance(md, str):
                    try:
                        md = json.loads(md)
                    except Exception:
                        md = {}
                return {
                    "round_id": round_id,
                    "email": email,
                    "account_id": None,
                    "green_fee_amount": md.get("green_fee_amount") or green_fee_amount,
                    "status": "invited",
                    "is_new_guest": True,
                    "idempotent": True,
                }

        await self._assert_booking_seats_available(round_data)

        invitation_code = self.generate_invitation_code(6)
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        
        token_data = {
            "account_id": account_id,
            "otp": invitation_code,
            "token_type": "guest_invitation",
            "is_used": False,
            "expires_at": expires_at,
            "metadata": json.dumps({
                "round_id": str(round_id),
                "green_fee_amount": float(green_fee_amount),
                "email": email,
                "is_new_guest": not account_exists,
            }),
        }
        await self.repository._insert("verification_tokens", token_data)
        
        round_name = round_data.get("name", "Round")

        if not account_exists:
             try:
                product_name = await settings_service.get_app_name()
                brand_name = f"{product_name} Team"
                support_email = await settings_service.get_support_email()
                login_url = config("LOGIN_URL", default="/login")

                await sender.send_guest_invitation_email(
                    recipient_email=email,
                    recipient_name="Guest",
                    template_variables={
                        "invitation_code": invitation_code,
                        "round_name": round_name,
                        "green_fee_amount": f"{green_fee_amount:,.2f}",
                        "product_name": product_name,
                        "brand": brand_name,
                        "support_id": support_email,
                        "login_url": login_url,
                        "subject": f"Round Invitation - {round_name}",
                    },
                    use_template_file=True,
                )
             except Exception as e:
                 logger.error(f"Failed to send guest invitation email: {e}")
        else:
             is_member = await self.is_account_active_member_for_round(
                 str(account_id), str(round_id)
             )
             fee_for_message = 0.0 if is_member else float(green_fee_amount)
             try:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="round_invitation",
                    title="New Round Invitation",
                    message=(
                        f"You've been invited to join '{round_name}'."
                        if is_member
                        else f"You've been invited to join '{round_name}'. Green fee: {fee_for_message:,.2f}"
                    ),
                    data={
                        "round_id": str(round_id),
                        "round_name": round_name,
                        "green_fee_amount": fee_for_message,
                        "invitation_code": invitation_code,
                        "payment_required": not is_member,
                    },
                    is_action_required=True,
                    action_url=f"/rounds/{round_id}",
                    send_email=True,
                    idempotency_key=f"round_invitation:{round_id}:{invitation_code}",
                )
             except Exception as e:
                 logger.error(f"Failed to send guest invitation notification: {e}")

        return {
            "round_id": round_id,
            "email": email,
            "account_id": account_id,
            "green_fee_amount": green_fee_amount,
            "status": "invited",
            "is_new_guest": not account_exists,
        }

    async def resolve_guest_green_fee_amount(
        self,
        round_id: str,
        account_id: str,
        participant: Optional[Dict[str, Any]] = None,
        email: Optional[str] = None,
    ) -> float:
        payment_settings = {}
        try:
            payment_settings = await settings_service.get_payment_settings()
        except Exception:
            payment_settings = {}

        if isinstance(payment_settings, dict):
            overrides = payment_settings.get("green_fee_account_overrides", {})
            if isinstance(overrides, dict):
                override_value = overrides.get(str(account_id))
                if override_value is not None:
                    try:
                        override_amount = float(override_value)
                        if override_amount > 0:
                            return override_amount
                    except (TypeError, ValueError):
                        pass

        if participant:
            participant_fee = participant.get("green_fee_amount")
            if participant_fee is not None:
                try:
                    fee_value = float(participant_fee)
                    if fee_value <= 0:
                        return 0.0
                    return fee_value
                except (TypeError, ValueError):
                    pass

        token_email = (email or "").strip()
        token_query = """
            SELECT metadata
            FROM verification_tokens
            WHERE token_type = 'guest_invitation'
              AND is_used = false
              AND (expires_at IS NULL OR expires_at > NOW())
              AND metadata::jsonb @> jsonb_build_object('round_id', $1::text)
              AND (
                account_id = $2
                OR account_id IS NULL
                OR ($3 <> '' AND LOWER(COALESCE(metadata->>'email', '')) = LOWER($3))
              )
            ORDER BY created_at DESC
            LIMIT 1
        """
        try:
            token_rows = await self.db.select(
                token_query, (str(round_id), str(account_id), token_email)
            )
        except Exception:
            token_rows = []

        if token_rows:
            token_metadata = token_rows[0].get("metadata") or {}
            if isinstance(token_metadata, str):
                try:
                    token_metadata = json.loads(token_metadata)
                except Exception:
                    token_metadata = {}
            if isinstance(token_metadata, dict):
                token_green_fee = token_metadata.get("green_fee_amount")
                if token_green_fee is not None:
                    try:
                        amount = float(token_green_fee)
                        if amount <= 0:
                            return 0.0
                        return amount
                    except (TypeError, ValueError):
                        pass

        try:
            round_settings = await self.repository.get_round_settings(round_id)
        except Exception:
            round_settings = {}

        if isinstance(round_settings, dict):
            for key in ("green_fee_amount", "guest_green_fee_amount"):
                value = round_settings.get(key)
                if value is None:
                    continue
                try:
                    amount = float(value)
                    if amount > 0:
                        return amount
                except (TypeError, ValueError):
                    continue

        if isinstance(payment_settings, dict):
            for key in (
                "green_fee_amount",
                "guest_green_fee_amount",
                "default_guest_green_fee_amount",
            ):
                value = payment_settings.get(key)
                if value is None:
                    continue
                try:
                    amount = float(value)
                    if amount > 0:
                        return amount
                except (TypeError, ValueError):
                    continue

        raise Error(
            "Green fee not found. Set green_fee_amount during guest invite, configure round settings, or define a payment override.",
            400,
        )

    @staticmethod
    def _requested_scoring_format(round_settings: Any) -> Optional[str]:
        """The `scoring_format` asked for in a round_settings payload:
        'stroke', 'stableford' or None when not given. Pairs/team formats and
        match play aren't built yet, so anything else is rejected."""
        if not isinstance(round_settings, dict):
            return None
        raw = round_settings.get("scoring_format")
        if raw in (None, ""):
            return None
        value = normalize_scoring_format(raw)
        if value is None:
            raise Error(
                "scoring_format must be 'stroke' or 'stableford'.",
                400,
            )
        return value

    @staticmethod
    def generate_invitation_code(length: int = 6) -> str:
        characters = string.ascii_uppercase + string.digits
        return "".join(secrets.choice(characters) for _ in range(length))

    async def update_round(
        self, round_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        existing_round = await self.repository.get_round(round_id)
        if not existing_round:
            raise Error("Round not found", 404)
        has_changes = False

        round_settings = data.pop("round_settings", None)
        if round_settings is None:
            round_settings = data.pop("roundSettings", None)
        if round_settings is None:
            round_settings = data.pop("settings", None)
        data.pop("participants", None)
        data.pop("skip_invitations", None)
        # The booking a round is played on is fixed when it's created.
        data.pop("tee_time_booking_id", None)
        
        hole_type = data.get("hole_type")
        if hole_type:
            if hole_type == "full_18":
                data["hole_count"] = 18
            elif hole_type in {"front_9", "back_9"}:
                data["hole_count"] = 9
        
        # Parse dates/times for update
        if "start_date" in data and isinstance(data["start_date"], str):
             try:
                 data["start_date"] = datetime.strptime(data["start_date"], "%Y-%m-%d").date()
             except ValueError:
                 pass
        
        if "end_date" in data and isinstance(data["end_date"], str):
             try:
                 data["end_date"] = datetime.strptime(data["end_date"], "%Y-%m-%d").date()
             except ValueError:
                 pass

        if "start_time" in data and isinstance(data["start_time"], str):
             try:
                 if len(data["start_time"]) == 5:
                      data["start_time"] = datetime.strptime(data["start_time"], "%H:%M").time()
                 elif len(data["start_time"]) == 8:
                      data["start_time"] = datetime.strptime(data["start_time"], "%H:%M:%S").time()
             except ValueError:
                 pass
        
        if isinstance(round_settings, dict) and "scoring_format" in round_settings:
            requested_format = self._requested_scoring_format(round_settings)
            if requested_format is not None:
                round_settings["scoring_format"] = requested_format
                if "game_format_id" not in data and "game_format" not in data:
                    fmt = await self.repository.get_game_format(
                        "Stableford" if requested_format == "stableford" else "Stroke Play"
                    )
                    if fmt and str(fmt["id"]) != str(existing_round.get("game_format_id")):
                        data["game_format_id"] = fmt["id"]

        # Handle game_format conversion (similar to create_round)
        game_format_name = data.pop("game_format", None)
        if game_format_name and "game_format_id" not in data:
            fmt = await self.repository.get_game_format(game_format_name)
            if fmt:
                data["game_format_id"] = fmt["id"]
            else:
                # Try fuzzy match
                norm = "".join(
                    c if c.isalnum() else "_"
                    for c in game_format_name.lower()
                )
                fmt2 = await self.repository.get_game_format_fuzzy(norm)
                if fmt2:
                    data["game_format_id"] = fmt2["id"]
        
        async with self.db.transaction():
             if data:
                 await self.repository.update_round(round_id, data)
                 has_changes = True
             
             if round_settings:
                 if not isinstance(round_settings, dict):
                      raise Error("round_settings must be an object", 400)

                 participants_settings = round_settings.pop("participants", None)

                 # A per-player "handicap" sent with the round is that
                 # player's playing handicap for *this round* only. It's kept
                 # in round_settings.playing_handicaps (read by
                 # _playing_handicap) and never written to golfers.handicap --
                 # one player must not be able to change another's official
                 # handicap index by editing a round.
                 handicap_overrides: Dict[str, Any] = {}
                 if participants_settings and isinstance(participants_settings, list):
                     for p_setting in participants_settings:
                         if not isinstance(p_setting, dict):
                             continue
                         acc_id = p_setting.get("account_id")
                         if acc_id and p_setting.get("handicap") is not None:
                             try:
                                 handicap_overrides[str(acc_id)] = float(p_setting["handicap"])
                             except (ValueError, TypeError):
                                 continue

                 existing_settings = await self.repository.get_round_settings(round_id)
                 if handicap_overrides:
                     stored = (existing_settings or {}).get("playing_handicaps")
                     sent = round_settings.get("playing_handicaps")
                     # Explicit playing_handicaps in the payload win.
                     round_settings["playing_handicaps"] = {
                         **(stored if isinstance(stored, dict) else {}),
                         **handicap_overrides,
                         **(sent if isinstance(sent, dict) else {}),
                     }
                 merged_settings = {**existing_settings, **round_settings}
                 merged_settings = {k: v for k, v in merged_settings.items() if v is not None}
                 if merged_settings != existing_settings:
                     await self.repository.upsert_round_settings(round_id, merged_settings)
                     has_changes = True
                 
                 if participants_settings and isinstance(participants_settings, list):
                     for p_setting in participants_settings:
                         acc_id = p_setting.get("account_id")
                         if acc_id:
                             await self.update_participant_settings(
                                 round_id, 
                                 acc_id, 
                                 tee_box_id=await self._resolve_tee_box_id(p_setting.get("tee_box_id")),
                                 starting_hole=p_setting.get("starting_hole"),
                                 push_dashboard=False,
                             )
                             has_changes = True

        if has_changes:
            await self._push_dashboard_refresh(["rounds", "leaderboards", "overview", "round_scores"])
        return await self.repository.get_round(round_id)

    async def get_rounds_with_participants(self, filters: dict = None) -> Dict[str, Any]:
         filters = filters or {}
         page = int(filters.pop("page", 1))
         page_size = int(filters.pop("pageSize", filters.pop("page_size", 50)))

         rounds, total = await self.repository.get_rounds_paginated(
             filters, page=page, page_size=page_size
         )
         for r in rounds:
             r["player_count"] = await self.repository.get_participants_count(r["id"])
             r["round_settings"] = await self.repository.get_round_settings(r["id"])
         
         return {
             "data": rounds,
             "total": total,
             "page": page,
             "pageSize": page_size,
         }

    async def add_participant(
        self,
        round_id: str,
        participant: Any,
        status: str = "invited",
        skip_invitation: bool = False,
        tee_box_id: Optional[Any] = None,
        starting_hole: Optional[int] = None,
    ) -> Dict[str, Any]:
        if skip_invitation:
            status = "active"

        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        booking = await self._get_round_booking(round_data)

        if isinstance(participant, str):
            account_id = participant
            if booking:
                self._assert_on_booking(booking, [account_id])
        elif isinstance(participant, dict):
            if "account_id" in participant:
                account_id = participant["account_id"]
                if booking:
                    self._assert_on_booking(booking, [account_id])
            elif "email" in participant:
                inv_res = await self.invite_guest_to_round(
                    round_id, 
                    participant.get("email"), 
                    float(participant.get("green_fee_amount", 0.0))
                )
                return {
                    "round_id": round_id,
                    "account_id": inv_res.get("account_id"),
                    "status": "invited",
                    "is_guest": True,
                    "email": inv_res.get("email")
                }
            elif "first_name" in participant:
                 await self._assert_booking_seats_available(round_data)
                 guest_account = await self.account_manager.create_guest_account(participant)
                 account_id = guest_account["id"]
                 status = "active"
            else:
                raise Error("Invalid participant format", 400)
        else:
             raise Error("Invalid participant format", 400)

        existing = await self.repository.get_participant(round_id, account_id)
        if existing:
            return {
                "round_id": round_id,
                "account_id": account_id,
                "status": existing.get("status"),
                "starting_hole": existing.get("starting_hole"),
                "tee_box_id": existing.get("tee_box_id"),
                "idempotent": True,
            }

        if not (isinstance(participant, dict) and "first_name" in participant):
            await self._assert_booking_seats_available(round_data)

        if not tee_box_id:
             account_data = await self.account_manager.get_account(account_id)
             if account_data:
                tee_box_id = await self._resolve_tee_box_id(
                    await self._get_default_tee_box_for_gender(account_data.get("gender"))
                )

        participant_data = {
            "round_id": round_id,
            "account_id": account_id,
            "status": status,
            "starting_hole": starting_hole or 1,
        }
        if tee_box_id:
            participant_data["tee_box_id"] = await self._resolve_tee_box_id(tee_box_id)

        await self.repository.create_round_participants([participant_data])
        
        if status == "active":
            await self._add_participant_to_round_chat(round_id, account_id)
        elif status == "invited":
             try:
                round_info = await self.repository.get_round(round_id)
                if round_info:
                    round_name = round_info.get("name", "Round")
                    creator_name = await self.repository.get_creator_name(round_info.get("created_by"))
                    await self.notification_service.notify_round_invitation(
                        user_id=account_id,
                        round_id=round_id,
                        round_name=round_name,
                        inviter_name=creator_name,
                    )
             except Exception as e:
                 logger.error(f"Failed to send invite notification: {e}")
        
        await self._push_dashboard_refresh(["rounds", "overview"])
        return participant_data

    async def add_participants(self, round_id: str, participants: List[Any]) -> List[Dict[str, Any]]:
        # Per-participant failures are logged and skipped below, so check the
        # booking up front -- otherwise a full booking would silently add
        # nobody instead of telling the inviter why.
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        if round_data.get("tee_time_booking_id"):
            new_keys = set()
            for p in participants:
                if isinstance(p, (str, UUID)) or (
                    isinstance(p, dict) and p.get("account_id")
                ):
                    account_id = str(p if not isinstance(p, dict) else p["account_id"])
                    if account_id in new_keys or await self.repository.get_participant(
                        round_id, account_id
                    ):
                        continue
                    new_keys.add(account_id)
                elif isinstance(p, dict) and p.get("email"):
                    new_keys.add("email:" + str(p["email"]).strip().lower())
                elif isinstance(p, dict):
                    new_keys.add(f"guest:{len(new_keys)}")
            booking = await self._get_round_booking(round_data)
            if booking:
                self._assert_on_booking(booking, [k for k in new_keys if ":" not in k])
            await self._assert_booking_seats_available(round_data, len(new_keys))

        results = []
        seen_account_ids = set()
        seen_emails = set()
        for p in participants:
            try:
                if isinstance(p, dict) and p.get("account_id"):
                    dedupe_key = str(p.get("account_id"))
                    if dedupe_key in seen_account_ids:
                        continue
                    seen_account_ids.add(dedupe_key)
                elif isinstance(p, str):
                    dedupe_key = str(p)
                    if dedupe_key in seen_account_ids:
                        continue
                    seen_account_ids.add(dedupe_key)
                elif isinstance(p, dict) and p.get("email"):
                    dedupe_email = str(p.get("email")).strip().lower()
                    if dedupe_email in seen_emails:
                        continue
                    seen_emails.add(dedupe_email)

                res = await self.add_participant(round_id, p)
                results.append(res)
            except Exception as e:
                logger.error(f"Error adding participant: {e}")
        return results

    async def remove_participant(self, round_id: str, account_id: str, remove_scores: bool = True):
        pid, count, guest_removed = await self.repository.remove_participant_and_related_data(
            round_id, account_id, remove_scores
        )
        if not pid and not guest_removed:
             raise Error("Participant not found", 404)
        
        await self._push_dashboard_refresh(["rounds", "leaderboards", "overview", "round_scores"])
        if pid:
            await self.dashboard_realtime.publish_round_scores(str(round_id))
        
        return {"roundId": round_id, "accountId": account_id, "scoresRemoved": count}

    async def delete_round(self, round_id: str, force: bool = False):
        existing = await self.repository.get_round(round_id)
        if not existing:
            if not force:
                return {"status": "not_found"}
            raise Error("Round not found", 404)
        
        await self.repository.delete_round_cascade(round_id)
        await self._push_dashboard_refresh(["rounds", "leaderboards", "overview", "round_scores"])
        return {"roundId": round_id, "status": "deleted"}

    async def join_round(self, round_id: str, account_id: str) -> Dict[str, Any]:
        """A golfer booked on the round's tee time joins the flight's round
        (no invitation needed). add_participant checks the tee time and seats."""
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        if round_data.get("is_complete"):
            raise Error("This round has finished", 400)
        if not round_data.get("tee_time_booking_id"):
            raise Error("Only rounds played on a tee time can be joined", 400)
        existing = await self.repository.get_participant(round_id, account_id)
        if existing and self._status_lower(existing.get("status")) in {"active", "completed"}:
            return existing
        if existing and self._status_lower(existing.get("status")) == "invited":
            result = await self.accept_invitation(round_id, account_id)
        else:
            result = await self.add_participant(round_id, account_id, skip_invitation=True)
        # The rest of the flight sees the new player on their scorecards.
        try:
            await self.dashboard_realtime.publish_round_scores(str(round_id))
        except Exception as e:
            logger.error(f"Failed to broadcast join of round {round_id}: {e}")
        return result

    async def accept_invitation(self, round_id: str, account_id: str):
        participant = await self.repository.get_participant(round_id, account_id)
        if not participant:
             raise Error("Not a participant", 404)
        
        current_status = self._status_lower(participant.get("status"))
        if current_status == "active":
             raise Error("Already accepted", 400)
        if current_status == "completed":
             raise Error("You've already completed this round", 400)

        if current_status != "invited":
            # Re-joining: the booking must still be confirmed. A declined
            # player gave their seat up, so one must still be free; a
            # withdrawn player never released theirs (withdrawal keeps the
            # paid seat), so they just take it back.
            round_data = await self._get_round_record(str(round_id))
            await self._get_round_booking(round_data)
            if current_status != "withdrawn":
                await self._assert_booking_seats_available(round_data)

        await self.repository.update_participant(round_id, account_id, {"status": "active"})
        await self._add_participant_to_round_chat(round_id, account_id)
        await self.repository.update_invitation_metadata_status(round_id, account_id, "active")
        await self._notify_participants_of_join(round_id, account_id)
        await self._push_dashboard_refresh(["rounds", "overview"])
        return {"status": "active"}

    async def decline_invitation(self, round_id: str, account_id: str):
        participant = await self.repository.get_participant(round_id, account_id)
        if not participant:
             raise Error("Not a participant", 404)

        await self.repository.update_participant(round_id, account_id, {"status": "declined"})
        await self.repository.update_invitation_metadata_status(round_id, account_id, "declined")
        await self._push_dashboard_refresh(["rounds", "overview"])
        return {"status": "declined"}

    async def withdraw_participant(
        self, round_id: str, account_id: str, requested_by: str, is_admin: bool = False
    ):
        """
        Marks a participant "withdrawn" — e.g. they left mid-round or were
        never actually present — without touching their `round_scores` rows,
        unlike `remove_participant` (which hard-deletes both). A withdrawn
        participant keeps whatever they already scored, but the mobile
        client stops requiring a score from them on remaining holes.
        """
        participant = await self.repository.get_participant(round_id, account_id)
        if not participant:
            raise Error("Not a participant", 404)
        if participant["status"] == "withdrawn":
            raise Error("Already withdrawn", 400)

        if not is_admin and str(requested_by) != str(account_id):
            participants = await self.repository.get_round_participants_enriched(round_id)
            participant_ids = {str(p.get("account_id")) for p in participants if p.get("account_id")}
            if str(requested_by) not in participant_ids:
                raise Error("Only round participants can remove another player", 403)

        active_count = sum(
            1
            for p in await self.repository.get_round_participants_enriched(round_id)
            if p.get("status") == "active"
        )
        if active_count <= 1:
            raise Error("Can't remove the last active player", 400)

        await self.repository.update_participant(round_id, account_id, {"status": "withdrawn"})
        await self._push_dashboard_refresh(["rounds", "overview"])
        return {"status": "withdrawn"}

    async def _submit_scores_via_tournament(
        self,
        round_id: str,
        tournament_id: str,
        scores: List[Dict[str, Any]],
        entered_by: str,
        valid_holes: Sequence[int],
        hole_type: Optional[str],
    ) -> List[Dict[str, Any]]:
        """
        Non-staff score entry on a tournament-linked round goes through the
        tournament scoring path (score lock, per-score version check,
        scorer permissions, rate limit, tournament audit log).
        """
        from fastapi import HTTPException

        from src.modules.tournament.manager import TournamentManager

        normalized: List[Dict[str, Any]] = []
        for score in scores:
            if not isinstance(score, dict):
                raise Error("Each score must be an object", 400)
            item = dict(score)
            if item.get("hole_number") is None:
                raise Error("hole_number is required for each score", 400)
            try:
                hole_number = int(item["hole_number"])
            except (TypeError, ValueError):
                raise Error("hole_number must be an integer", 400)
            item["hole_number"] = self._normalize_hole_number(
                hole_number, valid_holes, hole_type
            )
            normalized.append(item)

        tournament_manager = TournamentManager(self.db)
        denied_reason: Optional[str] = None
        try:
            result = await tournament_manager.service.submit_tournament_round_scores(
                tournament_id=tournament_id,
                round_id=round_id,
                scores=normalized,
                entered_by=entered_by,
                actor_account_type="golfer",
            )
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
            denied_reason = str(
                exc.detail.get("message") if isinstance(exc.detail, dict) else exc.detail
            )
        if denied_reason is not None:
            # Raised outside the except block: oguild's Error re-raises the
            # exception currently being handled instead of a new one.
            raise Error(
                "This is a tournament round: scores are entered by approved "
                "tournament scorers via "
                f"/tournaments/{tournament_id}/rounds/{round_id}/scores/entry/ "
                f"({denied_reason})",
                403,
            )
        return list((result or {}).get("saved") or [])

    async def add_scores(self, round_id: str, scores: List[Dict[str, Any]], entered_by: str, is_admin: bool = False):
        round_data = await self.repository.get_round(round_id)
        if not round_data:
             raise Error("Round not found", 404)

        if not isinstance(scores, list) or not scores:
            raise Error("scores must be a non-empty array", 400)

        if not is_admin and round_data.get("is_complete"):
            raise Error("This round is complete. Scores can no longer be changed.", 409)

        valid_holes = await self._get_round_hole_numbers(round_data)
        hole_type = round_data.get("hole_type")

        if not is_admin:
            # Tournament rounds carry their own score lock, version checks
            # and scorer permissions -- never bypass them through the casual
            # round endpoint.
            tournament_id = await self._get_round_tournament_id(str(round_id))
            if tournament_id:
                return await self._submit_scores_via_tournament(
                    round_id=str(round_id),
                    tournament_id=tournament_id,
                    scores=scores,
                    entered_by=str(entered_by),
                    valid_holes=valid_holes,
                    hole_type=hole_type,
                )
            await self._get_round_booking(round_data)

        round_settings = await self.repository.get_round_settings(round_id)
        score_entry_mode = (round_settings or {}).get("score_entry_mode", "anyone")

        # A round may designate a marshal recorder (set when the round was created).
        # Marshals record scores for the selected golfers without being round
        # participants themselves, so they are authorized to submit scores.
        recorder = (round_settings or {}).get("recorder") or {}
        recorder_account_id = (
            str(recorder.get("accountId") or recorder.get("account_id") or "").strip()
            if isinstance(recorder, dict)
            else ""
        )
        is_recorder = (
            bool(recorder_account_id) and str(entered_by) == recorder_account_id
        )

        participants = await self.repository.get_round_participants_enriched(round_id)
        participant_ids = {str(p.get("account_id")) for p in participants if p.get("account_id")}
        participant_map = {str(p.get("account_id")): p for p in participants if p.get("account_id")}

        if not is_admin and not is_recorder:
            submitter = participant_map.get(str(entered_by))
            if submitter is None:
                raise Error("Only round participants can submit scores", 403)
            if self._status_lower(submitter.get("status")) not in self.PLAYING_STATUSES:
                raise Error("You must be playing in this round to enter scores", 403)

        joining: set = set()
        # Players who left the round (withdrawn/declined): their entries are
        # dropped, not allowed to fail the batch and lose everyone else's.
        departed: set = set()
        for score in scores:
            account_id = score.get("account_id")
            hole_number = score.get("hole_number")
            strokes = score.get("strokes")

            if not account_id:
                raise Error("account_id is required for each score", 400)
            if hole_number is None:
                raise Error("hole_number is required for each score", 400)
            if strokes is None:
                raise Error("strokes is required for each score", 400)

            try:
                hole_number = int(hole_number)
            except (TypeError, ValueError):
                raise Error("hole_number must be an integer", 400)
            score["hole_number"] = self._normalize_hole_number(
                hole_number, valid_holes, hole_type
            )

            try:
                strokes = int(strokes)
            except (TypeError, ValueError):
                raise Error("strokes must be an integer", 400)
            if strokes < 1:
                raise Error("strokes must be greater than 0", 400)
            score["strokes"] = strokes

            if not is_admin and str(account_id) not in participant_ids:
                raise Error("Cannot submit score for a non-participant", 403)

            target = participant_map.get(str(account_id))
            target_status = self._status_lower(target.get("status")) if target is not None else None
            # The marker scores the whole group: an invitee who never tapped
            # "accept" is still out on the course, so scoring them counts as
            # joining (set active below). Declined/withdrawn stay blocked.
            if target_status == "invited":
                joining.add(str(account_id))
            elif target is not None and target_status not in self.PLAYING_STATUSES:
                departed.add(str(account_id))
                continue

            if not is_admin and not is_recorder and score_entry_mode == "self_only" and str(account_id) != str(entered_by):
                raise Error("This round only allows you to submit your own scores", 403)

            if not is_admin and score_entry_mode == "scattered" and str(account_id) == str(entered_by):
                raise Error("This round does not allow you to submit your own scores", 403)
        
        if departed:
            scores = [s for s in scores if str(s.get("account_id")) not in departed]
            if not scores:
                raise Error(
                    "Scores can only be entered for players who are playing this round",
                    400,
                )

        saved_scores = []
        async with self.db.transaction():
             if joining:
                 await self.db.commit(
                     """
                     UPDATE round_participants SET status = 'active', updated_at = CURRENT_TIMESTAMP
                     WHERE round_id = $1 AND account_id = ANY($2::uuid[]) AND LOWER(status) = 'invited'
                     """,
                     (str(round_id), sorted(joining)),
                 )
             for score in scores:
                 existing = await self.repository.get_round_scores(
                     round_id, score["account_id"], score["hole_number"]
                 )
                 score["round_id"] = round_id
                 score["entered_by"] = entered_by
                 res = await self.repository.upsert_round_score(score)
                 old = existing[0] if existing else None
                 await self.repository.create_round_score_audit_log(
                     round_id=round_id,
                     account_id=str(score["account_id"]),
                     hole_number=int(score["hole_number"]),
                     actor_account_id=str(entered_by),
                     old_strokes=old.get("strokes") if old else None,
                     new_strokes=int(res.get("strokes") or score["strokes"]),
                     old_version=old.get("score_version") if old else None,
                     new_version=int(res.get("score_version") or 1),
                     reason=score.get("reason"),
                     metadata={"source": "round_score_entry"},
                 )
                 saved_scores.append(res)

        event_payload = {
            "roundId": str(round_id),
            "saved": [
                {
                    "accountId": str(s.get("account_id")),
                    "holeNumber": int(s.get("hole_number")),
                    "strokes": int(s.get("strokes")),
                    "scoreVersion": int(s.get("score_version") or 1),
                    "updatedAt": str(s.get("updated_at")),
                }
                for s in saved_scores
            ],
        }
        event = await self.repository.create_round_score_event(
            round_id=str(round_id), actor_account_id=str(entered_by), payload=event_payload
        )
        await self._push_dashboard_refresh(["leaderboards", "rounds", "overview"])
        await self.dashboard_realtime.publish_round_scores(round_id)
        await self.dashboard_realtime._broadcast_payload(
            f"round:{round_id}:score_events",
            {
                "type": "round_score_event",
                "sequence": int(event.get("sequence") or 0),
                "event": event_payload,
            },
        )
        try:
            from src.modules.tournament.manager import TournamentManager

            tournament_manager = TournamentManager(self.db)
            await tournament_manager.publish_tournament_updates_for_round_scores(
                round_id=str(round_id),
                saved_scores=saved_scores,
                entered_by=str(entered_by),
            )
        except Exception as exc:
            logger.warning(
                f"Failed to publish linked tournament score updates for round {round_id}: {exc}"
            )

        # Notify each player whose score someone else recorded (marshal/other
        # participant), not the person who entered it. Batched to one
        # notification per player per call (not per hole), and throttled via
        # idempotency_key so rapid successive entries during a live scoring
        # session don't spam a push per hole.
        round_name = round_data.get("name") or "your round"
        notified_account_ids = set()
        for saved in saved_scores:
            account_id = str(saved.get("account_id") or "")
            if not account_id or account_id == str(entered_by):
                continue
            if account_id in notified_account_ids:
                continue
            notified_account_ids.add(account_id)
            try:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="score_update",
                    title="Score updated",
                    message=f"Your score for '{round_name}' was just updated.",
                    data={"round_id": str(round_id)},
                    idempotency_key=f"score_update:{round_id}:{account_id}",
                    idempotency_ttl_seconds=120,
                )
            except Exception as exc:
                logger.warning(
                    f"Failed to publish score_update notification for account {account_id} on round {round_id}: {exc}"
                )

        return saved_scores

    async def delete_score(
        self,
        round_id: str,
        account_id: str,
        hole_number: int,
        deleted_by: str,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        round_data = await self.repository.get_round(str(round_id))
        if not round_data:
            raise Error("Round not found", 404)

        if not is_admin:
            if round_data.get("is_complete"):
                raise Error("This round is complete. Scores can no longer be changed.", 409)
            if await self._get_round_tournament_id(str(round_id)):
                raise Error(
                    "This is a tournament round: score corrections are made by "
                    "tournament staff.",
                    403,
                )

        participants = await self.repository.get_round_participants_enriched(str(round_id))
        participant_map = {
            str(p.get("account_id")): p for p in participants if p.get("account_id")
        }
        participant_ids = set(participant_map)

        if not is_admin and str(account_id) not in participant_ids:
            raise Error("Cannot delete score for a non-participant", 403)

        if not is_admin:
            round_settings = await self.repository.get_round_settings(str(round_id))
            recorder = (round_settings or {}).get("recorder") or {}
            recorder_account_id = (
                str(recorder.get("accountId") or recorder.get("account_id") or "").strip()
                if isinstance(recorder, dict)
                else ""
            )
            if not (recorder_account_id and recorder_account_id == str(deleted_by)):
                deleter = participant_map.get(str(deleted_by))
                if deleter is None or self._status_lower(deleter.get("status")) not in self.PLAYING_STATUSES:
                    raise Error("Only players in this round can delete its scores", 403)

        requested_hole = int(hole_number)
        valid_holes = await self._get_round_hole_numbers(round_data)
        hole_number = self._normalize_hole_number(
            requested_hole, valid_holes, round_data.get("hole_type")
        )

        existing = await self.repository.get_round_scores(
            str(round_id), str(account_id), int(hole_number)
        )
        if not existing and hole_number != requested_hole:
            # Back-9 scores saved before hole numbers were normalised are
            # stored as 1..9.
            hole_number = requested_hole
            existing = await self.repository.get_round_scores(
                str(round_id), str(account_id), int(hole_number)
            )
        if not existing:
            raise Error("Score not found", 404)
        previous = existing[0]

        deleted = await self.repository.delete_round_score(
            str(round_id), str(account_id), int(hole_number)
        )
        if not deleted:
            raise Error("Score not found", 404)

        event_payload = {
            "roundId": str(round_id),
            "deleted": [
                {
                    "accountId": str(account_id),
                    "holeNumber": int(hole_number),
                    "deletedAt": datetime.now(timezone.utc).isoformat(),
                }
            ],
        }
        event = await self.repository.create_round_score_event(
            round_id=str(round_id),
            actor_account_id=str(deleted_by),
            payload=event_payload,
        )
        await self.repository.create_round_score_audit_log(
            round_id=str(round_id),
            account_id=str(account_id),
            hole_number=int(hole_number),
            actor_account_id=str(deleted_by),
            old_strokes=previous.get("strokes"),
            new_strokes=0,
            old_version=previous.get("score_version"),
            new_version=int(previous.get("score_version") or 1) + 1,
            reason="score_deleted",
            metadata={"source": "round_score_delete"},
        )

        await self._push_dashboard_refresh(["leaderboards", "rounds", "overview", "round_scores"])
        await self.dashboard_realtime.publish_round_scores(str(round_id))
        await self.dashboard_realtime._broadcast_payload(
            f"round:{round_id}:score_events",
            {
                "type": "round_score_event",
                "sequence": int(event.get("sequence") or 0),
                "event": event_payload,
            },
        )
        try:
            from src.modules.tournament.manager import TournamentManager

            tournament_manager = TournamentManager(self.db)
            await tournament_manager.publish_tournament_updates_for_round_scores(
                round_id=str(round_id),
                saved_scores=[],
                entered_by=str(deleted_by),
            )
        except Exception as exc:
            logger.warning(
                f"Failed to publish linked tournament score updates for round {round_id}: {exc}"
            )

        return {
            "roundId": str(round_id),
            "accountId": str(account_id),
            "holeNumber": int(hole_number),
            "deleted": True,
        }

    async def get_round_score_events(
        self, round_id: str, since_seq: int = 0, limit: int = 200
    ) -> Dict[str, Any]:
        round_data = await self.repository.get_round(str(round_id))
        if not round_data:
            raise Error("Round not found", 404)
        events = await self.repository.get_round_score_events(
            round_id=str(round_id), since_seq=since_seq, limit=limit
        )
        next_seq = since_seq
        if events:
            next_seq = int(events[-1].get("sequence") or since_seq)
        return {
            "round_id": str(round_id),
            "since_seq": since_seq,
            "next_seq": next_seq,
            "events": events,
        }

    async def complete_round(self, round_id: str):
         round_data = await self._get_round_record(str(round_id))
         if round_data.get("is_complete"):
             # Already complete: don't re-notify or re-evaluate achievements.
             return {"id": round_id, "is_complete": True, "already_complete": True}

         await self.repository.update_round(round_id, {"is_complete": True})
         # Clean up outstanding guest invites for this round.
         try:
            await self.db.commit(
                """
                UPDATE verification_tokens
                SET is_used = true, used_at = NOW()
                WHERE token_type = 'guest_invitation'
                    AND is_used = false
                    AND metadata::jsonb @> jsonb_build_object('round_id', $1::text)
                """,
                (str(round_id),)
            )
         except Exception as e:
             logger.error(
                 f"complete_round {round_id}: failed to expire outstanding guest invitations: {e}"
             )

         participant_account_ids: List[str] = []
         playing_account_ids: List[str] = []
         try:
             participants = await self.get_round_participants(str(round_id))
             for p in participants or []:
                 if not p.get("account_id"):
                     continue
                 participant_account_ids.append(str(p["account_id"]))
                 if self._status_lower(p.get("status")) in self.PLAYING_STATUSES:
                     playing_account_ids.append(str(p["account_id"]))
         except Exception as e:
             logger.error(f"complete_round {round_id}: failed to load participants: {e}")

         if participant_account_ids:
             try:
                 await self.notification_service.notify_round_completed(
                     round_id=str(round_id),
                     round_name=(round_data or {}).get("name") or "Round",
                     participant_account_ids=participant_account_ids,
                 )
             except Exception as e:
                 logger.error(
                     f"complete_round {round_id}: failed to send round completed notifications: {e}"
                 )

         # Only players who actually played (not invited / declined /
         # withdrawn) are evaluated for achievements.
         hole_count = int(round_data.get("hole_count") or 18)
         for account_id in playing_account_ids:
             try:
                 await self.achievement_service.evaluate_and_award(
                     account_id, str(round_id), hole_count=hole_count
                 )
             except Exception as e:
                 logger.error(
                     f"complete_round {round_id}: achievement evaluation failed for account {account_id}: {e}"
                 )

         await self._push_dashboard_refresh(["rounds", "leaderboards", "overview", "round_scores"])
         await self.dashboard_realtime.publish_round_scores(round_id)
         return {"id": round_id, "is_complete": True}
    
    async def reset_round(self, round_id: str, is_staff: bool = False):
         round_data = await self._get_round_record(str(round_id))
         if not is_staff and round_data.get("is_complete"):
             if await self._get_round_tournament_id(str(round_id)):
                 raise Error("Only staff can reset a completed tournament round", 403)
         async with self.db.transaction():
             await self.db.commit("DELETE FROM round_scores WHERE round_id=$1", (round_id,))
             await self.repository.update_round(round_id, {"is_complete": False})
         await self._push_dashboard_refresh(["rounds", "leaderboards", "overview", "round_scores"])
         await self.dashboard_realtime.publish_round_scores(round_id)
         return {"id": round_id, "is_complete": False}

    async def get_round_with_scores(
        self, round_id: str, roles: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Get a round with all participants and their scores, fully enriched.
        """
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        
        # 1. Root Level Enrichments
        round_data["round_settings"] = await self.repository.get_round_settings(round_id)
        scoring_mode = await self._get_round_scoring_mode(
            round_id, round_data.get("round_settings")
        )
        round_data["scoring_mode"] = scoring_mode
        # Stroke play ranks on score to par; Stableford on points.
        scoring_format = round_scoring_format(round_data.get("round_settings"))
        round_data["scoring_format"] = scoring_format
        # Clients need to know a round is a tournament round: its scores are
        # entered by marshals / approved scorers only.
        round_data["tournament_id"] = await self._get_round_tournament_id(str(round_id))
        
        game_format_id = round_data.get("game_format_id")
        if game_format_id:
            round_data["game_format"] = await self.repository.get_game_format_by_id(game_format_id)
            
        creator_id = round_data.get("created_by")
        if creator_id:
            round_data["created_by_account"] = await self.repository.get_account_minimal(creator_id)
            
        # Get scorecard data for root enrichment
        scorecard_info = await self.get_round_scorecard(round_id)
        round_data["scorecard"] = {"holes": scorecard_info.get("holes", [])}
        round_data["player_count"] = await self.repository.get_participants_count(round_id)
        
        # Prepare a mini-round object for nested scores
        mini_round = {
            "id": round_data.get("id"),
            "name": round_data.get("name"),
            "type": round_data.get("type"),
            "game_format_id": game_format_id,
            "game_format": round_data.get("game_format"),
            "start_date": round_data.get("start_date"),
            "hole_type": round_data.get("hole_type"),
            "hole_count": round_data.get("hole_count"),
            "is_complete": round_data.get("is_complete"),
            "tee_time_booking_id": str(round_data["tee_time_booking_id"]) if round_data.get("tee_time_booking_id") else None,
            "created_by": creator_id,
            "created_by_account": round_data.get("created_by_account"),
            "created_at": round_data.get("created_at")
        }
        
        # 2. Participants and Scores Enrichment.
        # The round board / scoreboard is a players view — marshals and officials
        # are scorers, not competitors, so they must never appear as participants
        # (e.g. in the marshal scoring station's player list). Default to players
        # only; a caller that genuinely needs other roles can still pass them.
        participants = await self.repository.get_round_participants_enriched(
            round_id, roles=roles if roles is not None else ["player"]
        )
        
        # Total par for scoreToPar calculation
        total_par = sum(h["par"] for h in round_data["scorecard"]["holes"])
        
        enriched_participants = []
        for p in participants:
            enriched_p = await self._enrich_participant_data(
                round_id,
                p,
                mini_round,
                total_par,
                scoring_mode=scoring_mode,
                round_settings=round_data.get("round_settings"),
            )
            enriched_participants.append(enriched_p)
            
        # 3. Position + leaderboard presentation fields
        round_data["participants"] = self._rank_round_leaderboard(
            enriched_participants,
            round_complete=bool(round_data.get("is_complete")),
            scoring_format=scoring_format,
        )

        # Tournament draw info (tee time + group position) so the marshal station
        # can show each player's group and who is Player 1-4. Best-effort: a
        # missing draw just leaves these empty.
        tournament_id = round_data.get("tournament_id")
        if tournament_id:
            try:
                reg_rows = await self.db.select(
                    "SELECT account_id, registration_metadata FROM tournament_registrations "
                    "WHERE tournament_id = $1",
                    (str(tournament_id),),
                )
                meta_by: Dict[str, Dict[str, Any]] = {}
                for r in reg_rows or []:
                    m = r.get("registration_metadata") or {}
                    if isinstance(m, str):
                        import json as _json
                        try:
                            m = _json.loads(m)
                        except Exception:
                            m = {}
                    meta_by[str(r.get("account_id"))] = m if isinstance(m, dict) else {}
                for p in round_data["participants"]:
                    m = meta_by.get(str(p.get("account_id"))) or {}
                    p["tee_time"] = m.get("tee_time")
                    p["draw_position"] = m.get("position")
                    p["draw_group"] = m.get("group")
            except Exception as exc:  # pragma: no cover - best effort
                logger.warning("attach draw info failed for round %s: %s", round_id, exc)
        return round_data

    UNRANKED_STATUSES = frozenset({"declined", "withdrawn"})

    def _rank_round_leaderboard(
        self,
        participants: List[Dict[str, Any]],
        round_complete: bool = False,
        scoring_format: str = "stroke",
    ) -> List[Dict[str, Any]]:
        """
        Order a round leaderboard by score relative to par over the holes
        each player has actually played (`score_to_par`, net or gross per
        the round's scoring mode) -- raw totals would rank someone thru 9
        ahead of someone thru 18. Ties between players who have both
        finished are split by countback (back 9, last 6, last 3, last hole);
        otherwise they share a position ("T2"). Below the ranked players:
        those with no scores yet ("-"), then withdrawn ("WD") and -- once
        the round is closed -- anyone who started but didn't finish ("DNF").
        A Stableford round ranks on `stableford_total` instead, highest
        first, with countback on points over the same segments (most wins).
        """
        ranked: List[Dict[str, Any]] = []
        not_started: List[Dict[str, Any]] = []
        out: List[Dict[str, Any]] = []
        for p in participants:
            status = self._status_lower(p.get("status"))
            holes = int(p.get("holes_completed") or 0)
            if status == "withdrawn":
                p["entry_status"] = "withdrawn"
                out.append(p)
            elif status in self.UNRANKED_STATUSES or holes <= 0:
                p["entry_status"] = "not_started" if holes <= 0 else status
                not_started.append(p)
            elif round_complete and not self._has_finished_round(p):
                p["entry_status"] = "dnf"
                out.append(p)
            else:
                p["entry_status"] = "active"
                ranked.append(p)

        if scoring_format == "stableford":
            # Negated so best-first is still an ascending sort.
            score_key = lambda p: -int(p.get("stableford_total") or 0)  # noqa: E731
            countback = self._stableford_countback_key
        else:
            score_key = lambda p: int(p.get("score_to_par") or 0)  # noqa: E731
            countback = self._round_countback_key
        ranked.sort(key=score_key)
        assign_tied_positions(
            ranked,
            score_key=score_key,
            is_finished=self._has_finished_round,
            countback=countback,
        )
        for p in not_started + out:
            label = {"withdrawn": "WD", "dnf": "DNF"}.get(p["entry_status"], "-")
            p["position"] = None
            p["position_display"] = label
            p["position_label"] = label
        return ranked + not_started + out

    @staticmethod
    def _has_finished_round(participant: Dict[str, Any]) -> bool:
        return str(participant.get("thru_display") or "") == "F"

    @staticmethod
    def _round_countback_key(participant: Dict[str, Any]):
        use_net = str(participant.get("scoring_mode") or "gross").lower() == "net"
        return countback_key(
            (
                s.get("hole_number"),
                s.get("net") if use_net else s.get("strokes"),
            )
            for s in (participant.get("scores") or [])
            if s.get("hole_number") is not None
        )

    @staticmethod
    def _stableford_countback_key(participant: Dict[str, Any]):
        return stableford_countback_key(
            (s.get("hole_number"), s.get("stableford_points") or 0)
            for s in (participant.get("scores") or [])
            if s.get("hole_number") is not None
        )

    def _apply_leaderboard_positions(
        self, participants: List[Dict[str, Any]], score_field: str = "gross"
    ) -> None:
        """
        Apply tie-aware leaderboard positions.
        Keeps existing numeric `position` for backward compatibility and adds:
        - position_display: "1", "T2", etc.
        """
        if not participants:
            return

        rank = 0
        prev_score = None
        tie_count = 0

        for idx, participant in enumerate(participants, start=1):
            score_value = int(participant.get(score_field) or 0)
            if prev_score is None or score_value != prev_score:
                rank = idx
                tie_count = 1
            else:
                tie_count += 1

            participant["position"] = rank
            participant["position_display"] = (
                f"T{rank}" if tie_count > 1 else str(rank)
            )
            prev_score = score_value

    async def _get_round_scoring_mode(
        self, round_id: str, round_settings: Optional[Dict[str, Any]] = None
    ) -> str:
        row = await self.db.select(
            """
            SELECT t.scoring_mode
            FROM tournament_rounds tr
            JOIN tournaments t ON t.id = tr.tournament_id
            WHERE tr.round_id = $1
            LIMIT 1
            """,
            (str(round_id),),
        )
        if row:
            mode = str(row[0].get("scoring_mode") or "").strip().lower()
            if mode in {"gross", "net"}:
                return mode

        if (round_settings or {}).get("net_scoring") is True:
            return "net"
        return "gross"

    @staticmethod
    def _playing_handicap(
        participant: Dict[str, Any],
        round_settings: Optional[Dict[str, Any]],
        course: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Strokes a player gets for this round. In order: the playing handicap
        set for them on this round (play setup / round settings), else their
        handicap scaled by the round's handicap allowance. With `course`
        (rating / slope / par) the handicap index is first turned into a WHS
        course handicap: index x slope / 113 + (rating - par), halved for 9
        holes. A plus handicap is a negative index and gives strokes back.
        0 when the round has handicaps switched off.
        """
        settings = round_settings or {}
        if settings.get("handicaps") is False:
            return 0

        # Tournament round: the playing handicap frozen at registration
        # (index x the tournament's allowance) is the one the scoreboard
        # uses, so the scorecard must agree with it.
        frozen = participant.get("tournament_playing_handicap")
        if frozen not in (None, ""):
            try:
                return int(frozen)
            except (TypeError, ValueError):
                pass

        overrides = settings.get("playing_handicaps")
        if isinstance(overrides, dict):
            override = overrides.get(str(participant.get("account_id")))
            if override is not None:
                try:
                    return round_half_away_from_zero(override)
                except (TypeError, ValueError):
                    pass

        base = participant.get("playing_hcp")
        has_index = participant.get("handicap") not in (None, "")
        if course is not None and has_index:
            # The stored playing_hcp is just a copy of the index; the course
            # handicap comes from the index.
            base = participant.get("handicap")
        elif base in (None, 0, 0.0, ""):
            base = participant.get("handicap")
        try:
            base_value = float(base or 0)
        except (TypeError, ValueError):
            return 0
        # No handicap at all (e.g. a guest): no strokes either way, rather
        # than the course's rating-minus-par adjustment on a phantom scratch.
        if course is not None and has_index:
            try:
                slope = float(course.get("slope_rating") or 113)
                rating = float(course.get("course_rating") or course.get("par") or 72)
                par = float(course.get("par") or 72)
                base_value = base_value * slope / 113 + (rating - par)
                if course.get("nine"):
                    base_value /= 2
            except (TypeError, ValueError):
                pass
        # Only a missing allowance means full (100%); an explicit 0% is a
        # real setting (players get no strokes), not "unset".
        raw_allowance = settings.get("handicap_allowance")
        if raw_allowance is None or (
            isinstance(raw_allowance, str) and not raw_allowance.strip()
        ):
            allowance = 100.0
        else:
            try:
                allowance = float(raw_allowance)
            except (TypeError, ValueError):
                allowance = 100.0
        return round_half_away_from_zero(base_value * allowance / 100)

    @staticmethod
    async def _course_context(hole_type: Any) -> Dict[str, Any]:
        """Course rating / slope / par from the club settings, for WHS course handicaps."""
        h = await settings_service.get_handicap_settings()
        return {
            "course_rating": h.get("course_rating", 68.0),
            "slope_rating": h.get("slope_rating", 118),
            "par": h.get("course_par", 72),
            "nine": str(hole_type or "").strip().lower() in ("front_9", "back_9"),
        }

    @staticmethod
    def _strokes_received(playing_hcp: int, stroke_index: Any) -> int:
        """Handicap strokes on one hole: one per full 18, plus one more on the
        hardest holes (stroke index <= the remainder)."""
        try:
            si = int(stroke_index or 0)
        except (TypeError, ValueError):
            si = 0
        if playing_hcp < 0:
            # Plus handicap: strokes are given back, starting at the easiest
            # hole (stroke index 18) and working up.
            owed = -playing_hcp
            back = owed // 18
            if si > 0 and (owed % 18) >= (19 - si):
                back += 1
            return -back
        strokes = playing_hcp // 18
        if si > 0 and (playing_hcp % 18) >= si:
            strokes += 1
        return strokes

    async def _enrich_participant_data(
        self, 
        round_id: str, 
        participant: Dict[str, Any], 
        mini_round: Dict[str, Any],
        total_par: int,
        scoring_mode: str = "gross",
        round_settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Helper to enrich participant data with scores and stats.
        """
        account_id = participant["account_id"]
        course = await self._course_context(mini_round.get("hole_type"))
        p_hcp_int = self._playing_handicap(participant, round_settings, course)
        participant["playing_hcp"] = p_hcp_int
        
        # Fetch enriched scores (joined with hole info)
        scores_raw = await self.repository.get_round_scores_enriched(round_id, account_id)
        
        processed_scores = []
        gross_total = 0
        net_total = 0
        stableford_total = 0
        par_played = 0
        
        # Minimal account for nesting in scores
        mini_account = {
            "id": account_id,
            "email": participant.get("email"),
            "username": participant.get("username"),
            "first_name": participant.get("first_name"),
            "last_name": participant.get("last_name"),
            "account_type": participant.get("account_type", "golfer"),
            "is_active": True,
            "is_verified": True
        }
        
        for s in scores_raw:
            score_dict = dict(s)
            h_gross = score_dict.get("strokes", 0)
            gross_total += h_gross
            par_played += int(score_dict.get("par") or 0)
            
            # Metadata and nesting
            score_dict["round"] = mini_round
            score_dict["account"] = mini_account
            
            # Net calculation
            h_si = score_dict.get("stroke_index", 0)
            strokes_received = self._strokes_received(p_hcp_int, h_si)
            score_dict["strokes_received"] = strokes_received
            score_dict["net"] = int(h_gross - strokes_received)
            net_total += int(score_dict["net"])
            score_dict["hcp"] = h_si # User requested hcp as alias for strokeIndex
            # Points vs par on the net score (gross when handicaps are off:
            # the playing handicap is then 0).
            points = (
                stableford_points(score_dict.get("par"), score_dict["net"])
                if int(h_gross or 0) > 0
                else None
            )
            score_dict["stableford_points"] = points
            stableford_total += points or 0
            
            processed_scores.append(score_dict)
        
        participant["scores"] = processed_scores
        participant["name"] = f"{participant['first_name']} {participant['last_name']}".strip()
        participant["gross"] = int(gross_total)
        participant["net"] = int(net_total)
        use_net = str(scoring_mode).lower() == "net"
        participant["scoring_mode"] = "net" if use_net else "gross"
        participant["total_strokes"] = participant["net"] if use_net else participant["gross"]
        participant["scoring_format"] = round_scoring_format(round_settings)
        participant["stableford_total"] = int(stableford_total)
        participant["holes_completed"] = len(processed_scores)
        participant["score_to_par"] = (
            int(participant["total_strokes"] - par_played)
            if participant["holes_completed"] > 0
            else int(-total_par)
        )
        participant["net_to_par"] = (
            int(participant["net"] - par_played)
            if participant["holes_completed"] > 0
            else 0
        )
        participant["today_gross"] = participant["gross"]
        participant["today_to_par"] = participant["score_to_par"]
        participant["thru"] = participant["holes_completed"]
        participant["thru_display"] = (
            "F" if participant["holes_completed"] >= int(mini_round.get("hole_count") or 18)
            else str(participant["holes_completed"])
        )
        
        return participant

    async def get_participant_scores(self, round_id: str, account_id: str) -> Dict[str, Any]:
        """
        Get enriched scores for a specific participant.
        """
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
            
        participant = await self.repository.get_round_participants_enriched(round_id)
        target_p = next(
            (p for p in participant if str(p["account_id"]) == str(account_id) or str(p["id"]) == str(account_id)), 
            None
        )
        
        if not target_p:
            raise Error("Participant not found", 404)
        
        # Prepare context for enrichment
        game_format_id = round_data.get("game_format_id")
        game_format = await self.repository.get_game_format_by_id(game_format_id) if game_format_id else None
        creator_id = round_data.get("created_by")
        creator_account = await self.repository.get_account_minimal(creator_id) if creator_id else None
        
        mini_round = {
            "id": round_data.get("id"),
            "name": round_data.get("name"),
            "type": round_data.get("type"),
            "game_format_id": game_format_id,
            "game_format": game_format,
            "start_date": round_data.get("start_date"),
            "hole_type": round_data.get("hole_type"),
            "hole_count": round_data.get("hole_count"),
            "is_complete": round_data.get("is_complete"),
            "tee_time_booking_id": str(round_data["tee_time_booking_id"]) if round_data.get("tee_time_booking_id") else None,
            "created_by": creator_id,
            "created_by_account": creator_account,
            "created_at": round_data.get("created_at")
        }
        
        scorecard_info = await self.get_round_scorecard(round_id)
        holes = scorecard_info.get("holes", [])
        total_par = sum(h["par"] for h in holes)
        round_settings = await self.repository.get_round_settings(round_id)
        scoring_mode = await self._get_round_scoring_mode(round_id, round_settings)
        
        enriched_p = await self._enrich_participant_data(
            round_id,
            target_p,
            mini_round,
            total_par,
            scoring_mode=scoring_mode,
            round_settings=round_settings,
        )
        return enriched_p

    async def get_round_scorecard(self, round_id: str, account_id: Optional[str] = None) -> Dict[str, Any]:
        round_data = await self.repository.get_round(round_id)
        if not round_data:
            raise Error("Round not found", 404)
        
        # Get scorecard holes with meters for Gents and Ladies
        scorecard_id = round_data.get("scorecard_id")
        holes = []
        totals = {
            "outs": {"metres_gents": 0, "metres_ladies": 0, "par": 0},
            "in": {"metres_gents": 0, "metres_ladies": 0, "par": 0},
            "tot": {"metres_gents": 0, "metres_ladies": 0, "par": 0}
        }
        
        if scorecard_id:
            holes_query = """
                SELECT 
                    h.hole_number, 
                    h.par, 
                    h.stroke_index,
                    COALESCE(tg.meters, 0) as metres_gents,
                    COALESCE(tl.meters, 0) as metres_ladies
                FROM scorecard_holes sh
                JOIN holes h ON sh.hole_id = h.id
                LEFT JOIN tee_box_holes tg ON tg.hole_id = h.id AND tg.tee_box_id = (SELECT id FROM tee_boxes WHERE name = 'Gents' LIMIT 1)
                LEFT JOIN tee_box_holes tl ON tl.hole_id = h.id AND tl.tee_box_id = (SELECT id FROM tee_boxes WHERE name = 'Ladies' LIMIT 1)
                WHERE sh.scorecard_id = $1
                ORDER BY h.hole_number ASC
            """
            holes_result = await self.db.select(holes_query, (scorecard_id,))
            if holes_result:
                for h in holes_result:
                    hole_data = dict(h)
                    # Rename hole_number to holeNumber for response (handled by camelCase serializer but explicit here for clarity)
                    processed_hole = {
                        "hole_number": hole_data["hole_number"],
                        "par": hole_data["par"],
                        "stroke_index": hole_data["stroke_index"],
                        "metres_gents": hole_data["metres_gents"],
                        "metres_ladies": hole_data["metres_ladies"]
                    }
                    holes.append(processed_hole)
                    
                    # Accumulate totals
                    h_num = hole_data["hole_number"]
                    h_par = hole_data["par"]
                    h_gents = hole_data["metres_gents"]
                    h_ladies = hole_data["metres_ladies"]
                    
                    # Tot (1-18)
                    totals["tot"]["par"] += h_par
                    totals["tot"]["metres_gents"] += h_gents
                    totals["tot"]["metres_ladies"] += h_ladies
                    
                    # Outs (1-9)
                    if 1 <= h_num <= 9:
                        totals["outs"]["par"] += h_par
                        totals["outs"]["metres_gents"] += h_gents
                        totals["outs"]["metres_ladies"] += h_ladies
                    
                    # In (10-18)
                    if 10 <= h_num <= 18:
                        totals["in"]["par"] += h_par
                        totals["in"]["metres_gents"] += h_gents
                        totals["in"]["metres_ladies"] += h_ladies

        # Get participants with scores
        participants = await self.repository.get_round_participants_enriched(round_id)

        # Defensive inclusion: ensure requesting user is present in scorecard payload.
        # Some historical rounds can end up with incomplete participant rows.
        if account_id:
            already_present = any(
                str(p.get("account_id")) == str(account_id)
                for p in participants
            )
            if not already_present:
                account_rows = await self.db.select(
                    """
                    SELECT a.id AS account_id, a.first_name, a.last_name, a.profile_image_url,
                           a.gender, a.is_guest as account_is_guest,
                           g.handicap, g.playing_hcp
                    FROM accounts a
                    LEFT JOIN golfers g ON g.account_id = a.id
                    WHERE a.id = $1
                    LIMIT 1
                    """,
                    (str(account_id),),
                )
                if account_rows:
                    fallback_participant = dict(account_rows[0])
                    fallback_participant.setdefault("status", "active")
                    fallback_participant.setdefault("is_guest", False)
                    fallback_participant.setdefault("tee_box_id", None)
                    fallback_participant.setdefault("starting_hole", 1)
                    fallback_participant.setdefault("green_fee_amount", None)
                    fallback_participant.setdefault("payment_id", None)
                    fallback_participant.setdefault("qr_code", None)
                    fallback_participant.setdefault("payment_status", None)
                    fallback_participant.setdefault("payment_reference", None)
                    fallback_participant.setdefault("tee_time_booking_id", None)
                    fallback_participant.setdefault("tee_time_payment_id", None)
                    fallback_participant.setdefault("tee_time_payment_reference", None)
                    fallback_participant.setdefault("tee_box_name", None)
                    fallback_participant.setdefault("tee_box_color", None)
                    participants.append(fallback_participant)
        
        # Build hole stroke index map for net score calculations
        si_map = {h["hole_number"]: h["stroke_index"] for h in holes}
        par_map = {h["hole_number"]: h["par"] for h in holes}
        scorecard_round_settings = await self.repository.get_round_settings(round_id)
        scoring_format = round_scoring_format(scorecard_round_settings)
        course = await self._course_context(round_data.get("hole_type"))
        
        # Enrich participants with their scores
        for participant in participants:
            participant_id = participant.get("account_id")
            scores_raw = await self.repository.get_round_scores(round_id, participant_id)
            
            p_hcp_int = self._playing_handicap(participant, scorecard_round_settings, course)
            participant["playing_hcp"] = p_hcp_int
            
            processed_scores = []
            gross_total = 0
            net_total = 0
            stableford_total = 0
            
            if scores_raw:
                for s in scores_raw:
                    score_dict = dict(s)
                    h_num = score_dict.get("hole_number")
                    h_gross = score_dict.get("strokes", 0)
                    gross_total += h_gross
                    
                    # Calculate net score for this hole
                    h_si = si_map.get(h_num, 0)
                    strokes_received = self._strokes_received(p_hcp_int, h_si)
                    score_dict["strokes_received"] = strokes_received
                    score_dict["net"] = int(h_gross - strokes_received)
                    net_total += score_dict["net"]
                    points = (
                        stableford_points(par_map.get(h_num), score_dict["net"])
                        if int(h_gross or 0) > 0
                        else None
                    )
                    score_dict["stableford_points"] = points
                    stableford_total += points or 0
                    processed_scores.append(score_dict)
            
            participant["scores"] = processed_scores
            participant["gross"] = int(gross_total)
            # Sum of per-hole nets, so a part-played round only deducts the
            # strokes received on the holes actually played.
            participant["net"] = int(net_total)
            participant["stableford_total"] = int(stableford_total)
        
        return {
            "competition": round_data.get("name"),
            "course_rating": course["course_rating"],
            "slope_rating": course["slope_rating"],
            "scoring_format": scoring_format,
            "date": round_data.get("start_date"),
            "hole_type": round_data.get("hole_type"),
            "holes": holes,
            "totals": totals,
            "participants": participants
        }

    async def export_round_scorecard(
        self,
        round_id: str,
        export_format: str = "csv",
        account_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        scorecard = await self.get_round_scorecard(round_id=round_id, account_id=account_id)
        fmt = str(export_format or "csv").strip().lower()
        if fmt not in {"csv", "xlsx", "pdf"}:
            raise Error("format must be one of: csv, xlsx, pdf", 400)

        holes = scorecard.get("holes") or []
        participants = scorecard.get("participants") or []
        hole_numbers = sorted(
            [int(h.get("hole_number")) for h in holes if h.get("hole_number") is not None]
        )
        headers = ["account_id", "player_name", "gross", "net", "playing_hcp"] + [
            f"h{h}" for h in hole_numbers
        ]

        rows: List[Dict[str, Any]] = []
        for participant in participants:
            player_name = (
                participant.get("display_name")
                or f"{participant.get('first_name', '')} {participant.get('last_name', '')}".strip()
                or participant.get("username")
            )
            row = {
                "account_id": participant.get("account_id"),
                "player_name": player_name,
                "gross": participant.get("gross"),
                "net": participant.get("net"),
                "playing_hcp": participant.get("playing_hcp"),
            }
            by_hole: Dict[str, Any] = {}
            for score in participant.get("scores") or []:
                hole_no = score.get("hole_number")
                if hole_no is None:
                    continue
                by_hole[str(hole_no)] = score.get("strokes")
            for h in hole_numbers:
                row[f"h{h}"] = by_hole.get(str(h))
            rows.append(row)

        safe_name = str(scorecard.get("competition") or "round").replace(" ", "_")
        ext_map = {"csv": "csv", "xlsx": "xlsx", "pdf": "pdf"}
        mime_map = {
            "csv": "text/csv",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "pdf": "application/pdf",
        }
        filename = f"{safe_name}_scorecard.{ext_map[fmt]}"

        if fmt == "csv":
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=headers)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: row.get(k) for k in headers})
            return {
                "filename": filename,
                "content_type": mime_map[fmt],
                "content": buffer.getvalue().encode("utf-8"),
            }

        if fmt == "xlsx":
            from openpyxl import Workbook

            wb = Workbook()
            ws = wb.active
            ws.title = "Scorecard"
            ws.append(headers)
            for row in rows:
                ws.append([row.get(h) for h in headers])
            out = io.BytesIO()
            wb.save(out)
            return {
                "filename": filename,
                "content_type": mime_map[fmt],
                "content": out.getvalue(),
            }

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

        out = io.BytesIO()
        doc = SimpleDocTemplate(out, pagesize=landscape(A4))
        table_data = [headers] + [[row.get(h, "") for h in headers] for row in rows]
        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        doc.build([table])
        return {"filename": filename, "content_type": mime_map[fmt], "content": out.getvalue()}

    async def get_round_participants(
        self,
        round_id: str,
        roles: Optional[List[str]] = None,
        requester_account_id: Optional[str] = None,
        requester_account_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Get enriched participants for a round."""
        participants = await self.repository.get_round_participants_enriched(
            round_id, roles=roles
        )
        return await self._apply_marshal_scope_filter_for_round_participants(
            round_id=round_id,
            participants=participants,
            requester_account_id=requester_account_id,
            requester_account_type=requester_account_type,
        )

    async def get_starter_participants(
        self,
        round_id: str,
        identifier: Optional[str] = None,
        starting_hole: Optional[int] = None,
        validated: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        round_data = await self._get_round_record(str(round_id))
        participants = await self.repository.get_round_participants_enriched(
            str(round_id)
        )
        result: List[Dict[str, Any]] = []

        for participant in participants:
            starter_state = await self._build_starter_participant_state(
                round_data, dict(participant)
            )
            if identifier and not self._identifier_matches_participant(
                starter_state, str(identifier)
            ):
                continue
            if (
                starting_hole is not None
                and int(starter_state.get("expected_starting_hole") or 0)
                != int(starting_hole)
            ):
                continue
            if validated is not None and bool(
                starter_state.get("is_starter_validated")
            ) != bool(validated):
                continue
            result.append(starter_state)

        return result

    async def validate_starter_participant(
        self,
        round_id: str,
        account_id: str,
        validated_by: str,
        starting_hole: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        round_data = await self._get_round_record(str(round_id))
        participants = await self.repository.get_round_participants_enriched(
            str(round_id)
        )
        participant = next(
            (
                dict(item)
                for item in participants
                if str(item.get("account_id")) == str(account_id)
            ),
            None,
        )
        if not participant:
            raise Error("Participant not found for round", 404)

        starter_state = await self._build_starter_participant_state(
            round_data, participant
        )
        expected_hole = int(starter_state.get("expected_starting_hole") or 1)
        attempted_hole = (
            int(starting_hole) if starting_hole is not None else expected_hole
        )
        if attempted_hole != expected_hole:
            raise Error(
                f"Participant is assigned to starting hole {expected_hole}",
                400,
            )
        if not starter_state.get("is_eligible_for_validation"):
            reasons = starter_state.get("eligibility_reasons") or []
            raise Error(
                f"Can't validate this player yet -- {self._describe_validation_reasons(reasons)}.",
                400,
            )

        await self.repository.update_participant(
            str(round_id),
            str(account_id),
            {
                "starter_validated_at": datetime.now(timezone.utc),
                "starter_validated_by": str(validated_by),
                "starter_validated_hole": attempted_hole,
                "starter_validation_notes": notes,
            },
        )

        refreshed = await self.repository.get_round_participants_enriched(
            str(round_id)
        )
        participant = next(
            (
                dict(item)
                for item in refreshed
                if str(item.get("account_id")) == str(account_id)
            ),
            None,
        )
        if not participant:
            raise Error("Participant not found after validation", 404)

        return await self._build_starter_participant_state(
            round_data, participant
        )

    async def _apply_marshal_scope_filter_for_round_participants(
        self,
        round_id: str,
        participants: List[Dict[str, Any]],
        requester_account_id: Optional[str],
        requester_account_type: Optional[str],
    ) -> List[Dict[str, Any]]:
        if not requester_account_id or not participants:
            return participants

        account_type = str(requester_account_type or "").strip().lower()
        if account_type in {"admin", "staff", "dev"}:
            return participants

        tournament_rows = await self.db.select(
            "SELECT tournament_id FROM tournament_rounds WHERE round_id = $1 LIMIT 1",
            (str(round_id),),
        )
        if not tournament_rows:
            return participants
        tournament_id = str(tournament_rows[0].get("tournament_id") or "")
        if not tournament_id:
            return participants

        from src.modules.tournament.manager import TournamentManager

        tournament_manager = TournamentManager(self.db)
        registration = await tournament_manager.service.repository.get_confirmed_registration_for_account(
            tournament_id=tournament_id, account_id=str(requester_account_id)
        )
        if not registration:
            return participants

        role = str(registration.get("registration_role") or "player").strip().lower()
        if role not in {"marshal", "official"}:
            return participants

        permissions = await tournament_manager.service.repository.get_tournament_scorer_permissions_for_account(
            tournament_id=tournament_id, account_id=str(requester_account_id)
        )
        if not permissions:
            return []

        has_tournament_scope = any(
            str(p.get("scope_type") or "").strip().lower() == "tournament"
            for p in permissions
        )
        if has_tournament_scope:
            return participants

        allowed_player_ids = {
            str(p.get("player_account_id"))
            for p in permissions
            if str(p.get("scope_type") or "").strip().lower() == "player"
            and p.get("player_account_id")
        }
        allowed_team_ids = {
            str(p.get("team_id"))
            for p in permissions
            if str(p.get("scope_type") or "").strip().lower() == "team"
            and p.get("team_id")
        }

        filtered: List[Dict[str, Any]] = []
        for participant in participants:
            account_id = str(participant.get("account_id") or "")
            if not account_id:
                continue
            if account_id in allowed_player_ids:
                filtered.append(participant)
                continue
            if allowed_team_ids:
                team_ids = await tournament_manager.service.repository.get_team_ids_for_account_in_tournament(
                    tournament_id=tournament_id, account_id=account_id
                )
                if any(str(team_id) in allowed_team_ids for team_id in team_ids):
                    filtered.append(participant)

        return filtered

    async def get_round_settings(self, round_id: str) -> Dict[str, Any]:
        """Get round settings."""
        return await self.repository.get_round_settings(round_id)

    async def get_invited_rounds_for_guest(self, account_id: str) -> List[Dict[str, Any]]:
         invitations = await self.repository.get_invited_rounds_for_guest(account_id)
         results = []
         seen_rounds = set()
         
         for inv in invitations:
              md = inv.get("metadata") or {}
              if isinstance(md, str): 
                  try: md = json.loads(md)
                  except: md = {}
              rid = md.get("round_id")
              if not rid or rid in seen_rounds: continue
              seen_rounds.add(rid)

              r_data = await self.repository.get_round(rid)
              if r_data:
                  results.append({
                      "round_id": rid,
                      "round_name": r_data.get("name"),
                      "green_fee_amount": md.get("green_fee_amount"),
                      "status": "invited"
                  })
         return results

    async def validate_invitation_code(self, invitation_code: str):
         res = await self.db.select(
             """
             SELECT *
             FROM verification_tokens
             WHERE otp = $1
               AND token_type = 'guest_invitation'
               AND is_used = false
               AND (expires_at IS NULL OR expires_at > NOW())
             ORDER BY created_at DESC
             LIMIT 1
             """,
             (invitation_code,)
         )
         if not res:
             raise Error("Invalid code", 404)
         
         token = res[0]
         if token.get("is_used"):
             raise Error("Invitation code has already been used", 400)

         expires_at = token.get("expires_at")
         if expires_at:
             if isinstance(expires_at, str):
                 expires_at = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
             if expires_at.tzinfo is None:
                 expires_at = expires_at.replace(tzinfo=timezone.utc)
             if datetime.now(timezone.utc) > expires_at:
                 raise Error("Invitation code has expired", 400)

         md = token.get("metadata")
         if isinstance(md, str): 
             try: md = json.loads(md)
             except: md = {}
         if not isinstance(md, dict):
             md = {}

         used_count = int(md.get("used_count") or 0)
         max_uses = int(md.get("max_uses") or 1)
         if used_count >= max_uses:
             raise Error("Invitation code usage limit reached", 400)
         
         round_id = md.get("round_id")
         round_name = None
         if round_id:
              r_data = await self.repository.get_round(round_id)
              if r_data:
                  round_name = r_data.get("name")

         return {
             "token_id": token.get("id"),
             # Set when the invite was issued to an existing account.
             "account_id": str(token.get("account_id")) if token.get("account_id") else None,
             "invitation_code": invitation_code,
             "round_id": round_id,
             "round_name": round_name,
             "email": md.get("email"),
             "green_fee_amount": md.get("green_fee_amount"),
             "expires_at": token.get("expires_at"),
             "is_new_guest": md.get("is_new_guest"),
             "invite_type": md.get("invite_type") or md.get("invitation_type"),
             "tournament_id": md.get("tournament_id"),
             "registration_role": md.get("registration_role"),
             "requested_scopes": md.get("requested_scopes") or [],
             "max_uses": max_uses,
             "used_count": used_count,
         }
         
    async def initialize_guest_payment(
        self, round_id: str, account_id: str, provider: str = "paystack"
    ):
         payment_mgr = Payment(self.db)
         round_data = await self.repository.get_round(round_id)
         if not round_data:
             raise Error("Round not found", 404)
         participant = await self.repository.get_participant(round_id, account_id)
         acct = await self.account_manager.get_account(account_id)
         email = (acct or {}).get("email")
         if not email:
             account_rows = await self.db.select(
                 "SELECT email FROM accounts WHERE id = $1 LIMIT 1",
                 (account_id,),
             )
             if account_rows:
                 email = (account_rows[0] or {}).get("email")
         token_email = None
         green_fee = await self.resolve_guest_green_fee_amount(
             round_id=round_id,
             account_id=account_id,
             participant=participant,
             email=email,
         )
         token_account_id = None
         if not email:
             token_query = """
                 SELECT id, account_id, metadata
                 FROM verification_tokens
                 WHERE token_type = 'guest_invitation'
                   AND is_used = false
                   AND (expires_at IS NULL OR expires_at > NOW())
                   AND metadata::jsonb @> jsonb_build_object('round_id', $1::text)
                   AND (
                     account_id = $2
                     OR account_id IS NULL
                     OR ($3 <> '' AND LOWER(COALESCE(metadata->>'email', '')) = LOWER($3))
                   )
                 ORDER BY created_at DESC
                 LIMIT 1
             """
             token_rows = await self.db.select(
                 token_query, (str(round_id), str(account_id), email or "")
             )
             if token_rows:
                 token_row = dict(token_rows[0])
                 token_account_id = token_row.get("account_id")
                 metadata = token_row.get("metadata") or {}
                 if isinstance(metadata, str):
                     try:
                         metadata = json.loads(metadata)
                     except Exception:
                         metadata = {}
                 token_email = metadata.get("email")
                 if token_email:
                     email = token_email
         if not email:
             raise Error(
                 "Account email is required for payment. Ensure invited/guest account has an email.",
                 400,
             )

         if participant:
             current_fee = participant.get("green_fee_amount")
             try:
                 current_fee_value = float(current_fee) if current_fee is not None else None
             except (TypeError, ValueError):
                 current_fee_value = None
             if current_fee_value != float(green_fee):
                 await self.repository.update_participant(
                     round_id,
                     account_id,
                     {"green_fee_amount": float(green_fee)},
                 )
         else:
             await self.repository.create_round_participants(
                 [
                     {
                         "round_id": round_id,
                         "account_id": account_id,
                         "status": "invited",
                         "is_guest": True,
                         "green_fee_amount": float(green_fee),
                         "starting_hole": 1,
                     }
                 ]
             )

         if token_account_id is None:
             await self.db.commit(
                 """
                 UPDATE verification_tokens
                 SET account_id = $1
                 WHERE token_type = 'guest_invitation'
                   AND is_used = false
                   AND metadata::jsonb @> jsonb_build_object('round_id', $2::text)
                   AND LOWER(COALESCE(metadata->>'email', '')) = LOWER($3)
                   AND account_id IS NULL
                 """,
                 (account_id, str(round_id), email),
             )

         provider = (provider or "paystack").strip().lower()
         payment_metadata = {
             "round_id": round_id,
             "account_id": account_id,
             "payment_type": "green_fee",
             "green_fee_amount": float(green_fee),
             "provider": provider,
         }
         if provider == "apple_iap":
             return await payment_mgr.create_external_payment(
                 amount=float(green_fee),
                 email=email,
                 gateway_name="apple_iap",
                 method="apple_iap",
                 metadata=payment_metadata,
             )
         # The Green Fee type carries the Paystack split.
         green_fee_type = await self.db.select(
             "SELECT id FROM payment_types WHERE code = 'green_fee' LIMIT 1"
         )
         return await payment_mgr.initialize_payment(
             amount=float(green_fee),
             email=email,
             metadata=payment_metadata,
             payment_type_id=str(green_fee_type[0]["id"]) if green_fee_type else None,
         )

    async def is_account_active_member_for_round(
        self, account_id: str, round_id: str
    ) -> bool:
         from src.modules.membership.active import is_active_member

         # Member on the round's date; the club's (Lagos) today when unset.
         round_data = await self.repository.get_round(round_id)
         target_date = (round_data or {}).get("start_date")
         return await is_active_member(self.db, account_id, target_date)

    async def _is_green_fee_enforcement_enabled(self) -> bool:
         """
         System-level bypass:
           payment_settings.enforce_guest_green_fee_before_activation
         Defaults to True when unset.
         """
         try:
             payment_settings = await settings_service.get_payment_settings()
         except Exception:
             payment_settings = {}

         if isinstance(payment_settings, dict):
             value = payment_settings.get(
                 "enforce_guest_green_fee_before_activation", True
             )
             if isinstance(value, bool):
                 return value
             if isinstance(value, str):
                 return value.strip().lower() in {"1", "true", "yes", "on"}
             if isinstance(value, (int, float)):
                 return bool(value)
         return True

    async def _has_settled_green_fee_payment(
        self,
        round_id: str,
        account_id: str,
        participant: Optional[Dict[str, Any]] = None,
    ) -> bool:
         """
         A non-member is considered paid if there's a linked payment in a settled state
         or a settled green-fee payment found via metadata.
         """
         settled_statuses = {"completed", "success", "successful", "confirmed", "paid"}

         payment_id = (participant or {}).get("payment_id") if participant else None
         if payment_id:
             rows = await self.db.select(
                 "SELECT status FROM payments WHERE id = $1 LIMIT 1",
                 (payment_id,),
             )
             if rows and str(rows[0].get("status", "")).lower() in settled_statuses:
                 return True

         metadata_query = """
             SELECT status
             FROM payments
             WHERE metadata @> $1::jsonb
               AND (
                 LOWER(COALESCE(metadata->>'payment_type','')) = 'green_fee'
                 OR metadata ? 'green_fee_amount'
               )
             ORDER BY created_at DESC
             LIMIT 1
         """
         metadata_filter = json.dumps(
             {"round_id": str(round_id), "account_id": str(account_id)}
         )
         rows = await self.db.select(metadata_query, (metadata_filter,))
         if rows and str(rows[0].get("status", "")).lower() in settled_statuses:
             return True

         return False
         
    async def complete_guest_payment(self, payment_id: str, round_id: str, account_id: str):
         payment_data = await self.db.select("SELECT * FROM payments WHERE id=$1", (payment_id,))
         if not payment_data:
             raise Error("Payment not found", 404)
         metadata = payment_data[0].get("metadata") or {}
         if isinstance(metadata, str):
             try:
                 metadata = json.loads(metadata)
             except Exception:
                 metadata = {}
         
         qr = generate_payment_qr_code(
             payment_id, 
             payment_data[0].get("reference"), 
             "green_fee", 
             round_id, 
             float(payment_data[0].get("amount", 0)),
             metadata={
                 **(metadata if isinstance(metadata, dict) else {}),
                 "round_id": round_id,
                 "account_id": account_id,
             },
         )
         await self.db.commit("UPDATE payments SET qr_code = $1 WHERE id = $2", (qr, payment_id))
         return {"payment_id": payment_id, "qr_code": qr, "status": "completed"}

    async def confirm_guest_payment(
        self,
        payment_id: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
        requester_account_id: Optional[str] = None,
        is_staff: bool = False,
    ) -> Dict[str, Any]:
         payment_rows = await self.db.select(
             "SELECT id, reference, metadata, amount, status, created_by FROM payments WHERE id = $1 LIMIT 1",
             (payment_id,),
         )
         if not payment_rows:
             raise Error("Payment not found", 404)

         payment_row = dict(payment_rows[0])
         metadata = payment_row.get("metadata") or {}
         if isinstance(metadata, str):
             try:
                 metadata = json.loads(metadata)
             except Exception:
                 metadata = {}
         if not isinstance(metadata, dict):
             metadata = {}

         round_id = metadata.get("round_id")
         account_id = metadata.get("account_id")
         if not round_id or not account_id:
             raise Error(
                 "Payment metadata missing round or account information",
                 400,
             )

         # Ownership is checked for requests made on a user's behalf (the
         # HTTP route passes the requester); internal callers such as the
         # staff manual-payment flow in services/payment.py pass none.
         if requester_account_id is not None and not is_staff:
             payer_ids = {
                 str(v)
                 for v in (account_id, payment_row.get("created_by"))
                 if v
             }
             if str(requester_account_id) not in payer_ids:
                 raise Error("You can only confirm your own payment", 403)

         payment_mgr = Payment(self.db)
         verified_payment = await payment_mgr.verify_payment(
             payment_row.get("reference"),
             provider=(provider or "paystack").strip().lower(),
             receipt_data=receipt_data,
             expected_bundle_id=expected_bundle_id,
             expected_product_id=expected_product_id,
         )

         if verified_payment.get("status") not in ["completed", "success"]:
             return {
                 "status": verified_payment.get("status"),
                 "payment": verified_payment,
             }

         completion = await self.complete_guest_payment(
             payment_id=str(payment_id),
             round_id=str(round_id),
             account_id=str(account_id),
         )
         return {
             "status": "success",
             "payment": verified_payment,
             "round_id": str(round_id),
             "account_id": str(account_id),
             **completion,
         }
    
    async def update_participant_settings(
        self,
        round_id: str,
        account_id: str,
        tee_box_id=None,
        starting_hole=None,
        push_dashboard: bool = True,
    ):
         res = await self.repository.update_participant(
             round_id, account_id, 
             {k: v for k, v in {"tee_box_id": tee_box_id, "starting_hole": starting_hole}.items() if v is not None}
         )
         if push_dashboard:
             await self._push_dashboard_refresh(["rounds", "overview"])
         return {"tee_box_id": tee_box_id, "starting_hole": starting_hole}
         
    async def complete_guest_registration(
        self,
        invitation_code: str,
        guest_data: Dict[str, Any],
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
    ):
        info = await self.validate_invitation_code(invitation_code)

        def _split_name(name_value: str) -> tuple[str, str]:
            clean = str(name_value or "").strip()
            if not clean:
                return "", ""
            parts = [p for p in clean.split() if p]
            if len(parts) == 1:
                return parts[0], "Guest"
            return parts[0], " ".join(parts[1:])

        first_name = str(guest_data.get("first_name") or "").strip()
        last_name = str(guest_data.get("last_name") or "").strip()
        full_name = str(guest_data.get("name") or "").strip()
        if (not first_name or not last_name) and full_name:
            sf, sl = _split_name(full_name)
            if not first_name:
                first_name = sf
            if not last_name:
                last_name = sl
        if first_name and not last_name and " " in first_name:
            sf, sl = _split_name(first_name)
            first_name, last_name = sf, sl

        email = str(guest_data.get("email") or info.get("email") or "").strip().lower()
        phone_number = str(guest_data.get("phone_number") or "").strip()

        if info.get("invite_type") == "marshal_onboarding":
            if not first_name or not last_name:
                raise Error("first_name and last_name are required", 400)
            if not phone_number:
                raise Error("phone_number is required for marshal onboarding", 400)
        else:
            if not email:
                raise Error("Email required", 400)
            if info.get("email") and email.lower() != str(info.get("email")).lower():
                raise Error("Email does not match the invitation", 400)

        guest_account = None
        invited_account_id = info.get("account_id")

        def _is_invited_guest(account: Dict[str, Any]) -> bool:
            # An invite code only proves you hold the invite, not that you own
            # whichever account an email or phone belongs to.
            return bool(
                invited_account_id
                and str(account.get("id")) == str(invited_account_id)
                and account.get("is_guest")
            )

        if email:
            existing = await self.account_manager.get_account_by_email(email)
            if existing and existing.get("id") and not _is_invited_guest(existing):
                raise Error("An account with this email already exists. Sign in instead.", 409)

        if phone_number:
            existing_by_phone = await self.account_manager.get_account_by_phone(phone_number)
            if existing_by_phone and existing_by_phone.get("id"):
                # An invite code only proves you hold the invite, not that you
                # own whichever account a phone number belongs to. Only reuse an
                # existing account when the invite was issued to that exact
                # account and it is still a guest account; anyone else signs in.
                if not _is_invited_guest(existing_by_phone):
                    raise Error(
                        "This phone number is already registered. Sign in to your account instead.",
                        409,
                    )
                guest_account = existing_by_phone
                update_data: Dict[str, Any] = {}
                existing_first = str(guest_account.get("first_name") or "").strip()
                existing_last = str(guest_account.get("last_name") or "").strip()
                if first_name and first_name != existing_first:
                    update_data["first_name"] = first_name
                if last_name and last_name != existing_last:
                    update_data["last_name"] = last_name
                if email and not str(guest_account.get("email") or "").strip():
                    update_data["email"] = email
                if update_data:
                    await self.db.commit(
                        """
                        UPDATE accounts
                        SET first_name = COALESCE($2, first_name),
                            last_name = COALESCE($3, last_name),
                            email = COALESCE($4, email),
                            updated_at = NOW()
                        WHERE id = $1
                        """,
                        (
                            str(guest_account["id"]),
                            update_data.get("first_name"),
                            update_data.get("last_name"),
                            update_data.get("email"),
                        ),
                    )
                    refreshed = await self.account_manager.get_account(str(guest_account["id"]))
                    if refreshed:
                        guest_account = refreshed

        if not guest_account:
            guest_account = await self.account_manager.create_guest_account(
                {
                    "email": email or None,
                    "username": guest_data.get("username") or "",
                    "first_name": first_name,
                    "last_name": last_name,
                    "phone_number": phone_number,
                }
            )
        raw_password = str(guest_data.get("password") or "").strip()
        # Never let an invite overwrite the password of an account that
        # already has one (read fresh: a reused account may come back as
        # just an id).
        rows = await self.db.select(
            "SELECT password_hash FROM accounts WHERE id = $1", (str(guest_account["id"]),)
        )
        if raw_password and not (rows and rows[0].get("password_hash")):
            await self.db.commit(
                "UPDATE accounts SET password_hash = $2 WHERE id = $1",
                (str(guest_account["id"]), self.auth.hash_password(raw_password)),
            )

        if info.get("invite_type") == "marshal_onboarding":
            from src.modules.tournament.manager import TournamentManager

            tournament_id = str(info.get("tournament_id") or "")
            if not tournament_id:
                raise Error("Invalid marshal onboarding invitation", 400)
            tournament_manager = TournamentManager(self.db)
            registration = await tournament_manager.service._register_account_to_tournament(
                tournament_id=tournament_id,
                account_id=str(guest_account["id"]),
                status="confirmed",
                payment_status="not_required",
                source="invite",
                registered_by_admin=True,
                registration_role=str(info.get("registration_role") or "marshal"),
                registration_roles=[str(info.get("registration_role") or "marshal")],
            )
            scopes = info.get("requested_scopes") or []
            if scopes:
                await tournament_manager.service.admin_set_registration_scoring_permissions(
                    registration_id=str(registration["id"]),
                    scopes=scopes,
                    approved_by=str(guest_account["id"]),
                )

        max_uses = int(info.get("max_uses") or 1)
        used_count = int(info.get("used_count") or 0) + 1
        token_id = str(info.get("token_id"))
        metadata_update = {"used_count": used_count}
        if max_uses > 0:
            metadata_update["max_uses"] = max_uses
        await self.db.commit(
            """
            UPDATE verification_tokens
            SET metadata = (CASE jsonb_typeof(metadata)
                    WHEN 'object' THEN metadata
                    WHEN 'string' THEN COALESCE((metadata #>> '{}')::jsonb, '{}'::jsonb)
                    ELSE '{}'::jsonb END) || $2::jsonb,
                is_used = CASE WHEN $3::int >= $4::int THEN true ELSE is_used END,
                updated_at = NOW()
            WHERE id = $1
            """,
            (token_id, metadata_update, used_count, max_uses),
        )

        token_payload = {
            "sub": str(guest_account["id"]),
            "account_type": "guest",
            "is_guest": True,
             # Add other claims if necessary
        }
        tokens = self.auth.generate_token_pair(token_payload)
        return {
            **tokens,
            "account": guest_account
        }

    async def _generate_unique_username(self, first_name: str = "") -> str:
        base = re.sub(r"[^a-z0-9]+", "", first_name.lower())[:20] or "user"
        for _ in range(100):
            suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(5))
            candidate = f"{base}{suffix}"
            if not await self.db.select("SELECT 1 FROM accounts WHERE username=$1", (candidate,)):
                return candidate
        return f"{base}{secrets.token_hex(4)}"

    async def _generate_guest_number(self) -> str:
        res = await self.db.select(
            "SELECT last_name FROM accounts WHERE is_guest=true AND last_name ~ '^[0-9]+$' ORDER BY CAST(last_name AS INTEGER) DESC LIMIT 1"
        )
        if res:
            return f"{int(res[0]['last_name']) + 1:03d}"
        return "001"

    async def _get_or_create_guest_account(self, email: str, password_hash: str, username: str):
        existing = await self.account_manager.get_account_by_email(email)
        if existing:
            return existing["id"]
        
        guest_num = await self._generate_guest_number()
        data = {
            "email": email,
            "username": username,
            "password_hash": password_hash,
            "first_name": "Guest",
            "last_name": guest_num,
            "is_guest": True,
            "is_active": True,
            "is_verified": True
        }
        res = await self.db.insert("accounts", data)
        aid = res["id"] if isinstance(res, dict) else res[0]["id"]
        await self.db.insert("golfers", {"account_id": aid})
        return aid

    async def get_pending_payment(self, round_id: str, account_id: str):
        return await self.repository.get_pending_payment(round_id, account_id)
