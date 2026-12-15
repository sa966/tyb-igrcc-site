import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
import uuid
from uuid import UUID

from oguild.response import Error

from src import Database, database, logger
from src.core.manager import BaseManager

from .active import active_membership_sql, club_today, membership_row_is_active
from .billing import renewal_status
from .renewal_settings import get_renewal_settings
from .period import history_status_sql, membership_display_status
from .util import build_tybid_prefix, generate_membership_number, normalize_plan_name


def _as_end_date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


class MembershipRepository(BaseManager):
    """Repository for membership-related database operations."""

    def __init__(self, db: Database = database):
        super().__init__(db)

    async def get_all_members_with_filters(
        self, filters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Fetch all members with applied filters and processed history."""
        filters = filters or {}
        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 50))
        offset = (page - 1) * page_size

        params = []
        param_idx = 1
        is_search_mode = bool(filters.get("query"))

        # Filter Setup
        status_filter = filters.get("status")
        statuses = []
        if status_filter:
            if isinstance(status_filter, str):
                statuses = [s.strip() for s in status_filter.split(",")]
            else:
                statuses = (
                    status_filter
                    if isinstance(status_filter, list)
                    else [str(status_filter)]
                )

        year_val = filters.get("year")
        year = None
        if year_val:
            try:
                year = int(year_val)
            except (ValueError, TypeError):
                pass
        membership_type = filters.get("membership_type")
        plan_id = filters.get("plan_id") or filters.get("planId")
        plan_name = filters.get("plan")

        where_conditions = []

        # Non-staff listings (public /memberships/search/ and the signed-in
        # directory) are the callers that pass match_tybid=False: they never
        # show deactivated or deletion-pending accounts. Staff listings keep
        # them (staff need to find and restore those people).
        if filters.get("public_listing") or not filters.get("match_tybid", True):
            where_conditions.append(
                "a.is_active = true AND a.deletion_requested_at IS NULL"
            )

        if is_search_mode:
            query_str = filters["query"]
            search_pattern = f"%{query_str.strip()}%"
            words = [w for w in query_str.strip().split() if w.strip()]

            search_fields = [
                f"a.username ILIKE ${param_idx}",
                f"am.membership_number ILIKE ${param_idx}",
                f"a.membership_number ILIKE ${param_idx}",
            ]
            # TYBIDs are login identifiers: only staff may look people up by
            # them (the public search must not confirm a TYBID's owner).
            if filters.get("match_tybid", True):
                search_fields.insert(0, f"a.tybid ILIKE ${param_idx}")
            params.append(search_pattern)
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

            where_conditions.append(f"({' OR '.join(search_fields)})")

        if year:
            where_conditions.append(
                f"(EXTRACT(YEAR FROM am.start_date) = ${param_idx} OR EXTRACT(YEAR FROM am.end_date) = ${param_idx})"
            )
            params.append(year)
            param_idx += 1

        if "pending" not in [str(x).lower() for x in statuses]:
            # An unpaid checkout isn't a membership: hidden unless asked for.
            where_conditions.append("LOWER(COALESCE(am.status, '')) <> 'pending'")
        status_set = {str(x).strip().lower() for x in statuses if str(x).strip()}
        if not year and status_set in ({"active"}, {"expired"}):
            # No year: "Active" = a member today, "Expired" = lapsed (no
            # active membership today), whatever their last row says.
            today_sql = active_membership_sql("cur_f", f"'{club_today().isoformat()}'")
            exists = f"EXISTS (SELECT 1 FROM account_memberships cur_f WHERE cur_f.account_id = a.id AND {today_sql})"
            where_conditions.append(exists if status_set == {"active"} else f"NOT {exists}")
            statuses = []
        if statuses:
            status_phs = []
            for s in statuses:
                status_phs.append(f"${param_idx}")
                params.append(s)
                param_idx += 1
            where_conditions.append(f"am.status IN ({', '.join(status_phs)})")

        if membership_type:
            where_conditions.append(f"mp.membership_type = ${param_idx}")
            params.append(membership_type)
            param_idx += 1

        if plan_id:
            where_conditions.append(f"mp.id = ${param_idx}")
            params.append(plan_id)
            param_idx += 1

        if plan_name:
            where_conditions.append(f"mp.plan_name = ${param_idx}")
            params.append(plan_name)
            param_idx += 1

        where_clause = (
            f"WHERE {' AND '.join(where_conditions)}" if where_conditions else ""
        )

        # Status History subquery
        today = club_today()
        history_subquery = f"""
            (
                SELECT jsonb_object_agg(EXTRACT(YEAR FROM h.start_date)::text, {history_status_sql('h', today)})
                FROM (
                    SELECT DISTINCT ON (EXTRACT(YEAR FROM h2.start_date))
                        h2.start_date, h2.end_date, h2.status, h2.created_at
                    FROM account_memberships h2
                    WHERE h2.account_id = a.id
                    ORDER BY EXTRACT(YEAR FROM h2.start_date) DESC, h2.created_at DESC
                ) h
            ) as membership_status_history
        """

        # Join Strategy: a search finds matching accounts even with no membership
        # (adding any player to a round), except for the staff members list,
        # which only ever shows people who have a membership.
        if is_search_mode and not filters.get("members_only"):
            join_clause = """
                FROM accounts a
                LEFT JOIN account_memberships am ON a.id = am.account_id
                LEFT JOIN golfers f ON a.id = f.account_id
                LEFT JOIN membership_plans mp ON am.membership_plan_id = mp.id
            """
        else:
            join_clause = """
                FROM account_memberships am
                INNER JOIN accounts a ON am.account_id = a.id
                LEFT JOIN golfers f ON a.id = f.account_id
                INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
            """

        active_today_sql = active_membership_sql("cur", f"'{today.isoformat()}'")

        # Sorting (whitelisted): name = surname then first name.
        direction = "DESC" if str(filters.get("sort_dir") or "").lower() == "desc" else "ASC"
        sort_columns = {
            "name": f"LOWER(sub.last_name) {direction} NULLS LAST, LOWER(sub.first_name) {direction} NULLS LAST",
            "first_name": f"LOWER(sub.first_name) {direction} NULLS LAST, LOWER(sub.last_name) {direction} NULLS LAST",
            "membership_id": f"sub.tybid {direction} NULLS LAST",
            "plan": f"sub.plan_name {direction} NULLS LAST, LOWER(sub.last_name) ASC",
            "status": f"sub.is_active_today {'ASC' if direction == 'DESC' else 'DESC'}, sub.status {direction} NULLS LAST, LOWER(sub.last_name) ASC",
            "joined": f"sub.joined_date {direction} NULLS LAST",
        }
        sort_by = str(filters.get("sort_by") or "")
        order_by = sort_columns.get(sort_by) or "sub.joined_date DESC"
        order_by += ", sub.account_id"

        # Use DISTINCT ON (a.id) to ensure only one row per account is returned (the latest membership).
        main_query = f"""
            SELECT * FROM (
                SELECT DISTINCT ON (a.id)
                    am.id, COALESCE(a.membership_number, am.membership_number) AS membership_number, am.status, am.start_date, am.end_date, am.renewal_date, am.auto_renewal, am.form_url,
                    a.public_id,
                    EXISTS (
                        SELECT 1 FROM account_memberships cur
                        WHERE cur.account_id = a.id
                          AND {active_today_sql}
                    ) AS is_active_today,
                    am.created_at as joined_date, am.updated_at, a.id as account_id, a.created_at as account_created_at,
                    a.title, a.first_name, a.middle_name, a.last_name, a.email, a.username, a.gender, a.date_of_birth, a.profile_image_url, a.tybid, a.is_guest,
                    COALESCE(f.handicap, 0.0) as handicap, mp.id as plan_id, mp.membership_type, mp.plan_name, mp.duration_months,
                    mp.description, mp.base_price, mp.discount_percentage, mp.final_price, mp.benefits, mp.restrictions,
                    {history_subquery}
                {join_clause}
                {where_clause}
                ORDER BY a.id, am.start_date DESC, am.created_at DESC
            ) sub
            ORDER BY {order_by}
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """
        params.extend([page_size, offset])
        results = await self.db.select(main_query, tuple(params))
        members = list(results) if results else []

        for member in members:
            if member.get("plan_name"):
                member["plan_name"] = normalize_plan_name(member["plan_name"])
            if "tybid" in member:
                member["tybNumber"] = member.pop("tybid")
            # Current status = active-today rule; otherwise the latest row's
            # label, e.g. "Expired (2025)" for a lapsed member.
            if member.pop("is_active_today", False):
                member["display_status"] = "Active"
            elif member.get("end_date") is not None and _as_end_date(member["end_date"]) < today:
                # Their latest membership has ended: lapsed, whatever that
                # year's row says ("Paid" for 2025 read as if still paid).
                member["display_status"] = f"Lapsed ({_as_end_date(member['end_date']).year})"
            elif member.get("status") is not None or member.get("end_date") is not None:
                member["display_status"] = membership_display_status(member, today)
            else:
                member["display_status"] = None

            history = member.pop("membership_status_history", {})
            if isinstance(history, str):
                history = json.loads(history)
            history = history or {}

            history = self._fill_history_gaps(
                history, member.get("account_created_at")
            )
            history = self._filter_history_by_new_status(history)
            member["membershipStatus"] = dict(
                sorted(history.items(), key=lambda x: x[0])
            )

        count_query = f"""
            SELECT COUNT(DISTINCT a.id) AS total 
            {join_clause}
            {where_clause}
        """
        total_res = await self.db.select(count_query, tuple(params[:-2]))
        total = total_res[0]["total"] if total_res else 0

        return {
            "members": members,
            "meta": {
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size,
            }
        }

    async def get_account_membership_history(
        self, account_id: str
    ) -> Tuple[Dict[str, str], Optional[date]]:
        """Fetch and calculate membership status history for an account."""
        query = f"""
            SELECT DISTINCT ON (EXTRACT(YEAR FROM h.start_date))
                EXTRACT(YEAR FROM h.start_date)::text as year,
                h.status,
                {history_status_sql('h', club_today())} AS status_label,
                h.start_date,
                h.created_at
            FROM account_memberships h
            WHERE account_id = $1
            ORDER BY EXTRACT(YEAR FROM h.start_date) DESC,
                     -- an abandoned/unpaid checkout must not hide the paid
                     -- membership for the same year
                     CASE WHEN LOWER(COALESCE(h.status, '')) IN ('pending', 'failed', 'cancelled')
                          THEN 1 ELSE 0 END,
                     h.created_at DESC
        """
        results = await self.db.select(query, (account_id,))

        history = {
            row["year"]: row.get("status_label") or row["status"] for row in results
        }

        # Determine joined year
        joined_date = None
        for row in reversed(results):
            if row["status"] in ["new", "paid"]:
                joined_date = row["start_date"]
                break

        return history, joined_date

    async def get_account_membership_details(
        self, account_id: str
    ) -> Dict[str, Any]:
        """Fetch full membership details for an account."""
        if not account_id:
            raise Error("Account ID is required", 400)

        account = await self.get_data("accounts", filters={"id": account_id})
        if not account:
            raise Error("Account not found", 404)

        account = {k: v for k, v in account.items() if k != "password_hash"}
        today = club_today()

        # Memberships and Plans
        query = """
            SELECT am.*, am.created_at as joined_date, mp.id as plan_id, mp.membership_type, mp.plan_name,
                   mp.duration_months, mp.description, mp.base_price, mp.discount_percentage,
                   mp.final_price, mp.recurring_fee, mp.benefits, mp.restrictions, mp.is_active as plan_is_active
            FROM account_memberships am
            INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
            WHERE am.account_id = $1
            ORDER BY am.start_date DESC, am.created_at DESC
        """
        results = await self.db.select(query, (account_id,))

        memberships = []
        for m in results:
            if m.get("plan_name"):
                m["plan_name"] = normalize_plan_name(m["plan_name"])

            payment = (
                await self.get_data(
                    "payments", filters={"id": m.get("payment_id")}
                )
                if m.get("payment_id")
                else None
            )

            plan_fields = {
                "plan_id",
                "membership_type",
                "plan_name",
                "duration_months",
                "description",
                "base_price",
                "discount_percentage",
                "final_price",
                "recurring_fee",
                "benefits",
                "restrictions",
                "plan_is_active",
            }
            membership_data = {
                k: v for k, v in m.items() if k not in plan_fields
            }
            membership_data["payment"] = payment
            membership_data["membership_number"] = (
                account.get("membership_number") or m.get("membership_number")
            )
            membership_data["period_year"] = (
                m["start_date"].year if hasattr(m.get("start_date"), "year") else None
            )
            membership_data["display_status"] = membership_display_status(m, today)
            membership_data["is_current"] = membership_row_is_active(m, today)
            membership_data["plan"] = {
                "id": m.get("plan_id"),
                "membership_type": m.get("membership_type"),
                "plan_name": m.get("plan_name"),
                "duration_months": m.get("duration_months"),
                "description": m.get("description"),
                "base_price": m.get("base_price"),
                "discount_percentage": m.get("discount_percentage"),
                "final_price": m.get("final_price"),
                "recurring_fee": m.get("recurring_fee"),
                "benefits": m.get("benefits"),
                "restrictions": m.get("restrictions"),
                "is_active": m.get("plan_is_active", True),
            }
            memberships.append(membership_data)

        # The member's first row is the one-time joining fee; every later row is
        # a yearly subscription. The app's "Dues history" lists only the latter.
        if memberships:
            def _first_key(row):
                return (str(row.get("start_date") or ""), str(row.get("created_at") or ""))
            first = min(memberships, key=_first_key)
            for row in memberships:
                paid_meta = ((row.get("payment") or {}).get("metadata")) or {}
                annual = row is not first or (
                    isinstance(paid_meta, dict) and paid_meta.get("fee_kind") == "annual"
                )
                row["fee_kind"] = "annual" if annual else "joining"
                row["annual_amount"] = (row.get("plan") or {}).get("recurring_fee")

        # Status History
        history, joined_date = await self.get_account_membership_history(
            account_id
        )
        # A staff-approved correction wins over the first membership year.
        joined_date = account.pop("joined_date", None) or joined_date
        if joined_date:
            account["joinedDate"] = str(joined_date)[:10]

        # Fill Gaps and Filter History
        history = self._fill_history_gaps(history, account.get("created_at"))
        history = self._filter_history_by_new_status(history)

        account["handicap"] = await self.get_handicap(account_id)

        current = next((m for m in memberships if m.get("is_current")), None)
        return {
            "account": account,
            "memberships": memberships,
            "current_membership_id": str(current["id"]) if current else None,
            "display_status": (
                "Active"
                if current
                else (memberships[0]["display_status"] if memberships else None)
            ),
            "total_memberships": len(memberships),
            "active_memberships": sum(
                1 for m in memberships if m.get("status") == "active"
            ),
            "membershipStatus": dict(
                sorted(history.items(), key=lambda x: x[0])
            ),
            # Renewing for next year (opens 1 Nov; one-off payment in the app).
            "renewal": renewal_status(memberships, today, await get_renewal_settings(self.db, today)),
        }

    async def get_member_by_tybid(self, tybid: str) -> Dict[str, Any]:
        """Fetch member details by TYBID."""
        account = await self.find_account_by_tybid(tybid)
        if not account:
            raise Error("Member not found", 404)

        details = await self.get_account_membership_details(account["id"])
        details["tybid"] = tybid
        details["golfer"] = await self.get_golfer_details(account["id"])
        details["performance"] = await self.get_performance_analytics(
            account["id"]
        )

        return details

    async def get_member_by_public_id(self, public_id: str) -> Dict[str, Any]:
        """Public member card, looked up by the opaque accounts.public_id."""
        try:
            public_uuid = str(uuid.UUID(str(public_id)))
        except (ValueError, TypeError, AttributeError):
            raise Error("Member not found", 404)
        rows = await self.db.select(
            "SELECT id FROM accounts WHERE public_id = $1 AND is_active = true",
            (public_uuid,),
        )
        if not rows:
            raise Error("Member not found", 404)
        account_id = str(rows[0]["id"])
        details = await self.get_account_membership_details(account_id)
        details["public_id"] = public_uuid
        details["golfer"] = await self.get_golfer_details(account_id)
        details["performance"] = await self.get_performance_analytics(account_id)
        return details

    def _fill_history_gaps(
        self, history: Dict[str, str], created_at: Any
    ) -> Dict[str, str]:
        """Fill gaps in membership history with Unpaid."""
        years = [int(y) for y in history.keys() if y.isdigit()]
        if created_at:
            if isinstance(created_at, datetime):
                years.append(created_at.year)
            elif isinstance(created_at, str):
                try:
                    years.append(
                        datetime.fromisoformat(
                            created_at.replace("Z", "+00:00")
                        ).year
                    )
                except:
                    pass

        if years:
            for y in range(min(years), max(max(years), date.today().year) + 1):
                if str(y) not in history:
                    history[str(y)] = "Unpaid"
        return history

    def _filter_history_by_new_status(
        self, history: Dict[str, str]
    ) -> Dict[str, str]:
        """Filter history to keep only years from the latest 'new' status onwards."""
        new_years = [
            int(y)
            for y, s in history.items()
            if str(y).isdigit() and s and isinstance(s, str) and s.strip().lower() == "new"
        ]
        if new_years:
            cutoff = max(new_years)
            return {
                y: s
                for y, s in history.items()
                if not str(y).isdigit() or int(y) >= cutoff
            }
        return history

    async def find_or_create_account(
        self, member_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Find or create an account based on tybid, email or identifiers."""
        # Check by Tybid first
        tybid = (
            member_data.get("tybid")
            or member_data.get("tyb_id")
            or member_data.get("TYB Number")
        )
        # Check by Tybid first
        tybid = (
            member_data.get("tybid")
            or member_data.get("tyb_id")
            or member_data.get("TYB Number")
        )
        if tybid:
            acc_resp = await self.get_data("accounts", filters={"tybid": tybid})
            if acc_resp and isinstance(acc_resp, dict) and acc_resp.get("data"):
                acc = acc_resp["data"][0]
                return {**acc, "_newly_created": False}

        email = member_data.get("email")
        if email:
            acc_resp = await self.get_data("accounts", filters={"email": email})
            if acc_resp and isinstance(acc_resp, dict) and acc_resp.get("data"):
                acc = acc_resp["data"][0]
                return {**acc, "_newly_created": False}

        username = member_data.get("username")
        if username:
            acc_resp = await self.get_data(
                "accounts", filters={"username": username}
            )
            if acc_resp and isinstance(acc_resp, dict) and acc_resp.get("data"):
                acc = acc_resp["data"][0]
                return {**acc, "_newly_created": False}

        # Fallback: Check by Name (First + Last + Middle) to prevent duplicates
        # But only if the found account has NO email or the SAME email.
        first = member_data.get("first_name")
        last = member_data.get("last_name")
        if first and last:
            filters = {
                "first_name": first,
                "last_name": last,
            }
            if member_data.get("middle_name"):
                filters["middle_name"] = member_data.get("middle_name")
            
            acc_resp = await self.get_data("accounts", filters=filters)
            if acc_resp and isinstance(acc_resp, dict) and acc_resp.get("data"):
                for acc in acc_resp["data"]:
                    # If it has the SAME email, it's a match (though email check should have caught it)
                    # If it has NO email, we can "claim" it (e.g. converting a guest/imported record)
                    if not acc.get("email") or acc.get("email") == email:
                        return {**acc, "_newly_created": False}

        if not username:
            username = await self.generate_golfer_username(
                member_data.get("first_name"),
                member_data.get("last_name"),
                member_data.get("middle_name"),
            )

        # Create new account
        data = {
            "first_name": member_data.get("first_name"),
            "last_name": member_data.get("last_name"),
            "middle_name": member_data.get("middle_name"),
            "email": email,
            "username": username,
            "title": member_data.get("title"),
            "is_active": True,
            "is_verified": False,
        }
        res = await self.create_data("accounts", data)
        return {**res, "_newly_created": True}

    async def create_membership_for_year(
        self,
        account_id: str,
        membership_plan_id: str,
        year: int,
        status: str = "active",
    ) -> Dict[str, Any]:
        """Create or update a membership record for a specific year."""
        plan = await self.get_data(
            "membership_plans", filters={"id": membership_plan_id}
        )
        if not plan:
            raise Error(f"Plan {membership_plan_id} not found", 404)

        # Memberships always cover a calendar year (1 Jan - 31 Dec).
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)

        existing = await self.db.select(
            "SELECT id FROM account_memberships WHERE account_id = $1 AND membership_plan_id = $2 AND start_date = $3 LIMIT 1",
            (account_id, membership_plan_id, start_date),
        )
        if existing:
            mid = existing[0]["id"]
            
            # Explicitly handle None status (which update_data filters out)
            if status is None:
                 await self.db.commit("UPDATE account_memberships SET status = NULL WHERE id = $1", (mid,))
            
            await self.update_data(
                "account_memberships",
                mid,
                {
                    "start_date": start_date,
                    "end_date": end_date,
                    "status": status,
                },
            )
            return {"id": mid, "updated": True}

        from .period import ensure_account_membership_number
        m_nums = [await ensure_account_membership_number(self.db, account_id)]

        data = {
            "account_id": account_id,
            "membership_plan_id": membership_plan_id,
            "status": status,
            "start_date": start_date,
            "end_date": end_date,
            "auto_renewal": False,
            "membership_number": m_nums[0],
        }
        res = await self.create_data("account_memberships", data)
        
        # Explicitly set status to NULL if creates as None (bypass manager filters/defaults)
        if status is None and res:
            try:
                mid = res[0]["id"] if isinstance(res, list) else res["id"]
                await self.db.commit("UPDATE account_memberships SET status = NULL WHERE id = $1", (mid,))
            except Exception as e:
                # Assuming logger is defined elsewhere, otherwise this line would cause an error
                # logger.error(f"Failed to set status to NULL for membership {res}: {e}")
                pass # Or handle the error appropriately

        if isinstance(res, list):
            return {"id": res[0]["id"], "updated": False}
        return {"id": res["id"], "updated": False}

    async def get_membership_plans_map(self) -> Dict[str, str]:
        """Fetch mapping of membership types to plan IDs."""
        query = "SELECT id, membership_type FROM membership_plans WHERE is_active = true"
        results = await self.db.select(query)
        return {row["membership_type"]: row["id"] for row in results}

    async def find_account_by_tybid(
        self, tybid: str
    ) -> Optional[Dict[str, Any]]:
        """Find an active account by TYBID (or its TYB/ membership number)."""
        from src.modules.authentication.identity import tybid_from_membership_no

        query = "SELECT * FROM accounts WHERE tybid = $1 AND is_active = true"
        result = await self.db.select(query, (tybid_from_membership_no(tybid),))
        return dict(result[0]) if result else None

    async def get_golfer_details(
        self, account_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch golfer profile details for an account."""
        query = """
            SELECT g.*, c.name as club_name
            FROM golfers g
            LEFT JOIN clubs c ON g.club_id = c.id
            WHERE g.account_id = $1
        """
        result = await self.db.select(query, (account_id,))
        return dict(result[0]) if result else None

    async def get_performance_analytics(
        self, account_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch performance analytics for an account."""
        query = (
            "SELECT * FROM player_performance_analytics WHERE account_id = $1"
        )
        result = await self.db.select(query, (account_id,))
        return dict(result[0]) if result else None

    async def get_handicap(self, account_id: str) -> Optional[float]:
        """Get golfer handicap."""
        query = "SELECT handicap FROM golfers WHERE account_id = $1 LIMIT 1"
        result = await self.db.select(query, (account_id,))
        return result[0].get("handicap") if result else None

    async def generate_tybid(
        self,
        account_id: str,
        first_name: str = "",
        last_name: str = "",
        middle_name: str = "",
    ) -> str:
        """Generate and assign a unique TYBID."""
        if not first_name or not last_name:
            acc = await self.get_data("accounts", filters={"id": account_id})
            if acc:
                first_name = first_name or acc.get("first_name", "")
                last_name = last_name or acc.get("last_name", "")
                middle_name = middle_name or acc.get("middle_name", "")

        if not first_name or not last_name:
            acc = await self.db.select(
                "SELECT first_name, last_name, middle_name FROM accounts WHERE id = $1",
                (account_id,),
            )
            if acc:
                acc = dict(acc[0])
                first_name = first_name or acc.get("first_name", "")
                last_name = last_name or acc.get("last_name", "")
                middle_name = middle_name or acc.get("middle_name", "")

        result = await self.db.select(
            "SELECT generate_tybid($1, $2, $3) as tybid",
            (first_name, middle_name, last_name),
        )
        return result[0]["tybid"] if result else ""

    async def generate_golfer_username(
        self, first_name: str = "", last_name: str = "", middle_name: str = ""
    ) -> str:
        """Generate a unique username based on names."""
        import re
        import secrets

        first_clean = re.sub(r"[^a-z0-9]+", "", (first_name or "").lower())[:15]
        middle_clean = re.sub(r"[^a-z0-9]+", "", (middle_name or "").lower())[:15]
        last_clean = re.sub(r"[^a-z0-9]+", "", (last_name or "").lower())[:15]
        if first_clean and last_clean:
            base_username = f"{first_clean}_{last_clean}"
        elif first_clean and middle_clean:
            base_username = f"{first_clean}_{middle_clean}"
        elif middle_clean and last_clean:
            base_username = f"{middle_clean}_{last_clean}"
        elif first_clean:
            base_username = first_clean
        elif last_clean:
            base_username = last_clean
        elif middle_clean:
            base_username = middle_clean
        else:
            base_username = "golfer"

        result = await self.db.select(
            "SELECT username FROM accounts WHERE username LIKE $1 || '%' ORDER BY username",
            (base_username,),
        )
        existing_numbers = []
        for row in result:
            username = row["username"]
            if username == base_username:
                existing_numbers.append(0)
            elif username.startswith(base_username):
                suffix = username[len(base_username) :]
                if suffix.isdigit():
                    existing_numbers.append(int(suffix))

        next_number = 0
        while next_number in existing_numbers:
            next_number += 1
        candidate = (
            base_username
            if next_number == 0
            else f"{base_username}{next_number}"
        )

        if not await self.record_exists(
            "accounts", candidate, column="username"
        ):
            return candidate

        for _ in range(100):
            candidate = f"{base_username}_{secrets.randbelow(999999)}"
            if not await self.record_exists(
                "accounts", candidate, column="username"
            ):
                return candidate
        return f"{base_username}_{secrets.randbelow(999999)}"

    async def backfill_missing_tybids(
        self, account_ids: List[str] = None
    ) -> int:
        """Backfill missing tybids for all accounts ordered by created_at."""
        from asyncpg.exceptions import UniqueViolationError

        query = "SELECT id, first_name, last_name, middle_name, created_at FROM accounts WHERE tybid IS NULL ORDER BY created_at ASC"
        accounts = await self.db.select(query)
        prefix_sequences = {}
        count = 0
        
        for account in accounts:
            prefix = build_tybid_prefix(
                account.get("last_name", ""),
                account.get("first_name", ""),
                account.get("middle_name", ""),
            )
            
            # Simple retry loop for uniqueness
            max_retries = 3
            for attempt in range(max_retries):
                if prefix not in prefix_sequences:
                    query_max = f"SELECT tybid FROM accounts WHERE tybid ~ '^{prefix}\\d+$' ORDER BY length(tybid) DESC, tybid DESC LIMIT 1"
                    result = await self.db.select(query_max)
                    current_seq = 0
                    if result:
                        try:
                            current_seq = int(result[0]["tybid"][len(prefix) :])
                        except:
                            current_seq = 0
                    prefix_sequences[prefix] = current_seq
                
                next_seq = prefix_sequences[prefix] + 1
                prefix_sequences[prefix] = next_seq
                tybid = f"{prefix}{next_seq:03d}"
                
                try:
                    await self.update_data("accounts", account["id"], {"tybid": tybid})
                    count += 1
                    break # Success, move to next account
                except Exception as e:
                    # Check if it's a unique violation (either direct, wrapped, or by message)
                    is_unique_violation = isinstance(e, UniqueViolationError)
                    if not is_unique_violation and hasattr(e, "__cause__"):
                         is_unique_violation = isinstance(e.__cause__, UniqueViolationError)
                    
                    if not is_unique_violation:
                        error_msg = str(e).lower()
                        if "duplicate key" in error_msg or "unique constraint" in error_msg:
                            is_unique_violation = True

                    if not is_unique_violation:
                        raise e

                    # Clear locally cached sequence to force re-fetch on next attempt
                    if prefix in prefix_sequences:
                        del prefix_sequences[prefix]
                    
                    if attempt == max_retries - 1:
                        logger.warning(f"Failed to assign TYBID specific for account {account['id']} after {max_retries} attempts.")
            
        return count

    async def search_members(
        self,
        query_str: str,
        page: int = 1,
        page_size: int = 20,
        match_tybid: bool = True,
    ) -> Dict[str, Any]:
        """Search for members by name, username, membership number and (staff
        callers only) TYBID."""
        return await self.get_all_members_with_filters(
            {
                "query": query_str,
                "page": page,
                "page_size": page_size,
                "match_tybid": match_tybid,
            }
        )

    async def delete_account_related_data(
        self, account_id: str, hard_delete: bool = False
    ) -> None:
        """Delete or cancel all membership-related data for an account."""
        if hard_delete:
            await self.db.commit(
                "DELETE FROM account_memberships WHERE account_id = $1",
                (account_id,),
            )
            await self.db.commit(
                "DELETE FROM golfers WHERE account_id = $1", (account_id,)
            )
        else:
            await self.db.commit(
                "UPDATE account_memberships SET status = 'cancelled', auto_renewal = false WHERE account_id = $1",
                (account_id,),
            )
            # A deactivated member must stop getting "book now" reminders,
            # keep no live sessions, and stop receiving pushes.
            await self.db.commit(
                "UPDATE booking_reminders SET status = 'cancelled' WHERE account_id = $1 AND status = 'scheduled'",
                (account_id,),
            )
            await self.db.commit(
                "UPDATE sessions SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP WHERE account_id = $1 AND status = 'active'",
                (account_id,),
            )
            await self.db.commit(
                "UPDATE device_tokens SET is_active = false, invalidated_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE account_id = $1 AND is_active = true",
                (account_id,),
            )

    async def get_memberships_by_plan(self, plan_id: str) -> List[Dict[str, Any]]:
        """Fetch all memberships associated with a plan."""
        return await self.db.select(
            "SELECT id, account_id, status FROM account_memberships WHERE membership_plan_id = $1",
            (plan_id,),
        )

    async def cancel_memberships_by_plan(self, plan_id: str) -> None:
        """Cancel all memberships associated with a plan."""
        await self.db.commit(
            "UPDATE account_memberships SET status = 'cancelled', auto_renewal = false WHERE membership_plan_id = $1",
            (plan_id,),
        )

    async def get_golfers_ranked(
        self,
        sort_field: str,
        order_clause: str,
        secondary_sort: str,
        limit: int,
        offset: int,
    ) -> List[Dict[str, Any]]:
        """Fetch ranked golfers with performance analytics."""
        query = f"""
            SELECT 
                a.id as account_id, a.public_id, a.tybid, a.first_name, a.last_name, a.middle_name,
                a.email, a.profile_image_url, g.handicap,
                COALESCE(ppa.total_rounds, 0) as total_rounds,
                ppa.average_score, ppa.best_score, ppa.worst_score,
                ppa.rounds_under_par, ppa.rounds_par, ppa.rounds_over_par,
                ppa.under_par_percentage, ppa.last_round_date, ppa.first_round_date
            FROM accounts a
            LEFT JOIN golfers g ON a.id = g.account_id
            LEFT JOIN player_performance_analytics ppa ON a.id = ppa.account_id
            WHERE a.account_type = 'golfer' AND a.is_active = true
            ORDER BY {sort_field} {order_clause}, {secondary_sort}
            LIMIT $1 OFFSET $2
        """
        return await self.db.select(query, (limit, offset))

    async def get_active_golfer_count(self) -> int:
        """Get total count of active golfers."""
        query = "SELECT COUNT(*) AS total FROM accounts WHERE account_type = 'golfer' AND is_active = true"
        result = await self.db.select(query)
        return int(result[0]["total"] if result else 0)

    async def get_head_to_head_accounts(
        self, public_id_a: str, public_id_b: str
    ) -> List[Dict[str, Any]]:
        """Fetch accounts for head-to-head comparison by their public ids."""
        try:
            ids = (str(uuid.UUID(str(public_id_a))), str(uuid.UUID(str(public_id_b))))
        except (ValueError, TypeError, AttributeError):
            return []
        query = """
            SELECT a.*, g.handicap
            FROM accounts a
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE (a.public_id = $1 OR a.public_id = $2) AND a.is_active = true
        """
        return await self.db.select(query, ids)

    async def get_rounds_played_together(
        self, account_a_id: str, account_b_id: str, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Fetch rounds where both players participated."""
        query = """
            SELECT DISTINCT r.id, r.name, r.start_date, r.type
            FROM rounds r
            INNER JOIN round_participants rp1 ON r.id = rp1.round_id
            INNER JOIN round_participants rp2 ON r.id = rp2.round_id
            WHERE rp1.account_id = $1 AND rp2.account_id = $2 AND r.is_complete = true
            ORDER BY r.start_date DESC LIMIT $3
        """
        return await self.db.select(query, (account_a_id, account_b_id, limit))

    async def get_round_scores_for_accounts(
        self, round_id: str, account_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """Fetch total strokes for specified accounts in a round."""
        placeholders = ", ".join([f"${i+2}" for i in range(len(account_ids))])
        query = f"""
            SELECT account_id, SUM(strokes) as total_strokes
            FROM round_scores
            WHERE round_id = $1 AND account_id IN ({placeholders})
            GROUP BY account_id
        """
        return await self.db.select(query, (round_id, *account_ids))

    async def get_report_data(self, filters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Fetch data for members report including history (consolidated)."""
        query = """
            SELECT 
                a.id, a.title, a.first_name, a.middle_name, a.last_name, a.email, a.phone_number, a.date_of_birth, a.tybid,
                g.handicap, g.playing_hcp,
                am.id as membership_id, COALESCE(a.membership_number, am.membership_number) AS membership_number, mp.plan_name, 
                am.status as membership_status, am.start_date, am.end_date
            FROM accounts a
            LEFT JOIN golfers g ON a.id = g.account_id
            INNER JOIN account_memberships am ON a.id = am.account_id
            INNER JOIN membership_plans mp ON am.membership_plan_id = mp.id
            WHERE a.account_type = 'golfer'
        """
        
        params = []
        if filters:
            if filters.get("status"):
                query += f" AND am.status = ${len(params) + 1}"
                params.append(filters["status"])
            
            if filters.get("exclude_members"):
                # Handle list of tybid exclusion
                placeholders = ", ".join([f"${len(params) + i + 1}" for i in range(len(filters["exclude_members"]))])
                query += f" AND (a.tybid IS NULL OR a.tybid NOT IN ({placeholders}))"
                params.extend(filters["exclude_members"])

            if filters.get("exclude_status"):
                placeholders = ", ".join([f"${len(params) + i + 1}" for i in range(len(filters["exclude_status"]))])
                query += f" AND (am.status IS NULL OR am.status NOT IN ({placeholders}))"
                params.extend(filters["exclude_status"])

        # Dynamic sorting
        sort_by = (filters.get("sort_by") or "last_name").lower()
        sort_order = (filters.get("sort_order") or "asc").upper()
        
        sort_map = {
            "last_name": "a.last_name",
            "last name": "a.last_name",
            "first_name": "a.first_name",
            "first name": "a.first_name",
            "tybid": "a.tybid",
            "tyb_id": "a.tybid",
            "tyb number": "a.tybid",
            "membership_number": "am.membership_number",
            "membership no": "am.membership_number",
            "plan_name": "mp.plan_name",
            "membership_plan": "mp.plan_name",
            "status": "am.status",
            "membership_status": "am.status"
        }
        
        db_sort_col = sort_map.get(sort_by, "a.last_name")
        db_sort_order = "ASC" if sort_order == "ASC" else "DESC"

        query += f" ORDER BY {db_sort_col} {db_sort_order}, a.first_name ASC, am.start_date DESC"
        
        return await self.db.select(query, tuple(params) if params else None)

    async def get_earliest_membership_year(self) -> Optional[int]:
        """Fetch the earliest year in membership records (consolidated)."""
        query = """
            SELECT EXTRACT(YEAR FROM MIN(start_date))::INTEGER as y 
            FROM account_memberships
            WHERE start_date IS NOT NULL
        """
        result = await self.db.select(query)
        return result[0].get("y") if result else None

    async def get_active_membership_plans(
        self, membership_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch all active membership plans, optionally filtered by type."""
        filters = {"is_active": True}
        if membership_type:
            filters["membership_type"] = membership_type
        
        result = await self.get_data("membership_plans", filters=filters, enrich=False)
        if isinstance(result, dict) and "data" in result:
            return result["data"]
        return []

    async def find_membership_history(self, account_id: str, plan_id: str, start_date: Any, end_date: Any) -> Optional[str]:
        """Find existence of a record."""
        query = "SELECT id FROM account_memberships WHERE account_id=$1 AND membership_plan_id=$2 AND start_date=$3 AND end_date=$4 LIMIT 1"
        res = await self.db.select(query, (account_id, plan_id, start_date, end_date))
        return res[0]["id"] if res else None
    async def get_memberships_by_year(
        self, account_id: str, year: int, table: str
    ) -> List[Dict[str, Any]]:
        """Fetch memberships for a specific account and year from a table."""
        return await self.db.select(
            f"SELECT id FROM {table} WHERE account_id = $1 AND EXTRACT(YEAR FROM start_date) = $2",
            (account_id, year),
        )

    async def delete_memberships_by_year(
        self, account_id: str, year: int
    ) -> int:
        """Delete memberships for a specific account and year."""
        res_a = await self.db.select(
            "DELETE FROM account_memberships WHERE account_id = $1 AND EXTRACT(YEAR FROM start_date) = $2 RETURNING id",
            (account_id, year),
        )
        return len(res_a or [])

    async def update_membership_history_status(
        self,
        account_id: str,
        plan_id: str,
        start_date: Any,
        end_date: Any,
        updates: Dict[str, Any],
    ) -> None:
        """Update status/details of an existing history record."""
        history_id = await self.find_membership_history(
            account_id, plan_id, start_date, end_date
        )
        if history_id:
            await self.update_data("account_memberships", history_id, updates)
