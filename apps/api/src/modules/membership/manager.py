import io
import re
import secrets
import string
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from decouple import config
from oguild.response import Error

from src import Database, database, logger
from src.core.auth import Auth
from src.core.manager import BaseManager
from src.services.cache import cache
from src.services.email import sender as email_sender
from src.services.excel import ExcelService
from src.services.media import media_service
from src.services.notification import NotificationService
from src.services.payment import Payment, PaystackService
from src.services.realtime import dashboard_realtime_service
from src.utils.sanitizer import parse_datetime

from .repository import MembershipRepository
from .service import MembershipService
from .util import (build_tybid_prefix, extract_year,
                    generate_membership_number, get_status_for_year,
                    get_value_by_variations, is_initial_only,
                    normalize_plan_name)


class MembershipManager(BaseManager):
    def __init__(self, db: Database = database):
        super().__init__(db)
        self.repository = MembershipRepository(db)
        self.service = MembershipService(db)
        self.notification_service = NotificationService()
        self.payment_manager = Payment(db)
        self.paystack = PaystackService()
        self.payment_expiry_minutes = 15
        self.auth = Auth()
        self.dashboard_realtime = dashboard_realtime_service


    async def _push_dashboard_refresh(
        self, sections: Optional[List[str]] = None
    ) -> None:
        try:
            await self.dashboard_realtime.publish_update(
                sections or ["memberships", "overview"]
            )
        except Exception as exc:
            logger.error(f"Failed to publish dashboard refresh: {exc}")


    async def cancel_membership(
        self, membership_id: str, cancellation_reason: Optional[str] = None
    ) -> bool:
        """
        Cancel a membership subscription.
        """
        membership_data = await self.get_data(
            "account_memberships", filters={"id": membership_id}
        )

        if membership_data.get("status") == "cancelled":
            raise Error("Membership is already cancelled", 400)

        async with self.db.transaction():
            await self.update_data(
                "account_memberships",
                membership_id,
                {
                    "status": "cancelled",
                    "auto_renewal": False,
                },
            )

        await self._push_dashboard_refresh(["memberships", "overview"])

        return True







    async def delete_member(
        self,
        account_id: str,
        *,
        hard_delete: bool = False,
        delete_memberships: bool = True,
    ) -> Dict[str, Any]:
        """
        Delete or deactivate a member and their memberships (active and history).
        """
        account = await self.get_data("accounts", filters={"id": account_id})
        if not account:
            raise Error("Account not found", 404)

        async with self.db.transaction():
            if hard_delete:
                await self.repository.delete_account_related_data(account_id, hard_delete=True)
                try:
                    await self.delete_data("accounts", account_id)
                except Error as exc:
                    raise Error(
                        f"Unable to delete account due to linked records: {exc}",
                        400,
                    ) from exc
                result_data = {"hardDeleted": True}
            else:
                await self.repository.delete_account_related_data(account_id, hard_delete=False)
                await self.update_data(
                    "accounts",
                    account_id,
                    {"is_active": False, "is_verified": False},
                )
                result_data = {"hardDeleted": False}

        await self._push_dashboard_refresh(["memberships", "overview", "accounts"])
        result_data["accountId"] = account_id
        return result_data

    async def create_membership_plan(
        self, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Create a new membership plan and automatically sync it to Paystack.
        Creates the Paystack plan FIRST so that if Paystack rejects the data,
        nothing is created locally.
        """
        required_fields = [
            "membership_type",
            "plan_name",
            "duration_months",
            "base_price",
        ]
        for field in required_fields:
            if not data.get(field):
                raise Error(f"{field} is required", 400)

        # Create Paystack plan FIRST. PaystackService.create_plan takes the
        # amount in naira and converts to kobo itself -- converting here too
        # registered plans at 100x their price.
        amount = float(data.get("recurring_fee") or data["base_price"])
        paystack_plan = await self.paystack.create_plan(
            name=data["plan_name"],
            amount=amount,
            interval="annually",
        )
        plan_code = paystack_plan.get("plan_code") or paystack_plan.get("code")
        data["paystack_plan_code"] = plan_code

        # Create the plan in database (includes paystack_plan_code)
        plan_result = await self.create_data("membership_plans", data)

        if isinstance(plan_result, list):
            plan = plan_result[0] if plan_result else {}
        elif isinstance(plan_result, dict):
            plan = plan_result
        else:
            raise Error("Failed to create membership plan", 500)

        plan_id = plan.get("id")
        if not plan_id:
            raise Error("Failed to create membership plan", 500)

        return plan

    async def update_membership_plan(
        self, plan_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update a membership plan and automatically sync changes to Paystack.
        """
        if not await self.record_exists(
            "membership_plans", plan_id, db=self.db
        ):
            raise Error("Membership plan not found", 404)

        # Get existing plan to check if it has paystack_plan_code
        existing_plan = await self.get_data(
            "membership_plans", filters={"id": plan_id}, enrich=False
        )

        if isinstance(existing_plan, dict) and "data" in existing_plan:
            existing_plan = existing_plan.get("data", [])
            if existing_plan:
                existing_plan = existing_plan[0]
            else:
                raise Error("Membership plan not found", 404)
        elif isinstance(existing_plan, dict):
            pass
        else:
            raise Error("Membership plan not found", 404)

        has_paystack_code = bool(existing_plan.get("paystack_plan_code"))

        # The joining fee shown and charged is final_price: keep it in step
        # with base price and discount so an edited price is what members pay.
        if "base_price" in data or "discount_percentage" in data:
            base = float(data.get("base_price", existing_plan.get("base_price")) or 0)
            discount = float(
                data.get("discount_percentage", existing_plan.get("discount_percentage")) or 0
            )
            data = {**data, "final_price": round(base * (1 - discount / 100), 2)}

        # Update the plan in database
        updated_plan = await self.update_data(
            "membership_plans", plan_id, data
        )

        if isinstance(updated_plan, list):
            updated_plan = updated_plan[0] if updated_plan else {}
        elif isinstance(updated_plan, dict):
            pass
        else:
            updated_plan = {"id": plan_id}

        # Automatically sync to Paystack if plan already has a code
        # or if price-related fields were updated
        price_fields_updated = any(
            field in data
            for field in ["base_price", "recurring_fee", "duration_months"]
        )

        # Recurring billing is off, so the Paystack plan only mirrors the price;
        # a Paystack hiccup must never block saving a price.
        try:
            if "recurring_fee" in data and data["recurring_fee"] is None:
                # Annual fee removed: nothing to mirror on Paystack.
                pass
            elif has_paystack_code and price_fields_updated:
                sync_result = await self.service.sync_paystack_plan(
                    plan_id, force=True
                )
                updated_plan["paystack_plan_code"] = sync_result.get("plan_code")
            elif not has_paystack_code:
                sync_result = await self.service.sync_paystack_plan(
                    plan_id, force=False
                )
                updated_plan["paystack_plan_code"] = sync_result.get("plan_code")
        except Exception as exc:
            logger.warning(f"Paystack plan sync failed for plan {plan_id}: {exc}")

        return updated_plan

    async def delete_membership_plan(
        self,
        plan_id: str,
        *,
        force: bool = False,
        hard_delete: bool = False,
    ) -> Dict[str, Any]:
        """
        Delete or deactivate a membership plan.
        """
        plan = await self.get_data("membership_plans", filters={"id": plan_id})
        if not plan:
            raise Error("Membership plan not found", 404)

        referencing_memberships = await self.repository.get_memberships_by_plan(plan_id)

        if referencing_memberships and not force:
            raise Error(
                "Membership plan is in use. Use force=true to deactivate or delete linked memberships.",
                400,
            )

        async with self.db.transaction():
            if referencing_memberships and force:
                if hard_delete:
                    membership_ids = [row["id"] for row in referencing_memberships]
                    await self.delete_data("account_memberships", membership_ids)
                else:
                    await self.repository.cancel_memberships_by_plan(plan_id)

            if hard_delete:
                await self.delete_data("membership_plans", plan_id)
            else:
                await self.update_data("membership_plans", plan_id, {"is_active": False})

        await self._push_dashboard_refresh(["memberships", "overview"])

        return {
            "planId": plan_id,
            "force": force,
            "hardDeleted": hard_delete,
            "membershipsAffected": len(referencing_memberships or []),
        }





    def _get_sort_clause(self, filters: Dict[str, Any]) -> str:
        """
        Helper to construct ORDER BY clause for get_all_members query.
        """
        if not filters:
            return "combined.end_date DESC, combined.start_date DESC, combined.joined_date DESC"

        sort_by = (
            filters.get("sort_by")
            or filters.get("sortBy")
            or filters.get("sort")
        )
        sort_order = (
            filters.get("order_by")
            or filters.get("orderBy")
            or filters.get("order")
            or filters.get("sortOrder")
            or "desc"
        )

        if not sort_by:
            return "combined.end_date DESC, combined.start_date DESC, combined.joined_date DESC"

        sort_column_map = {
            "first_name": "combined.first_name",
            "firstname": "combined.first_name",
            "last_name": "combined.last_name",
            "lastname": "combined.last_name",
            "tybid": "combined.tybid",
            "tybnumber": "combined.tybid",
            "membership_number": "combined.membership_number",
            "status": "combined.status",
            "joined_date": "combined.joined_date",
            "created_at": "combined.joined_date",
            "start_date": "combined.start_date",
            "end_date": "combined.end_date",
            "plan_name": "combined.plan_name",
            "plan": "combined.plan_name",
            "updated_at": "combined.updated_at",
        }

        column = sort_column_map.get(sort_by.lower().strip())
        if not column:
            return "combined.end_date DESC, combined.start_date DESC, combined.joined_date DESC"

        direction = "ASC" if str(sort_order).lower() == "asc" else "DESC"

        return f"{column} {direction} NULLS LAST"

    async def get_member_by_tybid(self, tybid: str) -> Dict[str, Any]:
        """Get member details by TYBID."""
        from src.modules.account.manager import AccountManager

        details = await self.repository.get_member_by_tybid(tybid)

        # Add account statistics
        account_manager = AccountManager(self.db)
        details["statistics"] = await account_manager.get_account_statistics(
            details["account"]["id"]
        )

        return details

    async def get_member_by_public_id(self, public_id: str) -> Dict[str, Any]:
        """Public member card by opaque public id (never by TYBID)."""
        from src.modules.account.manager import AccountManager

        details = await self.repository.get_member_by_public_id(public_id)
        account_manager = AccountManager(self.db)
        details["statistics"] = await account_manager.get_account_statistics(
            details["account"]["id"]
        )
        from .change_requests import MemberChangeRequests

        extras = await MemberChangeRequests(self.db).public_extras(details["account"]["id"])
        if extras.get("profile_submitted"):
            # Updated their profile: the repository no longer shows their details.
            return {"public_id": details.get("public_id"), "account": {}, "repository": {"profile_submitted": True}}
        details["repository"] = extras
        return details

    async def get_all_golfers_ranked(
        self,
        sort_by: str = "best_score",
        order: str = "asc",
        page: int = 1,
        page_size: int = 100,
    ) -> Dict[str, Any]:
        """
        Get all golfers ranked by scores.
        """
        valid_sort_fields = {
            "best_score": "COALESCE(ppa.best_score, 999)",
            "average_score": "COALESCE(ppa.average_score, 999)",
            "total_rounds": "COALESCE(ppa.total_rounds, 0)",
            "handicap": "COALESCE(g.handicap, 999)",
            "first_name": "LOWER(COALESCE(a.first_name, ''))",
            "last_name": "LOWER(COALESCE(a.last_name, ''))",
            "tybid": "LOWER(COALESCE(a.tybid, ''))",
        }

        if sort_by not in valid_sort_fields:
            sort_by = "best_score"

        order = "asc" if order.lower() not in ["asc", "desc"] else order.lower()
        sort_field = valid_sort_fields[sort_by]

        if sort_by in ["best_score", "handicap"]:
            order_clause = "ASC NULLS LAST" if order == "asc" else "DESC NULLS LAST"
        elif sort_by in ["first_name", "last_name", "tybid"]:
            order_clause = "ASC NULLS LAST" if order == "asc" else "DESC NULLS LAST"
        else:
            order_clause = "DESC NULLS LAST" if order == "desc" else "ASC NULLS LAST"

        total_records = await self.repository.get_active_golfer_count()

        if sort_by == "first_name":
            secondary_sort = "a.last_name ASC"
        elif sort_by == "last_name":
            secondary_sort = "a.first_name ASC"
        else:
            secondary_sort = "a.first_name ASC, a.last_name ASC"

        limit = max(1, page_size)
        offset = (max(1, page) - 1) * limit

        result = await self.repository.get_golfers_ranked(
            sort_field, order_clause, secondary_sort, limit, offset
        )

        golfers = []
        for idx, row in enumerate(result, 1):
            golfer_data = dict(row)
            golfer_data["rank"] = offset + idx
            golfers.append(golfer_data)

        return {
            "golfers": golfers,
            "total": total_records,
            "sort_by": sort_by,
            "order": order,
            "page": page,
            "page_size": page_size,
            "total_pages": (total_records + limit - 1) // limit if limit else 0,
        }

    async def get_head_to_head_comparison(
        self, public_id_a: str, public_id_b: str
    ) -> Dict[str, Any]:
        """
        Head-to-head comparison between two golfers identified by their
        public ids (TYBIDs are not public).
        """
        if not public_id_a or not public_id_b:
            raise Error("Both golfers are required", 400)
        if str(public_id_a) == str(public_id_b):
            raise Error("Pick two different golfers", 400)

        accounts = await self.repository.get_head_to_head_accounts(public_id_a, public_id_b)
        if len(accounts) != 2:
            raise Error("One or both golfers not found", 404)

        acc_a = next((dict(a) for a in accounts if str(a["public_id"]) == str(public_id_a)), None)
        acc_b = next((dict(a) for a in accounts if str(a["public_id"]) == str(public_id_b)), None)
        if not acc_a or not acc_b:
            raise Error("Could not match golfers to accounts", 404)

        from src.modules.account.manager import AccountManager
        account_manager = AccountManager(self.db)
        stats_a = await account_manager.get_account_statistics(acc_a["id"])
        stats_b = await account_manager.get_account_statistics(acc_b["id"])

        performance_a = await self.repository.get_performance_analytics(acc_a["id"])
        performance_b = await self.repository.get_performance_analytics(acc_b["id"])

        rounds = await self.repository.get_rounds_played_together(acc_a["id"], acc_b["id"])
        rounds_with_scores = []
        for rd in rounds:
            scores = await self.repository.get_round_scores_for_accounts(
                rd["id"], [acc_a["id"], acc_b["id"]]
            )
            s_a = next((s["total_strokes"] for s in scores if s["account_id"] == acc_a["id"]), None)
            s_b = next((s["total_strokes"] for s in scores if s["account_id"] == acc_b["id"]), None)
            if s_a is not None and s_b is not None:
                rounds_with_scores.append({
                    "round_id": str(rd["id"]),
                    "round_name": rd.get("name"),
                    "round_date": rd.get("start_date").isoformat() if rd.get("start_date") else None,
                    "round_type": rd.get("type"),
                    "score_a": s_a,
                    "score_b": s_b,
                    "winner": "a" if s_a < s_b else ("b" if s_b < s_a else "tie")
                })

        wins_a = sum(1 for r in rounds_with_scores if r["winner"] == "a")
        wins_b = sum(1 for r in rounds_with_scores if r["winner"] == "b")
        ties = sum(1 for r in rounds_with_scores if r["winner"] == "tie")

        all_ranked = await self.get_all_golfers_ranked(page_size=1000)
        rank_a = next((i for i, g in enumerate(all_ranked["golfers"], 1) if g["account_id"] == acc_a["id"]), None)
        rank_b = next((i for i, g in enumerate(all_ranked["golfers"], 1) if g["account_id"] == acc_b["id"]), None)

        return {
            "golfer_a": {
                "public_id": str(public_id_a),
                "account": {k: v for k, v in acc_a.items() if k != "password_hash"},
                "handicap": acc_a.get("handicap"),
                "statistics": stats_a,
                "performance": performance_a,
                "rank": rank_a
            },
            "golfer_b": {
                "public_id": str(public_id_b),
                "account": {k: v for k, v in acc_b.items() if k != "password_hash"},
                "handicap": acc_b.get("handicap"),
                "statistics": stats_b,
                "performance": performance_b,
                "rank": rank_b
            },
            "head_to_head": {
                "rounds_played_together": len(rounds_with_scores),
                "wins_a": wins_a,
                "wins_b": wins_b,
                "ties": ties,
                "recent_rounds": rounds_with_scores[:5]
            }
        }





async def sync_membership_plans():
    """
    Sync all membership plans to Paystack.
    """
    try:
        membership_manager = MembershipManager(database)
        result = await membership_manager.service.sync_all_plans_to_paystack()
        logger.info(
            f"Membership plans sync completed: {result.get('synced')} synced, "
            f"{result.get('skipped')} skipped, {result.get('errors')} errors"
        )
    except Exception as e:
        error_str = str(e)
        if "does not exist" in error_str or "relation" in error_str.lower():
            logger.warning(
                f"Membership plans table not found. Skipping sync. "
                f"Run migrations first. Error: {error_str}"
            )
        else:
            logger.error(
                f"Failed to sync membership plans on startup: {error_str}"
            )
