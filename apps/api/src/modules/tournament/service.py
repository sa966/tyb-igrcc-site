import asyncio
import math
import json
import csv
import io
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple
from collections import defaultdict, deque
from decouple import config
import asyncpg

from oguild.logs import logger
from oguild.response import Error

from src import Database, database
from src.services.notification import NotificationService
from src.services.payment import Payment
from src.services.realtime import dashboard_realtime_service
from src.services.cache import cache
from src.utils.sanitizer import parse_datetime
from src.modules.tournament.repository import TournamentRepository
from src.modules.round.manager import RoundManager
from src.modules.round.util import (
    assign_tied_positions,
    countback_key,
    round_half_away_from_zero,
)
from src.modules.account.manager import AccountManager
from src.modules.membership.util import drop_member_ids


# Strong refs so fire-and-forget publishes aren't garbage-collected mid-flight.
_BACKGROUND_TASKS: set = set()


class TournamentService:
    _local_rate_buckets: Dict[str, deque] = defaultdict(deque)

    # Who a tournament lets in. 'all' preserves open entry and is the default so
    # existing tournaments keep behaving exactly as before the column existed.
    PARTICIPATION_ALL = "all"
    PARTICIPATION_MEMBERS_ONLY = "members_only"
    PARTICIPATION_NON_MEMBERS_ONLY = "non_members_only"
    PARTICIPATION_TYPES = {
        PARTICIPATION_ALL,
        PARTICIPATION_MEMBERS_ONLY,
        PARTICIPATION_NON_MEMBERS_ONLY,
    }

    PARTICIPATION_LABELS = {
        PARTICIPATION_ALL: "Open to members and non-members",
        PARTICIPATION_MEMBERS_ONLY: "Members only",
        PARTICIPATION_NON_MEMBERS_ONLY: "Non-members only",
    }

    def __init__(self, db: Database = database):
        self.db = db
        self.repository = TournamentRepository(db)
        self.notification_service = NotificationService()
        self.payment_service = Payment(db)
        self.dashboard_realtime = dashboard_realtime_service
        self.account_manager = AccountManager(db)

    async def _push_dashboard_refresh(
        self, sections: Optional[Sequence[str]] = None
    ) -> None:
        try:
            await self.dashboard_realtime.publish_update(sections)
        except Exception as exc:
            logger.error(f"Failed to publish dashboard refresh: {exc}")

    @classmethod
    def normalise_participation_type(cls, raw: Any) -> str:
        """
        Coerce a participation type from a request payload.

        Returns the canonical value, defaulting to 'all' when absent. Raises on a
        value it does not recognise rather than quietly widening access, so a
        typo in the admin form cannot publish a tournament nobody can join.
        """
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return cls.PARTICIPATION_ALL
        value = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
        if value not in cls.PARTICIPATION_TYPES:
            raise Error(
                "participation_type must be one of: "
                + ", ".join(sorted(cls.PARTICIPATION_TYPES)),
                400,
            )
        return value

    @classmethod
    def is_eligible_for_participation(
        cls, participation_type: Optional[str], is_member: bool
    ) -> bool:
        """
        Whether an account with the given membership state may enter.

        Used by both the join list and the register endpoint so the button and
        the gate can never disagree.
        """
        try:
            normalised = cls.normalise_participation_type(participation_type)
        except Exception:
            # oguild.Error surfaces as HTTPException, so this catches that too.
            # An unrecognised stored value must not become a way in.
            return False
        if normalised == cls.PARTICIPATION_MEMBERS_ONLY:
            return is_member
        if normalised == cls.PARTICIPATION_NON_MEMBERS_ONLY:
            return not is_member
        return True

    def participation_label(self, participation_type: Optional[str]) -> str:
        try:
            normalised = self.normalise_participation_type(participation_type)
        except Exception:
            return self.PARTICIPATION_LABELS[self.PARTICIPATION_ALL]
        return self.PARTICIPATION_LABELS[normalised]

    async def _emit_tournament_scoreboard_refresh(
        self, tournament_id: str
    ) -> None:
        try:
            await self.publish_tournament_scoreboard(str(tournament_id))
        except Exception as exc:
            logger.error(
                "Failed to emit tournament scoreboard refresh for tournament_id=%s error=%s",
                tournament_id,
                exc,
            )

    async def create_tournament(self, data: Dict[str, Any]) -> Dict[str, Any]:
        start_date = data.get("start_date")
        end_date = data.get("end_date")
        if start_date and end_date:
            if isinstance(start_date, str):
                start_date = datetime.fromisoformat(
                    start_date.replace("Z", "+00:00")
                ).date()
            if isinstance(end_date, str):
                end_date = datetime.fromisoformat(
                    end_date.replace("Z", "+00:00")
                ).date()
            if end_date < start_date:
                raise Error("End date must be after or equal to start date", 400)

        data.setdefault("status", "draft")
        data.setdefault("tournament_type", "stroke_play")
        data.setdefault("format", "individual")
        data.setdefault("entry_fee", Decimal("0.00"))
        data.setdefault("number_of_rounds", 1)
        data.setdefault("is_active", True)
        data.setdefault("is_public", True)
        data.setdefault("currency", "NGN")
        data.setdefault("holes_per_round", 18)
        data.setdefault("scoring_type", "stroke")
        data.setdefault("scoring_mode", "gross")
        data.setdefault("tee_time_mode", "tee_times")
        data.setdefault("registration_requires_approval", True)
        # Normalise here so the CHECK constraint and the enforcement path both
        # only ever see canonical values.
        data["participation_type"] = self.normalise_participation_type(
            data.get("participation_type") or data.get("participationType")
        )
        data.setdefault("handicap_allowance", Decimal("100.00"))
        data.setdefault("purse_amount", Decimal("0.00"))
        self._validate_fee_and_allowance_fields(data)

        participants_payload = data.pop("participants", []) or []
        auto_include_creator = bool(data.pop("include_creator_as_participant", False))

        status_aliases = {
            "upcoming": "open_registration",
            "active": "in_progress",
            "closed": "registration_closed",
        }
        status_value = str(data.get("status") or "").strip().lower()
        if status_value in status_aliases:
            data["status"] = status_aliases[status_value]

        allowed_statuses = {
            "draft",
            "open_registration",
            "registration_closed",
            "in_progress",
            "completed",
            "cancelled",
        }
        if data.get("status") not in allowed_statuses:
            raise Error("Invalid tournament status", 400)

        if data.get("holes_per_round") not in (9, 18):
            raise Error("holes_per_round must be 9 or 18", 400)

        if data.get("scoring_mode") not in ("gross", "net"):
            raise Error("scoring_mode must be 'gross' or 'net'", 400)

        if data.get("tee_time_mode") not in ("tee_times", "shotgun"):
            raise Error("tee_time_mode must be 'tee_times' or 'shotgun'", 400)

        async with self.db.transaction():
            result = await self.repository.create_data("tournaments", data)

            if not result:
                raise Error("Failed to create tournament", 500)

            if isinstance(result, dict):
                tournament_id = result.get("id")
            elif isinstance(result, list) and len(result) > 0:
                tournament_id = result[0].get("id")
            else:
                raise Error("Failed to create tournament", 500)

            if not tournament_id:
                raise Error("Failed to get tournament ID after creation", 500)

            creator_id = data.get("created_by")
            if creator_id and auto_include_creator:
                await self._register_account_to_tournament(
                    tournament_id=tournament_id,
                    account_id=str(creator_id),
                    status="confirmed",
                    payment_status="not_required",
                    source="admin",
                    registered_by_admin=True,
                    approved_by=str(creator_id),
                    approval_note="Creator auto-included",
                )

            tournament_format = data.get("format", "individual")
            teams = data.get("teams")
            if (
                tournament_format in ["pair", "team"]
                and teams
                and isinstance(teams, list)
            ):
               await self._create_initial_teams(tournament_id, teams)

            result["id"] = tournament_id

            if participants_payload:
                await self._add_participants_to_tournament(
                    tournament_id=tournament_id,
                    participants=participants_payload,
                    actor_account_id=str(creator_id) if creator_id else None,
                    approve=True,
                )

        # Every tournament starts with Round 1 (dated on the start date) so
        # marshals and the scoreboard have a round to work with straight away.
        # Round slots upsert, so setting Round 1 up later just edits this one.
        try:
            await self.create_tournament_round(str(tournament_id), 1, {"name": "Round 1"})
        except Exception as exc:
            logger.warning(f"default Round 1 not created for tournament {tournament_id}: {exc}")

        await self._push_dashboard_refresh(["tournaments", "overview"])
        return result

    FEE_FIELDS = ("entry_fee", "entry_fee_member", "entry_fee_non_member")

    @classmethod
    def _validate_fee_and_allowance_fields(cls, data: Dict[str, Any]) -> None:
        for field in cls.FEE_FIELDS:
            if data.get(field) in (None, ""):
                continue
            amount = cls._money(data.get(field))
            if amount is None or amount < 0:
                raise Error(f"{field} must be a non-negative amount", 400)
        if data.get("handicap_allowance") not in (None, ""):
            try:
                allowance = float(data["handicap_allowance"])
            except (TypeError, ValueError):
                raise Error("handicap_allowance must be a percentage", 400)
            if allowance < 0 or allowance > 100:
                raise Error("handicap_allowance must be between 0 and 100", 400)

    async def get_joinable_tournaments(self, account_id: str) -> List[Dict[str, Any]]:
        """
        Tournaments this account can still enter, for the home screen.

        Eligibility is resolved server-side so the client never has to know the
        membership rules. Tournaments the account is already in come back
        flagged rather than removed, so the UI can drop the join button without
        a second request.
        """
        is_member = await self.repository.account_has_active_membership(account_id)
        rows = await self.repository.get_joinable_tournaments(account_id, is_member)

        results: List[Dict[str, Any]] = []
        for row in rows:
            entry = dict(row)
            entry["participation_type"] = self.normalise_participation_type(
                entry.get("participation_type")
            )
            entry["participation_label"] = self.participation_label(
                entry.get("participation_type")
            )
            entry["is_member_view"] = is_member
            entry["already_registered"] = bool(entry.get("already_registered"))
            entry.update(await self.get_entry_fee_quote(entry, account_id))

            max_participants = entry.get("max_participants")
            registered = entry.get("registered_count") or 0
            spots_left = None
            if max_participants is not None:
                spots_left = max(int(max_participants) - int(registered), 0)
            entry["spots_left"] = spots_left
            # Full tournaments stay off the list: joining one would only fail
            # later at the register endpoint.
            if spots_left == 0:
                continue

            results.append(entry)
        return results

    @staticmethod
    def _generate_numeric_invitation_code(length: int = 8) -> str:
        return "".join(secrets.choice("0123456789") for _ in range(length))

    async def _register_account_to_tournament(
        self,
        tournament_id: str,
        account_id: str,
        status: str,
        payment_status: str,
        source: str = "self",
        registered_by_admin: bool = False,
        approved_by: Optional[str] = None,
        approval_note: Optional[str] = None,
        handicap: Optional[float] = None,
        registration_metadata: Optional[Dict[str, Any]] = None,
        registration_role: str = "player",
        registration_roles: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        resolved_roles = self._resolve_registration_roles(
            primary_role=registration_role,
            secondary_roles=registration_roles,
        )

        def _first_row(result: Any) -> Optional[Dict[str, Any]]:
            if not result:
                return None
            if isinstance(result, dict):
                data_rows = result.get("data")
                if isinstance(data_rows, list) and data_rows:
                    return data_rows[0]
                if result.get("id"):
                    return result
                return None
            if isinstance(result, list) and result:
                first = result[0]
                return first if isinstance(first, dict) else None
            return None

        existing = await self.repository.get_existing_registration(
            tournament_id, account_id
        )
        # Freeze the handicap the first time this account is registered (an
        # explicit handicap from the admin always wins).
        frozen_handicap: Dict[str, Any] = {}
        if handicap is not None or not (
            existing and existing.get("handicap_at_registration") is not None
        ):
            allowance_row = await self.repository.get_tournament_handicap_allowance(
                str(tournament_id)
            )
            frozen_handicap = await self._freeze_handicap(
                {"handicap_allowance": allowance_row}, account_id, handicap
            )
        if existing:
            existing_roles = await self.repository.get_registration_roles(
                str(existing["id"])
            )
            merged_roles = sorted(
                set(resolved_roles)
                | {
                    str(role).strip().lower()
                    for role in (existing_roles or [])
                    if str(role).strip()
                }
            )
            updates: Dict[str, Any] = {
                "status": status,
                "payment_status": payment_status,
                "source": source,
                "registered_by_admin": registered_by_admin,
                "registration_role": registration_role,
            }
            if status == "confirmed":
                updates["confirmed_at"] = datetime.now(timezone.utc)
            if approved_by:
                updates["approved_by"] = approved_by
            if approval_note:
                updates["approval_note"] = approval_note
            updates.update(frozen_handicap)
            if registration_metadata:
                updates["registration_metadata"] = registration_metadata
            await self.repository.update_data(
                "tournament_registrations", existing["id"], updates
            )
            updated = await self.repository.get_data(
                "tournament_registrations", filters={"id": existing["id"]}
            )
            normalized = _first_row(updated)
            reg_row = normalized or dict(existing)
            await self.repository.sync_registration_roles(
                registration_id=str(reg_row["id"]),
                tournament_id=tournament_id,
                account_id=account_id,
                roles=merged_roles,
            )
            return reg_row

        payload: Dict[str, Any] = {
            "tournament_id": tournament_id,
            "account_id": account_id,
            "status": status,
            "payment_status": payment_status,
            "source": source,
            "registered_by_admin": registered_by_admin,
            "registration_role": registration_role,
        }
        if status == "confirmed":
            payload["confirmed_at"] = datetime.now(timezone.utc)
        if approved_by:
            payload["approved_by"] = approved_by
        if approval_note:
            payload["approval_note"] = approval_note
        payload.update(frozen_handicap)
        if registration_metadata:
            payload["registration_metadata"] = registration_metadata

        created = await self.repository.create_data(
            "tournament_registrations", payload
        )
        normalized_created = _first_row(created)
        if normalized_created:
            await self.repository.sync_registration_roles(
                registration_id=str(normalized_created["id"]),
                tournament_id=tournament_id,
                account_id=account_id,
                roles=resolved_roles,
            )
            return normalized_created
        raise Error("Failed to create tournament registration", 500)

    @staticmethod
    def _resolve_registration_roles(
        primary_role: str, secondary_roles: Optional[List[str]] = None
    ) -> List[str]:
        allowed = {"player", "marshal", "official", "spectator"}
        roles: List[str] = []
        for role in (secondary_roles or []):
            role_value = str(role).strip().lower()
            if role_value in allowed:
                roles.append(role_value)
        primary = str(primary_role or "player").strip().lower()
        if primary not in allowed:
            primary = "player"
        roles.append(primary)
        return sorted(set(roles))

    @staticmethod
    def _extract_registration_roles_input(data: Dict[str, Any]) -> List[str]:
        raw_roles = (
            data.get("registration_roles")
            or data.get("registrationRoles")
            or data.get("roles")
            or []
        )
        if isinstance(raw_roles, str):
            return [raw_roles]
        if isinstance(raw_roles, list):
            return raw_roles
        if isinstance(raw_roles, dict):
            return [str(role_key) for role_key, enabled in raw_roles.items() if enabled]
        raise Error(
            "registrationRoles must be an array, object, or string when provided",
            400,
        )

    async def _registration_has_any_role(
        self, registration: Dict[str, Any], allowed_roles: set[str]
    ) -> bool:
        primary = str(registration.get("registration_role") or "player").strip().lower()
        if primary in allowed_roles:
            return True
        registration_id = registration.get("id")
        if not registration_id:
            return False
        roles = await self.repository.get_registration_roles(str(registration_id))
        return any(str(role).strip().lower() in allowed_roles for role in (roles or []))

    async def _resolve_account_for_participant(
        self, participant: Any
    ) -> Dict[str, Any]:
        def _pick(meta: Dict[str, Any], *keys: str) -> Any:
            for key in keys:
                if key in meta and meta.get(key) not in (None, ""):
                    return meta.get(key)
            return None

        if isinstance(participant, str):
            account = await self.account_manager.get_account(participant)
            if not account:
                raise Error(f"Account not found: {participant}", 404)
            return account

        if not isinstance(participant, dict):
            raise Error("Invalid participant format", 400)

        account_id_value = _pick(participant, "account_id", "accountId")
        if account_id_value:
            account = await self.account_manager.get_account(str(account_id_value))
            if not account:
                raise Error(
                    f"Account not found: {account_id_value}", 404
                )
            return account

        tybid_value = _pick(participant, "tybid", "TYBID")
        if tybid_value:
            account = await self.repository.get_account_by_tybid(
                str(tybid_value).strip()
            )
            if not account:
                raise Error(f"No member found with Membership ID {tybid_value}", 404)
            return account

        phone_value = str(
            _pick(participant, "phone_number", "phoneNumber", "phone") or ""
        ).strip()
        if phone_value:
            existing_by_phone = await self.account_manager.get_account_by_phone(phone_value)
            if existing_by_phone:
                return existing_by_phone

        email_value = _pick(participant, "email")
        if email_value:
            existing = await self.account_manager.get_account_by_email(
                str(email_value).strip().lower()
            )
            if existing:
                return existing
            if bool(_pick(participant, "guest")) or participant.get("guest", True):
                email = str(email_value).strip().lower()
                first_name = str(
                    _pick(participant, "first_name", "firstName")
                    or email.split("@")[0][:20]
                    or "Guest"
                ).strip()
                last_name = str(_pick(participant, "last_name", "lastName") or "Player").strip()
                created = await self.repository.create_data(
                    "accounts",
                    {
                        "first_name": first_name,
                        "last_name": last_name,
                        "email": email,
                        "phone_number": phone_value or None,
                        "account_type": "guest",
                        "is_active": True,
                        "is_verified": False,
                        "is_guest": True,
                    },
                )
                account_id = (
                    created.get("id")
                    if isinstance(created, dict)
                    else created[0].get("id")
                )
                await self.repository.create_data(
                    "golfers",
                    {
                        "account_id": account_id,
                        "handicap": participant.get("handicap", 0.0),
                        "playing_hcp": participant.get("handicap", 0.0),
                    },
                )
                account = await self.account_manager.get_account(str(account_id))
                if account:
                    return account

        first_name_value = str(_pick(participant, "first_name", "firstName") or "").strip()
        last_name_value = str(_pick(participant, "last_name", "lastName") or "").strip()
        if _pick(participant, "guest") or first_name_value:
            first_name = first_name_value
            last_name = last_name_value
            phone_number = phone_value
            # If phone is provided, use phone as the only identity key.
            # Do not fallback to name-based matching in this path.
            if (not phone_number) and first_name and last_name:
                existing_guest = await self.repository.get_guest_account_by_name(
                    first_name=first_name,
                    last_name=last_name,
                )
                if existing_guest and existing_guest.get("id"):
                    account = await self.account_manager.get_account(
                        str(existing_guest["id"])
                    )
                    if account:
                        return account
            elif (not phone_number) and first_name and last_name == "":
                existing_guest = await self.repository.get_guest_account_by_name(
                    first_name=first_name,
                    last_name=last_name,
                )
                if existing_guest and existing_guest.get("id"):
                    existing_last = str(existing_guest.get("last_name") or "").strip()
                    if existing_last.lower() == "guest":
                        await self.db.commit(
                            "UPDATE accounts SET last_name = '' WHERE id = $1",
                            (str(existing_guest["id"]),),
                        )
                    account = await self.account_manager.get_account(
                        str(existing_guest["id"])
                    )
                    if account:
                        return account

            # Tournament import/onboarding supports name-only guests. If phone is absent,
            # create a minimal guest account directly (without global phone requirement).
            if phone_number:
                guest_payload = {
                    "first_name": first_name,
                    "last_name": last_name,
                    "phone_number": phone_number,
                    "club_id": participant.get("club_id"),
                    "handicap": participant.get("handicap", 0.0),
                }
                guest = await self.account_manager.create_guest_account(guest_payload)
                account = await self.account_manager.get_account(str(guest["id"]))
            else:
                created = await self.db.commit(
                    """
                    INSERT INTO accounts (
                        first_name,
                        last_name,
                        phone_number,
                        account_type,
                        is_active,
                        is_verified
                    ) VALUES ($1, $2, $3, 'guest', true, false)
                    RETURNING *
                    """,
                    (first_name, last_name, phone_number or None),
                )
                created_account = created if isinstance(created, dict) else created[0]
                guest_id = str(created_account["id"])
                await self.repository.create_data(
                    "golfers",
                    {
                        "account_id": guest_id,
                        "club_id": participant.get("club_id"),
                        "handicap": participant.get("handicap", 0.0),
                    },
                )
                account = await self.account_manager.get_account(guest_id)
            if not account:
                raise Error("Failed to create guest participant account", 500)
            return account

        raise Error(
            "Participant must include account_id, TYBID, existing email, or guest details",
            400,
        )

    async def _add_participants_to_tournament(
        self,
        tournament_id: str,
        participants: List[Any],
        actor_account_id: Optional[str],
        approve: bool = True,
    ) -> List[Dict[str, Any]]:
        created_or_updated: List[Dict[str, Any]] = []
        pending_scope_assignments: List[Dict[str, Any]] = []

        def _extract_registration_role(meta: Dict[str, Any]) -> str:
            role = str(
                meta.get("registration_role")
                or meta.get("registrationRole")
                or meta.get("role")
                or "player"
            ).strip().lower()
            if role not in {"player", "marshal", "official", "spectator"}:
                raise Error(
                    "registration_role must be one of: marshal, official, player, spectator",
                    400,
                )
            return role

        def _extract_registration_roles(meta: Dict[str, Any]) -> List[str]:
            roles_payload = (
                meta.get("registration_roles")
                or meta.get("registrationRoles")
                or meta.get("roles")
                or []
            )
            if isinstance(roles_payload, str):
                roles_payload = [roles_payload]
            if isinstance(roles_payload, dict):
                roles_payload = [
                    str(role_key)
                    for role_key, role_enabled in roles_payload.items()
                    if role_enabled
                ]
            if not isinstance(roles_payload, list):
                raise Error("roles must be an array when provided", 400)
            roles: List[str] = []
            for role in roles_payload:
                role_value = str(role).strip().lower()
                if role_value in {"player", "marshal", "official", "spectator"}:
                    roles.append(role_value)
            return roles

        for participant in participants:
            account = await self._resolve_account_for_participant(participant)
            account_id = str(account["id"])
            participant_meta = participant if isinstance(participant, dict) else {}
            status = "confirmed" if approve else "pending"
            payment_status = participant_meta.get("payment_status", "not_required")
            if payment_status not in ("pending", "paid", "not_required", "refunded"):
                payment_status = "not_required"
            selected_role = _extract_registration_role(participant_meta)
            selected_roles = _extract_registration_roles(participant_meta)

            reg = await self._register_account_to_tournament(
                tournament_id=tournament_id,
                account_id=account_id,
                status=status,
                payment_status=payment_status,
                source="admin",
                registered_by_admin=True,
                approved_by=actor_account_id if approve else None,
                approval_note=participant_meta.get("approval_note"),
                handicap=participant_meta.get("handicap"),
                registration_metadata=participant_meta.get("registration_metadata"),
                registration_role=selected_role,
                registration_roles=selected_roles,
            )
            created_or_updated.append(reg)

            scopes = (
                participant_meta.get("scoring_scopes")
                or participant_meta.get("scoringScopes")
                or participant_meta.get("requested_scopes")
                or participant_meta.get("requestedScopes")
            )
            if (
                approve
                and actor_account_id
                and isinstance(scopes, list)
                and bool(
                    {"marshal", "official"}
                    & set(self._resolve_registration_roles(selected_role, selected_roles))
                )
            ):
                pending_scope_assignments.append(
                    {
                        "registration_id": str(reg["id"]),
                        "scopes": scopes,
                        "approved_by": str(actor_account_id),
                    }
                )

        for assignment in pending_scope_assignments:
            await self.admin_set_registration_scoring_permissions(
                registration_id=assignment["registration_id"],
                scopes=assignment["scopes"],
                approved_by=assignment["approved_by"],
            )

        return created_or_updated

    async def _notify_new_participants(
        self,
        tournament_id: str,
        registrations: List[Dict[str, Any]],
        actor_account_id: Optional[str] = None,
    ) -> None:
        """Fan out a `tournament_assignment` notification to everyone who was just
        added to a tournament, so a player or marshal learns about it without
        having to open the app.

        MUST be called after the surrounding `db.transaction()` has committed.
        `publish_user_notification` writes through `db.commit`, which joins an
        ambient transaction rather than escaping it — notifying inside the block
        would tie notification rows to the registration transaction and let a
        push failure roll the registration back. Best-effort by contract."""
        if not registrations:
            return
        try:
            tournament = await self.repository.get_tournament_details(tournament_id)
            if not tournament:
                return
            marshal_names = await self._marshal_display_names(tournament_id)
            for reg in registrations:
                account_id = str(reg.get("account_id") or "")
                if not account_id:
                    continue
                role = str(reg.get("registration_role") or "player").strip().lower()
                extra_roles = reg.get("registration_roles") or reg.get("roles") or []
                resolved = self._resolve_registration_roles(role, extra_roles)
                if role not in resolved and resolved:
                    # Prefer a staff role when the row carries several, so a
                    # marshal who is also playing is notified as a marshal.
                    staff = sorted(resolved & {"marshal", "official"})
                    role = staff[0] if staff else sorted(resolved)[0]
                await self.notification_service.notify_tournament_assignment(
                    account_id=account_id,
                    tournament_id=str(tournament_id),
                    tournament_name=str(tournament.get("name") or "Tournament"),
                    registration_role=role,
                    registration_status=str(reg.get("status") or "confirmed"),
                    venue_name=tournament.get("venue_name"),
                    course_name=tournament.get("course_name"),
                    start_date=str(tournament.get("start_date"))
                    if tournament.get("start_date")
                    else None,
                    end_date=str(tournament.get("end_date"))
                    if tournament.get("end_date")
                    else None,
                    marshal_names=marshal_names,
                    assigned_by=actor_account_id,
                )
        except Exception as exc:
            logger.warning(
                "tournament_assignment fan-out failed for tournament %s: %s",
                tournament_id,
                exc,
            )

    async def _marshal_display_names(self, tournament_id: str) -> List[str]:
        """Display names of every approved marshal/official on a tournament, used
        in assignment notifications so players can see who is on the course."""
        try:
            scopes = await self.repository.get_tournament_scorer_permissions(tournament_id)
        except Exception:
            return []
        seen: List[str] = []
        for scope in scopes or []:
            name = " ".join(
                part
                for part in (scope.get("marshal_first_name"), scope.get("marshal_last_name"))
                if part
            ).strip()
            if not name:
                name = str(scope.get("marshal_username") or "").strip()
            if name and name not in seen:
                seen.append(name)
        return seen

    async def _create_initial_teams(self, tournament_id: str, teams: List[Dict[str, Any]]):
        for team_data in teams:
            team_name = team_data.get("team_name")
            members = team_data.get("members", [])

            if not team_name:
                raise Error("team_name is required for each team", 400)

            if not members or not isinstance(members, list):
                raise Error("members list is required for each team", 400)

        teams_data = [
            {
                "tournament_id": tournament_id,
                "team_name": team_data.get("team_name"),
                "status": "active",
            }
            for team_data in teams
        ]

        teams_result = await self.repository.create_data("tournament_teams", teams_data)
        created_teams = teams_result if isinstance(teams_result, list) else [teams_result]
        team_ids = [team.get("id") for team in created_teams if team.get("id")]

        if len(team_ids) != len(teams):
            raise Error("Failed to create some teams", 500)

        all_members_data = []
        for team_idx, team_data in enumerate(teams):
            team_id = team_ids[team_idx]
            members = team_data.get("members", [])

            for member in members:
                if isinstance(member, dict):
                    account_id = member.get("account_id")
                    role = member.get("role", "member")
                else:
                    account_id = member
                    role = "member"

                all_members_data.append(
                    {
                        "team_id": team_id,
                        "account_id": account_id,
                        "role": role,
                    }
                )

        if all_members_data:
            await self.repository.create_data("tournament_team_members", all_members_data)

    # ------------------------------------------------------------------
    # Entry fees: members and non-members can be charged differently.
    # NULL member / non-member fee falls back to the single entry_fee.
    # ------------------------------------------------------------------
    @staticmethod
    def _money(value: Any) -> Optional[Decimal]:
        if value is None or value == "":
            return None
        try:
            return Decimal(str(value))
        except Exception:
            return None

    @classmethod
    def entry_fee_for(cls, tournament: Dict[str, Any], is_member: bool) -> Decimal:
        """The entry fee this tournament charges a member / non-member."""
        tiered = cls._money(
            (tournament or {}).get(
                "entry_fee_member" if is_member else "entry_fee_non_member"
            )
        )
        if tiered is not None:
            return tiered
        return cls._money((tournament or {}).get("entry_fee")) or Decimal("0.00")

    async def is_member_for_tournament(
        self, account_id: str, tournament: Dict[str, Any]
    ) -> bool:
        """Member pricing is decided by membership on the tournament's start
        date (shared rule in membership/active.py)."""
        return bool(
            await self.repository.account_has_active_membership(
                account_id, on_date=(tournament or {}).get("start_date")
            )
        )

    async def get_entry_fee_quote(
        self, tournament: Dict[str, Any], account_id: Optional[str]
    ) -> Dict[str, Any]:
        """What this account would pay to enter, for detail / join screens."""
        is_member = False
        if account_id:
            try:
                is_member = await self.is_member_for_tournament(account_id, tournament)
            except Exception:
                is_member = False
        fee = self.entry_fee_for(tournament, is_member)
        return {
            "your_entry_fee": float(fee),
            "your_fee_tier": "member" if is_member else "non_member",
            "is_member_pricing": is_member,
        }

    # ------------------------------------------------------------------
    # Handicaps are frozen at registration: the index snapshot plus the
    # playing handicap (index x handicap_allowance %) that net scoring uses.
    # ------------------------------------------------------------------
    @staticmethod
    def handicap_allowance_percent(tournament: Optional[Dict[str, Any]]) -> float:
        raw = (tournament or {}).get("handicap_allowance")
        try:
            value = float(raw) if raw not in (None, "") else 100.0
        except (TypeError, ValueError):
            value = 100.0
        return value if value >= 0 else 100.0

    @classmethod
    def playing_handicap_for(
        cls, handicap_index: Any, tournament: Optional[Dict[str, Any]]
    ) -> Optional[int]:
        if handicap_index in (None, ""):
            return None
        try:
            index = float(handicap_index)
        except (TypeError, ValueError):
            return None
        return round_half_away_from_zero(
            index * cls.handicap_allowance_percent(tournament) / 100
        )

    async def _current_handicap_index(self, account_id: str) -> Optional[float]:
        try:
            golfer_res = await self.repository.get_data(
                "golfers", filters={"account_id": account_id}
            )
        except Exception:
            return None
        rows = golfer_res.get("data") if isinstance(golfer_res, dict) else None
        golfer = rows[0] if isinstance(rows, list) and rows else None
        if not isinstance(golfer, dict) or golfer.get("handicap") in (None, ""):
            return None
        try:
            return float(golfer["handicap"])
        except (TypeError, ValueError):
            return None

    async def _freeze_handicap(
        self,
        tournament: Optional[Dict[str, Any]],
        account_id: str,
        validated_handicap: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Registration columns that freeze the player's handicap."""
        index = validated_handicap
        if index is None:
            index = await self._current_handicap_index(account_id)
        if index is None:
            return {}
        cfg = await self.get_handicap_config((tournament or {}).get("id")) if (tournament or {}).get("id") else {}
        playing = self._day_handicap_for(index, tournament, cfg)
        if playing is None:
            playing = self._formula_handicap(index, tournament, cfg)
        return {
            "handicap_at_registration": index,
            "playing_handicap": playing,
        }

    async def register_for_tournament(
        self,
        tournament_id: str,
        account_id: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if data is None:
            data = {}

        tournament_res = await self.repository.get_data("tournaments", filters={"id": tournament_id, "is_active": True})
        
        tournament = None
        if tournament_res:
            if isinstance(tournament_res, dict) and "data" in tournament_res:
                if tournament_res["data"]:
                    tournament = tournament_res["data"][0]
            elif isinstance(tournament_res, list) and tournament_res:
                tournament = tournament_res[0]
            elif isinstance(tournament_res, dict):
                tournament = tournament_res
                
        if not tournament:
            raise Error("Tournament not found or inactive", 404)

        # Draft tournaments aren't published yet -- only an open registration
        # window accepts entries.
        if tournament["status"] != "open_registration":
            raise Error(
                f"Tournament is not accepting registrations. Current status: {tournament['status']}",
                400,
            )

        participation_type = tournament.get("participation_type")
        # Eligibility and pricing use the same question: is this account a
        # member on the tournament's start date (not today)?
        is_member = await self.is_member_for_tournament(account_id, tournament)
        if not self.is_eligible_for_participation(participation_type, is_member):
            raise Error(
                "This tournament is open to "
                + (
                    "members only"
                    if str(participation_type or "").strip().lower()
                    == self.PARTICIPATION_MEMBERS_ONLY
                    else "non-members only"
                ),
                403,
            )

        await self._validate_registration_timing(tournament)
        
        existing = await self.repository.get_existing_registration(tournament_id, account_id)
        if existing:
            status = existing["status"]
            if status == "confirmed":
                raise Error("You are already registered for this tournament", 400)
            if status == "pending":
                raise Error("You already have a pending registration for this tournament", 400)
            # cancelled / waitlisted: registering again re-uses that row (the
            # table is unique on tournament_id + account_id).

        if tournament.get("max_participants"):
             current_count = await self.repository.get_registration_count(tournament_id)
             if current_count >= tournament["max_participants"]:
                 raise Error("Tournament is full", 400)

        handicap = await self._validate_handicap(tournament, account_id)
        frozen_handicap = await self._freeze_handicap(tournament, account_id, handicap)

        is_member_pricing = is_member
        entry_fee = self.entry_fee_for(tournament, is_member_pricing)
        entry_fee_float = float(entry_fee)
        payment_status = "not_required" if entry_fee_float == 0 else "pending"
        initial_status = "pending"

        account_data = await self.repository.get_data("accounts", filters={"id": account_id})
        if not account_data:
            raise Error("Account not found", 404)
        
        # Determine actual account dict
        # (This is defensive, get_data typically returns dict wrapper or item based on enrich logic in base manager,
        # but here we just need email)
        acc = account_data if isinstance(account_data, dict) and "data" not in account_data else account_data.get("data", [{}])[0]
        account_email = acc.get("email")
        
        if not account_email:
             # Try get simple
             # BaseManager.get_data usually returns {"data": [...], "meta": ...} enriched, or dict if single.
             # Actually BaseManager returns Dict with "data".
             # Let's trust BaseManager behavior or refine.
             # If account_data contains "data", grab first.
             if "data" in account_data and account_data["data"]:
                 account_email = account_data["data"][0].get("email")
        
        from src.utils.email_gate import require_verified_email

        account_email = require_verified_email({**acc, "email": account_email})

        registration_role = str(
            data.get("registration_role")
            or data.get("registrationRole")
            or "player"
        ).strip().lower()
        allowed_roles = {"player", "marshal", "official", "spectator"}
        if registration_role not in allowed_roles:
            raise Error(
                f"registration_role must be one of: {', '.join(sorted(allowed_roles))}",
                400,
            )
        registration_roles = self._extract_registration_roles_input(data)

        registration_data = {
            "tournament_id": tournament_id,
            "account_id": account_id,
            "status": initial_status,
            "handicap_at_registration": handicap,
            "payment_status": payment_status,
            "registration_role": registration_role,
            **frozen_handicap,
        }
        if data.get("registration_number"):
            registration_data["registration_number"] = data.get("registration_number")
        registration_metadata = dict(data.get("registration_metadata") or {})
        requested_scopes = data.get("requested_scopes")
        if requested_scopes is not None:
            if not isinstance(requested_scopes, list):
                raise Error("requested_scopes must be an array", 400)
            registration_metadata["requested_scopes"] = requested_scopes
        if registration_metadata:
            registration_data["registration_metadata"] = registration_metadata

        async with self.db.transaction():
            if entry_fee_float > 0:
                return await self._initiate_tournament_payment(
                    tournament_id,
                    account_id,
                    entry_fee_float,
                    account_email,
                    tournament,
                    {**data, "fee_tier": "member" if is_member_pricing else "non_member"},
                )

            # Re-check capacity with the tournament row locked so two
            # concurrent registrations can't both take the last place.
            await self._assert_capacity_locked(tournament_id, tournament)

            if existing:
                created_item = await self._reuse_registration_row(
                    existing, registration_data
                )
            else:
                result = await self.repository.create_data("tournament_registrations", registration_data)
                # Helper to get created ID/Number
                created_item = result if isinstance(result, dict) else result[0]
            registration_id = created_item.get("id")
            registration_number = created_item.get("registration_number")
            if registration_id:
                await self.repository.sync_registration_roles(
                    registration_id=str(registration_id),
                    tournament_id=str(tournament_id),
                    account_id=str(account_id),
                    roles=self._resolve_registration_roles(
                        primary_role=registration_role,
                        secondary_roles=registration_roles,
                    ),
                )

            if not registration_number and registration_id:
                # Re-fetch if needed (db trigger might set it)
                 reg_res = await self.repository.get_existing_registration(tournament_id, account_id) # effectively by ID logic if we had it exposed
                 # Actually simpler to rely on what we have or query by ID directly
                 # BaseManager works by ID too filters={"id": ...}
                 reg_data = await self.repository.get_data("tournament_registrations", filters={"id": registration_id})
                 if reg_data and "data" in reg_data and reg_data["data"]:
                     registration_number = reg_data["data"][0].get("registration_number")

            await self._send_registration_notification(
                account_id, tournament, registration_number, "success"
            )
            
            response_data = created_item

        await self._push_dashboard_refresh(["tournaments", "overview"])
        return response_data

    async def _locked_capacity_state(
        self, tournament_id: str, tournament: Dict[str, Any]
    ) -> Tuple[Optional[int], int]:
        """
        Lock the tournament row (SELECT ... FOR UPDATE, so must run inside a
        transaction) and return (max_participants, current registrations).
        Registrations racing for the last place serialize on that lock.
        """
        locked = await self.repository.lock_tournament_for_registration(
            str(tournament_id)
        )
        max_participants = (
            (locked or {}).get("max_participants")
            if locked is not None
            else tournament.get("max_participants")
        )
        if not max_participants:
            return None, 0
        current_count = await self.repository.get_registration_count(
            str(tournament_id)
        )
        return int(max_participants), int(current_count or 0)

    async def _assert_capacity_locked(
        self, tournament_id: str, tournament: Dict[str, Any]
    ) -> None:
        max_participants, current_count = await self._locked_capacity_state(
            tournament_id, tournament
        )
        if max_participants and current_count >= max_participants:
            raise Error("Tournament is full", 400)

    async def _reuse_registration_row(
        self, existing: Dict[str, Any], updates: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Re-open a cancelled / waitlisted registration by updating its row
        rather than inserting a second one for the same account.
        """
        row_updates = {
            k: v
            for k, v in updates.items()
            if k not in {"tournament_id", "account_id", "registration_number"}
        }
        row_updates["cancelled_at"] = None
        row_updates["cancellation_reason"] = None
        row_updates["registered_at"] = datetime.now(timezone.utc)
        await self.repository.update_data(
            "tournament_registrations", existing["id"], row_updates
        )
        refreshed = await self.repository.get_data(
            "tournament_registrations", filters={"id": existing["id"]}
        )
        if isinstance(refreshed, dict) and refreshed.get("data"):
            return refreshed["data"][0]
        return {**existing, **row_updates}

    async def _validate_registration_timing(self, tournament):
        now = datetime.now(timezone.utc)
        if tournament.get("registration_start_date"):
            reg_start = tournament["registration_start_date"]
            if isinstance(reg_start, str):
                reg_start = parse_datetime(reg_start)
            if reg_start.tzinfo is None:
                reg_start = reg_start.replace(tzinfo=timezone.utc)
            if now < reg_start:
                raise Error("Registration has not started yet", 400)

        if tournament.get("registration_end_date"):
            reg_end = tournament["registration_end_date"]
            if isinstance(reg_end, str):
                reg_end = parse_datetime(reg_end)
            if reg_end.tzinfo is None:
                reg_end = reg_end.replace(tzinfo=timezone.utc)
            if now > reg_end:
                raise Error("Registration has ended", 400)

    async def _validate_handicap(self, tournament, account_id):
        handicap = None
        if tournament.get("handicap_required"):
            golfer_res = await self.repository.get_data("golfers", filters={"account_id": account_id})
            golfer = golfer_res.get("data", [])[0] if golfer_res and golfer_res.get("data") else None
            
            if not golfer or not golfer.get("handicap"):
                raise Error("Handicap is required for this tournament. Please update your profile.", 400)

            handicap = float(golfer["handicap"])
            if tournament.get("min_handicap") and handicap < float(tournament["min_handicap"]):
                raise Error(f"Your handicap ({handicap}) is below the minimum required ({tournament['min_handicap']})", 400)
            if tournament.get("max_handicap") and handicap > float(tournament["max_handicap"]):
                raise Error(f"Your handicap ({handicap}) exceeds the maximum allowed ({tournament['max_handicap']})", 400)
        return handicap

    async def _initiate_tournament_payment(self, tournament_id, account_id, amount, email, tournament, data):
        provider = str(data.get("provider") or "paystack").strip().lower()
        payment_metadata = {
            "tournament_id": tournament_id,
            "account_id": account_id,
            "registration_type": "tournament",
            "provider": provider,
        }
        if data.get("fee_tier"):
            payment_metadata["fee_tier"] = data["fee_tier"]
        
        # Payment Type lookup
        payment_type_res = await self.repository.get_data("payment_types", filters={"code": "tournament"}, enrich=False)
        payment_type_id = None
        if payment_type_res and "data" in payment_type_res and payment_type_res["data"]:
            payment_type_id = payment_type_res["data"][0]["id"]
            
        if provider == "apple_iap":
            payment_init = await self.payment_service.create_external_payment(
                amount=amount,
                email=email,
                currency=tournament.get("currency", "NGN"),
                gateway_name="apple_iap",
                method="apple_iap",
                metadata=payment_metadata,
                payment_type_id=payment_type_id,
                account_allocations=data.get("account_allocations"),
            )
        else:
            payment_init = await self.payment_service.initialize_payment(
                amount=amount,
                email=email,
                currency=tournament.get("currency", "NGN"),
                gateway_name="paystack",
                metadata=payment_metadata,
                callback_url=data.get("callback_url"),
                payment_type_id=payment_type_id,
                account_allocations=data.get("account_allocations"),
            )
        return {
            "payment_id": payment_init["payment_id"],
            "payment_reference": payment_init["payment_reference"],
            "authorization_url": payment_init.get("authorization_url"),
            "access_code": payment_init.get("access_code"),
            "amount": payment_init["amount"],
            "currency": payment_init["currency"],
            "status": payment_init["status"],
            "provider": provider,
        }
        
    async def _send_registration_notification(self, account_id, tournament, number, status_type):
        try:
            msg = f"You have successfully registered for {tournament.get('name')}"
            if status_type == "pending_payment_conf":
                msg = f"Your payment for {tournament.get('name')} has been confirmed. Registration is pending admin approval."
                
            await self.notification_service.publish_user_notification(
                user_id=account_id,
                notification_type="tournament_registration",
                title="Tournament Registration",
                message=msg,
                data={
                    "tournament_id": tournament.get("id"),
                    "tournament_name": tournament.get("name"),
                    "registration_number": number,
                },
                action_url=f"/tournaments/{tournament.get('id')}",
                send_email=True,
                idempotency_key=f"tournament_registration:{tournament.get('id')}:{number}",
            )
        except Exception as e:
            logger.error(f"Failed to send tournament registration notification: {e}")

    async def confirm_tournament_payment(
        self,
        payment_reference: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        payment_ver = await self.payment_service.verify_payment(
            payment_reference,
            provider=provider,
            receipt_data=receipt_data,
            expected_bundle_id=expected_bundle_id,
            expected_product_id=expected_product_id,
        )
        
        # Extract metadata
        # Assuming payment_ver has metadata or need to fetch DB payment
        # The manager fetched generic payment first.
        payment_res = await self.repository.get_data("payments", filters={"reference": payment_reference})
        if not payment_res or not payment_res.get("data"):
            raise Error("Payment not found", 404)
        
        payment_data = payment_res["data"][0]
        meta = payment_data.get("metadata", {})
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except:
                meta = {}
        
        tournament_id = meta.get("tournament_id") or meta.get("tournamentId")
        account_id = meta.get("account_id") or meta.get("accountId")
        
        if not tournament_id or not account_id:
            raise Error("Payment metadata missing tournament or account information", 400)
            
        payment_id = str(payment_data["id"])

        # Check existing (fast path; re-checked under the lock below).
        existing = await self.repository.get_existing_registration(tournament_id, account_id)
        if existing and str(existing.get("payment_id") or "") == payment_id:
            return {
                "payment": payment_ver,
                "registration": existing,
                "message": "Payment already confirmed for this registration",
                "idempotent": True,
            }
        if existing and existing["status"] in ["confirmed", "pending"]:
            # A second payment for an entry that is already held (double
            # checkout): refunded to the payer's wallet, staff told.
            return await self._refund_duplicate_entry_payment(
                payment_id, str(account_id), str(tournament_id), existing, payment_ver
            )

        if payment_ver.get("status") not in ["completed", "success"]:
            return {
                "payment": payment_ver,
                "message": "Payment verification failed or incomplete",
            }
            
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
            
        handicap = await self._validate_handicap(tournament, account_id)
        frozen_handicap = await self._freeze_handicap(tournament, account_id, handicap)

        result = await self._record_paid_registration(
            tournament_id, account_id, payment_id, payment_ver, tournament,
            handicap, frozen_handicap,
        )
        duplicate_of = result.get("_duplicate_of")
        if duplicate_of is not None:
            # Refunded after the lock is released (the wallet refund is
            # idempotent and runs in its own savepoint).
            return await self._refund_duplicate_entry_payment(
                payment_id, str(account_id), str(tournament_id), duplicate_of, payment_ver
            )
        return result

    async def _refund_duplicate_entry_payment(
        self,
        payment_id: str,
        account_id: str,
        tournament_id: str,
        existing: Dict[str, Any],
        payment_ver: Dict[str, Any],
    ) -> Dict[str, Any]:
        """A paid confirmation for an entry the golfer already holds (a
        double checkout): the second payment is refunded to the payer's
        wallet and staff are told -- same pattern as duplicate membership
        payments. A payment that hasn't settled has nothing to refund."""
        message = "You are already registered for this tournament"
        if str((payment_ver or {}).get("status") or "").lower() not in {"completed", "success"}:
            return {"payment": payment_ver, "registration": existing, "message": message}
        refund: Optional[Dict[str, Any]] = None
        try:
            refund = await self.payment_service.refund_payment_to_wallet(
                str(payment_id),
                str(account_id),
                reason="Duplicate tournament entry payment: already registered",
                context={
                    "tournament_id": str(tournament_id),
                    "registration_id": str(existing.get("id") or ""),
                    "refund_trigger": "duplicate_tournament_payment",
                },
            )
        except Exception as exc:
            logger.error(
                f"Wallet refund of duplicate tournament payment {payment_id} failed: {exc}"
            )
            await self.payment_service._notify_staff(
                notification_type="tournament_duplicate_refund_failed",
                title="Duplicate tournament payment needs a refund",
                message=(
                    "A second entry payment arrived for a golfer already registered for "
                    f"this tournament, and the automatic wallet refund failed: {exc}. "
                    f"Payment {payment_id}."
                ),
                data={"payment_id": str(payment_id), "tournament_id": str(tournament_id),
                      "account_id": str(account_id)},
                idempotency_key=f"tournament_duplicate_refund_failed:{payment_id}",
            )
            return {
                "payment": payment_ver,
                "registration": existing,
                "status": "refund_pending",
                "reason": "duplicate_tournament_payment",
                "message": (
                    f"{message}. Your extra payment will be refunded by the club."
                ),
            }

        amount = float(refund.get("refund_amount") or 0)
        if not refund.get("already_refunded"):
            try:
                await self.notification_service.publish_user_notification(
                    user_id=str(account_id),
                    notification_type="tournament_payment_refunded",
                    title="Duplicate tournament payment refunded",
                    message=(
                        "You were already registered for this tournament, so your extra "
                        f"payment of ₦{amount:,.2f} has been refunded to your wallet."
                    ),
                    data={
                        "payment_id": str(payment_id),
                        "tournament_id": str(tournament_id),
                        "refund_amount": amount,
                        "refund_method": "wallet",
                        "wallet_balance": refund.get("wallet_balance"),
                    },
                    action_url=f"/tournaments/{tournament_id}",
                    send_email=True,
                    idempotency_key=f"tournament_payment_refunded:{payment_id}",
                )
            except Exception as exc:
                logger.error(f"Failed to notify payer about duplicate tournament refund {payment_id}: {exc}")
        await self.payment_service._notify_staff(
            notification_type="tournament_duplicate_payment_refunded",
            title="Duplicate tournament payment refunded",
            message=(
                "A second entry payment for a golfer already registered for this "
                f"tournament was refunded to their wallet (₦{amount:,.2f}). Payment {payment_id}."
            ),
            data={"payment_id": str(payment_id), "tournament_id": str(tournament_id),
                  "account_id": str(account_id), "refund_amount": amount},
            idempotency_key=f"tournament_duplicate_payment_refunded:{payment_id}",
        )
        return {
            "payment": payment_ver,
            "registration": existing,
            "status": "refunded",
            "reason": "duplicate_tournament_payment",
            "refund": refund,
            "message": (
                f"{message}. This payment has been refunded to your wallet."
            ),
        }

    async def _record_paid_registration(
        self,
        tournament_id,
        account_id,
        payment_id: str,
        payment_ver: Dict[str, Any],
        tournament: Dict[str, Any],
        handicap,
        frozen_handicap: Dict[str, Any],
    ) -> Dict[str, Any]:
        async with self.db.transaction():
             # Lock the tournament: serializes concurrent confirmations (a
             # double-submitted confirm, or two players paying for the last
             # place) so capacity and idempotency are checked atomically
             # with the write.
             max_participants, current_count = await self._locked_capacity_state(
                 str(tournament_id), tournament
             )
             existing = await self.repository.get_existing_registration(tournament_id, account_id)
             if existing and str(existing.get("payment_id") or "") == payment_id:
                 return {
                     "payment": payment_ver,
                     "registration": existing,
                     "message": "Payment already confirmed for this registration",
                     "idempotent": True,
                 }
             if existing and existing["status"] in ["confirmed", "pending"]:
                 # Lost a race with another confirmation: refunded by the
                 # caller once this lock is released.
                 return {"_duplicate_of": dict(existing)}

             is_full = bool(max_participants) and current_count >= int(max_participants)
             reg_status = "waitlisted" if is_full else "pending"
             reg_data = {
                 "tournament_id": tournament_id,
                 "account_id": account_id,
                 "status": reg_status,
                 "handicap_at_registration": handicap,
                 "payment_id": payment_id,
                 "payment_status": "paid",
                 **frozen_handicap,
             }
             if existing:
                 created_item = await self._reuse_registration_row(existing, reg_data)
             else:
                 res = await self.repository.create_data("tournament_registrations", reg_data)
                 created_item = res if isinstance(res, dict) else res[0]
             if created_item.get("id"):
                 await self.repository.sync_registration_roles(
                     registration_id=str(created_item["id"]),
                     tournament_id=str(tournament_id),
                     account_id=str(account_id),
                     roles=["player"],
                 )
             
             reg_num = created_item.get("registration_number")

             if is_full:
                 logger.warning(
                     "Paid tournament registration waitlisted: tournament %s is full "
                     "(payment %s, account %s)",
                     tournament_id,
                     payment_id,
                     account_id,
                 )
             else:
                 await self._send_registration_notification(account_id, tournament, reg_num, "pending_payment_conf")
             
             await self._push_dashboard_refresh(["tournaments", "overview"])

             if is_full:
                 return {
                     "payment": payment_ver,
                     "registration": created_item,
                     "message": "Payment received, but the tournament filled up before it was confirmed. You've been placed on the waitlist. If a place doesn't open up by the time registration closes, your entry fee is refunded to your TYB wallet automatically.",
                 }
             return {
                 "payment": payment_ver,
                 "registration": created_item,
                 "message": "Payment confirmed successfully. Registration is pending admin approval."
             }

    WAITLIST_REFUND_JOB = "tournament_waitlist_refund"
    WAITLIST_REFUND_REASON = (
        "The tournament filled up and no place opened before registration "
        "closed; entry fee refunded to wallet"
    )

    async def refund_unplaced_waitlist(
        self, now: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Deadline job: once a tournament's registration has closed, every paid
        entry still on the waitlist never got a place -- refund its entry fee
        to the golfer's TYB wallet, cancel the registration and tell them.

        Safe to run from every worker: each entry is claimed once in
        scheduled_job_runs (claim released again if the refund fails, so the
        next sweep retries), and the wallet refund itself is idempotent per
        payment.
        """
        from src.modules.membership.active import claim_once

        now = now or datetime.now(timezone.utc)
        entries = await self.repository.get_unplaced_paid_waitlist(now)
        refunded: List[str] = []
        failed: List[str] = []
        touched_tournaments: set = set()
        for entry in entries:
            registration_id = str(entry["registration_id"])
            payment_id = str(entry["payment_id"])
            run_key = f"{registration_id}:{payment_id}"
            if not await claim_once(self.db, self.WAITLIST_REFUND_JOB, run_key):
                continue
            try:
                # Lock the row and re-check it is STILL a paid waitlist entry,
                # then refund and mark it in the same transaction: an admin
                # confirming the entry meanwhile either wins (no refund) or
                # waits and then sees it refunded/cancelled.
                async with self.db.transaction():
                    locked = await self.repository.lock_waitlisted_paid_registration(
                        registration_id
                    )
                    if locked and str(locked.get("payment_id")) != payment_id:
                        locked = None  # paid again with another payment
                    if locked:
                        refund = await self.payment_service.refund_payment_to_wallet(
                            payment_id=payment_id,
                            account_id=str(entry["account_id"]),
                            reason=self.WAITLIST_REFUND_REASON,
                            context={
                                "tournament_id": str(entry["tournament_id"]),
                                "registration_id": registration_id,
                                "refund_trigger": "tournament_waitlist_deadline",
                            },
                        )
                        await self.repository.mark_waitlist_refunded(
                            registration_id, self.WAITLIST_REFUND_REASON
                        )
                if not locked:
                    logger.info(
                        "Waitlist entry %s was placed/changed before its refund; skipped",
                        registration_id,
                    )
                    continue
            except Exception as exc:
                logger.error(
                    "Waitlist refund failed for registration %s (payment %s): %s",
                    registration_id,
                    payment_id,
                    exc,
                )
                failed.append(registration_id)
                try:
                    await self.db.commit(
                        "DELETE FROM scheduled_job_runs WHERE job_name = $1 AND run_key = $2",
                        (self.WAITLIST_REFUND_JOB, run_key),
                    )
                except Exception:
                    logger.error("Could not release waitlist refund claim %s", run_key)
                continue

            refunded.append(registration_id)
            touched_tournaments.add(str(entry["tournament_id"]))
            amount = float((refund or {}).get("refund_amount") or 0)
            currency = entry.get("currency") or "NGN"
            name = entry.get("tournament_name") or "the tournament"
            try:
                await self.notification_service.publish_user_notification(
                    user_id=str(entry["account_id"]),
                    notification_type="tournament_waitlist_refund",
                    title="Tournament entry refunded",
                    message=(
                        f"{name} filled up and no place opened before registration "
                        f"closed. Your entry fee of {currency} {amount:,.2f} has been "
                        "refunded to your TYB wallet."
                    ),
                    data={
                        "tournament_id": str(entry["tournament_id"]),
                        "registration_id": registration_id,
                        "payment_id": payment_id,
                        "refund_amount": amount,
                    },
                    action_url="/wallet",
                    send_email=True,
                    idempotency_key=f"tournament_waitlist_refund:{registration_id}:{payment_id}",
                )
            except Exception as exc:
                logger.error(f"Waitlist refund notification failed: {exc}")

        if touched_tournaments:
            await self._push_dashboard_refresh(["tournaments", "overview", "payments"])
        return {"refunded": refunded, "failed": failed, "checked": len(entries)}

    async def _get_registration_or_404(self, registration_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT * FROM tournament_registrations WHERE id = $1 LIMIT 1",
            (registration_id,),
        )
        if not rows:
            raise Error("Registration not found", 404)
        return dict(rows[0])

    async def remove_registration(
        self, registration_id: str, force: bool = False
    ) -> Dict[str, Any]:
        """Deletes the registration (not a cancellation). Someone who already has
        scores on the board is only removed when the caller says `force`."""
        reg = await self._get_registration_or_404(registration_id)
        tournament_id = str(reg["tournament_id"])
        account_id = str(reg["account_id"])
        if not force and await self.repository.account_has_tournament_scores(
            tournament_id, account_id
        ):
            raise Error(
                "This person already has recorded scores. Remove them anyway to delete those scores from the leaderboard.",
                409,
            )
        if force:
            await self.db.commit(
                """
                DELETE FROM round_scores
                WHERE account_id = $2
                  AND round_id IN (SELECT round_id FROM tournament_rounds WHERE tournament_id = $1)
                """,
                (tournament_id, account_id),
            )
        await self.repository.delete_registration_cascade(
            tournament_id, account_id, registration_id
        )
        await self.publish_tournament_scoreboard(tournament_id)
        return {"id": registration_id, "tournament_id": tournament_id, "removed": True}

    # ------------------------------------------------------------------
    # Handicap chart: the club's index -> course handicap table. Stored in the
    # settings table (entity_type "tournament") so it needs no migration, and
    # every switch is an admin setting so the day handicap stays flexible.
    # ------------------------------------------------------------------
    HANDICAP_CONFIG_KEY = "handicap_config"

    async def _load_handicap_setting(self, tournament_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            """
            SELECT setting_value FROM settings
            WHERE entity_type = 'tournament' AND entity_id = $1::uuid AND setting_key = $2
            LIMIT 1
            """,
            (str(tournament_id), self.HANDICAP_CONFIG_KEY),
        )
        value = rows[0].get("setting_value") if rows else None
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                value = None
        return value if isinstance(value, dict) else {}

    # Every handicap behaviour is a switch in the tournament's config; a new
    # one is just another entry here (key -> default).
    HANDICAP_SWITCHES: Dict[str, bool] = {
        "use_chart": False,           # day handicap from the club chart (slope and rating) instead of index x allowance
        "apply_allowance": True,      # multiply by the tournament's handicap allowance %
        "show_on_scoreboard": False,  # HCP tag in front of each player's name
        "show_gross_net": True,       # Gross / Net columns and the view toggle on the admin scoreboard
        "sort_by_holes_first": False, # scoreboard ranks the most holes completed first, then the best score
    }

    async def get_handicap_config(self, tournament_id: Any) -> Dict[str, Any]:
        """The switches (with defaults) plus the chart's rows ({"35.5": 33, ...})."""
        stored = await self._load_handicap_setting(str(tournament_id))
        chart = stored.get("chart") if isinstance(stored.get("chart"), dict) else None
        cfg: Dict[str, Any] = {
            key: bool(stored.get(key, default)) for key, default in self.HANDICAP_SWITCHES.items()
        }
        cfg["use_chart"] = cfg["use_chart"] and bool(chart and chart.get("rows"))
        cfg["chart"] = chart
        return cfg

    async def _save_handicap_config(self, tournament_id: str, stored: Dict[str, Any]) -> None:
        await self.db.commit(
            """
            INSERT INTO settings (entity_type, entity_id, category, setting_key, setting_value)
            VALUES ('tournament', $1::uuid, 'handicap', $2, $3::jsonb)
            ON CONFLICT (entity_type, entity_id, setting_key)
            DO UPDATE SET setting_value = EXCLUDED.setting_value, updated_at = CURRENT_TIMESTAMP
            """,
            (str(tournament_id), self.HANDICAP_CONFIG_KEY, json.dumps(stored)),
        )

    @staticmethod
    def _chart_key(index: Any) -> str:
        return f"{round(float(index), 1):.1f}"

    def _day_handicap_for(
        self, index: Any, tournament: Optional[Dict[str, Any]], cfg: Dict[str, Any]
    ) -> Optional[int]:
        """Chart lookup when the chart switch is on; None means "use the formula"."""
        if index in (None, "") or not cfg.get("use_chart"):
            return None
        rows = (cfg.get("chart") or {}).get("rows") or {}
        try:
            value = rows.get(self._chart_key(index))
        except (TypeError, ValueError):
            return None
        if value is None:
            return None
        # Course handicap from the chart, then the competition's allowance when that switch is on.
        if not cfg.get("apply_allowance", True):
            return int(value)
        allowance = self.handicap_allowance_percent(tournament)
        return round_half_away_from_zero(int(value) * allowance / 100)

    def _formula_handicap(
        self, index: Any, tournament: Optional[Dict[str, Any]], cfg: Dict[str, Any]
    ) -> Optional[int]:
        """Plain index, scaled by the allowance only when that switch is on."""
        if index in (None, ""):
            return None
        if cfg.get("apply_allowance", True):
            return self.playing_handicap_for(index, tournament)
        try:
            return round_half_away_from_zero(float(index))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def parse_handicap_chart(content: bytes, filename: str) -> Dict[str, Any]:
        """Reads the club chart (PDF as printed by HandicapMaster, or a CSV of
        index,course_handicap). A leading + is a plus handicap, stored negative."""
        import re

        text = ""
        name = (filename or "").lower()
        if name.endswith(".csv") or content[:4] != b"%PDF":
            text = content.decode("utf-8", errors="ignore").replace(",", " ")
        else:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(content)) as pdf:
                text = "\n".join((page.extract_text() or "") for page in pdf.pages)

        def signed(token: str) -> float:
            return -abs(float(token[1:])) if token.startswith("+") else float(token)

        rows: Dict[str, int] = {}
        for idx, ch in re.findall(r"(?<![\w.])([+-]?\d{1,2}\.\d)\s+([+-]?\d{1,2})(?![\d.])", text):
            key = f"{round(signed(idx), 1):.1f}"
            rows.setdefault(key, int(signed(ch)))
        if len(rows) < 100:
            raise Error("Could not read a handicap chart from that file.", 400)

        def meta(label: str) -> Optional[float]:
            m = re.search(label + r"[^\d]{0,12}(\d+(?:\.\d+)?)", text, re.I)
            return float(m.group(1)) if m else None

        return {
            "rows": rows,
            "course_rating": meta("Course Rating"),
            "slope_rating": meta("Slope Rating"),
            "course_par": meta("Course Par"),
            "entries": len(rows),
        }

    async def apply_handicap_settings(self, tournament_id: str) -> Dict[str, int]:
        """Sets every player's day handicap from the current switches. Hand-set
        values and players with no index are left exactly as they are."""
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        cfg = await self.get_handicap_config(tournament_id)
        regs = await self.db.select(
            """
            SELECT id, handicap_at_registration, playing_handicap, registration_metadata
            FROM tournament_registrations
            WHERE tournament_id = $1 AND status <> 'cancelled'
              AND (registration_role = 'player' OR EXISTS (
                    SELECT 1 FROM tournament_registration_roles r
                    WHERE r.registration_id = tournament_registrations.id AND r.is_active AND r.role = 'player'))
            """,
            (tournament_id,),
        )
        summary = {"updated": 0, "unchanged": 0, "no_index": 0, "manual": 0, "not_in_chart": 0}
        ids: List[str] = []
        values: List[int] = []
        for r in regs or []:
            meta = r.get("registration_metadata")
            if isinstance(meta, str):
                try:
                    meta = json.loads(meta)
                except ValueError:
                    meta = {}
            if isinstance(meta, dict) and str(meta.get("playing_handicap_manual")).lower() == "true":
                summary["manual"] += 1
                continue
            index = r.get("handicap_at_registration")
            if index is None:
                summary["no_index"] += 1
                continue
            if cfg.get("use_chart"):
                new = self._day_handicap_for(index, tournament, cfg)
                if new is None:
                    summary["not_in_chart"] += 1
                    continue
            else:
                new = self._formula_handicap(index, tournament, cfg)
            if r.get("playing_handicap") == new:
                summary["unchanged"] += 1
                continue
            ids.append(str(r["id"]))
            values.append(int(new))
        if ids:
            await self.db.commit(
                """
                UPDATE tournament_registrations tr SET playing_handicap = v.ph, updated_at = CURRENT_TIMESTAMP
                FROM unnest($1::uuid[], $2::int[]) AS v(id, ph) WHERE tr.id = v.id
                """,
                (ids, values),
            )
            summary["updated"] = len(ids)
        await self.publish_tournament_scoreboard(tournament_id)
        return summary

    async def update_handicap_settings(
        self,
        tournament_id: str,
        switches: Optional[Dict[str, Any]] = None,
        chart: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Saves any of the known switches and/or a new chart, then re-applies day handicaps."""
        stored = await self._load_handicap_setting(tournament_id)
        switches = {k: bool(v) for k, v in (switches or {}).items() if k in self.HANDICAP_SWITCHES and v is not None}
        if chart is not None:
            stored["chart"] = {**chart, "uploaded_at": datetime.now(timezone.utc).isoformat()}
            switches.setdefault("use_chart", True)
            if "show_on_scoreboard" not in stored:
                switches.setdefault("show_on_scoreboard", True)
        if switches.get("use_chart") and not (stored.get("chart") or {}).get("rows"):
            raise Error("Upload the handicap chart before turning it on.", 400)
        stored.update(switches)
        await self._save_handicap_config(tournament_id, stored)
        applied = await self.apply_handicap_settings(tournament_id)
        cfg = await self.get_handicap_config(tournament_id)
        chart_meta = cfg.pop("chart", None) or {}
        return {
            **cfg,
            "chart": {k: v for k, v in chart_meta.items() if k != "rows"} if chart_meta else None,
            "applied": applied,
        }

    REGISTRATION_ROLES = ("player", "marshal", "official", "spectator")

    async def update_registration_roles(
        self, registration_id: str, roles: List[str]
    ) -> Dict[str, Any]:
        wanted = []
        for r in roles or []:
            role = str(r).strip().lower()
            if role not in self.REGISTRATION_ROLES:
                raise Error(
                    f"Invalid role '{role}'. Must be one of: {', '.join(self.REGISTRATION_ROLES)}", 400
                )
            if role not in wanted:
                wanted.append(role)
        if not wanted:
            raise Error("At least one role is required", 400)
        reg = await self._get_registration_or_404(registration_id)
        tournament_id = str(reg["tournament_id"])
        account_id = str(reg["account_id"])
        primary = next((r for r in self.REGISTRATION_ROLES if r in wanted), wanted[0])
        await self.db.commit(
            "UPDATE tournament_registrations SET registration_role = $2, updated_at = CURRENT_TIMESTAMP WHERE id = $1",
            (registration_id, primary),
        )
        await self.repository.sync_registration_roles(
            registration_id=registration_id,
            tournament_id=tournament_id,
            account_id=account_id,
            roles=wanted,
        )
        # Scoring scopes only make sense for a scorer.
        if not ({"marshal", "official"} & set(wanted)):
            await self.repository.delete_scorer_permissions_for_registration(registration_id)
        # A new player needs a handicap frozen for net scoring.
        if "player" in wanted and reg.get("playing_handicap") is None:
            tournament = await self.repository.get_tournament_details(tournament_id)
            frozen = await self._freeze_handicap(tournament, account_id)
            if frozen:
                await self.db.commit(
                    """
                    UPDATE tournament_registrations
                    SET handicap_at_registration = $2, playing_handicap = $3
                    WHERE id = $1
                    """,
                    (registration_id, frozen["handicap_at_registration"], frozen["playing_handicap"]),
                )
        await self.publish_tournament_scoreboard(tournament_id)
        return {"id": registration_id, "registration_role": primary, "roles": wanted}

    async def admin_update_registration_details(
        self, registration_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Edit a player's details from the admin registrations table: name,
        handicap index, playing handicap, and draw tee time / group position.
        Every field is optional; only the ones supplied are changed."""
        import json as _json
        reg = await self._get_registration_or_404(registration_id)
        tournament_id = str(reg["tournament_id"])
        account_id = str(reg["account_id"])

        if data.get("first_name") is not None or data.get("last_name") is not None:
            await self.db.commit(
                "UPDATE accounts SET first_name = COALESCE($1, first_name), "
                "last_name = COALESCE($2, last_name), updated_at = now() WHERE id = $3",
                (
                    (str(data["first_name"]).strip() if data.get("first_name") is not None else None),
                    (str(data.get("last_name") or "").strip() if data.get("last_name") is not None else None),
                    account_id,
                ),
            )

        reg_sets: List[str] = []
        reg_params: List[Any] = []

        if data.get("handicap_index") not in (None, ""):
            try:
                idx = float(data["handicap_index"])
            except (TypeError, ValueError):
                raise Error("handicap_index must be a number", 400)
            await self.db.commit(
                "INSERT INTO golfers (account_id, handicap, handicap_source) VALUES ($1, $2, 'staff') "
                "ON CONFLICT (account_id) DO UPDATE SET handicap = $2, handicap_source = 'staff', updated_at = now()",
                (account_id, idx),
            )
            reg_sets.append(f"handicap_at_registration = ${len(reg_params) + 1}")
            reg_params.append(idx)

        meta_patch: Dict[str, Any] = {}
        if "playing_handicap" in data and data.get("playing_handicap") not in (None, ""):
            try:
                ph = int(round(float(data["playing_handicap"])))
            except (TypeError, ValueError):
                raise Error("playing_handicap must be a number", 400)
            reg_sets.append(f"playing_handicap = ${len(reg_params) + 1}")
            reg_params.append(ph)
            meta_patch["playing_handicap_manual"] = "true"
        if "tee_time" in data:
            meta_patch["tee_time"] = data.get("tee_time")
        if data.get("position") not in (None, ""):
            try:
                meta_patch["position"] = int(data["position"])
            except (TypeError, ValueError):
                raise Error("position must be a number", 400)
        if "entry_status" in data:
            status_val = str(data.get("entry_status") or "").strip().lower()
            if status_val in ("dq", "nr"):
                meta_patch["entry_status"] = status_val
            elif status_val in ("", "active", "clear"):
                meta_patch["entry_status"] = None
            else:
                raise Error("entry_status must be 'dq', 'nr', or empty to clear", 400)

        if meta_patch:
            reg_sets.append(
                f"registration_metadata = COALESCE(registration_metadata, '{{}}'::jsonb) || ${len(reg_params) + 1}::jsonb"
            )
            reg_params.append(_json.dumps(meta_patch))

        if reg_sets:
            reg_params.append(registration_id)
            await self.db.commit(
                f"UPDATE tournament_registrations SET {', '.join(reg_sets)}, updated_at = now() "
                f"WHERE id = ${len(reg_params)}",
                tuple(reg_params),
            )

        try:
            await self.publish_tournament_scoreboard(tournament_id)
        except Exception as exc:  # pragma: no cover - draft tournaments have no rounds yet
            logger.warning("scoreboard publish after edit failed: %s", exc)
        await self._push_dashboard_refresh(["tournaments", "overview"])
        rows = await self.get_tournament_registrations_detailed(tournament_id)
        return next((r for r in rows if str(r.get("id")) == str(registration_id)), {})

    async def set_registration_playing_handicap(
        self, registration_id: str, playing_handicap: Any
    ) -> Dict[str, Any]:
        """`None` clears the override and goes back to index x allowance."""
        reg = await self._get_registration_or_404(registration_id)
        tournament_id = str(reg["tournament_id"])
        if playing_handicap in (None, ""):
            tournament = await self.repository.get_tournament_details(tournament_id)
            value = self.playing_handicap_for(reg.get("handicap_at_registration"), tournament)
            manual = False
        else:
            try:
                number = float(playing_handicap)
                if not math.isfinite(number):
                    raise ValueError
                # Kept exactly as typed (24.7 stays 24.7), to two decimals.
                value = Decimal(str(round(number, 2)))
            except (TypeError, ValueError, OverflowError, ArithmeticError):
                raise Error("playing_handicap must be a number", 400)
            manual = True
        row = await self.repository.set_registration_playing_handicap(
            registration_id, value, manual
        )
        await self.publish_tournament_scoreboard(tournament_id)
        return {**(row or {}), "playing_handicap_manual": manual}

    async def update_registration_status(
        self,
        registration_id: str,
        status: str,
        cancellation_reason: Optional[str] = None,
        actor_account_id: Optional[str] = None,
        approval_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        valid_statuses = ["pending", "confirmed", "cancelled", "waitlisted"]
        if status not in valid_statuses:
            raise Error(f"Invalid status. Must be one of: {', '.join(valid_statuses)}", 400)
            
        reg_res = await self.repository.get_data(
            "tournament_registrations", filters={"id": registration_id}
        )
        reg = None
        if isinstance(reg_res, dict) and reg_res.get("data"):
            reg = reg_res["data"][0]
        elif isinstance(reg_res, dict) and reg_res.get("id"):
            reg = reg_res
        
        if not reg:
            raise Error("Registration not found", 404)
            
        tournament = await self.repository.get_tournament_details(reg["tournament_id"])
        
        update_data = {"status": status}
        now = datetime.now(timezone.utc)
        if status == "confirmed":
            update_data["confirmed_at"] = now
            if actor_account_id:
                update_data["approved_by"] = actor_account_id
            if approval_note:
                update_data["approval_note"] = approval_note
        elif status == "cancelled":
            update_data["cancelled_at"] = now
            if cancellation_reason:
                update_data["cancellation_reason"] = cancellation_reason
                
        refused_reason = None
        async with self.db.transaction():
            # Re-read under a row lock: the waitlist refund job may have just
            # refunded this entry's fee (it locks the same row).
            current = await self.repository.lock_registration(registration_id)
            if current:
                reg = {**reg, **current}
            if (
                status == "confirmed"
                and str((current or reg).get("payment_status") or "").lower() == "refunded"
            ):
                refused_reason = (
                    "This registration's entry fee has been refunded; it can't be "
                    "confirmed without a new payment. Ask the golfer to register "
                    "and pay again."
                )
            else:
                await self.repository.update_data(
                    "tournament_registrations", registration_id, update_data
                )
        if refused_reason:
            raise Error(refused_reason, 409)

        # Notification
        if tournament:
            await self._send_status_notification(reg["account_id"], status, tournament, cancellation_reason, reg)

        if status == "confirmed":
            await self._sync_confirmed_players_to_existing_rounds(
                tournament_id=str(reg["tournament_id"]),
                registrations=[{**reg, **update_data}],
            )
        elif status == "cancelled":
            await self._remove_registration_from_tournament_rounds(
                tournament_id=str(reg["tournament_id"]),
                account_id=str(reg["account_id"]),
            )
            
        await self._push_dashboard_refresh(["tournaments", "overview"])
        await self._emit_tournament_scoreboard_refresh(str(reg["tournament_id"]))
        
        # Return updated
        updated_res = await self.repository.get_data(
            "tournament_registrations", filters={"id": registration_id}
        )
        if isinstance(updated_res, dict) and updated_res.get("data"):
            return updated_res["data"][0]
        if isinstance(updated_res, dict):
            return updated_res
        return {}

    async def _resolve_scope_hole_limit(self, tournament_id: str) -> int:
        """Upper bound for a valid hole number on this tournament, i.e. its
        holes_per_round. Falls back to 18 when unknown/null."""
        try:
            rows = await self.db.select(
                "SELECT holes_per_round FROM tournaments WHERE id = $1 LIMIT 1",
                (tournament_id,),
            )
            if isinstance(rows, list) and rows:
                value = rows[0].get("holes_per_round")
                if value:
                    return int(value)
        except Exception:
            pass
        return 18

    @staticmethod
    def _normalize_scope_hole_numbers(
        scope: Dict[str, Any], idx: int, max_holes: int
    ) -> List[int]:
        """Validate, dedupe and sort the optional hole restriction on a scope.

        Empty/absent -> [] (all holes). Each hole must be an int in
        1..max_holes; anything else is a 400."""
        raw = scope.get("hole_numbers")
        if raw is None:
            raw = scope.get("holeNumbers")
        if raw is None:
            return []
        if not isinstance(raw, (list, tuple, set)):
            raise Error(
                f"requested_scopes[{idx}].hole_numbers must be a list of integers",
                400,
            )
        holes: set = set()
        for hole in raw:
            if isinstance(hole, bool) or not isinstance(hole, int):
                raise Error(
                    f"requested_scopes[{idx}].hole_numbers must contain integers only",
                    400,
                )
            if hole < 1 or hole > max_holes:
                raise Error(
                    f"requested_scopes[{idx}].hole_numbers contains out-of-range "
                    f"hole {hole} (valid 1..{max_holes})",
                    400,
                )
            holes.add(hole)
        return sorted(holes)

    async def _validate_requested_scopes(
        self, tournament_id: str, requested_scopes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        normalized: List[Dict[str, Any]] = []
        max_holes: Optional[int] = None
        for idx, scope in enumerate(requested_scopes or []):
            if not isinstance(scope, dict):
                raise Error(f"requested_scopes[{idx}] must be an object", 400)
            scope_type = str(
                scope.get("scope_type") or scope.get("scopeType") or ""
            ).strip().lower()
            if scope_type not in {"tournament", "team", "player"}:
                raise Error(
                    f"requested_scopes[{idx}].scope_type must be tournament, team or player",
                    400,
                )
            item: Dict[str, Any] = {"scope_type": scope_type}
            if scope_type == "team":
                team_id = scope.get("team_id") or scope.get("teamId")
                if not team_id:
                    raise Error(f"requested_scopes[{idx}].team_id is required", 400)
                # Use canonical team loader to avoid filter-shape/serializer mismatches.
                teams = await self.repository.get_tournament_teams(tournament_id)
                team_ids = {
                    str(team.get("id"))
                    for team in (teams or [])
                    if isinstance(team, dict) and team.get("id")
                }
                if str(team_id) not in team_ids:
                    raise Error(
                        f"Invalid team_id for scope index {idx} in tournament {tournament_id}",
                        400,
                    )
                item["team_id"] = str(team_id)
            if scope_type == "player":
                player_account_id = scope.get("player_account_id") or scope.get(
                    "playerAccountId"
                )
                if not player_account_id:
                    raise Error(
                        f"requested_scopes[{idx}].player_account_id is required", 400
                    )
                confirmed = await self.repository.get_confirmed_registration_for_account(
                    tournament_id, str(player_account_id)
                )
                if not confirmed:
                    raise Error(
                        f"requested_scopes[{idx}].player_account_id is not confirmed for tournament",
                        400,
                    )
                item["player_account_id"] = str(player_account_id)
            # Orthogonal per-hole restriction. Empty => all holes.
            if scope.get("hole_numbers") is not None or scope.get("holeNumbers") is not None:
                if max_holes is None:
                    max_holes = await self._resolve_scope_hole_limit(tournament_id)
                item["hole_numbers"] = self._normalize_scope_hole_numbers(
                    scope, idx, max_holes
                )
            else:
                item["hole_numbers"] = []
            normalized.append(item)
        return normalized

    async def admin_set_registration_scoring_permissions(
        self,
        registration_id: str,
        scopes: List[Dict[str, Any]],
        approved_by: str,
    ) -> Dict[str, Any]:
        registration = await self.repository.get_tournament_registration_by_id(
            registration_id
        )
        if not registration:
            raise Error("Registration not found", 404)
        if registration.get("status") != "confirmed":
            raise Error("Registration must be confirmed before assigning scoring scopes", 400)
        if not await self._registration_has_any_role(
            registration, {"marshal", "official"}
        ):
            raise Error("Only marshal/official registrations can have scoring scopes", 400)

        tournament_id = str(registration["tournament_id"])
        normalized_scopes = await self._validate_requested_scopes(tournament_id, scopes)
        permissions: List[Dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for scope in normalized_scopes:
            permissions.append(
                {
                    "tournament_id": tournament_id,
                    "registration_id": str(registration["id"]),
                    "account_id": str(registration["account_id"]),
                    "scope_type": scope["scope_type"],
                    "team_id": scope.get("team_id"),
                    "player_account_id": scope.get("player_account_id"),
                    "status": "approved",
                    "is_active": True,
                    "approved_by": approved_by,
                    "approved_at": now,
                }
            )

        async with self.db.transaction():
            await self.repository.revoke_tournament_scorer_permissions_for_registration(
                registration_id, approved_by
            )
            created_rows = await self.repository.create_tournament_scorer_permissions(
                permissions
            )
            # Attach each permission's hole restriction. create_data returns
            # rows in insertion order, so they line up with normalized_scopes.
            for perm_row, scope in zip(created_rows, normalized_scopes):
                hole_numbers = scope.get("hole_numbers") or []
                if hole_numbers and perm_row.get("id"):
                    await self.repository.insert_scorer_permission_holes(
                        str(perm_row["id"]), hole_numbers
                    )

        created = await self.repository.get_tournament_scorer_permissions_for_account(
            tournament_id=tournament_id, account_id=str(registration["account_id"])
        )
        try:
            await self.notification_service.publish_user_notification(
                user_id=str(registration["account_id"]),
                notification_type="tournament_scoring_scope_updated",
                title="Scoring Scope Updated",
                message="Your tournament scoring scope has been approved/updated.",
                data={
                    "tournament_id": tournament_id,
                    "registration_id": str(registration["id"]),
                    "scopes_count": len(created),
                },
                action_url=f"/tournaments/{tournament_id}",
                send_email=False,
                idempotency_key=f"tournament_scope_update:{registration_id}:{int(now.timestamp())}",
            )
        except Exception as exc:
            logger.error("Failed sending scope update notification: %s", exc)
        return {
            "registration_id": str(registration["id"]),
            "account_id": str(registration["account_id"]),
            "scopes": created,
        }

    async def admin_add_participants(
        self,
        tournament_id: str,
        participants: List[Any],
        actor_account_id: str,
        approve: bool = True,
    ) -> List[Dict[str, Any]]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        if not participants:
            raise Error("participants is required", 400)

        async with self.db.transaction():
            result = await self._add_participants_to_tournament(
                tournament_id=tournament_id,
                participants=participants,
                actor_account_id=actor_account_id,
                approve=approve,
            )
            await self._sync_confirmed_players_to_existing_rounds(
                tournament_id=tournament_id,
                registrations=result,
            )
        # Post-commit: notification rows must not join the registration
        # transaction, and a push failure must never undo the adds.
        await self._notify_new_participants(
            tournament_id=tournament_id,
            registrations=result,
            actor_account_id=actor_account_id,
        )
        await self._push_dashboard_refresh(["tournaments", "overview"])
        await self._emit_tournament_scoreboard_refresh(tournament_id)
        return result

    async def notify_registrants_schedule(
        self,
        tournament_id: str,
        actor_account_id: Optional[str] = None,
        send_email: bool = False,
    ) -> Dict[str, Any]:
        """Send each confirmed registrant their schedule: players get their tee-off
        time + tee; marshals get their assigned hole(s). Admin-triggered, so the
        organiser fires it when the draw is final. Best-effort per recipient; a
        single failure never aborts the run. Short idempotency window swallows
        accidental double-clicks while still allowing an intentional re-send."""
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        name = str(tournament.get("name") or "Tournament")
        rows = await self.db.select(
            """
            SELECT r.id, r.account_id, r.registration_role, r.registration_metadata,
                   (SELECT array_agg(h.hole_number ORDER BY h.hole_number)
                      FROM tournament_scorer_permissions sp
                      JOIN tournament_scorer_permission_holes h ON h.permission_id = sp.id
                     WHERE sp.registration_id = r.id AND sp.is_active) AS holes
              FROM tournament_registrations r
             WHERE r.tournament_id = $1 AND r.status = 'confirmed'
            """,
            (str(tournament_id),),
        )
        players_notified = marshals_notified = skipped = 0
        for row in rows or []:
            account_id = str(row.get("account_id") or "")
            if not account_id:
                skipped += 1
                continue
            meta = row.get("registration_metadata") or {}
            if isinstance(meta, str):
                import json as _json
                try:
                    meta = _json.loads(meta)
                except Exception:
                    meta = {}
            role = str(row.get("registration_role") or "player").strip().lower()
            holes = list(row.get("holes") or [])
            try:
                if role in ("marshal", "official"):
                    if not holes:
                        skipped += 1
                        continue
                    hole_label = ", ".join(f"Hole {h}" for h in holes)
                    await self.notification_service.publish_user_notification(
                        user_id=account_id,
                        notification_type="tournament_marshal_duty",
                        title=f"Marshal duty — {name}",
                        message=(
                            f"You're marshalling {hole_label}. Be on station before the "
                            f"first tee-off and record scores for players as they come through."
                        ),
                        data={"tournament_id": str(tournament_id), "holes": holes, "role": role},
                        action_url=f"/tournaments/{tournament_id}",
                        send_push=True,
                        send_email=send_email,
                        idempotency_key=f"marshal_duty:{tournament_id}",
                        idempotency_ttl_seconds=90,
                    )
                    marshals_notified += 1
                else:
                    tee_time = meta.get("tee_time")
                    if not tee_time:
                        skipped += 1
                        continue
                    tee = str(meta.get("tee") or "")
                    tee_label = (
                        "1st Tee" if tee == "1"
                        else "10th Tee (Back 9)" if tee == "10"
                        else "your tee"
                    )
                    await self.notification_service.publish_user_notification(
                        user_id=account_id,
                        notification_type="tournament_tee_time",
                        title=f"Your tee time — {name}",
                        message=(
                            f"You tee off at {tee_time} on the {tee_label}. Report to the "
                            f"starter at least 10 minutes before; 2-stroke penalty for lateness."
                        ),
                        data={
                            "tournament_id": str(tournament_id),
                            "tee": meta.get("tee"),
                            "tee_time": tee_time,
                            "group": meta.get("group"),
                        },
                        action_url=f"/tournaments/{tournament_id}",
                        send_push=True,
                        send_email=send_email,
                        idempotency_key=f"tee_time:{tournament_id}",
                        idempotency_ttl_seconds=90,
                    )
                    players_notified += 1
            except Exception as exc:
                logger.warning(
                    "notify_registrants_schedule failed for %s on %s: %s",
                    account_id, tournament_id, exc,
                )
                skipped += 1
        return {
            "players_notified": players_notified,
            "marshals_notified": marshals_notified,
            "skipped": skipped,
        }

    async def admin_import_participants_from_file(
        self,
        tournament_id: str,
        file: Any,
        actor_account_id: str,
        approve: bool = True,
    ) -> Dict[str, Any]:
        filename = str(getattr(file, "filename", "") or "").strip().lower()
        if not filename:
            raise Error("file is required", 400)

        def _norm_key(key: Any) -> str:
            return (
                str(key or "")
                .strip()
                .lower()
                .replace(" ", "")
                .replace("_", "")
                .replace("-", "")
            )

        def _pick(row: Dict[str, Any], aliases: List[str]) -> Any:
            normalized = {_norm_key(k): v for k, v in (row or {}).items()}
            for alias in aliases:
                value = normalized.get(_norm_key(alias))
                if value is not None and str(value).strip() != "":
                    return value
            return None

        def _to_bool(value: Any, default: bool = False) -> bool:
            if value is None:
                return default
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "y"}

        def _parse_roles(value: Any) -> Optional[List[str]]:
            if value is None:
                return None
            if isinstance(value, list):
                return [str(v).strip() for v in value if str(v).strip()]
            text = str(value).strip()
            if not text:
                return None
            if text.startswith("[") or text.startswith("{"):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, list):
                        return [str(v).strip() for v in parsed if str(v).strip()]
                    if isinstance(parsed, dict):
                        return [str(k).strip() for k, enabled in parsed.items() if enabled]
                except Exception:
                    pass
            return [part.strip() for part in text.split(",") if part.strip()]

        def _split_name(full_name: Any) -> tuple[Optional[str], Optional[str]]:
            text = str(full_name or "").strip()
            if not text:
                return None, None
            parts = [p for p in text.split() if p]
            if not parts:
                return None, None
            if len(parts) == 1:
                return parts[0], ""
            return parts[0], " ".join(parts[1:])

        rows: List[Dict[str, Any]] = []

        async def _read_tournament_excel_rows(upload_file: Any) -> List[Dict[str, Any]]:
            content = await upload_file.read()

            def _rows_to_dicts(rows_2d: List[List[Any]]) -> List[Dict[str, Any]]:
                if not rows_2d:
                    return []
                header_row_idx = None
                headers: List[str] = []
                for idx, row in enumerate(rows_2d):
                    values = [str(v).strip() if v is not None else "" for v in row]
                    if any(values):
                        header_row_idx = idx
                        headers = [v if v else f"col_{i}" for i, v in enumerate(values)]
                        break
                if header_row_idx is None:
                    return []

                parsed_rows: List[Dict[str, Any]] = []
                for row in rows_2d[header_row_idx + 1 :]:
                    values = [str(v).strip() if v is not None else "" for v in row]
                    if not any(values):
                        continue
                    row_map: Dict[str, Any] = {}
                    for i, value in enumerate(values):
                        if i < len(headers):
                            row_map[headers[i]] = value
                    parsed_rows.append(row_map)
                return parsed_rows

            # Dedicated parser for tournament imports (do not use membership ExcelService).
            # Try xlsx via openpyxl first.
            try:
                import openpyxl

                wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
                ws = wb.active
                matrix: List[List[Any]] = []
                for row in ws.iter_rows(values_only=True):
                    matrix.append(list(row))
                return _rows_to_dicts(matrix)
            except Exception:
                pass

            # Fallback for legacy .xls via xlrd (if available).
            try:
                import xlrd

                book = xlrd.open_workbook(file_contents=content)
                sheet = book.sheet_by_index(0)
                matrix = []
                for r in range(sheet.nrows):
                    matrix.append(sheet.row_values(r))
                return _rows_to_dicts(matrix)
            except Exception as exc:
                raise Error(
                    f"Failed to read Excel file for tournament import: {exc}",
                    400,
                )

        if filename.endswith(".csv"):
            raw_bytes = await file.read()
            text = raw_bytes.decode("utf-8-sig", errors="ignore")
            reader = csv.DictReader(io.StringIO(text))
            rows = [dict(r or {}) for r in reader]
        elif filename.endswith(".xlsx") or filename.endswith(".xls"):
            rows = await _read_tournament_excel_rows(file)
        else:
            raise Error("Unsupported file type. Use .csv, .xls, or .xlsx", 400)

        participants: List[Dict[str, Any]] = []
        for row in rows:
            account_id = _pick(row, ["accountId", "account_id"])
            tybid = _pick(row, ["tybid"])
            email = _pick(row, ["email"])
            phone_number = _pick(row, ["phoneNumber", "phone_number", "phone", "mobile"])
            first_name = _pick(row, ["firstName", "first_name", "firstname"])
            last_name = _pick(row, ["lastName", "last_name", "lastname"])
            single_name = _pick(row, ["name", "fullName", "full_name"])

            if not first_name and single_name:
                first_name, guessed_last_name = _split_name(single_name)
                if not last_name:
                    last_name = guessed_last_name
            if first_name and not last_name and " " in str(first_name).strip():
                split_first, split_last = _split_name(first_name)
                first_name = split_first or first_name
                last_name = split_last or last_name

            if not any([account_id, tybid, email, first_name]):
                continue

            participant: Dict[str, Any] = {}
            if account_id:
                participant["account_id"] = str(account_id).strip()
            if tybid:
                participant["tybid"] = str(tybid).strip()
            if email:
                participant["email"] = str(email).strip().lower()
            if phone_number:
                participant["phone_number"] = str(phone_number).strip()
            if first_name:
                participant["first_name"] = str(first_name).strip()
            if last_name is not None:
                participant["last_name"] = str(last_name).strip()

            role = _pick(row, ["registrationRole", "registration_role", "role"])
            if role:
                participant["registration_role"] = str(role).strip().lower()

            roles = _parse_roles(
                _pick(row, ["registrationRoles", "registration_roles", "roles"])
            )
            if roles:
                participant["registration_roles"] = roles

            handicap = _pick(row, ["handicap"])
            if handicap is not None:
                try:
                    participant["handicap"] = float(handicap)
                except Exception:
                    pass

            guest_flag = _pick(row, ["guest", "isGuest", "is_guest"])
            if guest_flag is not None:
                participant["guest"] = _to_bool(guest_flag)

            participants.append(participant)

        if not participants:
            raise Error("No valid participant rows found in file", 400)

        result = await self.admin_add_participants(
            tournament_id=tournament_id,
            participants=participants,
            actor_account_id=actor_account_id,
            approve=approve,
        )
        return {
            "imported_count": len(result or []),
            "rows_read": len(rows),
            "participants": result,
        }

    async def create_tournament_invitation(
        self,
        tournament_id: str,
        actor_account_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        invitation_type = str(
            payload.get("invitation_type")
            or payload.get("invitationType")
            or "marshal_onboarding"
        ).strip().lower()
        if invitation_type != "marshal_onboarding":
            raise Error("Unsupported invitation_type", 400)

        registration_role = str(
            payload.get("registration_role")
            or payload.get("registrationRole")
            or "marshal"
        ).strip().lower()
        if registration_role not in {"marshal", "official"}:
            raise Error("registration_role must be marshal or official", 400)

        requested_scopes = payload.get("scopes") or payload.get("requested_scopes") or []
        if not isinstance(requested_scopes, list):
            raise Error("scopes must be an array", 400)
        normalized_scopes = await self._validate_requested_scopes(
            tournament_id=str(tournament_id),
            requested_scopes=requested_scopes,
        )

        max_uses = int(payload.get("max_uses") or payload.get("maxUses") or 1)
        if max_uses < 1:
            raise Error("max_uses must be >= 1", 400)
        expires_in_hours = int(payload.get("expires_in_hours") or payload.get("expiresInHours") or 168)
        if expires_in_hours < 1:
            expires_in_hours = 1

        invitation_code = ""
        for _ in range(20):
            candidate = self._generate_numeric_invitation_code(8)
            existing = await self.db.select(
                """
                SELECT 1
                FROM verification_tokens
                WHERE otp = $1
                  AND token_type = 'guest_invitation'
                  AND is_used = false
                  AND (expires_at IS NULL OR expires_at > NOW())
                LIMIT 1
                """,
                (candidate,),
            )
            has_existing = isinstance(existing, list) and len(existing) > 0
            if not has_existing:
                invitation_code = candidate
                break
        if not invitation_code:
            raise Error("Unable to generate unique invitation code", 500)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)
        metadata = {
            "invite_type": invitation_type,
            "invitation_type": invitation_type,
            "tournament_id": str(tournament_id),
            "registration_role": registration_role,
            "requested_scopes": normalized_scopes,
            "max_uses": max_uses,
            "used_count": 0,
            "created_by": str(actor_account_id),
        }
        await self.db.commit(
            """
            INSERT INTO verification_tokens
            (account_id, otp, token_type, is_used, expires_at, metadata)
            VALUES ($1, $2, $3, false, $4, $5::jsonb)
            """,
            (
                str(actor_account_id),
                invitation_code,
                "guest_invitation",
                expires_at,
                metadata,
            ),
        )
        return {
            "invitation_code": invitation_code,
            "token_type": "guest_invitation",
            "tournament_id": str(tournament_id),
            "invitation_type": invitation_type,
            "registration_role": registration_role,
            "scopes": normalized_scopes,
            "max_uses": max_uses,
            "used_count": 0,
            "expires_at": expires_at,
        }

    async def _sync_confirmed_players_to_existing_rounds(
        self, tournament_id: str, registrations: List[Dict[str, Any]]
    ) -> None:
        account_ids: List[str] = []
        for reg in registrations or []:
            if str(reg.get("status")) != "confirmed":
                continue
            role_candidates: set[str] = {
                str(reg.get("registration_role") or "player").strip().lower()
            }
            for role in reg.get("roles") or []:
                role_candidates.add(str(role).strip().lower())
            reg_id = reg.get("id")
            if reg_id:
                stored_roles = await self.repository.get_registration_roles(str(reg_id))
                for role in stored_roles or []:
                    role_candidates.add(str(role).strip().lower())
            if "player" not in role_candidates:
                continue
            account_id = reg.get("account_id")
            if account_id:
                account_ids.append(str(account_id))

        if not account_ids:
            return

        linked_rounds = await self.db.select(
            """
            SELECT tr.round_id, r.is_complete
            FROM tournament_rounds tr
            LEFT JOIN rounds r ON r.id = tr.round_id
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number ASC
            """,
            (str(tournament_id),),
        )
        if not linked_rounds:
            return

        round_manager = RoundManager(self.db)
        for row in linked_rounds:
            round_id = str(row.get("round_id") or "")
            if not round_id:
                continue
            # A round that's already been played can't take new players.
            if row.get("is_complete"):
                continue
            for account_id in account_ids:
                # Approved players are in the field: add them as active (not
                # as an invitation they'd have to accept), and re-activate
                # anyone withdrawn by an earlier cancellation.
                existing = await round_manager.service.repository.get_participant(
                    round_id, account_id
                )
                if existing:
                    if str(existing.get("status") or "").lower() not in {"active", "completed"}:
                        await round_manager.service.repository.update_participant(
                            round_id, account_id, {"status": "active"}
                        )
                    continue
                await round_manager.add_participant(
                    round_id, account_id, status="active", skip_invitation=True
                )

    async def _remove_registration_from_tournament_rounds(
        self, tournament_id: str, account_id: str
    ) -> None:
        linked_rounds = await self.db.select(
            """
            SELECT round_id
            FROM tournament_rounds
            WHERE tournament_id = $1
            ORDER BY round_number ASC
            """,
            (str(tournament_id),),
        )
        if not linked_rounds:
            return

        round_manager = RoundManager(self.db)
        for row in linked_rounds:
            round_id = str(row.get("round_id"))
            if not round_id:
                continue
            # Once a player has scores in a round, keep them (the card is
            # part of the tournament record) and mark the player withdrawn;
            # only a round they never scored in drops them outright.
            existing_scores = await round_manager.service.repository.get_round_scores(
                round_id, str(account_id)
            )
            if existing_scores:
                participant = await round_manager.service.repository.get_participant(
                    round_id, str(account_id)
                )
                if participant and str(participant.get("status") or "").lower() != "withdrawn":
                    await round_manager.service.repository.update_participant(
                        round_id, str(account_id), {"status": "withdrawn"}
                    )
                continue
            try:
                await round_manager.remove_participant(
                    round_id=round_id,
                    account_id=str(account_id),
                    remove_scores=True,
                )
            except Exception as exc:
                if "Participant not found" in str(exc):
                    continue
                raise

    async def admin_submit_tournament_round_scores(
        self,
        tournament_id: str,
        round_id: str,
        scores: List[Dict[str, Any]],
        entered_by: str,
    ) -> Dict[str, Any]:
        return await self.submit_tournament_round_scores(
            tournament_id=tournament_id,
            round_id=round_id,
            scores=scores,
            entered_by=entered_by,
            actor_account_type="admin",
            override_lock=True,
        )

    async def _validate_score_entry_permission(
        self,
        tournament_id: str,
        scorer_account_id: str,
        scores: List[Dict[str, Any]],
    ) -> None:
        registration = await self.repository.get_confirmed_registration_for_account(
            tournament_id, scorer_account_id
        )
        if not registration:
            raise Error("Scorer is not a confirmed tournament registrant", 403)
        if not await self._registration_has_any_role(
            registration, {"marshal", "official"}
        ):
            raise Error("Only approved marshal/official scorers can submit scores", 403)

        permissions = await self.repository.get_tournament_scorer_permissions_for_account(
            tournament_id, scorer_account_id
        )
        # Default whole-field: a confirmed marshal/official with no permission rows
        # may score any player on any hole (see get_marshal_scoring_dashboard).
        default_whole_field = not permissions
        confirmed_accounts: Dict[str, Any] = {}

        for item in scores:
            account_id = str(item.get("account_id") or "")
            if not account_id:
                raise Error("account_id is required for all scores", 400)
            hole_number = item.get("hole_number")
            if hole_number is None:
                raise Error("hole_number is required for all scores", 400)
            try:
                hole_number = int(hole_number)
            except (TypeError, ValueError):
                raise Error("hole_number must be an integer", 400)
            if account_id not in confirmed_accounts:
                confirmed_accounts[account_id] = (
                    await self.repository.get_confirmed_registration_for_account(
                        tournament_id, account_id
                    )
                )
            if not confirmed_accounts[account_id]:
                raise Error(
                    f"Account {account_id} is not an approved tournament participant",
                    400,
                )
            if default_whole_field:
                continue

            # Per-(player, hole) check: allow iff SOME active permission grants
            # both the player and the hole.
            allowed = False
            account_team_ids: Optional[set] = None
            for perm in permissions:
                if not self._permission_grants_hole(perm, hole_number):
                    continue
                scope = perm.get("scope_type")
                if scope == "tournament":
                    allowed = True
                    break
                if scope == "player" and str(
                    perm.get("player_account_id") or ""
                ) == account_id:
                    allowed = True
                    break
                if scope == "team" and perm.get("team_id"):
                    if account_team_ids is None:
                        account_team_ids = {
                            str(t)
                            for t in await self.repository.get_team_ids_for_account_in_tournament(
                                tournament_id, account_id
                            )
                        }
                    if str(perm["team_id"]) in account_team_ids:
                        allowed = True
                        break
            if not allowed:
                raise Error(
                    f"Scoring permission denied for account {account_id} "
                    f"on hole {hole_number}",
                    403,
                )

    @staticmethod
    def _permission_grants_hole(perm: Dict[str, Any], hole_number: int) -> bool:
        """A permission grants a hole when its hole set is empty (all holes) or
        explicitly contains the hole."""
        holes = perm.get("hole_numbers") or []
        if not holes:
            return True
        return int(hole_number) in {int(h) for h in holes}

    async def _notify_missing_hole_gaps(
        self,
        tournament_id: str,
        round_id: str,
        hole_count: int,
        saved: List[Dict[str, Any]],
    ) -> None:
        """When a player's score lands on a hole but an EARLIER hole in their
        playing order has none, nudge that earlier hole's marshal to record it.
        Front or back nine are both handled via the player's starting tee. One
        reminder per (player, hole) per 30 minutes keeps it from repeating on
        every save, and it stops once the hole is filled."""
        hole_count = hole_count if hole_count in (9, 18) else 18
        account_ids = {str(s.get("account_id")) for s in saved if s.get("account_id")}
        for account_id in account_ids:
            scored_rows = await self.db.select(
                "SELECT hole_number FROM round_scores WHERE round_id = $1 AND account_id = $2",
                (round_id, account_id),
            )
            scored = {int(r["hole_number"]) for r in scored_rows or [] if r.get("hole_number") is not None}
            if not scored:
                continue
            reg = await self.db.select(
                "SELECT registration_metadata FROM tournament_registrations "
                "WHERE tournament_id = $1 AND account_id = $2 LIMIT 1",
                (tournament_id, account_id),
            )
            meta = (reg[0].get("registration_metadata") if reg else None) or {}
            if isinstance(meta, str):
                import json as _json
                try:
                    meta = _json.loads(meta)
                except Exception:
                    meta = {}
            try:
                start = int(str((meta or {}).get("tee") or 1))
            except (TypeError, ValueError):
                start = 1
            if start not in (1, 10):
                start = 1
            # Playing order from the starting tee (10th-tee starters play 10..18, 1..9).
            order = [((start - 1 + i) % hole_count) + 1 for i in range(hole_count)]
            index_of = {h: i for i, h in enumerate(order)}
            reached = max((index_of.get(h, -1) for h in scored), default=-1)
            if reached < 0:
                continue
            missing = [h for h in order[:reached] if h not in scored]
            if not missing:
                continue
            acct = await self.db.select(
                "SELECT first_name, last_name FROM accounts WHERE id = $1", (account_id,)
            )
            pname = (
                " ".join(x for x in [acct[0].get("first_name"), acct[0].get("last_name")] if x).strip()
                if acct else ""
            ) or "A player"
            for hole in missing:
                marshals = await self.db.select(
                    """
                    SELECT DISTINCT r.account_id
                    FROM tournament_scorer_permissions sp
                    JOIN tournament_scorer_permission_holes h ON h.permission_id = sp.id
                    JOIN tournament_registrations r ON r.id = sp.registration_id
                    WHERE sp.is_active AND h.hole_number = $1 AND r.tournament_id = $2
                    """,
                    (int(hole), tournament_id),
                )
                for m in marshals or []:
                    marshal_id = str(m["account_id"])
                    try:
                        await self.notification_service.publish_user_notification(
                            user_id=marshal_id,
                            notification_type="tournament_missing_hole",
                            title="Missing hole score",
                            message=f"{pname} has no score on Hole {hole}. They've moved on — please record it.",
                            data={
                                "tournament_id": str(tournament_id),
                                "round_id": str(round_id),
                                "account_id": account_id,
                                "hole_number": int(hole),
                            },
                            action_url="/marshal",
                            send_push=True,
                            idempotency_key=f"missing_hole:{round_id}:{account_id}:{hole}",
                            idempotency_ttl_seconds=1800,
                        )
                    except Exception as exc:  # pragma: no cover - best effort
                        logger.warning(
                            "missing-hole notify failed for marshal %s hole %s: %s",
                            marshal_id, hole, exc,
                        )

    async def submit_tournament_round_scores(
        self,
        tournament_id: str,
        round_id: str,
        scores: List[Dict[str, Any]],
        entered_by: str,
        actor_account_type: str,
        override_lock: bool = False,
        rate_limit_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        round_link = await self.db.select(
            """
            SELECT id FROM tournament_rounds
            WHERE tournament_id = $1 AND round_id = $2
            LIMIT 1
            """,
            (tournament_id, round_id),
        )
        if not round_link:
            raise Error("Round is not linked to this tournament", 400)

        round_data = await self.db.select(
            "SELECT id, is_complete FROM rounds WHERE id = $1 LIMIT 1",
            (round_id,),
        )
        if not round_data:
            raise Error("Round not found", 404)

        scoring_opens_at = tournament.get("scoring_opens_at")
        if scoring_opens_at is not None:
            if isinstance(scoring_opens_at, str):
                scoring_opens_at = parse_datetime(scoring_opens_at)
            if scoring_opens_at and datetime.now(timezone.utc) < scoring_opens_at:
                if actor_account_type not in {"admin", "staff", "dev"}:
                    raise Error(
                        f"Scoring is not open yet. It opens at {scoring_opens_at.isoformat()}",
                        403,
                    )

        is_admin_actor = actor_account_type in {"admin", "staff", "dev"}
        # No status or round-complete gate on purpose: an approved scorer can
        # always enter scores, so a tournament that is still marked
        # registration-closed (or a round flagged complete too early) never
        # stops live scoring or the live scoreboard. `override_lock` is still
        # accepted from older clients and is simply not needed any more.
        delegated_scorer = False
        if not is_admin_actor:
            await self._enforce_score_rate_limit(
                tournament_id, entered_by, rate_limit_override
            )
            await self._validate_score_entry_permission(
                tournament_id=tournament_id,
                scorer_account_id=entered_by,
                scores=scores,
            )
            delegated_scorer = True
        saved: List[Dict[str, Any]] = []
        suspicious_changes = 0
        confirmed_by_account: Dict[str, Any] = {}
        async with self.db.transaction():
            for item in scores or []:
                account_id = str(item.get("account_id") or "")
                hole_number = item.get("hole_number")
                strokes = item.get("strokes")
                if not account_id:
                    raise Error("account_id is required for all scores", 400)
                if hole_number is None:
                    raise Error("hole_number is required for all scores", 400)
                if strokes is None:
                    raise Error("strokes is required for all scores", 400)
                hole_number = int(hole_number)
                strokes = int(strokes)
                if account_id not in confirmed_by_account:
                    confirmed_by_account[account_id] = (
                        await self.repository.get_confirmed_registration_for_account(
                            tournament_id, account_id
                        )
                    )
                if not confirmed_by_account[account_id]:
                    raise Error(
                        f"Account {account_id} is not an approved tournament participant",
                        400,
                    )

                # Lock target score row if it exists to serialize concurrent updates.
                existing = await self.repository.get_round_score_row_for_update(
                    round_id, account_id, hole_number
                )
                expected_version = item.get("expected_score_version")
                if expected_version is not None:
                    expected_version = int(expected_version)
                    current_version = int(existing.get("score_version") or 1) if existing else 0
                    if current_version != expected_version:
                        raise Error(
                            f"Score version conflict for account {account_id}, hole {hole_number}. expected={expected_version}, current={current_version}",
                            409,
                        )

                if existing:
                    updated = await self.repository.update_round_score_with_version(
                        score_id=str(existing["id"]),
                        strokes=strokes,
                        entered_by=entered_by,
                        notes=item.get("notes"),
                        expected_score_version=expected_version,
                    )
                    if not updated:
                        current = await self.repository.get_round_score_row(
                            round_id, account_id, hole_number
                        )
                        raise Error(
                            f"Score version conflict for account {account_id}, hole {hole_number}. expected={expected_version}, current={int(current.get('score_version') or 0) if current else 0}",
                            409,
                        )
                    await self.repository.create_tournament_score_audit_log(
                        tournament_id=tournament_id,
                        round_id=round_id,
                        account_id=account_id,
                        hole_number=hole_number,
                        actor_account_id=entered_by,
                        old_strokes=existing.get("strokes"),
                        new_strokes=updated.get("strokes"),
                        old_version=existing.get("score_version"),
                        new_version=updated.get("score_version"),
                        reason=item.get("reason"),
                        metadata={"source": "tournament_score_entry"},
                    )
                    if abs(int(existing.get("strokes") or 0) - int(updated.get("strokes") or 0)) >= 3:
                        suspicious_changes += 1
                    saved.append(updated)
                else:
                    try:
                        created = await self.repository.insert_round_score_with_version(
                            round_id=round_id,
                            account_id=account_id,
                            hole_number=hole_number,
                            strokes=strokes,
                            entered_by=entered_by,
                            notes=item.get("notes"),
                        )
                    except asyncpg.exceptions.UniqueViolationError:
                        # Another writer inserted first; lock and update deterministically.
                        existing_after_conflict = await self.repository.get_round_score_row_for_update(
                            round_id, account_id, hole_number
                        )
                        if not existing_after_conflict:
                            raise
                        created = await self.repository.update_round_score_with_version(
                            score_id=str(existing_after_conflict["id"]),
                            strokes=strokes,
                            entered_by=entered_by,
                            notes=item.get("notes"),
                        )
                    await self.repository.create_tournament_score_audit_log(
                        tournament_id=tournament_id,
                        round_id=round_id,
                        account_id=account_id,
                        hole_number=hole_number,
                        actor_account_id=entered_by,
                        old_strokes=None,
                        new_strokes=created.get("strokes"),
                        old_version=None,
                        new_version=created.get("score_version"),
                        reason=item.get("reason"),
                        metadata={"source": "tournament_score_entry"},
                    )
                    saved.append(created)

        event_payload = {
            "tournamentId": tournament_id,
            "roundId": round_id,
            "saved": [
                {
                    "accountId": str(s.get("account_id")) if s.get("account_id") is not None else None,
                    "holeNumber": int(s.get("hole_number")) if s.get("hole_number") is not None else None,
                    "strokes": int(s.get("strokes")) if s.get("strokes") is not None else None,
                    "scoreVersion": int(s.get("score_version")) if s.get("score_version") is not None else None,
                    "updatedAt": str(s.get("updated_at")),
                }
                for s in saved
            ],
        }
        event_row = await self.repository.create_tournament_score_event(
            tournament_id=tournament_id,
            round_id=round_id,
            actor_account_id=entered_by,
            payload=event_payload,
        )
        sequence = int(event_row.get("sequence") or 0)

        # The scores and the event row are committed; fan-out (sockets, push,
        # alerts) runs after the response so a marshal's save returns at once.
        async def _publish_after_save() -> None:
            try:
                # Live scoreboard first and once (sequence included): this is what
                # people watch. The heavier round board and dashboards follow.
                scoreboard_payload = await self.publish_tournament_scoreboard(
                    str(tournament_id), sequence=sequence
                )
                await self.dashboard_realtime._broadcast_payload(
                    f"tournament:{tournament_id}:score_events",
                    {
                        "type": "tournament_score_event",
                        "sequence": sequence,
                        "event": event_payload,
                    },
                )
                await self.dashboard_realtime.publish_round_scores(str(round_id))
                await self._push_dashboard_refresh(["leaderboards", "rounds", "tournaments", "overview"])

                # Remind the hole's marshal when a player has moved on but an
                # earlier hole was never scored (best-effort; throttled per gap).
                try:
                    await self._notify_missing_hole_gaps(
                        tournament_id, round_id,
                        int(tournament.get("holes_per_round") or 18), saved,
                    )
                except Exception as gap_exc:  # pragma: no cover - best effort
                    logger.warning("missing-hole gap check failed: %s", gap_exc)

                # Tell players in the field that the standings moved. Best-effort: a
                # failed notification must never roll back a saved scorecard, and the
                # idempotency key inside throttles a burst of saves to one push.
                if scoreboard_payload:
                    try:
                        board = (
                            scoreboard_payload.get("scoreboard")
                            if isinstance(scoreboard_payload.get("scoreboard"), dict)
                            else scoreboard_payload
                        )
                        # One push to the whole field per few minutes, not one per save:
                        # sending to every registrant one by one is the heaviest thing a
                        # save sets off, and a busy round saves many times a minute.
                        push_gate = f"tournament_live_push:{tournament_id}:{round_id}"
                        try:
                            first_in_window = int(await cache.incr(push_gate)) == 1
                            if first_in_window:
                                await cache.expire(push_gate, 180)
                        except Exception:
                            first_in_window = True
                        audience = []
                        if first_in_window:
                            # Every golfer hears the standings, not only the players in the field.
                            audience = await self.repository.get_live_score_audience_account_ids(tournament_id)
                            audience = [str(a) for a in audience if str(a) != str(entered_by)]
                        if audience:
                            # The published board already lists its rounds, so the
                            # round number costs no extra query.
                            round_number = None
                            for row in board.get("rounds") or []:
                                if str(row.get("round_id")) == str(round_id):
                                    raw = row.get("round_number")
                                    if raw is not None:
                                        round_number = int(raw)
                                    break
                            await self.notification_service.notify_tournament_live_score(
                                tournament_id=str(tournament_id),
                                tournament_name=tournament.get("name") or "Tournament",
                                round_number=round_number,
                                scoreboard=board,
                                audience_account_ids=audience,
                            )
                    except Exception as exc:
                        logger.warning(
                            f"tournament_live_score notification failed for tournament "
                            f"{tournament_id}: {exc}"
                        )

                if suspicious_changes > 0:
                    try:
                        creator_id = tournament.get("created_by")
                        if creator_id:
                            await self.notification_service.publish_user_notification(
                                user_id=str(creator_id),
                                notification_type="tournament_suspicious_score_change",
                                title="Tournament Score Change Alert",
                                message=f"{suspicious_changes} large score adjustments were made in tournament {tournament.get('name')}.",
                                data={
                                    "tournament_id": tournament_id,
                                    "round_id": round_id,
                                    "sequence": sequence,
                                    "count": suspicious_changes,
                                },
                                action_url=f"/tournaments/{tournament_id}",
                                send_email=False,
                                idempotency_key=f"suspicious_score_change:{tournament_id}:{round_id}:{sequence}",
                            )
                    except Exception as exc:
                        logger.error("Failed to publish suspicious score notification: %s", exc)
            except Exception as exc:
                logger.warning(f"post-save publish failed for tournament {tournament_id}: {exc}")

        task = asyncio.create_task(_publish_after_save())
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)

        return {"saved": saved, "count": len(saved), "sequence": sequence}

    async def get_my_tournament_scoring_permissions(
        self, tournament_id: str, account_id: str
    ) -> Dict[str, Any]:
        registration = await self.repository.get_confirmed_registration_for_account(
            tournament_id, account_id
        )
        permissions = await self.repository.get_tournament_scorer_permissions_for_account(
            tournament_id=tournament_id, account_id=account_id
        )
        return {
            "tournament_id": tournament_id,
            "account_id": account_id,
            "registration_role": registration.get("registration_role")
            if registration
            else None,
            "scopes": permissions,
        }

    async def get_tournament_score_events(
        self, tournament_id: str, since_seq: int = 0, limit: int = 200
    ) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        events = await self.repository.get_tournament_score_events(
            tournament_id=tournament_id, since_seq=since_seq, limit=limit
        )
        next_seq = since_seq
        if events:
            next_seq = int(events[-1].get("sequence") or since_seq)
        return {
            "tournament_id": tournament_id,
            "since_seq": since_seq,
            "next_seq": next_seq,
            "events": events,
        }

    async def publish_tournament_updates_for_round_scores(
        self, round_id: str, saved_scores: List[Dict[str, Any]], entered_by: str
    ) -> Optional[Dict[str, Any]]:
        link = await self.db.select(
            """
            SELECT tournament_id
            FROM tournament_rounds
            WHERE round_id = $1
            LIMIT 1
            """,
            (round_id,),
        )
        if not link:
            return None

        tournament_id = str(link[0].get("tournament_id"))
        if not tournament_id:
            return None

        event_payload = {
            "tournamentId": tournament_id,
            "roundId": str(round_id),
            "saved": [
                {
                    "accountId": str(s.get("account_id"))
                    if s.get("account_id") is not None
                    else None,
                    "holeNumber": int(s.get("hole_number"))
                    if s.get("hole_number") is not None
                    else None,
                    "strokes": int(s.get("strokes"))
                    if s.get("strokes") is not None
                    else None,
                    "scoreVersion": int(s.get("score_version"))
                    if s.get("score_version") is not None
                    else None,
                    "updatedAt": str(s.get("updated_at")),
                }
                for s in saved_scores
            ],
        }
        event_row = await self.repository.create_tournament_score_event(
            tournament_id=tournament_id,
            round_id=str(round_id),
            actor_account_id=str(entered_by),
            payload=event_payload,
        )
        sequence = int(event_row.get("sequence") or 0)

        scoreboard_payload = await self.publish_tournament_scoreboard(tournament_id)
        if scoreboard_payload:
            scoreboard_payload["sequence"] = sequence
            await self.dashboard_realtime._broadcast_payload(
                f"tournament:{tournament_id}:scoreboard", drop_member_ids(scoreboard_payload)
            )

        await self.dashboard_realtime._broadcast_payload(
            f"tournament:{tournament_id}:score_events",
            {
                "type": "tournament_score_event",
                "sequence": sequence,
                "event": event_payload,
            },
        )
        return {
            "tournament_id": tournament_id,
            "sequence": sequence,
        }

    async def get_marshal_scoring_dashboard(
        self, tournament_id: str, account_id: str
    ) -> Dict[str, Any]:
        permissions = await self.repository.get_tournament_scorer_permissions_for_account(
            tournament_id=tournament_id, account_id=account_id
        )
        registration = await self.repository.get_confirmed_registration_for_account(
            tournament_id, account_id
        )
        if not registration:
            raise Error("Scorer is not a confirmed tournament registrant", 403)
        if not await self._registration_has_any_role(
            registration, {"marshal", "official"}
        ):
            raise Error("Only marshal/official roles can access scorer dashboard", 403)

        # Default whole-field: a confirmed marshal/official with no permission
        # rows may score the whole field, so the dashboard shows every player.
        default_whole_field = not permissions
        has_tournament = default_whole_field or any(
            p.get("scope_type") == "tournament" for p in permissions
        )
        player_targets = []
        if has_tournament:
            player_targets = await self.repository.get_tournament_confirmed_participants(
                tournament_id
            )
        else:
            player_ids = {
                str(p["player_account_id"])
                for p in permissions
                if p.get("scope_type") == "player" and p.get("player_account_id")
            }
            if player_ids:
                all_confirmed = await self.repository.get_tournament_confirmed_participants(
                    tournament_id
                )
                player_targets = [
                    p for p in all_confirmed if str(p.get("account_id")) in player_ids
                ]

        team_targets = await self.repository.get_tournament_team_scope_targets(
            tournament_id=tournament_id, scorer_account_id=account_id
        )

        # Union of holes across the marshal's permissions. null/[] means ALL
        # holes: either the whole-field default, or at least one permission that
        # is unrestricted (empty hole set).
        if default_whole_field:
            allowed_holes: Optional[List[int]] = None
        else:
            union_holes: set = set()
            any_unrestricted = False
            for p in permissions:
                holes = p.get("hole_numbers") or []
                if not holes:
                    any_unrestricted = True
                else:
                    union_holes.update(int(h) for h in holes)
            allowed_holes = None if any_unrestricted else sorted(union_holes)

        return {
            "tournament_id": tournament_id,
            "account_id": account_id,
            "registration_role": registration.get("registration_role"),
            "permissions": permissions,
            "tournament_scope": has_tournament,
            "allowed_holes": allowed_holes,
            "targets": {
                "players": player_targets,
                "teams": team_targets,
                "tournament_scope": has_tournament,
                "allowed_holes": allowed_holes,
            },
        }

    async def get_marshal_scoring_sheet(
        self, tournament_id: str, round_id: str, account_id: str
    ) -> Dict[str, Any]:
        """Everything the marshal's score screen needs for one round in a handful
        of cheap queries: scope, golfers, existing scores and hole pars. The
        generic round board enriches every golfer with joins the scorer never
        shows, which is what made the screen slow to open."""
        dashboard = await self.get_marshal_scoring_dashboard(tournament_id, account_id)
        link = await self.db.select(
            """
            SELECT r.is_complete, r.hole_count
            FROM tournament_rounds tr
            JOIN rounds r ON r.id = tr.round_id
            WHERE tr.tournament_id = $1 AND tr.round_id = $2
            LIMIT 1
            """,
            (tournament_id, round_id),
        )
        if not link:
            raise Error("Round is not linked to this tournament", 404)
        players = await self.db.select(
            """
            SELECT rp.account_id, a.first_name, a.last_name, a.username,
                   NULLIF(TRIM(tr.registration_metadata->>'display_name'), '') AS display_name_override
            FROM round_participants rp
            JOIN accounts a ON a.id = rp.account_id
            JOIN tournament_registrations tr
              ON tr.tournament_id = $2 AND tr.account_id = rp.account_id
             AND tr.status = 'confirmed'
            WHERE rp.round_id = $1
              AND (
                COALESCE(tr.registration_role, 'player') = 'player'
                OR EXISTS (
                    SELECT 1 FROM tournament_registration_roles trr
                    WHERE trr.registration_id = tr.id
                      AND trr.is_active = true
                      AND trr.role = 'player'
                )
              )
            ORDER BY a.last_name, a.first_name
            """,
            (round_id, tournament_id),
        )
        scores = await self.db.select(
            "SELECT account_id, hole_number, strokes FROM round_scores WHERE round_id = $1",
            (round_id,),
        )
        by_account: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for sc in scores:
            by_account[str(sc["account_id"])].append(
                {"hole_number": int(sc["hole_number"]), "strokes": int(sc["strokes"])}
            )
        participants = []
        for p in players:
            aid = str(p["account_id"])
            name = p.get("display_name_override") or " ".join(
                x for x in (p.get("first_name"), p.get("last_name")) if x
            ).strip() or (p.get("username") or "Player")
            participants.append(
                {
                    "account_id": aid,
                    "name": name,
                    "scores": by_account.get(aid, []),
                    "thru": len(by_account.get(aid, [])),
                }
            )
        scorecard = await RoundManager(self.db).get_round_scorecard(round_id)
        return {
            "dashboard": dashboard,
            "board": {
                "is_complete": bool(link[0].get("is_complete")),
                "hole_count": link[0].get("hole_count"),
                "participants": participants,
            },
            "holes": [
                {"hole_number": h.get("hole_number"), "par": h.get("par")}
                for h in (scorecard.get("holes") or [])
            ],
        }

    @staticmethod
    def division_label(
        playing_handicap: Any,
        gender: Optional[str],
        divisions: Any,
        veteran: bool = False,
    ) -> Optional[str]:
        """Category (division) a player falls in, from the tournament's divisions
        and their playing handicap.

        Veterans always land in a "Veterans" category — if the tournament has an
        explicit veteran division whose handicap band fits, its name is used;
        otherwise the player is labelled "Veterans" automatically, the same way
        ladies are routed to a ladies division by gender.  Everyone else prefers
        a gender match, then a men's / un-gendered band."""
        if playing_handicap in (None, ""):
            # Even without a handicap, a veteran is still a veteran and a lady
            # is still a lady — return the category so the board groups them.
            if veteran:
                return "Veterans"
            if not divisions:
                return None
            g = str(gender or "").strip().lower()
            if g in ("female", "lady", "ladies", "woman", "women"):
                return "Ladies"
            return None
        try:
            ph = float(playing_handicap)
        except (TypeError, ValueError):
            return None
        if isinstance(divisions, str):
            import json as _json
            try:
                divisions = _json.loads(divisions)
            except Exception:
                divisions = None
        if not isinstance(divisions, list):
            divisions = None

        g = str(gender or "").strip().lower()

        def is_vet(d: Dict[str, Any]) -> bool:
            return bool(d.get("veteran")) or str(d.get("gender") or "").strip().lower() in ("veteran", "vet")

        # Veterans get their own category group — always.
        if veteran:
            if divisions:
                for d in divisions:
                    if not isinstance(d, dict):
                        continue
                    mn, mx = d.get("min_handicap"), d.get("max_handicap")
                    try:
                        if mn is not None and ph < float(mn):
                            continue
                        if mx is not None and ph > float(mx):
                            continue
                    except (TypeError, ValueError):
                        continue
                    if is_vet(d):
                        return d.get("name") or "Veterans"
            return "Veterans"

        if not divisions:
            # No divisions configured — ladies still get their own category.
            if g in ("female", "lady", "ladies", "woman", "women"):
                return "Ladies"
            return None

        matches = []
        for d in divisions:
            if not isinstance(d, dict):
                continue
            mn, mx = d.get("min_handicap"), d.get("max_handicap")
            try:
                if mn is not None and ph < float(mn):
                    continue
                if mx is not None and ph > float(mx):
                    continue
            except (TypeError, ValueError):
                continue
            matches.append(d)
        if not matches:
            return None
        non_vet = [d for d in matches if not is_vet(d)]
        pool = non_vet or matches
        if g:
            for d in pool:
                if str(d.get("gender") or "").strip().lower() == g:
                    return d.get("name")
        for d in pool:
            if str(d.get("gender") or "").strip().lower() in ("", "male", "men", "any"):
                return d.get("name")
        return pool[0].get("name")

    async def get_tournament_registrations_detailed(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        """Registrations for the admin view. Marshal/official rows carry their
        active scoring scopes (including per-hole restrictions) so the
        permissions editor can pre-select what is already assigned."""
        rows = await self.repository.get_tournament_registrations_detailed(
            tournament_id
        )
        if not rows:
            return []

        roles_by_registration = defaultdict(set)
        for item in await self.repository.get_registration_roles_for_tournament(tournament_id) or []:
            roles_by_registration[str(item["registration_id"])].add(item["role"])

        scorer_ids = set()
        for row in rows:
            primary = str(row.get("registration_role") or "player").lower()
            roles = roles_by_registration[str(row["id"])] | {primary}
            row["roles"] = [primary, *sorted(roles - {primary})]
            if row.get("account_id") and roles.intersection({"marshal", "official"}):
                scorer_ids.add(str(row["account_id"]))

        scopes_by_account = defaultdict(list)
        if scorer_ids:
            all_scopes = await self.repository.get_tournament_scorer_permissions_for_accounts(
                tournament_id, sorted(scorer_ids)
            )
            for scope in all_scopes:
                scopes_by_account[str(scope["account_id"])].append(scope)

        tournament = await self.repository.get_tournament_details(tournament_id)
        divisions = (tournament or {}).get("divisions")
        for row in rows:
            row["scoring_scopes"] = scopes_by_account.get(str(row.get("account_id")), [])
            meta = row.get("registration_metadata")
            is_vet = bool(isinstance(meta, dict) and meta.get("veteran"))
            row["veteran"] = is_vet
            row["division"] = self.division_label(
                row.get("playing_handicap"), row.get("gender"), divisions, is_vet
            )
        return rows

    async def get_my_tournament_registrations(
        self, account_id: str, roles: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        role_filter = (
            {r.strip().lower() for r in roles if r and r.strip()}
            if roles
            else None
        )

        rows = await self.repository.get_my_tournament_registrations(account_id)

        results: List[Dict[str, Any]] = []
        for row in rows:
            primary_role = str(row.get("registration_role") or "player").lower()
            additional_roles = {
                str(r).lower() for r in (row.get("additional_roles") or [])
            }
            all_roles = {primary_role} | additional_roles

            if role_filter and not (all_roles & role_filter):
                continue

            entry = {
                "tournament_id": str(row.get("tournament_id")),
                "tournament_name": row.get("tournament_name"),
                "tournament_status": row.get("tournament_status"),
                "start_date": row.get("start_date"),
                "end_date": row.get("end_date"),
                "registration_role": primary_role,
                "roles": sorted(all_roles),
                "registration_status": row.get("registration_status"),
                "venue_name": row.get("venue_name"),
                "course_name": row.get("course_name"),
                "course_id": str(row["course_id"]) if row.get("course_id") else None,
                "holes_per_round": row.get("holes_per_round"),
                "number_of_rounds": row.get("number_of_rounds"),
                "tournament_rounds": row.get("tournament_rounds") or [],
                "marshal_names": [m for m in (row.get("marshal_names") or []) if m],
                "marshal_roster": [],
                "scopes": [],
            }

            if all_roles & {"marshal", "official"} and entry[
                "registration_status"
            ] == "confirmed":
                entry["scopes"] = await self.repository.get_tournament_scorer_permissions_for_account(
                    tournament_id=entry["tournament_id"], account_id=account_id
                )
                # Every marshal sees who covers which holes, as a timeline.
                entry["marshal_roster"] = await self.repository.get_marshal_roster(
                    entry["tournament_id"]
                )

            results.append(entry)

        return results

    # Nullable tournament columns an admin may clear by sending null.
    CLEARABLE_TOURNAMENT_FIELDS = frozenset({
        "description", "venue_name", "course_name", "course_id",
        "registration_start_date", "registration_end_date",
        "scoring_opens_at",
        "max_participants", "min_participants", "max_teams", "team_size",
        "entry_fee", "entry_fee_member", "entry_fee_non_member",
        "purse_amount", "min_handicap", "max_handicap",
        "cut_after_round", "cut_top_n", "divisions", "flights", "prizes",
        "sponsorships", "payout_rules", "rules", "terms_and_conditions",
        "playoff_rules", "published_at",
    })

    async def update_tournament(
        self, tournament_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        mutable_fields = {
            "name",
            "description",
            "tournament_type",
            "format",
            "status",
            "venue_name",
            "course_name",
            "course_id",
            "registration_start_date",
            "registration_end_date",
            "start_date",
            "end_date",
            "max_participants",
            "min_participants",
            "max_teams",
            "team_size",
            "entry_fee",
            "entry_fee_member",
            "entry_fee_non_member",
            "currency",
            "purse_amount",
            "handicap_required",
            "min_handicap",
            "max_handicap",
            "handicap_allowance",
            "holes_per_round",
            "scoring_type",
            "scoring_mode",
            "tee_time_mode",
            "cut_enabled",
            "cut_after_round",
            "cut_top_n",
            "divisions",
            "flights",
            "prizes",
            "sponsorships",
            "payout_rules",
            "rules",
            "terms_and_conditions",
            "playoff_rules",
            "registration_requires_approval",
            "number_of_rounds",
            "scoring_opens_at",
            "published_at",
            "is_active",
            "is_public",
        }
        update_data = {k: v for k, v in data.items() if k in mutable_fields}
        if not update_data:
            raise Error("No valid fields supplied for update", 400)
        self._validate_fee_and_allowance_fields(update_data)

        # An explicit null clears an optional field (e.g. no entry fee, no
        # handicap limits, no participant cap). The generic update_data
        # drops None values, so cleared columns are written separately.
        # NOT NULL columns can't be cleared and a null for them is ignored.
        cleared_fields = sorted(
            k for k, v in update_data.items()
            if v is None and k in self.CLEARABLE_TOURNAMENT_FIELDS
        )
        update_data = {k: v for k, v in update_data.items() if v is not None}

        if update_data:
            await self.repository.update_data("tournaments", tournament_id, update_data)
        if cleared_fields:
            await self.repository.clear_tournament_fields(tournament_id, cleared_fields)
        if "handicap_allowance" in update_data and float(
            update_data["handicap_allowance"]
        ) != self.handicap_allowance_percent(tournament):
            # The index stays frozen; only the allowance applied to it moved.
            hcp_cfg = await self.get_handicap_config(tournament_id)
            if hcp_cfg.get("use_chart") or not hcp_cfg.get("apply_allowance", True):
                # Chart mode (or allowance switched off): re-derive from the current
                # switches; hand-set values are kept by apply_handicap_settings.
                await self.apply_handicap_settings(str(tournament_id))
            else:
                await self.repository.refreeze_playing_handicaps(
                    str(tournament_id), float(update_data["handicap_allowance"])
                )
            await self._emit_tournament_scoreboard_refresh(str(tournament_id))
        await self._push_dashboard_refresh(["tournaments", "overview", "leaderboards"])
        return await self.get_tournament(tournament_id)

    async def delete_tournament(self, tournament_id: str) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        linked_round_rows = await self.db.select(
            """
            SELECT round_id
            FROM tournament_rounds
            WHERE tournament_id = $1
            ORDER BY round_number ASC
            """,
            (str(tournament_id),),
        )
        linked_round_ids: List[str] = []
        seen_round_ids: set[str] = set()
        for row in linked_round_rows or []:
            round_id = str(row.get("round_id") or "").strip()
            if round_id and round_id not in seen_round_ids:
                seen_round_ids.add(round_id)
                linked_round_ids.append(round_id)

        round_manager = RoundManager(self.db)
        deleted_rounds = 0
        for round_id in linked_round_ids:
            await round_manager.delete_round(round_id, force=True)
            deleted_rounds += 1

        await self.repository.delete_data("tournaments", [str(tournament_id)])
        await self._push_dashboard_refresh(["tournaments", "overview", "leaderboards"])
        return {
            "tournament_id": str(tournament_id),
            "deleted_rounds": deleted_rounds,
            "status": "deleted",
        }

    async def duplicate_tournament(
        self,
        tournament_id: str,
        actor_account_id: Optional[str] = None,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        source = await self.repository.get_tournament_details(str(tournament_id))
        if not source:
            raise Error("Tournament not found", 404)

        opts = overrides or {}
        include_scores = bool(opts.get("include_scores", True))

        tournament_cols = [
            "name",
            "description",
            "tournament_type",
            "format",
            "status",
            "venue_name",
            "course_name",
            "course_id",
            "registration_start_date",
            "registration_end_date",
            "start_date",
            "end_date",
            "max_participants",
            "min_participants",
            "max_teams",
            "team_size",
            "entry_fee",
            "entry_fee_member",
            "entry_fee_non_member",
            "currency",
            "purse_amount",
            "handicap_required",
            "min_handicap",
            "max_handicap",
            "handicap_allowance",
            "holes_per_round",
            "scoring_type",
            "scoring_mode",
            "tee_time_mode",
            "cut_enabled",
            "cut_after_round",
            "cut_top_n",
            "divisions",
            "flights",
            "prizes",
            "sponsorships",
            "payout_rules",
            "rules",
            "terms_and_conditions",
            "playoff_rules",
            "registration_requires_approval",
            "number_of_rounds",
            "published_at",
            "is_active",
            "is_public",
        ]

        new_tournament_payload: Dict[str, Any] = {
            col: source.get(col) for col in tournament_cols
        }
        new_tournament_payload["name"] = str(
            opts.get("name") or f"{source.get('name') or 'Tournament'} (Copy)"
        )
        new_tournament_payload["status"] = str(
            opts.get("status") or source.get("status") or "draft"
        )
        new_tournament_payload["created_by"] = str(
            opts.get("created_by") or actor_account_id or source.get("created_by") or ""
        ) or None
        # Let DB trigger generate a fresh tournament code.
        new_tournament_payload["tournament_code"] = None

        async with self.db.transaction():
            created_tournament = await self.repository.create_data(
                "tournaments", new_tournament_payload
            )
            if not created_tournament or not created_tournament.get("id"):
                raise Error("Failed to duplicate tournament", 500)
            new_tournament_id = str(created_tournament["id"])

            # Clone teams and members.
            team_rows = await self.db.select(
                """
                SELECT id, team_name, status
                FROM tournament_teams
                WHERE tournament_id = $1
                ORDER BY created_at ASC
                """,
                (str(tournament_id),),
            )
            team_id_map: Dict[str, str] = {}
            for team in team_rows or []:
                old_team_id = str(team["id"])
                new_team = await self.repository.create_data(
                    "tournament_teams",
                    {
                        "tournament_id": new_tournament_id,
                        "team_name": team.get("team_name"),
                        "status": team.get("status") or "active",
                    },
                )
                team_id_map[old_team_id] = str(new_team["id"])

            if team_id_map:
                team_members = await self.db.select(
                    """
                    SELECT team_id, account_id, role, joined_at
                    FROM tournament_team_members
                    WHERE team_id = ANY($1::uuid[])
                    ORDER BY joined_at ASC
                    """,
                    (list(team_id_map.keys()),),
                )
                for tm in team_members or []:
                    mapped_team_id = team_id_map.get(str(tm.get("team_id")))
                    if not mapped_team_id:
                        continue
                    await self.repository.create_data(
                        "tournament_team_members",
                        {
                            "team_id": mapped_team_id,
                            "account_id": str(tm.get("account_id")),
                            "role": tm.get("role") or "member",
                            "joined_at": tm.get("joined_at"),
                        },
                        returning=None,
                        on_conflict=True,
                    )

            # Clone registrations and roles.
            reg_rows = await self.db.select(
                """
                SELECT *
                FROM tournament_registrations
                WHERE tournament_id = $1
                ORDER BY created_at ASC
                """,
                (str(tournament_id),),
            )
            reg_id_map: Dict[str, str] = {}
            for reg in reg_rows or []:
                old_reg_id = str(reg["id"])
                reg_payload = {
                    "tournament_id": new_tournament_id,
                    "account_id": str(reg.get("account_id")),
                    "registration_number": None,  # trigger generates fresh value
                    "status": reg.get("status"),
                    "registration_role": reg.get("registration_role") or "player",
                    "source": reg.get("source") or "self",
                    "registered_by_admin": bool(reg.get("registered_by_admin")),
                    "handicap_at_registration": reg.get("handicap_at_registration"),
                    "playing_handicap": reg.get("playing_handicap"),
                    "payment_id": reg.get("payment_id"),
                    "payment_status": reg.get("payment_status"),
                    "registration_metadata": reg.get("registration_metadata"),
                    "registered_at": reg.get("registered_at"),
                    "confirmed_at": reg.get("confirmed_at"),
                    "approved_by": reg.get("approved_by"),
                    "approval_note": reg.get("approval_note"),
                    "cancelled_at": reg.get("cancelled_at"),
                    "cancellation_reason": reg.get("cancellation_reason"),
                    "created_at": reg.get("created_at"),
                    "updated_at": reg.get("updated_at"),
                }
                new_reg = await self.repository.create_data(
                    "tournament_registrations", reg_payload
                )
                reg_id_map[old_reg_id] = str(new_reg["id"])

            if reg_id_map:
                reg_roles = await self.db.select(
                    """
                    SELECT registration_id, account_id, role, is_active
                    FROM tournament_registration_roles
                    WHERE registration_id = ANY($1::uuid[])
                    ORDER BY created_at ASC
                    """,
                    (list(reg_id_map.keys()),),
                )
                for rr in reg_roles or []:
                    new_reg_id = reg_id_map.get(str(rr.get("registration_id")))
                    if not new_reg_id:
                        continue
                    await self.repository.create_data(
                        "tournament_registration_roles",
                        {
                            "registration_id": new_reg_id,
                            "tournament_id": new_tournament_id,
                            "account_id": str(rr.get("account_id")),
                            "role": rr.get("role"),
                            "is_active": bool(rr.get("is_active")),
                        },
                        returning=None,
                        on_conflict=True,
                    )

                scorer_scopes = await self.db.select(
                    """
                    SELECT *
                    FROM tournament_scorer_permissions
                    WHERE tournament_id = $1
                    ORDER BY created_at ASC
                    """,
                    (str(tournament_id),),
                )
                for scope in scorer_scopes or []:
                    old_reg_id = str(scope.get("registration_id") or "")
                    new_reg_id = reg_id_map.get(old_reg_id)
                    if not new_reg_id:
                        continue
                    old_team_id = str(scope.get("team_id") or "")
                    mapped_team_id = team_id_map.get(old_team_id) if old_team_id else None
                    await self.repository.create_data(
                        "tournament_scorer_permissions",
                        {
                            "tournament_id": new_tournament_id,
                            "registration_id": new_reg_id,
                            "account_id": str(scope.get("account_id")),
                            "scope_type": scope.get("scope_type"),
                            "team_id": mapped_team_id,
                            "player_account_id": scope.get("player_account_id"),
                            "status": scope.get("status") or "approved",
                            "is_active": bool(scope.get("is_active", True)),
                            "approved_by": scope.get("approved_by"),
                            "approved_at": scope.get("approved_at"),
                        },
                        returning=None,
                    )

            # Clone rounds + tournament_round links + round participants + scores.
            tr_rows = await self.db.select(
                """
                SELECT *
                FROM tournament_rounds
                WHERE tournament_id = $1
                ORDER BY round_number ASC
                """,
                (str(tournament_id),),
            )
            round_id_map: Dict[str, str] = {}
            for tr in tr_rows or []:
                old_round_id = str(tr.get("round_id"))
                source_round_rows = await self.db.select(
                    "SELECT * FROM rounds WHERE id = $1 LIMIT 1",
                    (old_round_id,),
                )
                if not source_round_rows:
                    continue
                source_round = source_round_rows[0]
                new_round = await self.repository.create_data(
                    "rounds",
                    {
                        "name": source_round.get("name"),
                        "type": source_round.get("type"),
                        "game_format_id": source_round.get("game_format_id"),
                        "scorecard_id": source_round.get("scorecard_id"),
                        "code": None,
                        "hole_type": source_round.get("hole_type"),
                        "hole_count": source_round.get("hole_count"),
                        "starting_hole": source_round.get("starting_hole"),
                        "start_date": source_round.get("start_date"),
                        "start_time": source_round.get("start_time"),
                        "end_date": source_round.get("end_date"),
                        "notes": source_round.get("notes"),
                        "is_complete": source_round.get("is_complete"),
                        "skip_invitations": source_round.get("skip_invitations"),
                        "settings": source_round.get("settings"),
                        "created_by": source_round.get("created_by")
                        or actor_account_id,
                    },
                )
                new_round_id = str(new_round["id"])
                round_id_map[old_round_id] = new_round_id

                await self.repository.create_data(
                    "tournament_rounds",
                    {
                        "tournament_id": new_tournament_id,
                        "round_id": new_round_id,
                        "round_number": tr.get("round_number"),
                        "round_date": tr.get("round_date"),
                        "tee_time_start": tr.get("tee_time_start"),
                        "is_final_round": tr.get("is_final_round"),
                    },
                    returning=None,
                )

                rp_rows = await self.db.select(
                    """
                    SELECT *
                    FROM round_participants
                    WHERE round_id = $1
                    ORDER BY created_at ASC
                    """,
                    (old_round_id,),
                )
                for rp in rp_rows or []:
                    await self.repository.create_data(
                        "round_participants",
                        {
                            "round_id": new_round_id,
                            "account_id": rp.get("account_id"),
                            "tee_box_id": rp.get("tee_box_id"),
                            "starting_hole": rp.get("starting_hole"),
                            "status": rp.get("status"),
                            "is_guest": rp.get("is_guest"),
                            "green_fee_amount": rp.get("green_fee_amount"),
                            "payment_id": rp.get("payment_id"),
                            "qr_code": rp.get("qr_code"),
                            "joined_at": rp.get("joined_at"),
                        },
                        returning=None,
                        on_conflict=True,
                    )

                if include_scores:
                    rs_rows = await self.db.select(
                        """
                        SELECT *
                        FROM round_scores
                        WHERE round_id = $1
                        ORDER BY hole_number ASC, created_at ASC
                        """,
                        (old_round_id,),
                    )
                    for rs in rs_rows or []:
                        await self.repository.create_data(
                            "round_scores",
                            {
                                "round_id": new_round_id,
                                "account_id": rs.get("account_id"),
                                "entered_by": rs.get("entered_by"),
                                "tee_box_id": rs.get("tee_box_id"),
                                "hole_number": rs.get("hole_number"),
                                "strokes": rs.get("strokes"),
                                "score_version": rs.get("score_version") or 1,
                                "notes": rs.get("notes"),
                            },
                            returning=None,
                            on_conflict=True,
                        )

            if team_id_map:
                result_rows = await self.db.select(
                    """
                    SELECT *
                    FROM tournament_results
                    WHERE tournament_id = $1
                    ORDER BY created_at ASC
                    """,
                    (str(tournament_id),),
                )
                for row in result_rows or []:
                    old_team = str(row.get("team_id") or "")
                    new_team_id = team_id_map.get(old_team) if old_team else None
                    await self.repository.create_data(
                        "tournament_results",
                        {
                            "tournament_id": new_tournament_id,
                            "team_id": new_team_id,
                            "total_score": row.get("total_score") or 0,
                            "total_score_relative_to_par": row.get(
                                "total_score_relative_to_par"
                            ),
                            "rounds_played": row.get("rounds_played") or 0,
                            "position": row.get("position"),
                            "status": row.get("status") or "completed",
                        },
                        returning=None,
                    )

        await self._push_dashboard_refresh(["tournaments", "overview", "leaderboards"])
        return await self.get_tournament(new_tournament_id)

    async def _send_status_notification(self, account_id, status, tournament, reason, reg):
        # ... logic from manager ...
        msg = f"Your registration for {tournament.get('name')} has been updated."
        if status == "confirmed":
            msg = f"Your registration for {tournament.get('name')} has been confirmed!"
        elif status == "cancelled":
            msg = f"Your registration for {tournament.get('name')} has been cancelled."
            if reason:
                msg += f" Reason: {reason}"
        elif status == "waitlisted":
            msg = f"Your registration for {tournament.get('name')} has been placed on the waitlist."
        elif status == "pending":
            msg = f"Your registration for {tournament.get('name')} is pending review."
            
        try:
            await self.notification_service.publish_user_notification(
                user_id=account_id,
                notification_type="tournament_registration_status",
                title=f"Tournament Registration {status.title()}",
                message=msg,
                data={
                   "tournament_id": tournament.get("id"),
                   "tournament_name": tournament.get("name"),
                   "registration_id": reg.get("id"),
                   "status": status
                },
                action_url=f"/tournaments/{tournament.get('id')}",
                send_email=True,
                idempotency_key=f"tournament_registration_status:{reg.get('id')}:{status}",
            )
        except Exception as e:
            logger.error(f"Failed status notification: {e}")

    async def get_tournament_leaderboard(self, tournament_id: str, round_number: Optional[int] = None, group_by: Optional[str] = None):
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
            
        fmt = tournament.get("format", "individual")
        
        if group_by == "round":
            return await self._get_leaderboard_by_round(tournament_id, fmt)
            
        if fmt in ["pair", "team"]:
            result = await self.repository.get_overall_team_leaderboard(tournament_id)
            if group_by == "team":
                return self._group_team_leaderboard(result)
            return result
        else:
            return await self.repository.get_overall_individual_leaderboard(tournament_id, round_number)

    @staticmethod
    def _format_to_par(value: Optional[int]) -> str:
        if value is None:
            return "-"
        if value == 0:
            return "E"
        if isinstance(value, float) and value != int(value):
            return f"{value:+g}"
        return f"{int(value):+d}"

    @staticmethod
    def _extract_sponsor_logos(sponsorships: Any) -> List[Dict[str, Any]]:
        """
        Ordered co-branding logos for the scoreboard header, sourced from the
        tournament's `sponsorships` jsonb field: [{"label", "image_url"}, ...].
        `sponsorships` is stored as a bare array (matching the existing
        frontend schema contract, z.array(jsonObjectSchema)) -- not wrapped
        in an object. Array order is display order (e.g. a co-host first,
        TYB's own logo last).
        """
        if not isinstance(sponsorships, list):
            return []
        result: List[Dict[str, Any]] = []
        for entry in sponsorships:
            if not isinstance(entry, dict):
                continue
            image_url = str(entry.get("image_url") or "").strip()
            if not image_url:
                continue
            result.append(
                {
                    "label": str(entry.get("label") or "").strip(),
                    "image_url": image_url,
                }
            )
        return result

    @staticmethod
    def _with_snake_case_aliases(payload: Any) -> Any:
        if isinstance(payload, list):
            return [TournamentService._with_snake_case_aliases(item) for item in payload]
        if not isinstance(payload, dict):
            return payload

        out: Dict[str, Any] = {}
        for key, value in payload.items():
            aliased_value = TournamentService._with_snake_case_aliases(value)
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

    @staticmethod
    def _clean_number(value: Any) -> Any:
        """Two decimals at most, and a whole number stays an int (62.0 -> 62)."""
        number = round(float(value), 2)
        return int(number) if number == int(number) else number

    @staticmethod
    def _strokes_received_for_hole(handicap: int, stroke_index: int) -> int:
        """Same allocation as casual rounds (RoundService._strokes_received),
        so a tournament scorecard and its scoreboard never disagree."""
        from src.modules.round.service import RoundService

        if stroke_index is None or int(stroke_index or 0) <= 0:
            return 0
        return RoundService._strokes_received(int(handicap or 0), stroke_index)

    async def _enforce_score_rate_limit(
        self,
        tournament_id: str,
        scorer_account_id: str,
        limit_override: Optional[int] = None,
    ) -> None:
        limit = int(
            limit_override
            if limit_override is not None
            else config("TOURNAMENT_SCORE_RATE_LIMIT_PER_MIN", default=120, cast=int)
        )
        if limit <= 0:
            return

        # Deterministic path for integration/load testing and multi-worker consistency.
        if limit_override is not None:
            recent = await self.repository.count_recent_score_events_for_actor(
                tournament_id=tournament_id,
                actor_account_id=scorer_account_id,
                window_seconds=60,
            )
            if recent >= limit:
                raise Error("Score entry rate limit exceeded. Try again shortly.", 429)
            return
        key = f"rate:tournament_score:{tournament_id}:{scorer_account_id}"
        try:
            count = await cache.incr(key)
            if count == 1:
                await cache.expire(key, 60)
            if int(count) > limit:
                raise Error("Score entry rate limit exceeded. Try again shortly.", 429)
            if count > 0:
                return
        except Error:
            raise
        except Exception:
            pass

        # Local fallback limiter when Redis is unavailable.
        now = datetime.now(timezone.utc).timestamp()
        bucket_key = f"{tournament_id}:{scorer_account_id}"
        bucket = self._local_rate_buckets[bucket_key]
        while bucket and (now - bucket[0]) > 60:
            bucket.popleft()
        if len(bucket) >= limit:
            raise Error("Score entry rate limit exceeded. Try again shortly.", 429)
        bucket.append(now)

    async def get_tournament_scoreboard(
        self, tournament_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        if anonymous_view and not bool(tournament.get("is_public")):
            raise Error("Tournament scoreboard is not public", 403)

        participants = await self.repository.get_tournament_scoreboard_participants(
            tournament_id
        )
        rounds = await self.repository.get_tournament_rounds_for_scoreboard(
            tournament_id
        )
        summaries = await self.repository.get_tournament_scoreboard_round_summaries(
            tournament_id
        )
        hole_scores = await self.repository.get_tournament_scoreboard_hole_scores(
            tournament_id
        )
        scoring_mode = str(tournament.get("scoring_mode") or "gross").strip().lower()
        if scoring_mode not in {"gross", "net"}:
            scoring_mode = "gross"

        summaries_by_account: Dict[str, List[Dict[str, Any]]] = {}
        for row in summaries:
            account_id = str(row["account_id"])
            summaries_by_account.setdefault(account_id, []).append(row)

        holes_by_account_round: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        latest_round_activity_by_account: Dict[str, Dict[str, Any]] = {}
        for row in hole_scores:
            account_id = str(row.get("account_id"))
            round_id = str(row.get("round_id"))
            updated_at = row.get("updated_at")
            holes_by_account_round.setdefault(account_id, {}).setdefault(
                round_id, []
            ).append(
                {
                    "hole_number": int(row.get("hole_number") or 0),
                    "strokes": int(row.get("strokes") or 0),
                    "par": int(row.get("par") or 0),
                    "stroke_index": int(row.get("stroke_index") or 0),
                    "updated_at": updated_at,
                }
            )
            existing_latest = latest_round_activity_by_account.get(account_id)
            if (
                existing_latest is None
                or (updated_at is not None and updated_at > existing_latest.get("updated_at"))
            ):
                latest_round_activity_by_account[account_id] = {
                    "round_id": round_id,
                    "updated_at": updated_at,
                }

        entries: List[Dict[str, Any]] = []
        for participant in participants:
            account_id = str(participant["account_id"])
            effective_handicap = participant.get("effective_handicap")
            if effective_handicap is None:
                effective_handicap = participant.get("handicap")
            if effective_handicap is None:
                effective_handicap = participant.get("handicap_at_registration")
            # Net uses the playing handicap frozen at registration (index x
            # the tournament's handicap allowance); legacy rows without one
            # derive it from the frozen index the same way.
            frozen_playing = participant.get("playing_handicap")
            if frozen_playing not in (None, ""):
                exact_hcp = float(frozen_playing)
            else:
                exact_hcp = float(self.playing_handicap_for(effective_handicap, tournament) or 0)
            # Whole strokes go on holes by stroke index; a decimal part (24.7) is
            # spread evenly over the holes played, so a finished round is
            # exactly gross minus the handicap.
            player_hcp = int(exact_hcp)
            hcp_fraction = round(exact_hcp - player_hcp, 2)
            # Net only means something for a player whose handicap is known.
            has_handicap = frozen_playing not in (None, "") or effective_handicap is not None
            gross_to_par_total = 0
            net_to_par_total = 0
            round_rows = summaries_by_account.get(account_id, [])
            latest_round_number = -1
            latest_round_hole_values: List[Tuple[int, int]] = []
            latest_round_finished = False

            total_strokes = 0
            total_par_played = 0
            total_to_par = 0
            total_holes_played = 0
            has_any_score = False
            did_not_finish = False

            rounds_payload: List[Dict[str, Any]] = []
            current_round_for_thru: Optional[Dict[str, Any]] = None
            round_payload_by_id: Dict[str, Dict[str, Any]] = {}

            for round_info in round_rows:
                holes_played = int(round_info.get("holes_played") or 0)
                gross_round_strokes = int(round_info.get("round_strokes") or 0)
                par_played = int(round_info.get("par_played") or 0)
                total_par = int(round_info.get("total_par") or 0)
                hole_count = int(round_info.get("hole_count") or 18)
                is_complete = bool(round_info.get("is_complete"))
                round_id = str(round_info.get("round_id"))
                round_holes = holes_by_account_round.get(account_id, {}).get(round_id, [])
                net_round_strokes = 0
                round_hole_values: List[Tuple[int, int]] = []
                # To par over the holes actually played *that have a par on
                # the round's scorecard* -- a stray score with no matching
                # hole would otherwise add strokes with no par to offset.
                to_par_over_known_holes = 0
                round_gross_over = 0
                round_net_over = 0
                if round_holes:
                    for hole in round_holes:
                        gross = int(hole.get("strokes") or 0)
                        stroke_index = int(hole.get("stroke_index") or 0)
                        net = gross - self._strokes_received_for_hole(
                            player_hcp, stroke_index
                        )
                        net_round_strokes += net
                        round_hole_values.append(
                            (
                                int(hole.get("hole_number") or 0),
                                net if scoring_mode == "net" else gross,
                            )
                        )
                        hole_par = int(hole.get("par") or 0)
                        if hole_par > 0:
                            to_par_over_known_holes += (
                                (net if scoring_mode == "net" else gross) - hole_par
                            )
                            round_gross_over += gross - hole_par
                            round_net_over += net - hole_par
                if round_holes and hcp_fraction:
                    fraction_strokes = hcp_fraction * len(round_holes) / max(hole_count, 1)
                    net_round_strokes = self._clean_number(net_round_strokes - fraction_strokes)
                    round_net_over = self._clean_number(round_net_over - fraction_strokes)
                    if scoring_mode == "net":
                        to_par_over_known_holes = self._clean_number(
                            to_par_over_known_holes - fraction_strokes
                        )
                round_strokes = (
                    net_round_strokes
                    if scoring_mode == "net" and holes_played > 0
                    else gross_round_strokes
                )

                round_to_par: Optional[int] = None
                round_thru = "-"
                if holes_played > 0:
                    has_any_score = True
                    total_strokes += round_strokes
                    total_par_played += par_played
                    total_holes_played += holes_played
                    round_to_par = (
                        to_par_over_known_holes
                        if round_holes
                        else round_strokes - par_played
                    )
                    total_to_par += round_to_par
                    if not round_holes:
                        round_gross_over = gross_round_strokes - par_played
                        round_net_over = net_round_strokes - par_played
                    gross_to_par_total += round_gross_over
                    net_to_par_total += round_net_over
                    # Started a round that has since been closed without
                    # finishing it.
                    if is_complete and holes_played < hole_count:
                        did_not_finish = True
                    # THRU is progress count (holes played), not max hole number entered.
                    round_thru = "F" if (is_complete or holes_played >= hole_count) else str(holes_played)
                    current_round_for_thru = round_info
                    round_number_value = int(round_info.get("round_number") or 0)
                    if round_number_value >= latest_round_number:
                        latest_round_number = round_number_value
                        latest_round_hole_values = round_hole_values
                        latest_round_finished = holes_played >= hole_count

                rounds_payload.append(
                    {
                        "round_id": str(round_info["round_id"]),
                        "round_number": int(round_info["round_number"]),
                        "holes_played": holes_played,
                        "thru": round_thru,
                        "strokes": round_strokes if holes_played > 0 else None,
                        "gross_strokes": gross_round_strokes if holes_played > 0 else None,
                        "net_strokes": net_round_strokes if holes_played > 0 else None,
                        "par_played": par_played if holes_played > 0 else None,
                        "total_par": total_par,
                        "to_par": round_to_par,
                        "to_par_label": self._format_to_par(round_to_par),
                        "gross_to_par": round_gross_over if holes_played > 0 else None,
                        "net_to_par": round_net_over if holes_played > 0 else None,
                        "is_complete": is_complete,
                    }
                )
                round_payload_by_id[str(round_info["round_id"])] = rounds_payload[-1]

            tournament_to_par: Optional[int] = None
            thru = "-"
            today: Optional[int] = None
            today_round_id: Optional[str] = None
            if has_any_score:
                tournament_to_par = total_to_par
                latest_activity = latest_round_activity_by_account.get(account_id)
                if latest_activity is not None:
                    today_round_id = str(latest_activity.get("round_id"))
                elif current_round_for_thru:
                    today_round_id = str(current_round_for_thru.get("round_id"))

                active_round_payload = (
                    round_payload_by_id.get(today_round_id) if today_round_id else None
                )
                if active_round_payload is not None:
                    thru = str(active_round_payload.get("thru") or "-")
                    today = active_round_payload.get("to_par")
            today_holes = []
            if today_round_id:
                today_holes = sorted(
                    holes_by_account_round.get(account_id, {}).get(today_round_id, []),
                    key=lambda h: int(h.get("hole_number") or 0),
                )
                for hole in today_holes:
                    gross = int(hole.get("strokes") or 0)
                    stroke_index = int(hole.get("stroke_index") or 0)
                    par = int(hole.get("par") or 0)
                    net = gross - self._strokes_received_for_hole(player_hcp, stroke_index)
                    hole["net"] = net
                    hole["to_par"] = (net - par) if scoring_mode == "net" else (gross - par)
                    hole.pop("stroke_index", None)
                    hole.pop("updated_at", None)

            entry_status_override = str(participant.get("entry_status_override") or "").strip().lower()
            if entry_status_override in ("dq", "nr"):
                entry_status = entry_status_override
            elif participant.get("is_withdrawn"):
                entry_status = "withdrawn"
            elif did_not_finish:
                entry_status = "dnf"
            else:
                entry_status = "active"

            # DQ and NR: suppress all scores — the board shows only the status label.
            if entry_status in ("dq", "nr"):
                has_any_score = False
                total_strokes = 0
                total_to_par = 0
                tournament_to_par = None
                today = None
                thru = "–"
                today_holes = []
                rounds_payload = []
                gross_to_par_total = 0
                net_to_par_total = 0
                total_par_played = 0
                total_holes_played = 0

            entries.append(
                {
                    "account_id": account_id,
                    "entry_status": entry_status,
                    "division": self.division_label(
                        self._clean_number(exact_hcp) if has_handicap else None,
                        participant.get("gender"),
                        tournament.get("divisions"),
                        bool(participant.get("veteran")),
                    ),
                    "veteran": bool(participant.get("veteran")),
                    "player": {
                        "first_name": participant.get("first_name"),
                        "last_name": participant.get("last_name"),
                        "display_name": participant.get("display_name_override")
                        or f"{participant.get('first_name', '')} {participant.get('last_name', '')}".strip(),
                        "username": participant.get("username"),
                        "tybid": participant.get("tybid"),
                        "profile_image_url": participant.get("profile_image_url"),
                        "handicap": (
                            float(effective_handicap)
                            if effective_handicap is not None
                            else None
                        ),
                        # None (not 0) when no handicap is known, so screens show a dash, not "HCP 0".
                        "playing_handicap": self._clean_number(exact_hcp) if has_handicap else None,
                    },
                    "has_score": has_any_score,
                    "finished": bool(has_any_score and latest_round_finished),
                    "_countback": countback_key(latest_round_hole_values),
                    "scoring_mode": scoring_mode,
                    "total_strokes": total_strokes if has_any_score else None,
                    "total_gross_strokes": (
                        sum(
                            int(rp.get("gross_strokes") or 0)
                            for rp in rounds_payload
                            if rp.get("holes_played")
                        )
                        if has_any_score
                        else None
                    ),
                    "total_net_strokes": (
                        self._clean_number(
                            sum(
                                rp.get("net_strokes") or 0
                                for rp in rounds_payload
                                if rp.get("holes_played")
                            )
                        )
                        if has_any_score
                        else None
                    ),
                    "par_played": total_par_played if has_any_score else None,
                    "to_par": tournament_to_par,
                    "to_par_label": self._format_to_par(tournament_to_par),
                    # Both views, whatever the tournament's scoring mode: the admin
                    # scoreboard can show gross and net side by side.
                    "has_handicap": has_handicap,
                    "gross_to_par": gross_to_par_total if has_any_score else None,
                    "net_to_par": self._clean_number(net_to_par_total) if has_any_score else None,
                    "today": today,
                    "today_label": self._format_to_par(today),
                    "thru": thru,
                    "today_round_id": today_round_id,
                    "today_holes": today_holes,
                    "holes_played": total_holes_played,
                    "rounds": rounds_payload,
                    "round_splits": {
                        f"r{int(rp['round_number'])}": {
                            "strokes": rp.get("strokes"),
                            "par_played": rp.get("par_played"),
                            "total_par": rp.get("total_par"),
                            "to_par": rp.get("to_par"),
                            "to_par_label": rp.get("to_par_label"),
                            "thru": rp.get("thru"),
                            "is_complete": rp.get("is_complete"),
                        }
                        for rp in rounds_payload
                    },
                }
            )

        handicap_cfg = await self.get_handicap_config(tournament_id)

        # Ranked players (scored, still in) first by to-par over holes
        # played; then players yet to score; withdrawn / DNF entries last.
        def _rank_group(row: Dict[str, Any]) -> int:
            if row.get("entry_status") in {"withdrawn", "dnf", "dq", "nr"}:
                return 2
            return 0 if row["has_score"] else 1

        # Admin switch "rank by holes completed first": whoever has completed the
        # most holes leads, then the best score; "thru 1 at -2" no longer outranks
        # a player on 11 holes. The same order feeds the app and the live-score push.
        holes_first = bool(handicap_cfg.get("sort_by_holes_first"))
        entries.sort(
            key=lambda row: (
                _rank_group(row),
                -int(row.get("holes_played") or 0) if holes_first else 0,
                row["to_par"] if row["to_par"] is not None else 9999,
                row["total_strokes"] if row["total_strokes"] is not None else 9999,
                -int(row.get("holes_played") or 0),
                row["player"].get("display_name") or "",
            )
        )

        # Level players are split by countback (latest round's back 9, last
        # 6, last 3, last hole) only once all of them have finished; anyone
        # still on course shares the position ("T3").
        ranked_entries = [row for row in entries if _rank_group(row) == 0]
        assign_tied_positions(
            ranked_entries,
            # Level = same to-par; total strokes only differ between players
            # who've played different numbers of holes, which isn't a tiebreak.
            score_key=(
                (lambda row: (int(row.get("holes_played") or 0), row["to_par"]))
                if holes_first
                else (lambda row: row["to_par"])
            ),
            is_finished=lambda row: bool(row.get("finished")),
            countback=lambda row: row.get("_countback"),
        )
        entries = ranked_entries + [row for row in entries if _rank_group(row) != 0]
        for row in entries:
            row.pop("_countback", None)
            if _rank_group(row) != 0:
                row["position"] = None
                row["position_label"] = {
                    "withdrawn": "WD",
                    "dnf": "DNF",
                    "dq": "DQ",
                    "nr": "NR",
                }.get(row.get("entry_status"), "-")
                row["position_display"] = row["position_label"]
                row["countback_applied"] = False

        cut_enabled = bool(tournament.get("cut_enabled"))
        cut_after_round = int(tournament.get("cut_after_round") or 0)
        cut_top_n = int(tournament.get("cut_top_n") or 0)
        completed_round_numbers = [
            int(r.get("round_number") or 0)
            for r in rounds
            if bool(r.get("is_complete"))
        ]
        latest_completed_round = (
            max(completed_round_numbers) if completed_round_numbers else 0
        )
        cut_active = (
            cut_enabled
            and cut_after_round > 0
            and cut_top_n > 0
            and latest_completed_round >= cut_after_round
        )
        cutline: Dict[str, Any] = {
            "enabled": cut_enabled,
            "active": cut_active,
            "after_round": cut_after_round if cut_enabled else None,
            "top_n": cut_top_n if cut_enabled else None,
            "evaluated_round": latest_completed_round if cut_active else None,
            "cut_to_par": None,
            "cut_to_par_label": None,
            "cut_total_strokes": None,
            "ties_at_cut": 0,
            "qualified_count": 0,
        }

        for row in entries:
            row["cut_status"] = None

        if cut_active:
            scored_entries = [row for row in entries if _rank_group(row) == 0]
            threshold_index = min(cut_top_n, len(scored_entries)) - 1
            if threshold_index >= 0:
                cut_reference = scored_entries[threshold_index]
                cut_to_par = cut_reference.get("to_par")
                cut_total_strokes = cut_reference.get("total_strokes")
                ties_at_cut = sum(
                    1
                    for row in scored_entries
                    if row.get("to_par") == cut_to_par
                    and row.get("total_strokes") == cut_total_strokes
                )
                qualified_count = sum(
                    1
                    for row in scored_entries
                    if (
                        (row.get("to_par"), row.get("total_strokes"))
                        <= (cut_to_par, cut_total_strokes)
                    )
                )

                cutline.update(
                    {
                        "cut_to_par": cut_to_par,
                        "cut_to_par_label": self._format_to_par(cut_to_par),
                        "cut_total_strokes": cut_total_strokes,
                        "ties_at_cut": ties_at_cut,
                        "qualified_count": qualified_count,
                    }
                )

                for row in entries:
                    if row.get("entry_status") in {"withdrawn", "dnf", "dq", "nr"}:
                        row["cut_status"] = "out"
                        continue
                    if not row.get("has_score"):
                        row["cut_status"] = "pending"
                        continue
                    in_cut = (
                        (row.get("to_par"), row.get("total_strokes"))
                        <= (cut_to_par, cut_total_strokes)
                    )
                    row["cut_status"] = "in" if in_cut else "out"

        return {
            "tournament": {
                "id": str(tournament["id"]),
                "name": tournament.get("name"),
                "status": tournament.get("status"),
                "format": tournament.get("format"),
                "number_of_rounds": int(tournament.get("number_of_rounds") or 1),
                "scoring_opens_at": str(tournament.get("scoring_opens_at")) if tournament.get("scoring_opens_at") else None,
                "start_date": str(tournament.get("start_date")) if tournament.get("start_date") else None,
                "end_date": str(tournament.get("end_date")) if tournament.get("end_date") else None,
                "cut_enabled": bool(tournament.get("cut_enabled")),
                "cut_after_round": int(tournament.get("cut_after_round") or 0)
                if tournament.get("cut_enabled")
                else None,
                "cut_top_n": int(tournament.get("cut_top_n") or 0)
                if tournament.get("cut_enabled")
                else None,
                "sponsor_logos": self._extract_sponsor_logos(
                    tournament.get("sponsorships")
                ),
                # Admin switch: show each player's handicap index and day handicap.
                "show_handicaps": handicap_cfg["show_on_scoreboard"],
                "show_gross_net": handicap_cfg["show_gross_net"],
                "sort_by_holes_first": handicap_cfg["sort_by_holes_first"],
            },
            "rounds": [
                {
                    "round_id": str(r["round_id"]),
                    "round_number": int(r["round_number"]),
                    "name": r.get("round_name"),
                    "hole_count": int(r.get("hole_count") or 18),
                    "is_complete": bool(r.get("is_complete")),
                }
                for r in rounds
            ],
            "cutline": cutline,
            "entries": entries,
        }

    async def get_missing_scores(self, tournament_id: str) -> Dict[str, Any]:
        """Admin: every hole with no recorded score, and the marshal responsible for it.

        A hole counts as *missing* when the player has scores on holes played both
        before and after it (from their starting tee): it was skipped or never sent.
        Holes before their first score or after their last are not flagged (not
        reached yet, or the player was not there), and a lone stray score flags nothing."""
        rows = await self.db.select(
            """
            SELECT tr.round_number, tr.round_id, rp.account_id,
                   COALESCE(NULLIF(TRIM(reg.registration_metadata->>'display_name'), ''),
                            NULLIF(TRIM(COALESCE(a.first_name,'') || ' ' || COALESCE(a.last_name,'')), ''), a.username) AS player,
                   COALESCE(rp.starting_hole, 1) AS starting_hole,
                   h.hole_number, h.par,
                   rs.strokes, rs.updated_at,
                   NULLIF(TRIM(COALESCE(m.first_name,'') || ' ' || COALESCE(m.last_name,'')), '') AS entered_by
            FROM tournament_rounds tr
            JOIN rounds r ON r.id = tr.round_id
            JOIN round_participants rp ON rp.round_id = tr.round_id
            JOIN accounts a ON a.id = rp.account_id
            JOIN tournament_registrations reg
              ON reg.tournament_id = tr.tournament_id AND reg.account_id = rp.account_id
             AND reg.status <> 'cancelled' AND reg.registration_role = 'player'
            JOIN scorecard_holes sh ON sh.scorecard_id = r.scorecard_id
            JOIN holes h ON h.id = sh.hole_id
            LEFT JOIN round_scores rs
              ON rs.round_id = tr.round_id AND rs.account_id = rp.account_id AND rs.hole_number = h.hole_number
            LEFT JOIN accounts m ON m.id = rs.entered_by
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number, player, h.hole_number
            """,
            (tournament_id,),
        )
        assign_rows = await self.db.select(
            """
            SELECT NULLIF(TRIM(COALESCE(a.first_name, '') || ' ' || COALESCE(a.last_name, '')), '') AS marshal,
                   COALESCE(array_agg(h.hole_number) FILTER (WHERE h.hole_number IS NOT NULL), ARRAY[]::smallint[]) AS holes
            FROM tournament_scorer_permissions p
            JOIN tournament_registrations m ON m.id = p.registration_id AND m.status <> 'cancelled'
            JOIN accounts a ON a.id = p.account_id
            LEFT JOIN tournament_scorer_permission_holes h ON h.permission_id = p.id
            WHERE p.tournament_id = $1 AND p.is_active = true AND p.status = 'approved' AND p.scope_type = 'tournament'
            GROUP BY p.id, a.first_name, a.last_name
            """,
            (tournament_id,),
        )
        by_hole: Dict[int, List[str]] = defaultdict(list)
        any_hole: List[str] = []
        for ar in assign_rows or []:
            name = ar.get("marshal")
            if not name:
                continue
            hs = [int(x) for x in (ar.get("holes") or [])]
            if hs:
                for hn in hs:
                    if name not in by_hole[hn]:
                        by_hole[hn].append(name)
            elif name not in any_hole:
                any_hole.append(name)

        # group by (round, player) and walk the holes in the order that player teed off
        players: Dict[Any, Dict[str, Any]] = {}
        for r in rows or []:
            key = (int(r["round_number"]), str(r["account_id"]))
            pl = players.setdefault(
                key,
                {"round_number": int(r["round_number"]), "account_id": str(r["account_id"]), "player": r["player"],
                 "start": int(r["starting_hole"]), "holes": []},
            )
            pl["holes"].append(r)
        missing: List[Dict[str, Any]] = []
        pending_total = 0
        for pl in players.values():
            total = len(pl["holes"]) or 18
            ordered = sorted(pl["holes"], key=lambda h: (int(h["hole_number"]) - pl["start"]) % total)
            scored_idx = [i for i, h in enumerate(ordered) if h["strokes"] is not None]
            first_idx = min(scored_idx, default=-1)
            last_idx = max(scored_idx, default=-1)
            latest = max((h for h in ordered if h["strokes"] is not None), key=lambda h: h["updated_at"], default=None)
            # Only holes with scores on both sides count: that is a skipped hole. A player with
            # one stray score (absent, or entered by mistake) has no span, so nothing is flagged.
            has_span = len(scored_idx) >= 2
            for i, h in enumerate(ordered):
                if h["strokes"] is not None:
                    continue
                hn = int(h["hole_number"])
                if has_span and first_idx < i < last_idx:
                    missing.append(
                        {
                            "round_number": pl["round_number"],
                            "account_id": pl["account_id"],
                            "player": pl["player"],
                            "hole_number": hn,
                            "par": int(h["par"]) if h.get("par") is not None else None,
                            "marshals": by_hole.get(hn) or [],
                            "any_marshal": any_hole,
                            "last_recorded_by": (latest or {}).get("entered_by"),
                            "players_started_on": pl["start"],
                        }
                    )
                else:
                    pending_total += 1
        by_hole_summary: Dict[int, Dict[str, Any]] = {}
        for m in missing:
            hs = by_hole_summary.setdefault(m["hole_number"], {"hole_number": m["hole_number"], "marshals": m["marshals"], "players": 0})
            hs["players"] += 1
        return {
            "missing": missing,
            "missing_count": len(missing),
            "players_affected": len({m["account_id"] for m in missing}),
            "pending_count": pending_total,
            "by_hole": [by_hole_summary[k] for k in sorted(by_hole_summary)],
        }

    async def remove_player_score(
        self,
        tournament_id: str,
        round_id: str,
        account_id: str,
        hole_number: int,
        actor_account_id: str,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Admin: delete one hole's score for a player. Logged in the audit trail
        and pushed to the live scoreboard straight away."""
        link = await self.db.select(
            "SELECT 1 FROM tournament_rounds WHERE tournament_id = $1 AND round_id = $2 LIMIT 1",
            (tournament_id, round_id),
        )
        if not link:
            raise Error("Round is not linked to this tournament", 404)
        async with self.db.transaction():
            existing = await self.repository.get_round_score_row_for_update(
                round_id, account_id, int(hole_number)
            )
            if not existing:
                raise Error("No score recorded for that hole", 404)
            await self.db.commit(
                "DELETE FROM round_scores WHERE id = $1", (str(existing["id"]),)
            )
            await self.repository.create_tournament_score_audit_log(
                tournament_id=tournament_id,
                round_id=round_id,
                account_id=account_id,
                hole_number=int(hole_number),
                actor_account_id=actor_account_id,
                old_strokes=existing.get("strokes"),
                new_strokes=0,
                old_version=existing.get("score_version"),
                new_version=int(existing.get("score_version") or 1) + 1,
                reason=reason or "Score removed by admin",
                metadata={"source": "admin_score_removal", "action": "removed"},
            )
        event_payload = {
            "tournamentId": tournament_id,
            "roundId": round_id,
            "saved": [],
            "removed": [{"accountId": account_id, "holeNumber": int(hole_number)}],
        }
        event_row = await self.repository.create_tournament_score_event(
            tournament_id=tournament_id,
            round_id=round_id,
            actor_account_id=actor_account_id,
            payload=event_payload,
        )
        sequence = int((event_row or {}).get("sequence") or 0)
        await self.publish_tournament_scoreboard(tournament_id, sequence=sequence)
        await self.dashboard_realtime.publish_round_scores(str(round_id))
        return {
            "removed": True,
            "account_id": account_id,
            "hole_number": int(hole_number),
            "old_strokes": existing.get("strokes"),
        }

    async def reset_tournament_scoreboard(
        self, tournament_id: str, actor_account_id: str
    ) -> Dict[str, Any]:
        """Wipe every score, event and audit row for a tournament and refresh the live board."""
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        round_ids = await self.db.select(
            "SELECT round_id FROM tournament_rounds WHERE tournament_id = $1",
            (tournament_id,),
        )
        round_id_list = [str(r["round_id"]) for r in round_ids]

        scores_deleted = 0
        events_deleted = 0
        audit_deleted = 0

        async with self.db.transaction():
            if round_id_list:
                deleted_scores = await self.db.select(
                    "DELETE FROM round_scores WHERE round_id = ANY($1::uuid[]) RETURNING id",
                    (round_id_list,),
                )
                scores_deleted = len(deleted_scores or [])

            deleted_events = await self.db.select(
                "DELETE FROM tournament_score_events WHERE tournament_id = $1 RETURNING id",
                (tournament_id,),
            )
            events_deleted = len(deleted_events or [])

            deleted_audit = await self.db.select(
                "DELETE FROM tournament_score_audit_logs WHERE tournament_id = $1 RETURNING id",
                (tournament_id,),
            )
            audit_deleted = len(deleted_audit or [])

        await self._emit_tournament_scoreboard_refresh(tournament_id)
        await self._push_dashboard_refresh(["leaderboards", "rounds", "tournaments", "overview"])

        logger.info(
            "Scoreboard reset for tournament %s by %s: scores=%d events=%d audit=%d",
            tournament_id, actor_account_id, scores_deleted, events_deleted, audit_deleted,
        )

        return {
            "tournament_id": tournament_id,
            "scores_deleted": scores_deleted,
            "events_deleted": events_deleted,
            "audit_logs_deleted": audit_deleted,
            "rounds_affected": len(round_id_list),
        }

    async def get_player_scorecard(
        self, tournament_id: str, account_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        """One player's full score sheet for the scoreboard dialog: every hole of
        every round with strokes, net, when it was recorded and by which marshal."""
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)
        if anonymous_view and not bool(tournament.get("is_public")):
            raise Error("Tournament scoreboard is not public", 403)
        reg_rows = await self.db.select(
            """
            SELECT a.first_name, a.last_name, a.tybid, tr.handicap_at_registration, tr.playing_handicap,
                   NULLIF(TRIM(tr.registration_metadata->>'display_name'), '') AS display_name_override
            FROM tournament_registrations tr
            JOIN accounts a ON a.id = tr.account_id
            WHERE tr.tournament_id = $1 AND tr.account_id = $2::uuid AND tr.status <> 'cancelled'
            ORDER BY (tr.registration_role = 'player') DESC
            LIMIT 1
            """,
            (tournament_id, account_id),
        )
        if not reg_rows:
            raise Error("Player not found in this tournament", 404)
        reg = reg_rows[0]
        index = reg.get("handicap_at_registration")
        day_hcp = reg.get("playing_handicap")
        has_handicap = day_hcp is not None or index is not None
        exact_hcp = float(day_hcp) if day_hcp is not None else float(
            self.playing_handicap_for(index, tournament) or 0
        )
        player_hcp = int(exact_hcp)
        hcp_fraction = round(exact_hcp - player_hcp, 2)
        rows = await self.db.select(
            """
            SELECT tr.round_number, tr.round_id, r.is_complete, h.hole_number, h.par, h.stroke_index,
                   COALESCE(rp.starting_hole, 1) AS starting_hole, COUNT(*) OVER (PARTITION BY tr.round_id) AS hole_total,
                   rs.strokes, rs.created_at, rs.updated_at,
                   NULLIF(TRIM(COALESCE(m.first_name, '') || ' ' || COALESCE(m.last_name, '')), '') AS marshal
            FROM tournament_rounds tr
            JOIN rounds r ON r.id = tr.round_id
            JOIN scorecard_holes sh ON sh.scorecard_id = r.scorecard_id
            JOIN holes h ON h.id = sh.hole_id
            LEFT JOIN round_scores rs
              ON rs.round_id = tr.round_id AND rs.account_id = $2::uuid AND rs.hole_number = h.hole_number
            LEFT JOIN accounts m ON m.id = rs.entered_by
            LEFT JOIN round_participants rp ON rp.round_id = tr.round_id AND rp.account_id = $2::uuid
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number, h.hole_number
            """,
            (tournament_id, account_id),
        )
        # Who is assigned to which hole (marshals with no hole limit cover every hole).
        assign_rows = await self.db.select(
            """
            SELECT p.id AS permission_id,
                   NULLIF(TRIM(COALESCE(a.first_name, '') || ' ' || COALESCE(a.last_name, '')), '') AS marshal,
                   COALESCE(array_agg(h.hole_number) FILTER (WHERE h.hole_number IS NOT NULL), ARRAY[]::smallint[]) AS holes
            FROM tournament_scorer_permissions p
            JOIN tournament_registrations m ON m.id = p.registration_id AND m.status <> 'cancelled'
            JOIN accounts a ON a.id = p.account_id
            LEFT JOIN tournament_scorer_permission_holes h ON h.permission_id = p.id
            WHERE p.tournament_id = $1 AND p.is_active = true AND p.status = 'approved'
              AND (p.scope_type = 'tournament' OR (p.scope_type = 'player' AND p.player_account_id = $2::uuid))
            GROUP BY p.id, a.first_name, a.last_name
            """,
            (tournament_id, account_id),
        )
        by_hole: Dict[int, List[str]] = defaultdict(list)
        anyone: List[str] = []
        for ar in assign_rows or []:
            if not ar.get("marshal"):
                continue
            hs = [int(x) for x in (ar.get("holes") or [])]
            if hs:
                for hn in hs:
                    if ar["marshal"] not in by_hole[hn]:
                        by_hole[hn].append(ar["marshal"])
            elif ar["marshal"] not in anyone:
                anyone.append(ar["marshal"])
        rounds: Dict[int, Dict[str, Any]] = {}
        for row in rows or []:
            rn = int(row["round_number"])
            rd = rounds.setdefault(
                rn,
                {
                    "round_number": rn,
                    "round_id": str(row["round_id"]),
                    "is_complete": bool(row.get("is_complete")),
                    "starting_hole": int(row.get("starting_hole") or 1),
                    "hole_total": int(row.get("hole_total") or 18),
                    "holes": [],
                },
            )
            strokes = row.get("strokes")
            par = int(row.get("par") or 0)
            si = int(row.get("stroke_index") or 0)
            received = self._strokes_received_for_hole(player_hcp, si) if has_handicap else 0
            rd["holes"].append(
                {
                    "hole_number": int(row["hole_number"]),
                    "par": par or None,
                    "stroke_index": si or None,
                    "strokes": int(strokes) if strokes is not None else None,
                    "strokes_received": received,
                    "net": (int(strokes) - received) if strokes is not None and has_handicap else None,
                    "recorded_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
                    "marshal": row.get("marshal"),
                    "status": "scored" if strokes is not None else "pending",
                    # Pending holes: the marshal(s) whose job it is to send this score.
                    "awaiting": [] if strokes is not None else (by_hole.get(int(row["hole_number"])) or []),
                }
            )
        for rd in rounds.values():
            # Play order starts at the hole the group teed off from (10th tee = back nine first).
            start, total = rd["starting_hole"], max(1, rd["hole_total"])
            rd["holes"].sort(key=lambda h: (h["hole_number"] - start) % total)
            rd["pending_holes"] = [h["hole_number"] for h in rd["holes"] if h["status"] == "pending"]
            nxt = next((h for h in rd["holes"] if h["status"] == "pending"), None)
            rd["next_hole"] = nxt["hole_number"] if nxt else None
            rd["any_marshal"] = anyone
            played = [h for h in rd["holes"] if h["strokes"] is not None]
            rd["holes_played"] = len(played)
            rd["gross_total"] = sum(h["strokes"] for h in played) if played else None
            rd["net_total"] = (
                self._clean_number(
                    sum(h["net"] for h in played if h["net"] is not None)
                    - hcp_fraction * len(played) / max(rd["hole_total"], 1)
                )
                if played and has_handicap
                else None
            )
            rd["par_played"] = sum(h["par"] or 0 for h in played) if played else None
        name = reg.get("display_name_override") or " ".join(
            x for x in (reg.get("first_name"), reg.get("last_name")) if x
        ).strip()
        return {
            "player": {
                "account_id": account_id,
                "display_name": name,
                "handicap_index": float(index) if index is not None else None,
                "day_handicap": self._clean_number(day_hcp) if day_hcp is not None else None,
                "has_handicap": has_handicap,
            },
            "rounds": [rounds[k] for k in sorted(rounds)],
        }

    async def publish_tournament_scoreboard(
        self, tournament_id: str, sequence: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        try:
            scoreboard = await self.get_tournament_scoreboard(tournament_id)
        except Exception as exc:
            logger.error(
                "Failed to build tournament scoreboard for tournament_id=%s error=%s",
                tournament_id,
                exc,
            )
            return None

        payload = {
            "type": "tournament_scoreboard_update",
            "tournamentId": str(tournament_id),
            "scoreboard": self._with_snake_case_aliases(scoreboard),
        }

        if sequence is not None:
            payload["sequence"] = sequence

        try:
            # Public channel: no membership IDs.
            await self.dashboard_realtime._broadcast_payload(
                f"tournament:{tournament_id}:scoreboard", drop_member_ids(payload)
            )
        except Exception as exc:
            logger.error(
                "Failed to broadcast tournament scoreboard for tournament_id=%s error=%s",
                tournament_id,
                exc,
            )
        return payload

    async def get_tournament_scoreboard_schema(
        self, tournament_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        """
        Provide frontend-facing contract + live example for tournament scoreboard events.
        """
        scoreboard = await self.get_tournament_scoreboard(
            tournament_id, anonymous_view=anonymous_view
        )
        round_splits_keys = sorted(
            {
                key
                for entry in (scoreboard.get("entries") or [])
                for key in (entry.get("round_splits") or {}).keys()
            }
        )
        payload_example = {
            "type": "tournament_scoreboard_update",
            "tournamentId": str(tournament_id),
            "scoreboard": self._with_snake_case_aliases(scoreboard),
        }
        return {
            "channel": f"tournament:{tournament_id}:scoreboard",
            "event_type": "tournament_scoreboard_update",
            "contract_version": "2026-05-20",
            "round_splits_keys": round_splits_keys,
            "field_guide": {
                "entries[].position": "Numeric rank; ties share same value.",
                "entries[].positionLabel": "Display rank, e.g. 1, T2.",
                "entries[].toPar": "Cumulative score relative to par.",
                "entries[].today": "Current round relative-to-par.",
                "entries[].thru": "Current progress, hole number or F.",
                "entries[].todayRoundId": "Round currently used for today/thru metrics.",
                "entries[].todayHoles[]": "Hole-by-hole scores for the current round.",
                "entries[].roundSplits.rN": "Per-round split object keyed by round number.",
                "entries[].roundSplits.rN.parPlayed": "Par total counted for that round split.",
                "entries[].roundSplits.rN.totalPar": "Full round par for that round (entire scorecard).",
                "entries[].cutStatus": "in | out | pending | null (when cut inactive).",
                "cutline": "Cut threshold metadata once cut becomes active.",
            },
            "payload_schema": {
                "type": "string",
                "tournamentId": "string",
                "scoreboard": {
                    "tournament": {
                        "id": "string",
                        "name": "string",
                        "status": "string",
                        "format": "string",
                        "numberOfRounds": "number",
                        "startDate": "string|null",
                        "endDate": "string|null",
                        "cutEnabled": "boolean",
                        "cutAfterRound": "number|null",
                        "cutTopN": "number|null",
                    },
                    "rounds": "array",
                    "cutline": "object",
                    "entries": "array",
                },
            },
            "payload_example": payload_example,
        }

    async def export_tournament_scoreboard(
        self,
        tournament_id: str,
        export_format: str = "csv",
        anonymous_view: bool = False,
    ) -> Dict[str, Any]:
        scoreboard = await self.get_tournament_scoreboard(
            tournament_id=tournament_id,
            anonymous_view=anonymous_view,
        )
        fmt = str(export_format or "csv").strip().lower()
        if fmt not in {"csv", "xlsx", "pdf"}:
            raise Error("format must be one of: csv, xlsx, pdf", 400)

        tournament = scoreboard.get("tournament") or {}
        entries = scoreboard.get("entries") or []
        rounds = scoreboard.get("rounds") or []
        round_numbers = [int(r.get("round_number") or 0) for r in rounds if r.get("round_number")]

        headers = [
            "position",
            "position_label",
            "account_id",
            "player_name",
            "tybid",
            "today_label",
            "thru",
            "total_strokes",
            "par_played",
            "to_par_label",
        ] + [f"r{rn}_to_par_label" for rn in round_numbers]

        rows: List[Dict[str, Any]] = []
        for item in entries:
            player = item.get("player") or {}
            round_splits = item.get("round_splits") or {}
            row = {
                "position": item.get("position"),
                "position_label": item.get("position_label"),
                "account_id": item.get("account_id"),
                "player_name": player.get("display_name")
                or f"{player.get('first_name', '')} {player.get('last_name', '')}".strip(),
                "tybid": player.get("tybid"),
                "today_label": item.get("today_label"),
                "thru": item.get("thru"),
                "total_strokes": item.get("total_strokes"),
                "par_played": item.get("par_played"),
                "to_par_label": item.get("to_par_label"),
            }
            for rn in round_numbers:
                rs = round_splits.get(f"r{rn}") or {}
                row[f"r{rn}_to_par_label"] = rs.get("to_par_label")
            rows.append(row)

        safe_name = str(tournament.get("name") or "tournament").replace(" ", "_")
        ext_map = {"csv": "csv", "xlsx": "xlsx", "pdf": "pdf"}
        mime_map = {
            "csv": "text/csv",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "pdf": "application/pdf",
        }
        filename = f"{safe_name}_scoreboard.{ext_map[fmt]}"

        if fmt == "csv":
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=headers)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: row.get(k) for k in headers})
            content = buffer.getvalue().encode("utf-8")
            return {"filename": filename, "content_type": mime_map[fmt], "content": content}

        if fmt == "xlsx":
            from openpyxl import Workbook

            wb = Workbook()
            ws = wb.active
            ws.title = "Scoreboard"
            ws.append(headers)
            for row in rows:
                ws.append([row.get(h) for h in headers])
            out = io.BytesIO()
            wb.save(out)
            return {"filename": filename, "content_type": mime_map[fmt], "content": out.getvalue()}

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

    async def get_public_scoreboards(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        query_filters: Dict[str, Any] = dict(filters or {})
        query_filters["is_public"] = True
        query_filters["is_active"] = True

        tournaments_result = await self.repository.get_tournament_with_counts(
            query_filters
        )
        tournaments = tournaments_result.get("data", []) if isinstance(
            tournaments_result, dict
        ) else []
        meta = tournaments_result.get("meta", {}) if isinstance(
            tournaments_result, dict
        ) else {}

        scoreboards: List[Dict[str, Any]] = []
        for tournament in tournaments:
            tournament_id = str(tournament.get("id"))
            if not tournament_id:
                continue
            scoreboards.append(
                {
                    "tournament_id": tournament_id,
                    "name": tournament.get("name"),
                    "status": tournament.get("status"),
                    "format": tournament.get("format"),
                    "start_date": str(tournament.get("start_date"))
                    if tournament.get("start_date")
                    else None,
                    "end_date": str(tournament.get("end_date"))
                    if tournament.get("end_date")
                    else None,
                    "number_of_rounds": int(tournament.get("number_of_rounds") or 1),
                    "is_public": bool(tournament.get("is_public")),
                    "total_participants": int(tournament.get("registered_count") or 0),
                    "approved_participants": int(tournament.get("approved_count") or 0),
                    "scoreboard_url": f"/api/v1/tournaments/{tournament_id}/scoreboard/",
                }
            )

        return {"data": scoreboards, "meta": meta}

    async def _get_leaderboard_by_round(self, tournament_id, fmt):
        rounds = await self.repository.get_rounds_list(tournament_id)
        output = {}
        
        for r in rounds:
            r_num = r["round_number"]
            r_id = str(r["round_id"])
            
            if fmt in ["pair", "team"]:
                team_data = await self.repository.get_round_team_leaderboard(tournament_id, r_id)
                teams_grouped = self._group_team_round_results(team_data)
                
                output[r_num] = {
                    "round_number": r_num,
                    "round_id": r_id,
                    "round_name": r["round_name"],
                    "round_date": str(r["round_date"]) if r["round_date"] else None,
                    "is_complete": r["is_complete"],
                    "teams": sorted(list(teams_grouped.values()), key=lambda x: x["round_score"])
                }
            else:
                 ind_data = await self.repository.get_round_individual_leaderboard(tournament_id, r_id)
                 # Map fields to match Manager output struct (ints, floats)
                 players = []
                 for row in ind_data:
                     players.append({
                         "account_id": str(row["account_id"]),
                         "first_name": row["first_name"],
                         "last_name": row["last_name"],
                         "username": row["username"],
                         "profile_image_url": row["profile_image_url"],
                         "handicap": float(row["handicap"]) if row["handicap"] else None,
                         "round_score": int(row["round_score"] or 0)
                     })
                     
                 output[r_num] = {
                    "round_number": r_num,
                    "round_id": r_id,
                    "round_name": r["round_name"],
                    "round_date": str(r["round_date"]) if r["round_date"] else None,
                    "is_complete": r["is_complete"],
                    "players": players
                 }
                 
        return sorted(list(output.values()), key=lambda x: x["round_number"])

    def _group_team_round_results(self, data):
        teams_dict = {}
        for row in data:
            tid = str(row["team_id"])
            if tid not in teams_dict:
                teams_dict[tid] = {
                    "team_id": tid,
                    "team_name": row["team_name"],
                    "round_score": int(row["round_score"] or 0),
                    "members": []
                }
            teams_dict[tid]["members"].append({
                "account_id": str(row["account_id"]),
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "username": row["username"],
                "profile_image_url": row["profile_image_url"],
                "handicap": float(row["handicap"]) if row["handicap"] else None
            })
        return teams_dict

    def _group_team_leaderboard(self, data):
        teams_dict = {}
        for row in data:
            tid = str(row["team_id"])
            if tid not in teams_dict:
                teams_dict[tid] = {
                    "team_id": tid,
                    "team_name": row["team_name"],
                    "position": row["position"],
                    "total_score": row["total_score"],
                    "total_score_relative_to_par": row["total_score_relative_to_par"],
                    "rounds_played": row["rounds_played"],
                    "final_status": row["final_status"],
                    "members": []
                }
            teams_dict[tid]["members"].append({
                "account_id": str(row["account_id"]),
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "username": row["username"],
                "profile_image_url": row["profile_image_url"],
                "handicap": float(row["handicap"]) if row["handicap"] else None
            })
            
        grouped = list(teams_dict.values())
        grouped.sort(key=lambda x: (x["position"] or 999, x["total_score"] or 999))
        return grouped

    async def create_tournament_round(self, tournament_id: str, round_number: int, round_data: Dict[str, Any]) -> Dict[str, Any]:
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        if round_number > tournament.get("number_of_rounds", 1):
            raise Error(
                f"Round number {round_number} exceeds tournament's number of rounds ({tournament.get('number_of_rounds', 1)})",
                400,
            )

        existing_query = """
            SELECT tr.id, tr.round_id, tr.round_number, tr.is_final_round,
                   r.name as round_name, r.start_date, r.start_time, r.hole_type, r.is_complete
            FROM tournament_rounds tr
            LEFT JOIN rounds r ON r.id = tr.round_id
            WHERE tr.tournament_id = $1 AND tr.round_number = $2
            LIMIT 1
        """
        existing = await self.db.select(existing_query, (tournament_id, round_number))
        if existing:
            row = dict(existing[0])
            existing_round_id = str(row.get("round_id"))

            # Upsert behavior: update the already-linked round in this slot.
            update_payload: Dict[str, Any] = {}
            for key in (
                "name",
                "start_date",
                "start_time",
                "hole_type",
                "game_format_id",
                "scorecard_id",
                "notes",
                "end_date",
            ):
                if key in round_data and round_data.get(key) is not None:
                    update_payload[key] = round_data.get(key)

            round_manager = RoundManager(self.db)
            if update_payload:
                await round_manager.update_round(existing_round_id, update_payload)

            participants = round_data.get("participants", [])
            if isinstance(participants, list) and participants:
                await round_manager.add_participants(existing_round_id, participants)
            await self._ensure_tournament_round_participants(
                tournament_id=tournament_id,
                round_id=existing_round_id,
                round_manager=round_manager,
            )

            refreshed = await self.repository.get_data("rounds", filters={"id": existing_round_id})
            round_row = (refreshed.get("data") or [{}])[0] if isinstance(refreshed, dict) else {}

            return {
                "id": existing_round_id,
                "tournament_round_id": str(row.get("id")),
                "round_number": int(row.get("round_number") or round_number),
                "is_final_round": bool(row.get("is_final_round")),
                "name": round_row.get("name", row.get("round_name")),
                "start_date": round_row.get("start_date", row.get("start_date")),
                "start_time": round_row.get("start_time", row.get("start_time")),
                "hole_type": round_row.get("hole_type", row.get("hole_type")),
                "is_complete": bool(round_row.get("is_complete", row.get("is_complete"))),
                "upserted": True,
            }

        round_date_input = round_data.get("start_date") or round_data.get("round_date")
        round_date: Optional[date] = None
        if round_date_input:
            if isinstance(round_date_input, datetime):
                round_date = round_date_input.date()
            elif isinstance(round_date_input, date):
                round_date = round_date_input
            elif isinstance(round_date_input, str):
                parsed_date = parse_datetime(round_date_input)
                if isinstance(parsed_date, datetime):
                    round_date = parsed_date.date()
                elif isinstance(parsed_date, date):
                    round_date = parsed_date
                else:
                    raise Error("Invalid start_date format. Expected ISO date string.", 400)
            else:
                raise Error("Invalid start_date type provided for the round.", 400)

        if not round_date:
            start_date = tournament.get("start_date")
            if isinstance(start_date, str):
                start_date = datetime.fromisoformat(start_date.replace("Z", "+00:00")).date()
            round_date = start_date + timedelta(days=(round_number - 1))

        tee_time_input = round_data.get("start_time") or round_data.get("tee_time_start")
        tee_time: Optional[time] = None
        if tee_time_input is not None:
            if isinstance(tee_time_input, datetime):
                tee_time = tee_time_input.time()
            elif isinstance(tee_time_input, time):
                tee_time = tee_time_input
            elif isinstance(tee_time_input, str):
                parsed_time = parse_datetime(tee_time_input)
                if isinstance(parsed_time, datetime):
                    tee_time = parsed_time.time()
                elif isinstance(parsed_time, time):
                    tee_time = parsed_time
                else:
                    raise Error("Invalid start_time format. Expected HH:MM or HH:MM:SS.", 400)
            else:
                raise Error("Invalid start_time type provided for the round.", 400)

        round_payload = {
            "name": round_data.get("name") or f"{tournament.get('name')} - Round {round_number}",
            "type": "tournament",
            "start_date": round_date,
            "start_time": tee_time,
            "hole_type": round_data.get("hole_type", "full_18"),
            "game_format_id": round_data.get("game_format_id"),
            "created_by": tournament.get("created_by"),
            "skip_invitations": True,
        }

        participants = round_data.get("participants", [])
        if not participants:
            registrants_acc_ids = await self.repository.get_registrants_account_ids(tournament_id)
            participants = registrants_acc_ids

        round_payload["participants"] = participants

        async with self.db.transaction():
            round_manager = RoundManager(self.db)
            created_round = await round_manager.create_round(round_payload)
            round_id = created_round.get("id")

            if not round_id:
                raise Error("Failed to create round", 500)

            tournament_round_data = {
                "tournament_id": tournament_id,
                "round_id": round_id,
                "round_number": round_number,
                "round_date": round_date,
                "is_final_round": round_number == tournament.get("number_of_rounds", 1),
            }

            if tee_time is not None:
                tournament_round_data["tee_time_start"] = tee_time

            tournament_round_result = await self.repository.create_data("tournament_rounds", tournament_round_data)
            
            # Helper to get ID
            tr_id = tournament_round_result.get("id") if isinstance(tournament_round_result, dict) else tournament_round_result[0].get("id")
            
            created_round["tournament_round_id"] = tr_id
            created_round["round_number"] = round_number
            created_round["is_final_round"] = tournament_round_data["is_final_round"]

        await self._push_dashboard_refresh(["tournaments", "rounds", "leaderboards", "overview"])
        await self._emit_tournament_scoreboard_refresh(tournament_id)
        return created_round

    async def add_tournament_round(self, tournament_id: str, round_id: str, round_number: int, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if data is None:
            data = {}
        
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
            raise Error("Tournament not found", 404)

        if round_number > tournament.get("number_of_rounds", 1):
             raise Error(f"Round number {round_number} exceeds limit", 400)
             
        round_check = await self.repository.get_data("rounds", filters={"id": round_id})
        if not round_check or not round_check.get("data"):
            raise Error("Round not found", 404)
            
        existing_query = """
            SELECT id, round_id, round_number, is_final_round
            FROM tournament_rounds
            WHERE tournament_id = $1 AND round_number = $2
            LIMIT 1
        """
        existing = await self.db.select(existing_query, (tournament_id, round_number))
        if existing:
             row = dict(existing[0])
             if str(row.get("round_id")) == str(round_id):
                 return {
                     "id": str(row.get("id")),
                     "tournament_id": str(tournament_id),
                     "round_id": str(row.get("round_id")),
                     "round_number": int(row.get("round_number") or round_number),
                     "is_final_round": bool(row.get("is_final_round")),
                     "idempotent": True,
                 }
             raise Error(f"Round {round_number} already exists", 400)
             
        link_query = "SELECT tournament_id FROM tournament_rounds WHERE round_id = $1"
        link = await self.db.select(link_query, (round_id,))
        if link:
            raise Error("Round already linked to another tournament", 400)
            
        round_detail = round_check["data"][0]
        round_date = round_detail.get("start_date")
        tee_time = round_detail.get("start_time")
        
        round_data = {
            "tournament_id": tournament_id,
            "round_id": round_id,
            "round_number": round_number,
            "round_date": round_date or data.get("round_date") or data.get("start_date"),
            "is_final_round": round_number == tournament.get("number_of_rounds", 1),
        }
        
        input_time = tee_time or data.get("tee_time_start") or data.get("start_time")
        if input_time:
            round_data["tee_time_start"] = input_time
            
        result = await self.repository.create_data("tournament_rounds", round_data)
        round_manager = RoundManager(self.db)
        await self._ensure_tournament_round_participants(
            tournament_id=tournament_id,
            round_id=str(round_id),
            round_manager=round_manager,
        )
        await self._push_dashboard_refresh(["tournaments", "rounds", "leaderboards", "overview"])
        await self._emit_tournament_scoreboard_refresh(tournament_id)
        
        return result if isinstance(result, dict) else result[0]

    async def _ensure_tournament_round_participants(
        self, tournament_id: str, round_id: str, round_manager: Optional[RoundManager] = None
    ) -> None:
        try:
            registrants_acc_ids = await self.repository.get_registrants_account_ids(tournament_id)
        except Exception as exc:
            logger.warning(
                f"Failed loading tournament registrants for round participant sync: {exc}"
            )
            return
        if not isinstance(registrants_acc_ids, list) or not registrants_acc_ids:
            return

        manager = round_manager or RoundManager(self.db)
        await manager.add_participants(round_id, registrants_acc_ids)


    async def get_tournaments(self, filters=None):
        return await self.repository.get_tournament_with_counts(filters or {})

    async def get_tournament(self, tournament_id):
        res = await self.repository.get_tournament_details(tournament_id)
        if not res:
            raise Error("Tournament not found", 404)
        registrations = await self.repository.get_tournament_registrations_detailed(
            str(tournament_id)
        )
        role_rows = await self.repository.get_registration_roles_for_tournament(
            str(tournament_id)
        )
        roles_by_registration: Dict[str, List[str]] = {}
        for row in role_rows or []:
            reg_id = str(row.get("registration_id") or "")
            role = str(row.get("role") or "").strip().lower()
            if reg_id and role:
                roles_by_registration.setdefault(reg_id, []).append(role)

        scope_rows = await self.repository.get_tournament_scorer_permissions(
            str(tournament_id)
        )
        scopes_by_registration: Dict[str, List[Dict[str, Any]]] = {}
        for scope in scope_rows or []:
            registration_id = str(scope.get("registration_id") or "")
            if not registration_id:
                continue
            scopes_by_registration.setdefault(registration_id, []).append(scope)

        for reg in registrations or []:
            reg_id = str(reg.get("id") or "")
            role = str(reg.get("registration_role") or "player").strip().lower()
            reg_roles = sorted(set(roles_by_registration.get(reg_id, []) or [role]))
            reg["roles"] = reg_roles
            # Keep a stable team shape for API consumers.
            in_team = bool(reg.get("in_team"))
            reg["is_team"] = in_team
            reg["team_id"] = str(reg.get("team_id") or "")
            reg["team_name"] = str(reg.get("team_name") or "")
            if bool({"marshal", "official"} & set(reg_roles)):
                reg["scoring_scopes"] = scopes_by_registration.get(reg_id, [])

        res["registrations"] = registrations
        res["approved_participants"] = [
            r
            for r in registrations
            if str(r.get("status")) == "confirmed"
            and "player"
            in {str(role).strip().lower() for role in (r.get("roles") or [])}
        ]
        res["pending_registrations"] = [
            r for r in registrations if str(r.get("status")) == "pending"
        ]
        return res

    async def get_tournament_participants(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        tournament = await self.repository.get_tournament_details(str(tournament_id))
        if not tournament:
            raise Error("Tournament not found", 404)

        registrations = await self.repository.get_tournament_registrations_detailed(
            str(tournament_id)
        )
        role_rows = await self.repository.get_registration_roles_for_tournament(
            str(tournament_id)
        )
        roles_by_registration: Dict[str, set[str]] = {}
        for role_row in role_rows or []:
            reg_id = str(role_row.get("registration_id") or "")
            role_value = str(role_row.get("role") or "").strip().lower()
            if reg_id and role_value:
                roles_by_registration.setdefault(reg_id, set()).add(role_value)
        participants: List[Dict[str, Any]] = []
        for row in registrations or []:
            if str(row.get("status")) != "confirmed":
                continue
            reg_id = str(row.get("id") or "")
            role_set = roles_by_registration.get(
                reg_id, {str(row.get("registration_role") or "player").strip().lower()}
            )
            if "player" not in role_set:
                continue
            row["roles"] = sorted(role_set)
            effective_handicap = row.get("handicap")
            if effective_handicap is None:
                effective_handicap = row.get("handicap_at_registration")
            row["handicap"] = (
                float(effective_handicap) if effective_handicap is not None else None
            )
            participants.append(row)
        return participants
    
    async def get_tournament_teams(self, tournament_id):
        return await self.repository.get_tournament_teams(tournament_id)
        
    async def create_tournament_teams(self, tournament_id, teams):
        tournament = await self.repository.get_tournament_details(tournament_id)
        if not tournament:
             raise Error("Tournament not found", 404)

        if tournament.get("format") not in ["pair", "team"]:
             raise Error("Format does not support teams", 400)
             
        await self._create_initial_teams(tournament_id, teams)
        return await self.repository.get_tournament_teams(tournament_id)

    async def add_team_member(self, tournament_id, team_id, account_id, role="member"):
        existing_team = await self.repository.check_team_membership(tournament_id, account_id)
        if existing_team and existing_team != str(team_id):
             raise Error("Member already in another team", 400)
             
        await self.repository.create_data(
            "tournament_team_members",
            {"team_id": team_id, "account_id": account_id, "role": role},
            on_conflict=True
        )
        await self._push_dashboard_refresh(["tournaments", "overview"])
        teams = await self.repository.get_tournament_teams(tournament_id)
        return next((t for t in teams if str(t.get("id")) == str(team_id)), {})

    async def remove_team_member(self, tournament_id, team_id, account_id):
        await self.repository.remove_team_member(team_id, account_id)
        await self._push_dashboard_refresh(["tournaments", "overview"])
        return {"message": "Member removed"}
