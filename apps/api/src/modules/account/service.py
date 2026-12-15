import json
import re
import secrets
import string
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import uuid4

from decouple import config
from oguild.logs import logger
from oguild.response import Error

from src import Database, database
from src.core.identity_policy import name_problem
from src.core.auth import Auth
from src.core.manager import BaseManager
from src.services.email import sender as email_sender
from src.services.notification import NotificationService
from src.services.settings_service import settings_service

from src.modules.membership.active import (club_today,
                                             is_active_member,
                                             membership_row_is_active)
from src.modules.membership.period import membership_display_status

from src.modules.authentication.identity import mask_email

from .repository import AccountRepository


class AccountService(BaseManager):
    ALLOWED_ACCOUNT_TYPES = {
        "admin",
        "staff",
        "starter",
        "marshal",
        "golfer",
        "guest",
        "dev",
    }

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.repository = AccountRepository(db)
        self.notification_service = NotificationService()
        self.auth = Auth()

    @staticmethod
    def _generate_username(first_name: str, last_name: str) -> str:
        base = "".join(
            ch for ch in f"{first_name}.{last_name}" if ch.isalnum()
        ).lower()
        if not base:
            base = "user"
        return f"{base}{secrets.randbelow(900000):06d}"

    async def get_account(self, account_id: str) -> Optional[Dict[str, Any]]:
        res = await self.repository.get_data(
            "accounts", filters={"id": account_id}
        )
        if res and isinstance(res, dict) and res.get("data"):
            return res["data"][0]
        if isinstance(res, dict) and res.get("id"):
            return res
        return None

    async def get_account_by_email(
        self, email: str
    ) -> Optional[Dict[str, Any]]:
        res = await self.repository.get_data(
            "accounts", filters={"email": email}
        )
        if res and res.get("data"):
            return res["data"][0]
        return None

    async def get_account_by_phone(
        self, phone_number: str
    ) -> Optional[Dict[str, Any]]:
        raw_phone = str(phone_number or "").strip()
        if not raw_phone:
            return None

        # Exact match first
        res = await self.repository.get_data(
            "accounts", filters={"phone_number": raw_phone}
        )
        if res and res.get("data"):
            return res["data"][0]

        # Fallback: compare numeric-only representations to handle +, spaces, dashes, etc.
        digits = "".join(ch for ch in raw_phone if ch.isdigit())
        if not digits:
            return None

        rows = await self.repository.db.select(
            """
            SELECT *
            FROM accounts
            WHERE regexp_replace(COALESCE(phone_number, ''), '[^0-9]', '', 'g') = $1
               OR (
                    length(regexp_replace(COALESCE(phone_number, ''), '[^0-9]', '', 'g')) >= 10
                AND right(regexp_replace(COALESCE(phone_number, ''), '[^0-9]', '', 'g'), 10)
                    = right($1, 10)
               )
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (digits,),
        )
        if rows:
            return rows[0]
        return None

    @staticmethod
    def _holder(account: Dict[str, Any]) -> str:
        """Who owns a clashing email/phone, for the admin's error message."""
        name = f"{account.get('first_name') or ''} {account.get('last_name') or ''}".strip() or "another account"
        ref = f"TYB/{account['tybid']}" if account.get("tybid") else (account.get("username") or "")
        return f"{name} ({ref})" if ref else name

    async def create_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        first_name = str(payload.get("first_name") or "").strip()
        last_name = str(payload.get("last_name") or "").strip()
        if not first_name or not last_name:
            raise Error("first_name and last_name are required", 400)

        # Staff-created accounts get no password: the person sets one from the
        # emailed link or by activating with their Membership ID.
        password = payload.get("password")

        account_type = str(payload.get("account_type") or "golfer").strip().lower()
        if account_type not in self.ALLOWED_ACCOUNT_TYPES:
            raise Error(
                f"account_type must be one of: {', '.join(sorted(self.ALLOWED_ACCOUNT_TYPES))}",
                400,
            )
        email = str(payload.get("email") or "").strip() or None
        phone_number = str(payload.get("phone_number") or "").strip() or None

        if email:
            existing_email = await self.get_account_by_email(email)
            if existing_email:
                raise Error(f"This email already belongs to {self._holder(existing_email)}. Open that account instead.", 409)

        if phone_number:
            existing_phone = await self.get_account_by_phone(phone_number)
            if existing_phone:
                raise Error(
                    f"This phone number already belongs to {self._holder(existing_phone)}. Open that account instead.",
                    409,
                )

        allowed_account_fields = {
            "title",
            "first_name",
            "middle_name",
            "last_name",
            "gender",
            "date_of_birth",
            "profile_image_url",
            "email",
            "username",
            "password_hash",
            "tybid",
            "phone_number",
            "account_type",
            "address",
            "is_active",
            "is_verified",
            "is_guest",
            "membership_sync_completed",
            "membership_synced_at",
            "role_id",
        }
        account_data = {
            key: value
            for key, value in payload.items()
            if key in allowed_account_fields
        }
        account_data.update(
            {
                "first_name": first_name,
                "last_name": last_name,
                "account_type": account_type,
                "password_hash": self.auth.hash_password(str(password)) if password else None,
            }
        )
        if email:
            account_data["email"] = email
        if phone_number:
            account_data["phone_number"] = phone_number
        if not account_data.get("username"):
            account_data["username"] = self._generate_username(
                first_name, last_name
            )
        if account_type == "guest":
            account_data["is_guest"] = True
            account_data.setdefault("is_verified", False)
        else:
            account_data.setdefault("is_guest", False)
            account_data.setdefault("is_verified", True)
        account_data.setdefault("is_active", True)

        # Every account gets a golfer profile: staff, marshals and starters
        # also play, and use the app's player side with the same sign-in.
        create_golfer_row = True
        golfer_data = {}
        if payload.get("handicap") is not None:
            golfer_data["handicap"] = payload.get("handicap")
        if payload.get("playing_hcp") is not None:
            golfer_data["playing_hcp"] = payload.get("playing_hcp")
        if payload.get("club_id") is not None:
            golfer_data["club_id"] = payload.get("club_id")

        async with self.repository.db.transaction():
            created_account = await self.repository.create_account(account_data)
            if create_golfer_row:
                golfer_data["account_id"] = created_account["id"]
                await self.repository.create_golfer(golfer_data)

        account_row = await self.get_account(str(created_account["id"]))
        if not account_row:
            account_row = created_account
        else:
            account_row = dict(account_row)

        account_row.pop("password_hash", None)

        return {
            "account": account_row,
            "created_golfer_profile": create_golfer_row,
        }

    async def get_membership_history(
        self,
        account_id: str,
        year: Optional[int] = None,
        limit: int = 10,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        Get membership history for an account.
        """
        where_conditions = ["am.account_id = $1"]
        params = [account_id]
        param_idx = 2

        if year:
            where_conditions.append(
                f"EXTRACT(YEAR FROM am.start_date) = ${param_idx}"
            )
            params.append(year)
            param_idx += 1

        where_clause = " AND ".join(where_conditions)

        # Insert params for LIMIT and OFFSET at the end of the list expected by repository
        params.extend([limit, offset])
        limit_param_idx = len(params) - 1
        offset_param_idx = len(params)

        memberships = await self.repository.get_membership_history(
            where_clause, params, limit_param_idx, offset_param_idx
        )
        total = await self.repository.get_membership_history_count(
            {}, where_clause, params[:-2]
        )

        processed_memberships = []
        for m in memberships:
            plan_name = m.get("plan_name")
            if plan_name:
                m["plan_name"] = self._normalize_plan_name(plan_name)

            processed_memberships.append(
                {
                    "id": str(m["id"]),
                    "membership_number": m["membership_number"],
                    "status": m["status"],
                    # "Active", "Upcoming (2027)" or "Expired (2025)" for a
                    # year that is over, so history reads differently from
                    # the current state.
                    "display_status": membership_display_status(m),
                    "start_date": (
                        str(m["start_date"]) if m.get("start_date") else None
                    ),
                    "end_date": (
                        str(m["end_date"]) if m.get("end_date") else None
                    ),
                    "renewal_date": (
                        str(m["renewal_date"])
                        if m.get("renewal_date")
                        else None
                    ),
                    "auto_renewal": m["auto_renewal"],
                    "form_url": m.get("form_url"),
                    "joined_date": (
                        str(m["joined_date"]) if m.get("joined_date") else None
                    ),
                    "updated_at": (
                        str(m["updated_at"]) if m.get("updated_at") else None
                    ),
                    "plan": {
                        "id": str(m["plan_id"]),
                        "membership_type": m["membership_type"],
                        "plan_name": m["plan_name"],
                        "duration_months": m["duration_months"],
                        "description": m["description"],
                        "base_price": (
                            float(m["base_price"])
                            if m.get("base_price") is not None
                            else None
                        ),
                        "discount_percentage": (
                            float(m["discount_percentage"])
                            if m.get("discount_percentage") is not None
                            else None
                        ),
                        "final_price": (
                            float(m["final_price"])
                            if m.get("final_price") is not None
                            else None
                        ),
                        "benefits": m.get("benefits"),
                        "restrictions": m.get("restrictions"),
                    },
                }
            )

        response = await self._pagination_response(
            processed_memberships, total, (offset // limit) + 1, limit
        )
        response["memberships"] = response.pop("data")
        return response

    def _filter_history_by_new_status(
        self, history: Dict[str, str]
    ) -> Dict[str, str]:
        """Filter history to keep only years from the latest 'new' status onwards."""
        new_years = [
            int(y)
            for y, s in history.items()
            if str(y).isdigit()
            and s
            and isinstance(s, str)
            and s.strip().lower() == "new"
        ]
        if new_years:
            cutoff = max(new_years)
            return {
                y: s
                for y, s in history.items()
                if not str(y).isdigit() or int(y) >= cutoff
            }
        return history

    def _normalize_plan_name(self, plan_name: str) -> str:
        return string.capwords(plan_name.replace("_", " "))

    async def get_account_profile(self, account_id: str) -> Dict[str, Any]:
        """
        Get full account profile, including membership details.
        """
        account_info = await self.repository.get_account_basic_info(account_id)
        if not account_info:
            raise Error("Account not found", 404)

        membership = await self.repository.get_latest_membership_details(
            account_id
        )

        membership_data = {}
        if membership:
            plan_name = membership.get("plan_name")
            if plan_name:
                plan_name = self._normalize_plan_name(plan_name)
            membership_data = {
                "id": str(membership["id"]),
                "membership_number": account_info.get("membership_number")
                or membership["membership_number"],
                "status": membership["status"],
                "start_date": (
                    str(membership["start_date"])
                    if membership.get("start_date")
                    else None
                ),
                "end_date": (
                    str(membership["end_date"])
                    if membership.get("end_date")
                    else None
                ),
                "renewal_date": (
                    str(membership["renewal_date"])
                    if membership.get("renewal_date")
                    else None
                ),
                "auto_renewal": membership.get("auto_renewal", False),
                "joined_date": (
                    str(membership["joined_date"])
                    if membership.get("joined_date")
                    else None
                ),
                "plan": {
                    "id": str(membership["plan_id"]),
                    "name": plan_name,
                    "membership_type": membership["membership_type"],
                    "duration_months": membership["duration_months"],
                    "final_price": (
                        float(membership["final_price"])
                        if membership.get("final_price") is not None
                        else None
                    ),
                },
            }

        total_rounds = await self.repository.get_total_rounds_count(account_id)
        total_connections = await self.repository.get_total_connections_count(
            account_id
        )
        stats = await self.repository.get_account_statistics(account_id) or {}

        history = account_info.get("membership_status_history") or {}
        if isinstance(history, str):
            try:
                history = json.loads(history)
            except:
                history = {}
        history = self._filter_history_by_new_status(history)

        def _to_float(value: Any, default: float = 0.0) -> float:
            try:
                if value is None:
                    return default
                return float(value)
            except (TypeError, ValueError):
                return default

        def _to_int(value: Any, default: int = 0) -> int:
            try:
                if value is None:
                    return default
                return int(value)
            except (TypeError, ValueError):
                return default

        # Is this account a marshal/official in a live tournament? Used by the app
        # to give them the marshal scoring workspace even if they're a golfer/guest.
        scorer_rows = await self.db.select(
            """
            SELECT 1 FROM tournament_registrations r
            JOIN tournaments t ON t.id = r.tournament_id
            WHERE r.account_id = $1::uuid
              AND LOWER(COALESCE(r.status, '')) = 'confirmed'
              AND LOWER(COALESCE(t.status, '')) NOT IN ('completed', 'archived', 'cancelled', 'deleted')
              AND (
                r.registration_role IN ('marshal', 'official')
                OR EXISTS (
                    SELECT 1 FROM tournament_registration_roles rr
                    WHERE rr.registration_id = r.id AND rr.role IN ('marshal', 'official')
                )
              )
            LIMIT 1
            """,
            (str(account_id),),
        )
        is_tournament_scorer = bool(scorer_rows)

        profile = {
            "id": str(account_info["id"]),
            "first_name": account_info["first_name"],
            "last_name": account_info["last_name"],
            "gender": account_info["gender"],
            "date_of_birth": (
                str(account_info["date_of_birth"])
                if account_info.get("date_of_birth")
                else None
            ),
            "profile_image_url": account_info["profile_image_url"],
            "email": account_info["email"],
            "phone_number": account_info.get("phone_number"),
            "username": account_info["username"],
            "account_type": account_info["account_type"],
            "is_tournament_scorer": is_tournament_scorer,
            "address": account_info["address"],
            "is_active": account_info["is_active"],
            "is_verified": account_info["is_verified"],
            "is_guest": account_info.get("is_guest", False),
            # Visible to the owner and staff only (other viewers get the
            # profile through scrub_public_pii, which drops the TYBID).
            "tybid": account_info.get("tybid"),
            "membership_number": account_info.get("membership_number")
            or (membership or {}).get("membership_number"),
            "public_id": (
                str(account_info["public_id"]) if account_info.get("public_id") else None
            ),
            "created_at": (
                str(account_info["created_at"])
                if account_info.get("created_at")
                else None
            ),
            "updated_at": (
                str(account_info["updated_at"])
                if account_info.get("updated_at")
                else None
            ),
            "handicap": _to_float(account_info.get("handicap"), 0.0),
            "playingHcp": _to_float(account_info.get("playing_hcp"), 0.0),
            "club_id": (
                str(account_info["club_id"])
                if account_info.get("club_id")
                else None
            ),
            "club_name": account_info.get("club_name"),
            "membership": membership_data,
            "has_active_membership": bool(membership and membership.get("is_current")),
            "membershipStatus": dict(
                sorted(history.items(), key=lambda x: x[0])
            ),
            "totalRounds": total_rounds,
            "totalConnections": total_connections,
            "stats": {
                "total_rounds": total_rounds,
                "total_connections": total_connections,
                "average_score": (
                    _to_float(stats.get("average_score"), 0.0) if stats else 0.0
                ),
                "best_score": _to_int(
                    stats.get("best_score"), 0
                ) if stats else 0,
            },
        }
        return profile

    async def update_account_profile(
        self,
        account_id: str,
        data: Dict[str, Any],
        allow_account_type_change: bool = False,
        allow_status_change: bool = False,
    ) -> Dict[str, Any]:
        """
        Update account profile details.
        Handles both account table updates and golfer table updates within a transaction logic (via sequential calls).
        """
        # Separate data for accounts and golfers tables
        account_fields = [
            "first_name",
            "last_name",
            "middle_name",
            "title",
            "gender",
            "date_of_birth",
            "address",
            "profile_image_url",
            "phone_number",
            "username",
        ]
        golfer_fields = ["handicap", "club_id"]

        if "account_type" in data:
            if not allow_account_type_change:
                raise Error("Only admin can change account_type", 403)
            account_type = str(data.get("account_type") or "").strip().lower()
            if account_type not in self.ALLOWED_ACCOUNT_TYPES:
                raise Error(
                    f"account_type must be one of: {', '.join(sorted(self.ALLOWED_ACCOUNT_TYPES))}",
                    400,
                )
            account_fields = account_fields + ["account_type"]
            data = {**data, "account_type": account_type}

        if "is_active" in data:
            if not allow_status_change:
                raise Error("Only admin can change account status", 403)
            account_fields = account_fields + ["is_active"]
            data = {**data, "is_active": bool(data.get("is_active"))}

        account_update_data = {
            k: v for k, v in data.items() if k in account_fields
        }
        golfer_update_data = {
            k: v for k, v in data.items() if k in golfer_fields
        }
        # Every route into here that can carry a handicap is staff-gated
        # (players go through handicap change requests), so a handicap set
        # here is a staff-confirmed one.
        if golfer_update_data.get("handicap") is not None:
            golfer_update_data["handicap_source"] = "staff"
            golfer_update_data["handicap_confirmed_at"] = datetime.now(timezone.utc)

        if account_update_data:
            await self.repository.update_account(
                account_id, account_update_data
            )

        if golfer_update_data:
            golfer_id = await self.repository.get_golfer_id(account_id)
            if golfer_id:
                await self.repository.update_golfer(
                    golfer_id, golfer_update_data
                )
            else:
                # Create golfer record if it doesn't exist
                golfer_data = {**golfer_update_data, "account_id": account_id}
                await self.repository.create_golfer(golfer_data)

        await self._emit_scoreboard_refresh_for_profile_update(
            account_id,
            changed_fields=set(account_update_data.keys())
            | set(golfer_update_data.keys()),
        )
        return await self.get_account_profile(account_id)

    async def _emit_scoreboard_refresh_for_profile_update(
        self, account_id: str, changed_fields: set[str]
    ) -> None:
        watched = {
            "first_name",
            "last_name",
            "username",
            "profile_image_url",
            "handicap",
        }
        if not (changed_fields & watched):
            return

        try:
            tournament_rows = await self.db.select(
                """
                SELECT DISTINCT tournament_id
                FROM tournament_registrations
                WHERE account_id = $1
                  AND status = 'confirmed'
                  AND COALESCE(registration_role, 'player') = 'player'
                ORDER BY tournament_id
                LIMIT 50
                """,
                (str(account_id),),
            )
            if not tournament_rows:
                return

            from src.modules.tournament.manager import TournamentManager

            tournament_manager = TournamentManager(self.db)
            for row in tournament_rows:
                tournament_id = row.get("tournament_id")
                if tournament_id:
                    await tournament_manager.service._emit_tournament_scoreboard_refresh(
                        str(tournament_id)
                    )
        except Exception as exc:
            logger.error(
                "Failed scoreboard profile refresh for account_id=%s error=%s",
                account_id,
                exc,
            )

    async def get_my_connections(self, account_id: str) -> Dict[str, Any]:
        connections = await self.repository.get_connections(account_id)
        formatted = []
        for c in connections:
            formatted.append(
                {
                    "id": str(c["id"]),
                    "friend_id": str(c["friend_id"]),
                    "status": c["status"],
                    "first_name": c["first_name"],
                    "last_name": c["last_name"],
                    "profile_image": c["profile_image_url"],
                    "username": c["username"],
                    "tybid": c["tybid"],
                    "handicap": (
                        float(c["handicap"])
                        if c.get("handicap") is not None
                        else 0.0
                    ),
                    "playing_hcp": (
                        float(c["playing_hcp"])
                        if c.get("playing_hcp") is not None
                        else 0.0
                    ),
                }
            )
        return {"connections": formatted}

    async def get_account_statistics(self, account_id: str) -> Dict[str, Any]:
        stats = await self.repository.get_account_statistics(account_id)
        if not stats:
            return {
                "account_id": account_id,
                "total_rounds": 0,
                "average_score": 0,
                "best_score": 0,
            }
        return stats

    async def add_connection(
        self, account_id: str, friend_id: str
    ) -> Dict[str, Any]:
        if account_id == friend_id:
            raise Error("Cannot add yourself as a connection", 400)

        if not await self.repository.check_account_exists(friend_id):
            raise Error("User not found", 404)

        existing = await self.repository.check_connection_exists(
            account_id, friend_id
        )
        if existing:
            status = existing["status"]
            if status == "accepted":
                raise Error("Already connected", 400)
            elif status == "pending":
                raise Error("Connection request already pending", 400)
            elif status == "rejected":
                await self.repository.update_connection_status(
                    existing["id"], "pending"
                )
                account_name = await self.repository.get_account_name(
                    account_id
                )
                await self.notification_service.publish_user_notification(
                    user_id=friend_id,
                    notification_type="connection_request",
                    title="New Connection Request",
                    message=f"{account_name} sent you a connection request",
                    data={
                        "connection_id": str(existing["id"]),
                        "requester_id": account_id,
                    },
                )

                # Send Email
                try:
                    friend_data = await self.repository.get_account_basic_info(
                        friend_id
                    )
                    requester_data = (
                        await self.repository.get_account_basic_info(
                            account_id
                        )
                    )

                    if (
                        friend_data
                        and friend_data.get("email")
                        and requester_data
                    ):
                        await email_sender.send_connection_request_email(
                            recipient_email=friend_data["email"],
                            recipient_name=f"{friend_data['first_name']} {friend_data['last_name']}".strip(),
                            template_variables={
                                "product_name": config(
                                    "PRODUCT_NAME", default="GolfApp"
                                ),
                                "recipient_first_name": friend_data[
                                    "first_name"
                                ],
                                "requester_name": f"{requester_data['first_name']} {requester_data['last_name']}".strip(),
                                "requester_username": requester_data.get(
                                    "username", ""
                                ),
                                "app_link": config(
                                    "APP_DEEP_LINK",
                                    default="https://golfapp.com",
                                ),
                                "support_id": config(
                                    "SUPPORT_EMAIL",
                                    default="support@golfapp.com",
                                ),
                                "brand": config(
                                    "TEAM_NAME", default="GolfApp Team"
                                ),
                            },
                        )
                except Exception as e:
                    logger.error(
                        f"Failed to send connection request email: {e}"
                    )

                return existing

        new_conn = await self.repository.create_connection_request(
            account_id, friend_id
        )

        account_name = await self.repository.get_account_name(account_id)
        await self.notification_service.publish_user_notification(
            user_id=friend_id,
            notification_type="connection_request",
            title="New Connection Request",
            message=f"{account_name} sent you a connection request",
            data={
                "connection_id": str(new_conn["id"]),
                "requester_id": account_id,
            },
        )

        try:
            friend_data = await self.repository.get_account_basic_info(
                friend_id
            )
            requester_data = await self.repository.get_account_basic_info(
                account_id
            )

            if friend_data and friend_data.get("email") and requester_data:
                await email_sender.send_connection_request_email(
                    recipient_email=friend_data["email"],
                    recipient_name=f"{friend_data['first_name']} {friend_data['last_name']}".strip(),
                    template_variables={
                        "product_name": config(
                            "PRODUCT_NAME", default="GolfApp"
                        ),
                        "recipient_first_name": friend_data["first_name"],
                        "requester_name": f"{requester_data['first_name']} {requester_data['last_name']}".strip(),
                        "requester_username": requester_data.get(
                            "username", ""
                        ),
                        "app_link": config(
                            "APP_DEEP_LINK", default="https://golfapp.com"
                        ),
                        "support_id": config(
                            "SUPPORT_EMAIL", default="support@golfapp.com"
                        ),
                        "brand": config("TEAM_NAME", default="GolfApp Team"),
                    },
                )
        except Exception as e:
            logger.error(f"Failed to send connection request email: {e}")

        return new_conn

    async def get_connection_requests(self, account_id: str) -> Dict[str, Any]:
        requests = await self.repository.get_pending_connection_requests(
            account_id
        )
        formatted = []
        for r in requests:
            formatted.append(
                {
                    "id": str(r["id"]),
                    "account_id": str(r["account_id"]),
                    "status": r["status"],
                    "created_at": str(r["created_at"]),
                    "requester": {
                        "first_name": r["first_name"],
                        "last_name": r["last_name"],
                        "profile_image": r["profile_image_url"],
                        "username": r["username"],
                        "tybid": r["tybid"],
                        "handicap": (
                            float(r["handicap"])
                            if r.get("handicap") is not None
                            else 0.0
                        ),
                        "playing_hcp": (
                            float(r["playing_hcp"])
                            if r.get("playing_hcp") is not None
                            else 0.0
                        ),
                    },
                }
            )
        return {"requests": formatted}

    async def accept_connection(
        self, account_id: str, connection_id: str
    ) -> Dict[str, Any]:
        conn = await self.repository.get_connection_by_id(connection_id)
        if not conn:
            raise Error("Connection request not found", 404)

        if str(conn["friend_id"]) != account_id:
            raise Error("Unauthorized to accept this request", 403)

        if conn["status"] != "pending":
            raise Error(f"Connection request is already {conn['status']}", 400)

        await self.repository.update_connection_status(
            connection_id, "accepted"
        )

        # Notify sender
        accepter_name = await self.repository.get_account_name(account_id)
        await self.notification_service.publish_user_notification(
            user_id=str(conn["account_id"]),
            notification_type="connection_accepted",
            title="Connection Accepted",
            message=f"{accepter_name} accepted your connection request",
            data={"connection_id": connection_id, "accepter_id": account_id},
        )

        return {"message": "Connection accepted"}

    async def decline_connection(
        self, account_id: str, connection_id: str
    ) -> Dict[str, Any]:
        conn = await self.repository.get_connection_by_id(connection_id)
        if not conn:
            raise Error("Connection request not found", 404)

        if str(conn["friend_id"]) != account_id:
            raise Error("Unauthorized to decline this request", 403)

        if conn["status"] != "pending":
            raise Error(f"Connection request is already {conn['status']}", 400)

        await self.repository.update_connection_status(
            connection_id, "rejected"
        )
        return {"message": "Connection declined"}

    async def remove_connection(
        self, account_id: str, friend_id: str
    ) -> Dict[str, Any]:
        conn = await self.repository.find_connection_by_users(
            account_id, friend_id
        )
        if not conn:
            raise Error("Connection not found", 404)

        await self.repository.delete_connection(conn["id"])
        return {"message": "Connection removed"}

    async def get_round_invites(self, account_id: str) -> Dict[str, Any]:
        invites = await self.repository.get_round_invites(account_id)
        formatted = []
        for i in invites:
            is_member = False
            try:
                round_id = str(i.get("round_id"))
                round_start = i.get("start_date")
                # Membership on the round's own date (shared rule).
                is_member = await is_active_member(
                    self.db, account_id, round_start
                )
            except Exception:
                is_member = False

            payment_required = not is_member
            green_fee_amount = 0 if is_member else float(i.get("green_fee_amount") or 0)
            formatted.append(
                {
                    "id": str(i["id"]),
                    "round_id": str(i["round_id"]),
                    "status": i["status"],
                    "payment_required": payment_required,
                    "green_fee_amount": green_fee_amount,
                    "created_at": str(i["created_at"]),
                    "round": {
                        "name": i["name"],
                        "start_date": str(i["start_date"]),
                        "start_time": str(i["start_time"]),
                        "hole_type": i["hole_type"],
                        "game_format_id": str(i.get("game_format_id") or ""),
                        "creator": f"{i['creator_first_name']} {i['creator_last_name']}",
                    },
                }
            )
        return {"invites": formatted}

    async def get_my_rounds(self, account_id: str) -> Dict[str, Any]:
        rounds = await self.repository.get_my_rounds(account_id)
        # Format dates/times
        for r in rounds:
            r["start_date"] = (
                str(r["start_date"]) if r.get("start_date") else None
            )
            r["start_time"] = (
                str(r["start_time"]) if r.get("start_time") else None
            )
            r["end_date"] = str(r["end_date"]) if r.get("end_date") else None
            r["created_at"] = (
                str(r["created_at"]) if r.get("created_at") else None
            )
            r["updated_at"] = (
                str(r["updated_at"]) if r.get("updated_at") else None
            )
            r["id"] = str(r["id"])

            settings = {}
            if "settings" in r and r["settings"]:
                setting_value = r["settings"]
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

            r["round_settings"] = settings
            r.pop("settings", None)

        return {"rounds": rounds}

    async def get_my_equipment(self, account_id: str) -> Dict[str, Any]:
        equipment = await self.repository.get_my_equipment(account_id)
        return {"equipment": equipment}

    async def add_equipment(
        self, account_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        data["account_id"] = account_id
        if "is_active" not in data:
            data["is_active"] = True
        return await self.repository.add_equipment(data)

    async def get_my_bookings(self, account_id: str) -> Dict[str, Any]:
        bookings = await self.repository.get_my_bookings(account_id)
        for b in bookings:
            b["booking_date"] = (
                str(b["booking_date"]) if b.get("booking_date") else None
            )
            b["tee_date"] = str(b["tee_date"]) if b.get("tee_date") else None
            b["tee_time"] = str(b["tee_time"]) if b.get("tee_time") else None
            b["created_at"] = (
                str(b["created_at"]) if b.get("created_at") else None
            )
            b["updated_at"] = (
                str(b["updated_at"]) if b.get("updated_at") else None
            )
            b["id"] = str(b["id"])
        return {"bookings": bookings}

    async def get_account_gallery(
        self, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        account_id = filters.get("account_id")
        if not account_id:
            raise Error("Account ID is required", 400)

        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 20))
        if page_size <= 0:
            page_size = 20
        if page <= 0:
            page = 1
        offset = (page - 1) * page_size

        conditions = ["ag.account_id = $1", "ag.is_active = true"]
        params = [account_id]
        param_idx = 2

        filter_columns = {
            "id": "ag.id",
            "media_id": "ag.media_id",
            "album_name": "ag.album_name",
            "is_public": "ag.is_public",
            "media_type": "m.media_type",
            "file_format": "m.file_format",
        }

        for key, value in filters.items():
            if key in filter_columns and key not in (
                "account_id",
                "page",
                "page_size",
            ):
                conditions.append(f"{filter_columns[key]} = ${param_idx}")
                params.append(value)
                param_idx += 1

        where_clause = " AND ".join(conditions)

        params.extend([page_size, offset])
        limit_idx = len(params) - 1
        offset_idx = len(params)

        items = await self.repository.get_account_gallery(
            where_clause, params, limit_idx, offset_idx
        )
        total = await self.repository.get_account_gallery_count(
            where_clause, params[:-2]
        )

        formatted = []
        for row in items:
            formatted.append(
                {
                    "id": str(row["id"]),
                    "account_id": str(row["account_id"]),
                    "media_id": str(row["media_id"]),
                    "album_name": row["album_name"],
                    "is_public": row["is_public"],
                    "is_active": row["is_active"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "file_name": row["file_name"],
                    "file_url": row["file_url"],
                    "alt_text": row["alt_text"],
                    "caption": row["caption"],
                    "media_type": row["media_type"],
                    "file_size_bytes": row["file_size_bytes"],
                    "file_format": row["file_format"],
                    "mime_type": row["mime_type"],
                    "thumbnail_url": row["thumbnail_url"],
                }
            )

        return await self._pagination_response(
            formatted, total, page, page_size
        )

    async def set_gallery_image_as_profile(
        self, account_id: str, media_id: str
    ) -> Dict[str, Any]:
        image = await self.repository.get_gallery_image(account_id, media_id)
        if not image:
            raise Error("Media not found in your gallery or is inactive", 404)

        await self.repository.update_account(
            account_id, {"profile_image_url": image["file_url"]}
        )
        await self._emit_scoreboard_refresh_for_profile_update(
            account_id, changed_fields={"profile_image_url"}
        )
        return await self.get_account_profile(account_id)

    async def get_accounts_with_membership(
        self, filters: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        filters = filters or {}
        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 50))
        if page_size <= 0:
            page_size = 50
        if page <= 0:
            page = 1

        offset = (page - 1) * page_size
        today = club_today()

        # Active accounts unless the caller filters on status.
        is_active = str(filters.get("is_active", "")).strip().lower()
        conditions = [
            "a.is_active = false" if is_active == "false"
            else "1=1" if is_active == "all"
            else "a.is_active = true"
        ]
        params = []
        param_idx = 1
        # Yes/no filters (admin Accounts table).
        yes_no = {
            "member": "a.membership_number IS NOT NULL",
            "has_login": "a.password_hash IS NOT NULL",
            "is_verified": "a.is_verified",
            "is_guest": "a.is_guest",
        }
        for key, condition in yes_no.items():
            choice = str(filters.get(key, "")).strip().lower()
            if choice in ("true", "yes"):
                conditions.append(f"COALESCE({condition}, false)")
            elif choice in ("false", "no"):
                conditions.append(f"NOT COALESCE({condition}, false)")

        filter_columns = {
            "id": "a.id",
            "email": "a.email",
            "username": "a.username",
            "account_type": "a.account_type",
            "first_name": "a.first_name",
            "last_name": "a.last_name",
            "tybid": "a.tybid",
            "gender": "a.gender",
            "club_id": "g.club_id",
        }

        for key, value in filters.items():
            if key in filter_columns and key not in ("page", "page_size"):
                conditions.append(f"{filter_columns[key]} = ${param_idx}")
                params.append(value)
                param_idx += 1
            elif key == "search" or key == "query":
                search_term = str(value).strip()
                words = [w for w in search_term.split() if w.strip()]

                search_fields = [
                    f"a.tybid ILIKE ${param_idx}",
                    f"a.username ILIKE ${param_idx}",
                    f"a.email ILIKE ${param_idx}",
                    f"am.membership_number ILIKE ${param_idx}",
                ]
                search_pattern = f"%{search_term}%"
                params.append(search_pattern)
                p_idx = param_idx
                param_idx += 1

                name_conds = []
                for word in words:
                    name_conds.append(
                        f"CONCAT_WS(' ', a.title, a.first_name, a.middle_name, a.last_name) ILIKE ${param_idx}"
                    )
                    params.append(f"%{word}%")
                    param_idx += 1

                if name_conds:
                    name_clause = f"({' AND '.join(name_conds)})"
                    search_fields.append(name_clause)

                conditions.append(f"({' OR '.join(search_fields)})")
            elif key == "status":
                statuses = (
                    [s.strip() for s in value.split(",")]
                    if isinstance(value, str)
                    else value
                )
                status_phs = []
                for s in statuses:
                    status_phs.append(f"${param_idx}")
                    params.append(s)
                    param_idx += 1
                conditions.append(f"am.status IN ({', '.join(status_phs)})")
            elif key == "membership_type":
                conditions.append(f"am.membership_type = ${param_idx}")
                params.append(value)
                param_idx += 1
            elif key == "plan_id" or key == "planId":
                conditions.append(f"am.plan_id = ${param_idx}")
                params.append(value)
                param_idx += 1
            elif key == "year":
                try:
                    year_val = int(value)
                    conditions.append(
                        f"(EXTRACT(YEAR FROM am.start_date) = ${param_idx} OR EXTRACT(YEAR FROM am.end_date) = ${param_idx})"
                    )
                    params.append(year_val)
                    param_idx += 1
                except:
                    pass

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        params.extend([page_size, offset, today])

        limit_param_idx = len(params) - 2
        offset_param_idx = len(params) - 1
        date_param_idx = len(params)

        count_params = params[:-3] + [today]
        total = await self.repository.get_accounts_with_membership_count(
            where_clause, count_params, len(count_params)
        )

        # Whitelisted, so the sort can't inject SQL.
        sort_columns = {
            "created_at": "a.created_at",
            "updated_at": "a.updated_at",
            "name": "lower(a.last_name), lower(a.first_name)",
            "email": "lower(a.email)",
            "account_type": "a.account_type",
            "handicap": "g.handicap",
            "membership_number": "am.membership_number",
        }
        sort_sql = sort_columns.get(str(filters.get("sort_by") or "created_at"), "a.created_at")
        direction = "ASC" if str(filters.get("sort_dir") or "").lower() == "asc" else "DESC"
        order_by = ", ".join(f"{col} {direction} NULLS LAST" for col in sort_sql.split(", "))

        results = await self.repository.get_accounts_with_membership(
            where_clause,
            params,
            limit_param_idx,
            offset_param_idx,
            date_param_idx,
            order_by=order_by,
        )

        items = []
        for row in results:
            membership_number = row.get("membership_number")
            membership_status = row.get("membership_status") or "none"
            membership_end_date = row.get("membership_end_date")
            membership_plan_id = row.get("membership_plan_id")

            is_member = bool(membership_number) and membership_row_is_active(
                {
                    "status": membership_status,
                    "start_date": row.get("membership_start_date"),
                    "end_date": membership_end_date,
                },
                today,
            )

            membership_data = None
            membership_id = row.get("membership_id")
            if (
                (is_member or membership_status != "none")
                and membership_plan_id
                and membership_id
            ):
                membership_data = {
                    "id": str(membership_id),
                    "membership_number": membership_number,
                    "status": membership_status,
                    # Lets the table tell a lapsed member (last year paid) from a non-member.
                    "start_date": str(row["membership_start_date"]) if row.get("membership_start_date") else None,
                    "end_date": str(membership_end_date) if membership_end_date else None,
                    "plan": {
                        "id": str(membership_plan_id),
                        "name": row.get("membership_plan_name"),
                        "membership_type": row.get("membership_plan_type"),
                    },
                }

            history = row.get("membership_status_history") or {}
            if isinstance(history, str):
                try:
                    history = json.loads(history)
                except:
                    history = {}

            history = self._filter_history_by_new_status(history)

            items.append(
                {
                    "id": str(row["id"]),
                    "title": row.get("title"),
                    "firstName": row.get("first_name"),
                    "lastName": row.get("last_name"),
                    "tybNumber": row.get("tybid"),
                    # The Membership ID the table shows ("TYB/E118"); None for non-members.
                    "membershipNumber": (f"TYB/{row['tybid']}" if row.get("tybid") else membership_number) if is_member or membership_data else None,
                    "email": row.get("email"),
                    "username": row.get("username"),
                    "profile_image_url": row.get("profile_image_url"),
                    "accountType": row.get("account_type"),
                    "isActive": row.get("is_active", True),
                    "isVerified": row.get("is_verified", False),
                    "isGuest": row.get("is_guest", False),
                    "is_member": is_member,
                    "membership": membership_data,
                    "status": membership_status,
                    "createdAt": row.get("created_at"),
                    "updatedAt": row.get("updated_at"),
                    "handicap": float(row.get("handicap", 0.0)),
                    "playing_hcp": float(row.get("playing_hcp", 0.0)),
                    "membershipStatus": dict(
                        sorted(history.items(), key=lambda x: x[0])
                    ),
                }
            )

        response = await self._pagination_response(
            items, total, page, page_size
        )
        response["accounts"] = response.pop("data", [])
        return response

    GUEST_INVITES_PER_DAY = 20

    async def invite_guest(
        self, email: str, invited_by: Optional[str] = None
    ) -> Dict[str, Any]:
        if not email or not email.strip():
            raise Error("Email is required", 400)

        email = email.strip().lower()

        if invited_by:
            # Each inviter gets a daily budget so this can't be used to spam
            # arbitrary inboxes with club-branded mail.
            recent = await self.db.select(
                """
                SELECT COUNT(*) AS total FROM verification_tokens
                WHERE token_type = 'guest_invitation'
                  AND metadata->>'invited_by' = $1
                  AND created_at > NOW() - INTERVAL '1 day'
                """,
                (str(invited_by),),
            )
            if recent and int(recent[0].get("total") or 0) >= self.GUEST_INVITES_PER_DAY:
                raise Error(
                    "You've reached today's guest invitation limit. Please try again tomorrow.",
                    429,
                )

        account_result = await self.repository.get_data(
            "accounts", filters={"email": email}
        )

        if account_result and account_result.get("data"):
            raise Error("Account with this email already exists", 400)

        code = "".join(
            secrets.choice(string.ascii_uppercase + string.digits)
            for _ in range(6)
        )
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)

        token_data = {
            "token_type": "guest_invitation",
            "otp": code,
            "expires_at": expires_at,
            "metadata": {"email": email, "invited_by": str(invited_by) if invited_by else None},
            "is_used": False,
        }
        await self.repository.create_data("verification_tokens", token_data)

        # Send invitation email
        await email_sender.send_general_guest_invitation_email(
            recipient_email=email,
            recipient_name="Guest",
            template_variables={
                "code": code,
                "invitation_code": code,
                "email": email,
                "product_name": config("PRODUCT_NAME", default="GolfApp"),
                "app_link": config(
                    "APP_DEEP_LINK", default="https://golfapp.com"
                ),
                "support_id": config(
                    "SUPPORT_EMAIL", default="support@golfapp.com"
                ),
                "brand": config("TEAM_NAME", default="GolfApp Team"),
            },
        )
        logger.info(f"Guest invitation sent to {email} with code {code}")

        return {"message": "Invitation sent successfully"}

    async def create_guest_account(
        self, guest_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        first_name = str(guest_data.get("first_name") or "").strip()
        last_name = str(guest_data.get("last_name") or "").strip()
        phone_number = str(guest_data.get("phone_number") or "").strip()
        email = str(guest_data.get("email") or "").strip().lower()
        send_welcome_email = bool(guest_data.get("send_welcome_email", False))

        if not first_name or not last_name:
            raise Error("first_name and last_name are required", 400)
        if not phone_number and not email:
            raise Error("phone_number or email is required", 400)

        existing_by_phone = (
            await self.get_account_by_phone(phone_number) if phone_number else None
        )
        existing_by_email = (
            await self.get_account_by_email(email) if email else None
        )
        if (
            existing_by_phone
            and existing_by_email
            and str(existing_by_phone.get("id")) != str(existing_by_email.get("id"))
        ):
            raise Error(
                "The supplied phone number and email belong to different accounts",
                409,
            )

        existing_account = existing_by_phone or existing_by_email
        if existing_account and existing_account.get("id"):
            # Whoever named this person (a booker, a round host, a guest
            # sign-up) doesn't own the account: reuse it, never edit its
            # name, phone or email -- that would let anyone repoint someone
            # else's email and reset their password.
            return {
                "id": existing_account["id"],
                "existing_account": True,
            }

        account_data = {
            "first_name": first_name,
            "last_name": last_name,
            "account_type": "guest",
            "is_active": True,
            "is_verified": False,
        }
        if phone_number:
            account_data["phone_number"] = phone_number
        if email:
            account_data["email"] = email
        res = await self.repository.create_data("accounts", account_data)

        if res:
            gid = res.get("id") or res[0].get("id")
            await self.repository.create_golfer(
                {
                    "account_id": gid,
                    "club_id": guest_data.get("club_id"),
                    "handicap": guest_data.get("handicap", 0.0),
                }
            )
            if send_welcome_email and email:
                try:
                    app_name = await settings_service.get_app_name()
                    support_email = await settings_service.get_support_email()
                    await email_sender.send_starter_guest_welcome_email(
                        recipient_email=email,
                        recipient_name=f"{first_name} {last_name}".strip(),
                        template_variables={
                            "first_name": first_name,
                            "email": email,
                            "product_name": app_name,
                            "team_name": f"{app_name} Team",
                            "support_id": support_email,
                            "support_email": support_email,
                        },
                        use_template_file=True,
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to send starter guest welcome email: {e}"
                    )
            return {"id": gid, "is_guest": True}

        raise Error("Failed to create guest account", 500)

    async def get_user_notifications(
        self, user_id: str, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        filters = filters or {}

        if "is_read" in filters:
            val = filters["is_read"]
            if isinstance(val, str):
                filters["is_read"] = val.lower() == "true"

        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 50))
        if page_size <= 0:
            page_size = 50
        if page_size > 100:
            page_size = 100
        if page <= 0:
            page = 1

        offset = (page - 1) * page_size

        notifications = await self.repository.get_user_notifications(
            user_id, page_size, offset, filters
        )
        total = await self.repository.get_total_notifications_count(
            user_id, filters
        )

        # Category (bookings, club_news...) lets the app group and filter the
        # inbox the same way Settings -> Notifications groups the switches.
        from src.modules.notification_center.templates import category_for_type

        for item in notifications or []:
            if isinstance(item, dict):
                item["category"] = category_for_type(item.get("type"))

        return await self._pagination_response(
            notifications, total, page, page_size
        )

    async def get_unread_notification_count(
        self, user_id: str
    ) -> Dict[str, Any]:
        count = await self.repository.get_unread_notification_count(user_id)
        return {"count": count}

    async def mark_notification_read(
        self, notification_id: str, user_id: str
    ) -> Dict[str, Any]:
        notification = await self.repository.mark_notification_read(
            notification_id, user_id
        )
        if not notification:
            raise Error("Notification not found", 404)
        return notification

    def _infer_push_provider(
        self, platform: str, push_token: str, token_type: str
    ) -> str:
        normalized_platform = (platform or "").lower()
        normalized_type = (token_type or "push").lower()
        if push_token.startswith("ExponentPushToken["):
            return "expo"
        if normalized_platform == "android":
            return "fcm"
        if normalized_platform == "ios":
            if normalized_type in {"voip", "pushkit", "callkit"}:
                return "apns_voip"
            return "apns"
        return "expo"

    async def register_device_token(
        self,
        account_id: str,
        session_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        installation_id = payload.get("installation_id")
        push_token = payload.get("push_token")
        platform = (payload.get("platform") or "").lower()
        token_type = (payload.get("token_type") or "push").lower()

        if not installation_id:
            raise Error("installation_id is required", 400)
        if not push_token:
            raise Error("push_token is required", 400)
        if platform not in {"android", "ios", "web"}:
            raise Error("platform must be one of: android, ios, web", 400)

        session = await self.repository.db.select(
            """
            SELECT id
            FROM sessions
            WHERE id = $1
              AND account_id = $2
              AND status = 'active'
              AND expires_at > CURRENT_TIMESTAMP
            """,
            (session_id, account_id),
        )
        if not session:
            raise Error("Active session not found", 401)

        provider = payload.get("provider") or self._infer_push_provider(
            platform, push_token, token_type
        )

        created = await self.repository.upsert_device_token(
            {
                "account_id": account_id,
                "session_id": session_id,
                "installation_id": installation_id,
                "push_token": push_token,
                "platform": platform,
                "provider": provider,
                "token_type": token_type,
                "app_version": payload.get("app_version"),
                "build_version": payload.get("build_version"),
                "device_name": payload.get("device_name"),
                "device_model": payload.get("device_model"),
                "os_name": payload.get("os_name"),
                "os_version": payload.get("os_version"),
                "manufacturer": payload.get("manufacturer"),
                "is_physical_device": payload.get("is_physical_device", True),
            }
        )
        await self.repository.deactivate_device_tokens_of_other_accounts(
            account_id=account_id,
            installation_id=installation_id,
            push_token=push_token,
        )
        return created

    async def unregister_device_token(
        self,
        account_id: str,
        session_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        installation_id = payload.get("installation_id")
        token_type = (payload.get("token_type") or "push").lower()
        push_token = payload.get("push_token")

        if not installation_id:
            raise Error("installation_id is required", 400)

        deactivated = await self.repository.deactivate_device_token(
            account_id=account_id,
            session_id=session_id,
            installation_id=installation_id,
            token_type=token_type,
            push_token=push_token,
        )
        return {"deactivated": deactivated}

    async def link_membership(
        self, current_account_id: str, tybid: str
    ) -> Dict[str, Any]:
        raise Error("Deprecated endpoint. Use OTP-based membership sync.", 410)

    async def _get_membership_sync_mode(self) -> str:
        system_settings = await settings_service.get_system_settings(force_refresh=True)
        general_settings = system_settings.get("general", {}) if isinstance(system_settings, dict) else {}
        mode = str(general_settings.get("membership_sync_mode", "auto")).strip().lower()
        return "manual_approval" if mode == "manual_approval" else "auto"

    def _is_synced(self, account: Dict[str, Any]) -> bool:
        return bool(account.get("membership_sync_completed"))

    async def _perform_membership_merge(
        self,
        current_account_id: str,
        target_account_id: str,
        enforce_email_match: bool = True,
        linked_via: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Link a legacy membership record onto the account the member uses.

        `current_account_id` is the *surviving* account: the one the member
        signed in with, which owns their wallet, tee-time bookings, sessions,
        scores and statistics. `target_account_id` is the dormant legacy
        record that holds the membership rows and the club TYBID.

        The legacy direction (delete the new account, copy its credentials
        onto the old row) could not be made safe: `wallets`, `wallet_transactions`
        and `tee_time_bookings` are all `ON DELETE CASCADE` from `accounts`, so
        deleting the signed-in account silently destroyed the player's balance,
        ledger history and bookings. Every account now has a wallet row, so that
        loss would have hit every single link.

        So this merges in the opposite direction and deletes nothing:

        - membership rows move from the legacy account to the surviving one;
        - the club TYBID moves across, so TYBID lookups resolve to the live
          account, and is cleared from the legacy row (`accounts.tybid` is
          UNIQUE, so it cannot stay in both places);
        - the legacy account is deactivated rather than removed, preserving the
          audit trail and the `membership_sync_requests` row that points at it;
        - its sessions are revoked so a dormant login cannot keep being used;
        - the surviving account's wallet, bookings and history are never
          touched, because they are never moved or deleted.

        `enforce_email_match` guards the self-service OTP path, where the member
        must prove the TYBID is theirs. Staff-initiated links pass False, since
        the 949 legacy records with no email on file could never satisfy it.
        """
        current_account = await self.get_account(current_account_id)
        if not current_account:
            raise Error("Current account not found", 404)

        target_account = await self.get_account(target_account_id)
        if not target_account:
            raise Error("Membership account not found", 404)

        if str(target_account["id"]) == str(current_account["id"]):
            raise Error("Membership already synced to this email", 409)

        current_email = (current_account.get("email") or "").strip().lower()
        target_email = (target_account.get("email") or "").strip().lower()
        if enforce_email_match and target_email and target_email != current_email:
            raise Error(
                "Membership associated with this TYBID belongs to a different account.",
                409,
            )

        if self._is_synced(target_account):
            raise Error("Membership has already been synced to an account", 409)

        # A club-register person may have a TYBID but no membership rows at
        # all: the identity (TYBID, membership number, golfer/handicap) is
        # still merged, and memberships move only if there are any.
        current_id = str(current_account["id"])
        legacy_id = str(target_account["id"])
        legacy_tybid = (target_account.get("tybid") or "").strip()
        superseded_tybid = (current_account.get("tybid") or "").strip()
        # The club register's number is the person's permanent number; the
        # survivor's own (newer) number is only kept when the register had none.
        legacy_number = (target_account.get("membership_number") or "").strip() or None
        current_number = (current_account.get("membership_number") or "").strip() or None
        person_number = legacy_number or current_number
        # Keep a real datetime for the query parameters and render it as a
        # string for the response: asyncpg rejects an ISO string where a
        # timestamptz is expected.
        merged_at_dt = datetime.now(timezone.utc)
        merged_at = merged_at_dt.isoformat()

        golfer_rows = await self.db.select(
            """
            SELECT id, account_id, handicap, playing_hcp, club_id
            FROM golfers
            WHERE account_id = $1 OR account_id = $2
            """,
            (current_id, legacy_id),
        )
        golfer_rows = [dict(g) for g in golfer_rows or [] if isinstance(g, dict)]
        current_golfer = next(
            (g for g in golfer_rows if str(g.get("account_id")) == current_id), None
        )
        legacy_golfer = next(
            (g for g in golfer_rows if str(g.get("account_id")) == legacy_id), None
        )

        async with self.repository.db.transaction():
            # Move the legacy rows (idempotent: a row the survivor already has
            # for the same plan and period stays behind instead of tripping
            # the uniqueness index), and stamp every row with the person's
            # permanent number.
            await self.db.commit(
                """
                UPDATE account_memberships m
                SET account_id = $1,
                    membership_number = COALESCE($3::varchar, m.membership_number),
                    updated_at = NOW()
                WHERE (
                    m.account_id = $2
                    AND NOT (
                        LOWER(COALESCE(m.status, '')) NOT IN ('pending', 'cancelled')
                        AND EXISTS (
                            SELECT 1 FROM account_memberships d
                            WHERE d.account_id = $1
                              AND d.membership_plan_id = m.membership_plan_id
                              AND d.start_date = m.start_date
                              AND d.end_date = m.end_date
                              AND LOWER(COALESCE(d.status, '')) NOT IN ('pending', 'cancelled')
                        )
                    )
                ) OR (m.account_id = $1 AND $3::varchar IS NOT NULL)
                """,
                (current_id, legacy_id, person_number),
            )

            if legacy_tybid:
                # The one sanctioned Membership ID change (keep_tybid_permanent):
                # the surviving account takes the legacy ID, for this transaction only.
                await self.db.select("SELECT set_config('tyb.allow_tybid_change', 'on', true)")
                # accounts.tybid / membership_number are UNIQUE, so the legacy
                # row must give them up before the surviving account adopts them.
                await self.db.commit(
                    """
                    UPDATE accounts
                    SET tybid = NULL,
                        membership_number = NULL,
                        is_active = FALSE,
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    (legacy_id,),
                )
                await self.db.commit(
                    """
                    UPDATE accounts
                    SET tybid = $1,
                        membership_sync_completed = TRUE,
                        membership_synced_at = $2,
                        membership_number = COALESCE($4::varchar, membership_number),
                        updated_at = NOW()
                    WHERE id = $3
                    """,
                    (legacy_tybid, merged_at_dt, current_id, person_number),
                )
            else:
                await self.db.commit(
                    """
                    UPDATE accounts
                    SET membership_number = NULL,
                        is_active = FALSE,
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    (legacy_id,),
                )
                await self.db.commit(
                    """
                    UPDATE accounts
                    SET membership_sync_completed = TRUE,
                        membership_synced_at = $1,
                        membership_number = COALESCE($3::varchar, membership_number),
                        updated_at = NOW()
                    WHERE id = $2
                    """,
                    (merged_at_dt, current_id, person_number),
                )

            if current_number and legacy_number and current_number != legacy_number:
                await self.db.commit(
                    """
                    INSERT INTO membership_number_reassignments (
                        account_id, old_membership_number, new_membership_number,
                        conflicting_account_id, reason, needs_review
                    )
                    VALUES ($1, $2, $3, $4, 'merge', false)
                    """,
                    (current_id, current_number, legacy_number, legacy_id),
                )

            # Golfer record: adopt the register's golfer row when the survivor
            # has none; otherwise fill in a handicap/club the survivor lacks
            # (an unset handicap is stored as 0.0).
            if legacy_golfer and not current_golfer:
                await self.db.commit(
                    "UPDATE golfers SET account_id = $1, updated_at = NOW() WHERE id = $2",
                    (current_id, str(legacy_golfer["id"])),
                )
            elif legacy_golfer and current_golfer:
                await self.db.commit(
                    """
                    UPDATE golfers
                    SET handicap = CASE WHEN COALESCE(handicap, 0) = 0 THEN COALESCE($2, handicap) ELSE handicap END,
                        playing_hcp = CASE WHEN COALESCE(playing_hcp, 0) = 0 THEN COALESCE($3, playing_hcp) ELSE playing_hcp END,
                        club_id = COALESCE(club_id, $4),
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    (
                        str(current_golfer["id"]),
                        legacy_golfer.get("handicap"),
                        legacy_golfer.get("playing_hcp"),
                        legacy_golfer.get("club_id"),
                    ),
                )

            # A deactivated account must not keep an active refresh token.
            await self.db.commit(
                """
                UPDATE sessions
                SET status = 'revoked', updated_at = NOW()
                WHERE account_id = $1 AND status = 'active'
                """,
                (legacy_id,),
            )

        session_expires_at = datetime.now(timezone.utc) + timedelta(
            days=self.auth.refresh_token_expire_days
        )
        session_id = str(uuid4())

        token_response = self.auth.generate_token_pair(
            {
                "sub": str(current_account["id"]),
                "account_type": current_account.get("account_type", "golfer"),
                "is_active": True,
                "session_id": str(session_id),
            }
        )

        await self.repository.create_data(
            "sessions",
            {
                "id": session_id,
                "account_id": current_account["id"],
                "refresh_token_hash": self.auth.hash_token(
                    token_response["refresh_token"]
                ),
                "status": "active",
                "expires_at": session_expires_at.isoformat(),
            },
        )

        merge_summary = {
            "linked_account_id": str(current_account["id"]),
            "legacy_account_id": str(target_account["id"]),
            "membership_tybid": legacy_tybid or None,
            "superseded_tybid": superseded_tybid or None,
            "membership_number": person_number,
            "superseded_membership_number": (
                current_number if current_number and current_number != person_number else None
            ),
            "linked_via": linked_via or ("staff" if not enforce_email_match else "self_service"),
            "merged_at": merged_at,
        }
        logger.info("membership merge completed: %s", merge_summary)

        # Report the surviving account, not the deactivated legacy row.
        account_data = await self.get_account_profile(str(current_account["id"]))
        if isinstance(account_data, dict):
            account_data["membership_merge"] = merge_summary
        return {**token_response, "account": account_data, "merge": merge_summary}

    MEMBERSHIP_SYNC_MAX_CODES_PER_HOUR = 5

    async def _claimable_membership_record(
        self, current_account_id: str, tybid: str
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """(the signed-in account, the club-register record it may claim).

        Only a record nobody signs in with can be claimed: merging deactivates
        it, so claiming a live account would lock its owner out.
        """
        if not (tybid or "").strip():
            raise Error("Enter your Membership ID, e.g. TYB/K030.", 400)
        current_account = await self.get_account(current_account_id)
        if not current_account:
            raise Error("Current account not found", 404)
        target_account = await self.repository.get_account_by_tybid(tybid.strip())
        if not target_account:
            raise Error("No membership found for this Membership ID", 404)
        if str(target_account["id"]) == str(current_account["id"]):
            raise Error("This membership is already linked to your account", 409)
        if self._is_synced(target_account) or target_account.get("password_hash"):
            raise Error(
                "This membership already has its own login. Sign in with it, or contact the club.",
                409,
            )
        return current_account, target_account

    async def _queue_membership_sync_request(
        self, current_account: Dict[str, Any], target_account: Dict[str, Any], tybid: str
    ) -> Dict[str, Any]:
        """Hand the claim to staff (Accounts > Membership links) to confirm."""
        message = "The club will confirm it's you and link your membership. We'll let you know."
        pending = await self.db.select(
            """
            SELECT id FROM membership_sync_requests
            WHERE requester_account_id = $1 AND target_account_id = $2 AND status = 'pending'
            LIMIT 1
            """,
            (current_account["id"], target_account["id"]),
        )
        if pending:
            return {"status": "approval", "request_id": str(pending[0]["id"]), "message": message}
        created = await self.repository.create_data(
            "membership_sync_requests",
            {
                "requester_account_id": current_account["id"],
                "target_account_id": target_account["id"],
                "tybid": tybid,
                "requester_email": current_account.get("email"),
                "status": "pending",
            },
        )
        request_id = (
            str(created.get("id")) if isinstance(created, dict) else str(created[0].get("id"))
        )
        return {"status": "approval", "request_id": request_id, "message": message}

    async def request_membership_sync_otp(
        self, current_account_id: str, tybid: str
    ) -> Dict[str, Any]:
        """Claim a club-register membership: the code goes to the email on the
        *register record*, so only its owner can finish. A record with no
        email has nowhere to send one, so staff confirm the claim instead."""
        current_account, target_account = await self._claimable_membership_record(
            current_account_id, tybid
        )
        target_email = (target_account.get("email") or "").strip()
        if not target_email:
            return await self._queue_membership_sync_request(current_account, target_account, tybid)

        recent = await self.db.select(
            """
            SELECT COUNT(*)::int AS n FROM verification_tokens
            WHERE account_id = $1 AND token_type = 'membership_sync'
              AND created_at > NOW() - INTERVAL '1 hour'
            """,
            (current_account_id,),
        )
        if recent and int(recent[0]["n"]) >= self.MEMBERSHIP_SYNC_MAX_CODES_PER_HOUR:
            raise Error("Too many codes requested. Please wait an hour and try again.", 429)

        code = "".join(str(secrets.randbelow(10)) for _ in range(6))
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

        await self.db.commit(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP
            WHERE account_id = $1
              AND token_type = 'membership_sync'
              AND is_used = false
            """,
            (current_account_id,),
        )

        await self.repository.create_data(
            "verification_tokens",
            {
                "account_id": current_account_id,
                "otp": code,
                "token_type": "membership_sync",
                "is_used": False,
                "expires_at": expires_at.isoformat(),
                "metadata": {
                    "tybid": tybid,
                    "target_account_id": str(target_account["id"]),
                },
            },
        )

        recipient_name = (
            f"{target_account.get('first_name') or ''} {target_account.get('last_name') or ''}".strip()
            or target_email
        )
        try:
            await email_sender.send_email_verification(
                recipient_email=target_email,
                recipient_name=recipient_name,
                template_variables={
                    "name": target_account.get("first_name") or recipient_name,
                    "otp": code,
                    "product_name": config("PRODUCT_NAME", default="GolfApp"),
                    "support_id": config("SUPPORT_EMAIL", default="support@golfapp.com"),
                    "brand": config("TEAM_NAME", default="GolfApp Team"),
                },
            )
        except Exception as exc:
            logger.error("Failed to send membership sync OTP email: %s", exc)
            raise Error("Failed to send OTP email", 500)

        destination = mask_email(target_email)
        return {
            "status": "otp",
            "tybid": tybid,
            "expires_at": expires_at.isoformat(),
            "destination": destination,
            "message": f"We sent a 6-digit code to {destination}, the email on your club record.",
        }

    MEMBERSHIP_SYNC_MAX_OTP_ATTEMPTS = 5

    async def verify_membership_sync_otp(
        self, current_account_id: str, tybid: str, otp: str
    ) -> Dict[str, Any]:
        if not tybid:
            raise Error("TYBID is required", 400)
        if not otp:
            raise Error("OTP is required", 400)

        rows = await self.db.select(
            """
            SELECT *
            FROM verification_tokens
            WHERE account_id = $1
              AND token_type = 'membership_sync'
              AND otp = $2
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (current_account_id, otp),
        )
        if not rows:
            # Count the wrong guess against the caller's live sync code(s);
            # burn them after MEMBERSHIP_SYNC_MAX_OTP_ATTEMPTS failures.
            await self.db.select(
                """
                UPDATE verification_tokens
                SET attempts = COALESCE(attempts, 0) + 1,
                    is_used = CASE WHEN COALESCE(attempts, 0) + 1 >= $2 THEN true ELSE is_used END,
                    used_at = CASE WHEN COALESCE(attempts, 0) + 1 >= $2 THEN CURRENT_TIMESTAMP ELSE used_at END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE account_id = $1
                  AND token_type = 'membership_sync'
                  AND is_used = false
                  AND expires_at > CURRENT_TIMESTAMP
                RETURNING attempts
                """,
                (current_account_id, self.MEMBERSHIP_SYNC_MAX_OTP_ATTEMPTS),
            )
            raise Error("Invalid or expired OTP", 400)
        token = dict(rows[0])
        if int(token.get("attempts") or 0) >= self.MEMBERSHIP_SYNC_MAX_OTP_ATTEMPTS:
            raise Error("Too many incorrect attempts. Please request a new code.", 400)
        if token.get("is_used"):
            raise Error("OTP has already been used", 400)
        expires_at = token.get("expires_at")
        if expires_at and datetime.now(timezone.utc) > expires_at:
            raise Error("OTP has expired", 400)

        metadata = token.get("metadata") or {}
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except Exception:
                metadata = {}
        if (metadata.get("tybid") or "").strip() != tybid.strip():
            raise Error("OTP does not match TYBID", 400)

        # The code went to the register record's own email, so a correct code
        # proves the claimant owns that record.
        current_account, target_account = await self._claimable_membership_record(
            current_account_id, tybid
        )
        if str(metadata.get("target_account_id") or "") != str(target_account["id"]):
            raise Error("OTP does not match TYBID", 400)

        consumed = await self.db.select(
            """
            UPDATE verification_tokens
            SET is_used = true, used_at = CURRENT_TIMESTAMP
            WHERE id = $1 AND is_used = false
            RETURNING id
            """,
            (token["id"],),
        )
        if not consumed:
            raise Error("OTP has already been used", 400)

        mode = await self._get_membership_sync_mode()
        if mode == "manual_approval":
            return await self._queue_membership_sync_request(current_account, target_account, tybid)

        return await self._perform_membership_merge(
            current_account_id=current_account_id,
            target_account_id=str(target_account["id"]),
            enforce_email_match=False,
            linked_via="self_service",
        )

    async def resend_membership_sync_otp(
        self, current_account_id: str, tybid: str
    ) -> Dict[str, Any]:
        return await self.request_membership_sync_otp(current_account_id, tybid)

    async def list_membership_sync_requests(
        self, status: Optional[str] = None, page: int = 1, page_size: int = 20
    ) -> Dict[str, Any]:
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20

        where = []
        params: List[Any] = []
        if status:
            where.append(f"msr.status = ${len(params)+1}")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""

        offset = (page - 1) * page_size
        params.extend([page_size, offset])

        rows = await self.db.select(
            f"""
            SELECT
                msr.*,
                req.email AS requester_email_current,
                req.username AS requester_username,
                req.first_name AS requester_first_name,
                req.last_name AS requester_last_name,
                req.phone_number AS requester_phone,
                tgt.email AS target_email_current,
                tgt.first_name AS target_first_name,
                tgt.last_name AS target_last_name,
                tgt.phone_number AS target_phone,
                tgt.membership_sync_completed AS target_sync_completed,
                rev.email AS reviewed_by_email
            FROM membership_sync_requests msr
            JOIN accounts req ON req.id = msr.requester_account_id
            JOIN accounts tgt ON tgt.id = msr.target_account_id
            LEFT JOIN accounts rev ON rev.id = msr.reviewed_by
            {where_sql}
            ORDER BY msr.created_at DESC
            LIMIT ${len(params)-1} OFFSET ${len(params)}
            """,
            tuple(params),
        )

        count_params: List[Any] = []
        count_where = []
        if status:
            count_where.append(f"status = ${len(count_params)+1}")
            count_params.append(status)
        count_where_sql = f"WHERE {' AND '.join(count_where)}" if count_where else ""
        total_rows = await self.db.select(
            f"SELECT COUNT(*)::bigint AS total FROM membership_sync_requests {count_where_sql}",
            tuple(count_params),
        )
        total = int(total_rows[0]["total"]) if total_rows else 0
        return {"data": rows or [], "meta": {"page": page, "pageSize": page_size, "total": total}}

    async def get_membership_sync_request(self, request_id: str) -> Dict[str, Any]:
        rows = await self.db.select(
            """
            SELECT
                msr.*,
                req.email AS requester_email_current,
                req.username AS requester_username,
                tgt.email AS target_email_current,
                tgt.membership_sync_completed AS target_sync_completed,
                rev.email AS reviewed_by_email
            FROM membership_sync_requests msr
            JOIN accounts req ON req.id = msr.requester_account_id
            JOIN accounts tgt ON tgt.id = msr.target_account_id
            LEFT JOIN accounts rev ON rev.id = msr.reviewed_by
            WHERE msr.id = $1
            LIMIT 1
            """,
            (request_id,),
        )
        if not rows:
            raise Error("Membership sync request not found", 404)
        return dict(rows[0])

    async def link_membership_by_staff(
        self,
        staff_account_id: str,
        account_id: str,
        tybid: str,
        review_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Staff-initiated link of a legacy membership record to an account.

        The self-service OTP path cannot serve the 949 legacy records that
        have no email on file: there is nowhere to send a code, and the
        email-match guard rejects the claim outright. This is the staff
        equivalent -- an admin or staff member vouches for the match, so the
        OTP and email-match requirements are both skipped.

        Everything else matches the self-service path: the same non-destructive
        merge runs, the same audit row is written, and nothing is deleted.
        """
        tybid_clean = (tybid or "").strip()
        if not tybid_clean:
            raise Error("TYBID is required", 400)
        if not account_id:
            raise Error("account_id is required", 400)

        account = await self.get_account(account_id)
        if not account:
            raise Error("Account not found", 404)

        if account.get("is_active") is False:
            raise Error("Target account is deactivated", 409)

        legacy_account = await self.repository.get_account_by_tybid(tybid_clean)
        if not legacy_account:
            raise Error("No membership record found for this TYBID", 404)

        legacy_id = str(legacy_account["id"])
        if legacy_id == str(account["id"]):
            # Already linked (e.g. a retried request): nothing to do.
            return {
                "request_id": None,
                "status": "approved",
                "linked_via": "staff",
                "already_linked": True,
                "merge": None,
            }

        # Reject before mutating anything, so a bad link cannot half-apply.
        if self._is_synced(legacy_account):
            raise Error("Membership has already been synced to an account", 409)

        request_id = str(uuid4())
        await self.db.commit(
            """
            INSERT INTO membership_sync_requests (
                id, requester_account_id, target_account_id, tybid,
                requester_email, status, review_note, reviewed_by,
                reviewed_at, updated_at
            )
            VALUES ($1, $2, $3, $4, $5, 'approved', $6, $7, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """,
            (
                request_id,
                str(account["id"]),
                legacy_id,
                tybid_clean,
                (account.get("email") or None),
                review_note or "Linked by staff",
                str(staff_account_id),
            ),
        )

        merge_result = await self._perform_membership_merge(
            current_account_id=str(account["id"]),
            target_account_id=legacy_id,
            enforce_email_match=False,
        )

        await self.db.commit(
            """
            UPDATE membership_sync_requests
            SET merged_account_id = $2, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """,
            (request_id, str(account["id"])),
        )

        return {
            "request_id": request_id,
            "status": "approved",
            "linked_via": "staff",
            "merge": merge_result.get("merge"),
        }

    async def membership_record_preview(self, tybid: str) -> Dict[str, Any]:
        """Whose record a Membership ID points at, so staff can check the name
        before linking it (a typo would merge the wrong person)."""
        if not (tybid or "").strip():
            raise Error("tybid is required", 400)
        record = await self.repository.get_account_by_tybid(tybid.strip())
        if not record:
            raise Error("No membership found for this Membership ID", 404)
        latest = await self.db.select(
            """
            SELECT m.status, p.plan_name
            FROM account_memberships m
            JOIN membership_plans p ON p.id = m.membership_plan_id
            WHERE m.account_id = $1
            ORDER BY m.end_date DESC NULLS LAST
            LIMIT 1
            """,
            (str(record["id"]),),
        )
        return {
            "id": str(record["id"]),
            "first_name": record.get("first_name"),
            "last_name": record.get("last_name"),
            "email": record.get("email"),
            "phone_number": record.get("phone_number"),
            "tybid": record.get("tybid"),
            "membership_number": record.get("membership_number"),
            "has_login": bool(record.get("password_hash")),
            "already_linked": self._is_synced(record),
            "membership_status": latest[0]["status"] if latest else None,
            "plan_name": latest[0]["plan_name"] if latest else None,
        }

    async def list_membership_link_candidates(
        self, account_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Sign-ups with no membership next to the unclaimed club-register
        record they probably are: same email, same phone (last 10 digits), or
        the record's first and last names both appear in the sign-up's name or
        email. Suggestions only: staff confirm each one."""
        rows = await self.db.select(
            """
            WITH record AS (
                SELECT a.id, a.tybid, a.membership_number, a.first_name, a.last_name,
                       a.email, a.phone_number,
                       lower(regexp_replace(a.first_name, '[^a-zA-Z]', '', 'g')) AS fn,
                       lower(regexp_replace(a.last_name, '[^a-zA-Z]', '', 'g')) AS ln,
                       right(regexp_replace(coalesce(a.phone_number, ''), '\\D', '', 'g'), 10) AS ph
                FROM accounts a
                WHERE a.password_hash IS NULL
                  AND a.tybid IS NOT NULL
                  AND NOT coalesce(a.membership_sync_completed, false)
                  AND EXISTS (SELECT 1 FROM account_memberships m WHERE m.account_id = a.id)
            ), signup AS (
                SELECT a.id, a.tybid, a.first_name, a.last_name, a.email, a.phone_number, a.created_at,
                       lower(regexp_replace(
                           coalesce(a.first_name, '') || coalesce(a.last_name, '') || coalesce(a.email, ''),
                           '[^a-zA-Z]', '', 'g')) AS hay,
                       right(regexp_replace(coalesce(a.phone_number, ''), '\\D', '', 'g'), 10) AS ph
                FROM accounts a
                WHERE a.password_hash IS NOT NULL
                  AND coalesce(a.is_active, true)
                  AND NOT coalesce(a.is_guest, false)
                  AND ($1::uuid IS NULL OR a.id = $1::uuid)
                  AND NOT EXISTS (
                      SELECT 1 FROM account_memberships m
                      WHERE m.account_id = a.id
                        AND lower(coalesce(m.status, '')) NOT IN ('pending', 'cancelled')
                  )
            )
            SELECT
                s.id AS account_id, s.tybid AS account_tybid, s.first_name AS account_first_name,
                s.last_name AS account_last_name, s.email AS account_email,
                s.phone_number AS account_phone, s.created_at AS account_created_at,
                r.id AS record_id, r.tybid AS record_tybid, r.membership_number AS record_membership_number,
                r.first_name AS record_first_name, r.last_name AS record_last_name,
                r.email AS record_email, r.phone_number AS record_phone,
                (r.email IS NOT NULL AND lower(r.email) = lower(s.email)) AS email_match,
                (length(r.ph) = 10 AND r.ph = s.ph) AS phone_match,
                (length(r.fn) >= 3 AND length(r.ln) >= 3
                    AND position(r.fn IN s.hay) > 0 AND position(r.ln IN s.hay) > 0) AS name_match
            FROM signup s
            JOIN record r ON
                (r.email IS NOT NULL AND lower(r.email) = lower(s.email))
                OR (length(r.ph) = 10 AND r.ph = s.ph)
                OR (length(r.fn) >= 3 AND length(r.ln) >= 3
                    AND position(r.fn IN s.hay) > 0 AND position(r.ln IN s.hay) > 0)
            WHERE NOT EXISTS (
                SELECT 1 FROM membership_sync_requests d
                WHERE d.requester_account_id = s.id AND d.target_account_id = r.id
                  AND d.status = 'rejected'
            )
            ORDER BY email_match DESC, phone_match DESC, s.created_at DESC
            LIMIT 300
            """,
            (account_id,),
        )
        return [dict(r) for r in rows or []]

    async def dismiss_membership_link_candidate(
        self, staff_account_id: str, account_id: str, tybid: str
    ) -> Dict[str, Any]:
        """"Not the same person": stored as a rejected sync request, which
        hides the pair from the suggestions."""
        if not account_id or not (tybid or "").strip():
            raise Error("account_id and tybid are required", 400)
        record = await self.repository.get_account_by_tybid(tybid.strip())
        if not record:
            raise Error("No membership found for this Membership ID", 404)
        await self.db.commit(
            """
            INSERT INTO membership_sync_requests (
                requester_account_id, target_account_id, tybid, status,
                review_note, reviewed_by, reviewed_at
            )
            VALUES ($1, $2, $3, 'rejected', 'Not the same person', $4, CURRENT_TIMESTAMP)
            """,
            (account_id, str(record["id"]), tybid.strip(), staff_account_id),
        )
        return {"account_id": account_id, "tybid": tybid.strip(), "status": "dismissed"}

    async def review_membership_sync_request(
        self, request_id: str, reviewer_account_id: str, action: str, review_note: Optional[str] = None
    ) -> Dict[str, Any]:
        rows = await self.db.select(
            "SELECT * FROM membership_sync_requests WHERE id = $1 LIMIT 1",
            (request_id,),
        )
        if not rows:
            raise Error("Membership sync request not found", 404)
        req = dict(rows[0])
        if req.get("status") != "pending":
            raise Error("Request has already been reviewed", 409)

        action_normalized = (action or "").strip().lower()
        if action_normalized not in {"approve", "reject"}:
            raise Error("Invalid action. Use approve or reject", 400)

        if action_normalized == "reject":
            await self.db.commit(
                """
                UPDATE membership_sync_requests
                SET status = 'rejected',
                    review_note = $2,
                    reviewed_by = $3,
                    reviewed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = $1
                """,
                (request_id, review_note, reviewer_account_id),
            )
            return {"id": request_id, "status": "rejected"}

        # Staff vouch for the match, as with a staff link.
        merge_result = await self._perform_membership_merge(
            current_account_id=str(req["requester_account_id"]),
            target_account_id=str(req["target_account_id"]),
            enforce_email_match=False,
        )
        merged_account_id = merge_result.get("account", {}).get("id")

        await self.db.commit(
            """
            UPDATE membership_sync_requests
            SET status = 'approved',
                review_note = $2,
                reviewed_by = $3,
                reviewed_at = CURRENT_TIMESTAMP,
                merged_account_id = $4,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """,
            (request_id, review_note, reviewer_account_id, merged_account_id),
        )
        return {"id": request_id, "status": "approved", "merged_account_id": merged_account_id}

    # ---- Self-service profile edits -------------------------------------

    SELF_EDITABLE_FIELDS = ("first_name", "last_name", "username", "phone_number", "gender")
    SELF_EDITABLE_GENDERS = ("female", "male")
    _USERNAME_RE = re.compile(r"^[a-z0-9._]{3,30}$")

    async def update_my_profile(self, account_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        A player editing their own profile. Only names, username, phone
        number and gender (female/male) can change here; email, account type, status and handicap
        can't (handicap goes through a change request staff approve).
        """
        blocked = sorted(
            k for k in payload
            if k in ("account_type", "is_active", "handicap", "playing_hcp", "club_id", "email")
        )
        if blocked:
            if "handicap" in blocked or "playing_hcp" in blocked:
                raise Error("Request a handicap change instead; staff approve it.", 403)
            raise Error(f"You can't change: {', '.join(blocked)}", 403)

        updates: Dict[str, Any] = {}
        for field in ("first_name", "last_name"):
            if field in payload:
                value = str(payload.get(field) or "").strip()
                if not value:
                    raise Error(f"{field.replace('_', ' ').capitalize()} can't be empty", 400)
                if len(value) > 50:
                    raise Error(f"{field.replace('_', ' ').capitalize()} is too long (max 50)", 400)
                updates[field] = value
        if updates:
            # Only a name that changes is checked, so an imported member stored
            # as "C Okoro" can still edit their phone or photo.
            current = await self.get_account(account_id) or {}
            changed = [v for f, v in updates.items() if v != str(current.get(f) or "").strip()]
            name_issue = name_problem(*changed) if changed else None
            if name_issue:
                raise Error(name_issue, 400)

        if "username" in payload:
            username = str(payload.get("username") or "").strip().lower().lstrip("@")
            if not self._USERNAME_RE.match(username):
                raise Error(
                    "Username must be 3–30 characters: lowercase letters, numbers, dots or underscores",
                    400,
                )
            if await self.repository.username_taken(username, account_id):
                raise Error(f"@{username} is already taken", 409)
            updates["username"] = username

        if "gender" in payload:
            gender = str(payload.get("gender") or "").strip().lower()
            if gender not in self.SELF_EDITABLE_GENDERS:
                raise Error("Gender must be female or male", 400)
            updates["gender"] = gender

        if "phone_number" in payload:
            phone = str(payload.get("phone_number") or "").strip()
            if phone and not re.match(r"^\+?[0-9 ()-]{7,20}$", phone):
                raise Error("Enter a valid phone number", 400)
            updates["phone_number"] = phone or None

        if not updates:
            return await self.get_account_profile(account_id)
        return await self.update_account_profile(account_id, updates)

    # ---- Handicap change requests ----------------------------------------

    HANDICAP_MIN = -10.0
    HANDICAP_MAX = 54.0

    @staticmethod
    def _serialize_handicap_request(row: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(row)
        for key in ("current_handicap", "requested_handicap", "live_handicap"):
            if out.get(key) is not None:
                out[key] = float(out[key])
        return out

    async def request_handicap_change(
        self, account_id: str, requested: Any, reason: Optional[str]
    ) -> Dict[str, Any]:
        try:
            value = round(float(requested), 1)
        except (TypeError, ValueError):
            raise Error("Enter your handicap index as a number, e.g. 12.4", 400)
        if not (self.HANDICAP_MIN <= value <= self.HANDICAP_MAX):
            raise Error(f"Handicap index must be between {self.HANDICAP_MIN:g} and {self.HANDICAP_MAX:g}", 400)

        if await self.repository.get_pending_handicap_request(account_id):
            raise Error("You already have a handicap change waiting for review", 409)

        current = await self.repository.get_golfer_handicap(account_id)
        if current is not None and round(current, 1) == value:
            raise Error("That's already your handicap index", 400)

        reason_text = str(reason or "").strip() or None
        if reason_text and len(reason_text) > 500:
            raise Error("Reason is too long (max 500 characters)", 400)

        row = await self.repository.create_handicap_request(
            {
                "account_id": str(account_id),
                "current_handicap": current,
                "requested_handicap": value,
                "reason": reason_text,
                "status": "pending",
            }
        )
        from src.services.staff_alerts import notify_staff

        await notify_staff(self.db, "handicap_request", "Handicap change request",
                           f"Requested handicap {value}", "/handicap-requests")
        return self._serialize_handicap_request(row)

    async def list_my_handicap_requests(self, account_id: str) -> List[Dict[str, Any]]:
        rows = await self.repository.list_my_handicap_requests(account_id)
        return [self._serialize_handicap_request(r) for r in rows]

    async def list_handicap_requests(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status and status not in ("pending", "approved", "rejected"):
            raise Error("status must be pending, approved or rejected", 400)
        rows = await self.repository.list_handicap_requests(status)
        return [self._serialize_handicap_request(r) for r in rows]

    async def review_handicap_request(
        self, request_id: str, reviewer_id: str, approve: bool, note: Optional[str] = None
    ) -> Dict[str, Any]:
        existing = await self.repository.get_handicap_request(request_id)
        if not existing:
            raise Error("Handicap request not found", 404)
        if existing.get("status") != "pending":
            raise Error(f"This request was already {existing.get('status')}", 409)
        if str(existing.get("account_id")) == str(reviewer_id):
            raise Error("You can't review your own handicap request", 403)
        note_text = str(note or "").strip() or None
        if not approve and not note_text:
            raise Error("Add a note so the player knows why", 400)

        # Review + handicap write commit together: an approved request can
        # never be left without the new handicap (or vice versa).
        # playing_hcp mirrors the handicap index (there is no course-specific
        # playing-handicap rule; registration sets it the same way).
        async with self.db.transaction():
            reviewed = await self.repository.review_handicap_request(
                request_id, "approved" if approve else "rejected", reviewer_id, note_text
            )
            if not reviewed:
                raise Error("This request was already reviewed", 409)
            account_id = str(reviewed["account_id"])
            requested = float(reviewed["requested_handicap"])
            if approve:
                await self.db.select(
                    """
                    INSERT INTO golfers (
                        account_id, handicap, playing_hcp,
                        handicap_confirmed_at, handicap_source
                    )
                    VALUES ($1, $2, $2, CURRENT_TIMESTAMP, 'request_approved')
                    ON CONFLICT (account_id) DO UPDATE
                        SET handicap = EXCLUDED.handicap,
                            playing_hcp = EXCLUDED.playing_hcp,
                            handicap_confirmed_at = CURRENT_TIMESTAMP,
                            handicap_source = 'request_approved',
                            updated_at = CURRENT_TIMESTAMP
                    RETURNING id
                    """,
                    (account_id, requested),
                )

        if approve:
            try:
                await self._emit_scoreboard_refresh_for_profile_update(
                    account_id, changed_fields={"handicap", "playing_hcp"}
                )
            except Exception as e:
                logger.error(f"scoreboard refresh after handicap approval failed: {e}")

        try:
            if approve:
                title = "Handicap updated"
                message = f"Your handicap index is now {requested:g}."
            else:
                title = "Handicap change not approved"
                message = f"Your request to change to {requested:g} wasn't approved. {note_text}"
            await self.notification_service.publish_user_notification(
                user_id=account_id,
                notification_type="handicap_request_approved" if approve else "handicap_request_rejected",
                title=title,
                message=message,
                data={
                    "category": "account",
                    "request_id": str(request_id),
                    "requested_handicap": requested,
                    "review_note": note_text,
                },
                action_url="/player/profile-edit",
            )
        except Exception as e:
            logger.error(f"Failed to notify handicap review for {account_id}: {e}")

        return self._serialize_handicap_request(reviewed)
