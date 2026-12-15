import asyncio
import csv
import json
import mimetypes
import os
import re
import secrets
import string
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from decouple import config
from oguild.response import Error

from src import Database, logger
from src.core.manager import BaseManager
from src.services.cache import cache
from src.services.email import sender as email_sender
from src.services.media import media_service
from src.services.notification import NotificationService
from src.services.payment import Payment, PaystackService
from src.services.pdf import pdf_service
from src.services.realtime import dashboard_realtime_service
from src.services.settings_service import settings_service
from src.utils.sanitizer import parse_datetime

from .active import club_today
from .period import (MembershipYearAlreadyCovered, activate_membership_row,
                     calendar_period, create_pending_membership,
                     ensure_account_membership_number)
from .repository import MembershipRepository
from .util import (attach_linked_members, extract_year, member_name_key, generate_membership_number,
                   get_status_for_year, get_value_by_variations,
                   is_initial_only, normalize_plan_name, to_date)


def _is_annual(payment: Dict[str, Any]) -> bool:
    """True when the payment was the yearly subscription (not the joining fee)."""
    meta = (payment or {}).get("metadata")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except ValueError:
            return False
    return isinstance(meta, dict) and meta.get("fee_kind") == "annual"


APPLE_MEMBERSHIP_SALES_CLOSED_MESSAGE = (
    "Membership is no longer sold as an Apple in-app subscription. "
    "Please pay for your membership in the app with card or bank transfer."
)


class MembershipService(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)
        self.repository = MembershipRepository(db)
        self.paystack = PaystackService()
        self.payment_manager = Payment(db)
        self.notification_service = NotificationService()
        self.dashboard_realtime = dashboard_realtime_service

    async def _push_dashboard_refresh(
        self, sections: Optional[List[str]] = None
    ) -> None:
        """Push dashboard refresh notification."""
        try:
            await self.dashboard_realtime.publish_update(
                sections or ["memberships", "overview"]
            )
        except Exception as exc:
            logger.error(f"Failed to publish dashboard refresh: {exc}")

    async def find_or_create_account(
        self, member_data: Dict[str, Any], auth_service
    ) -> Dict[str, Any]:
        """Find or create account with credentials and welcome email."""
        account = await self.repository.find_or_create_account(member_data)
        if not account.get("_newly_created"):
            return account

        email = member_data.get("email")
        if email:
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
            pwd = "".join(secrets.choice(alphabet) for _ in range(12))
            pwd_hash = auth_service.hash_password(pwd)
            await self.update_data(
                "accounts", account["id"], {"password_hash": pwd_hash}
            )

            try:
                app_name = await settings_service.get_app_name()
                support_email = await settings_service.get_support_email()
                await email_sender.send_new_user_details(
                    recipient_email=email,
                    recipient_name=f"{member_data.get('first_name')} {member_data.get('last_name')}",
                    template_variables={
                        "product_name": app_name,
                        "username": account.get("username"),
                        "email": email,
                        "password": pwd,
                        "first_name": member_data.get("first_name"),
                        "support_id": support_email,
                        "brand": f"{app_name} Team",
                        "subject": f"Welcome to {app_name}",
                    },
                    use_template_file=True,
                )
            except Exception as e:
                logger.error(f"Failed to send welcome email: {e}")
        return account

    @staticmethod
    def _resolve_members_report_pdf_layout(
        required_width: float,
        *,
        has_status_columns: bool = False,
        total_columns: int = 0,
    ) -> Dict[str, Any]:
        from reportlab.lib.pagesizes import A3, A4, landscape

        required_width = max(required_width, 1.0)
        require_landscape = has_status_columns or total_columns >= 10
        layouts = [
            {
                "name": "portrait_a4",
                "pagesize": A4,
                "left_margin": 0.35,
                "right_margin": 0.35,
                "top_margin": 0.45,
                "bottom_margin": 0.45,
                "title_font_size": 20,
                "header_font_size": 6.25,
                "cell_font_size": 5.75,
                "header_leading": 7.0,
                "cell_leading": 6.4,
                "padding": 1.75,
            },
            {
                "name": "landscape_a4",
                "pagesize": landscape(A4),
                "left_margin": 0.3,
                "right_margin": 0.3,
                "top_margin": 0.4,
                "bottom_margin": 0.4,
                "title_font_size": 22,
                "header_font_size": 6.4,
                "cell_font_size": 5.85,
                "header_leading": 7.0,
                "cell_leading": 6.5,
                "padding": 1.9,
            },
            {
                "name": "landscape_a3",
                "pagesize": landscape(A3),
                "left_margin": 0.25,
                "right_margin": 0.25,
                "top_margin": 0.45,
                "bottom_margin": 0.45,
                "title_font_size": 24,
                "header_font_size": 6.5,
                "cell_font_size": 5.75,
                "header_leading": 7.5,
                "cell_leading": 6.5,
                "padding": 2.0,
            },
        ]

        candidate_layouts = layouts[1:] if require_landscape else layouts

        for layout in candidate_layouts:
            usable_width = layout["pagesize"][0] - (
                (layout["left_margin"] + layout["right_margin"]) * 72
            )
            layout["usable_width"] = usable_width
            layout["scale"] = min(1.0, usable_width / required_width)
            if required_width <= usable_width * 0.92:
                return layout

        a3_pagesize = landscape(A3)
        custom_margin = 0.25
        custom_width = max(
            a3_pagesize[0],
            required_width + ((custom_margin * 2) * 72) + 24,
        )
        custom_layout = {
            "name": "custom_landscape",
            "pagesize": (custom_width, a3_pagesize[1]),
            "left_margin": custom_margin,
            "right_margin": custom_margin,
            "top_margin": 0.45,
            "bottom_margin": 0.45,
            "title_font_size": 24,
            "header_font_size": 6.5,
            "cell_font_size": 5.75,
            "header_leading": 7.5,
            "cell_leading": 6.5,
            "padding": 2.0,
        }
        custom_layout["usable_width"] = custom_width - (
            (custom_margin + custom_margin) * 72
        )
        custom_layout["scale"] = 1.0
        return custom_layout

    async def _payment_type_id_for_fee(self, annual: bool) -> Optional[str]:
        """Payment type for the split. The yearly fee needs the `annual_subscription`
        type with an active Paystack split: there is no fallback to the membership
        split, because that one sends the money to the tee-time bank account. The
        joining fee uses `membership`."""
        if annual:
            rows = await self.db.select(
                """
                SELECT pt.id FROM payment_types pt
                WHERE pt.code = 'annual_subscription' AND COALESCE(pt.is_active, true)
                  AND EXISTS (
                      SELECT 1 FROM payment_account_split_rules r
                      WHERE r.payment_type_id = pt.id AND r.is_active
                        AND r.paystack_split_code IS NOT NULL
                  )
                LIMIT 1
                """,
                (),
            )
            if not rows:
                raise Error(
                    "The annual subscription isn't open for payment yet. Please check back soon.", 400
                )
            return str(rows[0]["id"])
        payment_type = await self.get_data(
            "payment_types", filters={"code": "membership"}, enrich=False
        )
        if not payment_type:
            return None
        data = (
            payment_type["data"][0]
            if isinstance(payment_type, dict) and payment_type.get("data")
            else payment_type
        )
        return data.get("id") if data else None

    async def _member_payment_context(self, beneficiary_account_id: str) -> Dict[str, Any]:
        """Resolve a member's plan, annual fee and the calendar years they can be
        paid for. Payable = years (capped to the last few) from their first covered
        year through the year currently open for payment that have no active/paid
        row; 'outstanding' are the past unpaid ones. Used by the 'pay for another
        member' flow."""
        from .billing import annual_fee

        acct_rows = await self.db.select(
            "SELECT id, first_name, middle_name, last_name, email, membership_number, tybid "
            "FROM accounts WHERE id = $1::uuid",
            (str(beneficiary_account_id),),
        )
        if not acct_rows:
            raise Error("Member not found", 404)
        account = acct_rows[0]

        rows = await self.db.select(
            "SELECT membership_plan_id, status, start_date, end_date "
            "FROM account_memberships WHERE account_id = $1::uuid ORDER BY start_date DESC",
            (str(beneficiary_account_id),),
        ) or []

        covered: set = set()
        plan_id = None
        for r in rows:
            if plan_id is None and r.get("membership_plan_id"):
                plan_id = str(r["membership_plan_id"])  # their most recent plan
            if str(r.get("status") or "").strip().lower() in {"active", "paid", "new"}:
                start, end = r.get("start_date"), r.get("end_date")
                if start and end:
                    for year in range(start.year, end.year + 1):
                        covered.add(year)

        plan = None
        fee = None
        if plan_id:
            # get_data() with an id filter returns the record dict directly
            # (None when missing) — not a {"data": [...]} envelope.
            plan = await self.get_data(
                "membership_plans", filters={"id": plan_id}, enrich=False
            )
            fee = annual_fee(plan) if plan else None

        today = club_today()
        current = today.year
        # Renewal for next year opens 1 November.
        year_due = current + 1 if today.month >= 11 else current
        floor = max(min(covered) if covered else current, current - 5)
        payable = [y for y in range(floor, year_due + 1) if y not in covered]
        outstanding = [y for y in payable if y < current]
        default_year = current if current in payable else (payable[0] if payable else current)

        from .renewal_settings import get_renewal_settings

        payments_open = bool((await get_renewal_settings(self.db)).get("payments_enabled", True))
        if not payments_open:
            # Same master switch as the member's own renewal.
            reason = "The annual subscription isn't open for payment yet. Please check back soon."
        elif not plan_id:
            reason = "This member hasn't joined a plan yet."
        elif fee is None:
            reason = "This member's plan has no annual subscription."
        elif not payable:
            reason = "This member is fully paid up."
        else:
            reason = None

        return {
            "account": account, "plan": plan, "annual_fee": fee,
            "payable_years": payable, "outstanding_years": outstanding,
            "default_year": default_year, "reason": reason,
            "payments_open": payments_open,
        }

    async def get_member_outstanding(self, beneficiary_account_id: str) -> Dict[str, Any]:
        """Which years a member can be paid for (for the 'pay for another member'
        screen): outstanding years when there are any, otherwise the current year."""
        ctx = await self._member_payment_context(beneficiary_account_id)
        a = ctx["account"]
        name = " ".join(
            p for p in [a.get("first_name"), a.get("middle_name"), a.get("last_name")] if p
        ).strip()
        return {
            "beneficiary": {
                "account_id": str(a["id"]),
                "name": name or "Member",
                "membership_number": a.get("membership_number")
                or (f"TYB/{a['tybid']}" if a.get("tybid") else None),
            },
            "plan": ({"id": str(ctx["plan"]["id"]), "name": ctx["plan"].get("plan_name")}
                     if ctx["plan"] else None),
            "annual_fee": ctx["annual_fee"],
            "currency": "NGN",
            "payable_years": ctx["payable_years"],
            "outstanding_years": ctx["outstanding_years"],
            "default_year": ctx["default_year"],
            "can_pay": bool(
                ctx["payments_open"] and ctx["plan"]
                and ctx["annual_fee"] is not None and ctx["payable_years"]
            ),
            "reason": ctx["reason"],
        }

    async def search_members(self, query: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Minimal member lookup for the 'pay for another member' picker — any
        signed-in member may call it. Returns only name + membership number (no
        contact details) for golfer accounts matching the query (membership
        number, TYBID, or every word of the name)."""
        q = (query or "").strip()
        if len(q) < 2:
            return []
        words = [w for w in q.split() if w]
        name_likes = [f"%{w}%" for w in words] or [f"%{q}%"]
        rows = await self.db.select(
            """
            SELECT a.id, a.first_name, a.middle_name, a.last_name,
                   a.membership_number, a.tybid
            FROM accounts a
            WHERE a.account_type = 'golfer'
              AND COALESCE(a.is_active, true)
              AND COALESCE(a.is_guest, false) = false
              AND (
                a.membership_number ILIKE $1
                OR a.tybid ILIKE $1
                OR CONCAT_WS(' ', a.first_name, a.middle_name, a.last_name) ILIKE ALL($2::text[])
              )
            ORDER BY a.last_name, a.first_name
            LIMIT $3
            """,
            (f"%{q}%", name_likes, int(limit)),
        ) or []
        return [
            {
                "account_id": str(r["id"]),
                "name": " ".join(
                    x for x in [r.get("first_name"), r.get("middle_name"), r.get("last_name")] if x
                ).strip() or "Member",
                "membership_number": r.get("membership_number")
                or (f"TYB/{r['tybid']}" if r.get("tybid") else None),
            }
            for r in rows
        ]

    async def pay_for_member(self, data: Dict[str, Any], *, staff_checkout_key: Optional[str] = None) -> Dict[str, Any]:
        """A member pays another member's annual subscription for the chosen
        year(s). Paystack only (its own annual-subscription split), charged at the
        beneficiary's current plan annual fee per year. Books a pending row per
        year for the beneficiary, all on the one payment; confirmation activates
        them (crediting the beneficiary) and notifies them."""
        payer_account_id = data.get("payer_account_id")
        beneficiary_account_id = data.get("beneficiary_account_id")
        years = data.get("years") or []
        if not payer_account_id or not beneficiary_account_id:
            raise Error("payer_account_id and beneficiary_account_id are required", 400)
        if not isinstance(years, list) or not years:
            raise Error("Select at least one year to pay for", 400)
        try:
            years = sorted({int(y) for y in years})
        except (TypeError, ValueError):
            raise Error("years must be a list of calendar years", 400)

        ctx = await self._member_payment_context(beneficiary_account_id)
        if not ctx["payments_open"] or not ctx["plan"] or ctx["annual_fee"] is None:
            raise Error(ctx["reason"] or "This member can't be paid for right now.", 400)
        payable = set(ctx["payable_years"])
        invalid = [y for y in years if y not in payable]
        if invalid:
            raise Error(
                "These years can't be paid (already covered or out of range): "
                + ", ".join(map(str, invalid)),
                400,
            )

        # Annual-subscription split; refuses until the club has set it up.
        payment_type_id = await self._payment_type_id_for_fee(True)

        if staff_checkout_key:
            from src.core.identity_policy import has_valid_email_format

            checkout_email = (ctx["account"].get("email") or "").strip()
            if not has_valid_email_format(checkout_email):
                raise Error("Add a valid email to the member’s record before starting checkout.", 400)
        else:
            payer_rows = await self.db.select(
                "SELECT email FROM accounts WHERE id = $1::uuid", (str(payer_account_id),)
            )
            if not payer_rows or not (payer_rows[0].get("email") or "").strip():
                raise Error("You need a verified email on your account to pay.", 400)
            checkout_email = payer_rows[0]["email"]

        fee = float(ctx["annual_fee"])
        total = round(fee * len(years), 2)
        plan_id = str(ctx["plan"]["id"])

        metadata = {
            "subscription_type": "membership",
            "fee_kind": "annual",
            "paid_for_other": True,
            "beneficiary_account_id": str(beneficiary_account_id),
            "payer_account_id": str(payer_account_id),
            "membership_plan_id": plan_id,
            "years": years,
            "provider": "paystack",
        }
        if staff_checkout_key:
            metadata.update({"account_id": str(beneficiary_account_id), "staff_checkout_key": staff_checkout_key})
        payment_init = await self.payment_manager.initialize_payment(
            amount=total, email=checkout_email, currency="NGN", gateway_name="paystack",
            metadata=metadata, callback_url=data.get("callback_url"),
            payment_type_id=payment_type_id,
        )

        today = club_today()
        membership_ids = []
        async with self.db.transaction():
            for year in years:
                mid = await create_pending_membership(
                    self.db,
                    account_id=str(beneficiary_account_id),
                    membership_plan_id=plan_id,
                    year=year,
                    today=today,
                    auto_renewal=False,
                    payment_id=payment_init["payment_id"],
                )
                membership_ids.append(str(mid))

        result = payment_init.copy()
        result.pop("payment", None)
        result["membership_ids"] = membership_ids
        result["primary_membership_id"] = membership_ids[0] if membership_ids else None
        result["total_amount"] = result.pop("amount", total)
        result["years"] = years
        result["beneficiary_account_id"] = str(beneficiary_account_id)
        return result

    async def confirm_pay_for_member(self, primary_membership_id: str) -> Dict[str, Any]:
        """Verify a 'pay for a member' payment and activate every year it covers
        for the beneficiary, then notify them. Each year is activated on its own so
        a year that got covered meanwhile is skipped, not double-booked."""
        m_rows = await self.db.select(
            "SELECT * FROM account_memberships WHERE id = $1::uuid",
            (str(primary_membership_id),),
        )
        if not m_rows:
            raise Error("Not found", 404)
        primary = m_rows[0]
        payment_id = primary.get("payment_id")
        if not payment_id:
            raise Error("No payment linked to this membership", 400)
        p_rows = await self.db.select(
            "SELECT * FROM payments WHERE id = $1::uuid", (str(payment_id),)
        )
        if not p_rows:
            raise Error("Payment not found", 404)
        payment = p_rows[0]

        try:
            verified = await self.payment_manager.verify_payment(payment["reference"])
            if verified.get("status") not in ("completed", "success"):
                return {"status": verified.get("status"), "membership": dict(primary)}
        except Exception:
            if str(payment.get("status")) not in ("completed", "success"):
                return {"status": payment.get("status"), "membership": dict(primary)}

        siblings = await self.db.select(
            "SELECT * FROM account_memberships WHERE payment_id = $1::uuid "
            "AND LOWER(COALESCE(status, '')) = 'pending'",
            (str(payment_id),),
        ) or []
        today = club_today()
        activated_years = []
        for row in siblings:
            try:
                await activate_membership_row(self.db, dict(row), today, {})
                start = row.get("start_date")
                if start:
                    activated_years.append(start.year)
            except MembershipYearAlreadyCovered:
                continue
            except Exception as exc:  # pragma: no cover - best effort per year
                logger.warning(
                    "pay_for_member: activation failed for %s: %s", row.get("id"), exc
                )

        try:
            meta = payment.get("metadata") or {}
            if isinstance(meta, str):
                import json as _json
                meta = _json.loads(meta) if meta else {}
            payer_id = meta.get("payer_account_id")
            payer_name = "A member"
            if payer_id:
                pr = await self.db.select(
                    "SELECT first_name, last_name FROM accounts WHERE id = $1::uuid",
                    (str(payer_id),),
                )
                if pr:
                    payer_name = " ".join(
                        x for x in [pr[0].get("first_name"), pr[0].get("last_name")] if x
                    ).strip() or payer_name
            if activated_years:
                years_label = ", ".join(str(y) for y in sorted(set(activated_years)))
                await self.notification_service.publish_user_notification(
                    user_id=str(primary.get("account_id")),
                    notification_type="membership_paid_by_member",
                    title="Your membership was paid",
                    message=f"{payer_name} paid your annual membership for {years_label}.",
                    data={"years": sorted(set(activated_years)), "payer_account_id": payer_id},
                    action_url="/player/membership",
                    send_email=True,
                )
        except Exception as exc:  # pragma: no cover - notification is best effort
            logger.warning("pay_for_member: beneficiary notification failed: %s", exc)

        await self._push_dashboard_refresh(
            ["memberships", "overview", "payments", "revenue"]
        )
        return {
            "status": "active",
            "years": sorted(set(activated_years)),
            "beneficiary_account_id": str(primary.get("account_id")),
        }

    async def subscribe_to_membership(
        self, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Subscribe to membership with payment processing."""
        membership_plan_id = data.get("membership_plan_id")
        account_id = data.get("account_id")
        # No recurring billing (Paystack subscriptions are off, Apple
        # subscriptions are no longer sold): every year is a one-off payment.
        auto_renewal = False

        if not membership_plan_id or not account_id:
            raise Error("Plan and Account IDs required", 400)

        requested_provider = str(
            data.get("provider") or data.get("payment_provider") or "paystack"
        ).strip().lower()
        if requested_provider == "apple_iap":
            raise Error(APPLE_MEMBERSHIP_SALES_CLOSED_MESSAGE, 400)

        # Calendar-year membership: work out which year this payment covers
        # (this year, or next year once renewal opens on 1 Nov) and refuse
        # anything that would overlap an active row on any plan.
        from .period import get_active_rows, resolve_coverage_year

        today = club_today()
        coverage_year = resolve_coverage_year(
            today,
            await get_active_rows(self.db, account_id, today),
            data.get("year") or data.get("coverage_year"),
        )

        plan = await self.get_data(
            "membership_plans", filters={"id": membership_plan_id}
        )
        if not plan or not plan.get("is_active", True):
            raise Error("Invalid plan", 400)

        account = await self.get_data(
            "accounts", filters={"id": account_id}, enrich=False
        )
        if isinstance(account, dict) and "data" in account:
            account = account["data"][0] if account["data"] else None
        if not account:
            raise Error("Account not found", 404)
        from src.utils.email_gate import require_verified_email

        require_verified_email(account)

        base_price = float(plan.get("base_price", 0))
        discount = float(plan.get("discount_percentage", 0))
        final_price = float(
            Decimal(str(base_price)) * (1 - Decimal(str(discount)) / 100)
        )
        renewal_fee = float(
            plan.get("renewal_fee") or plan.get("recurring_fee") or base_price
        )
        # The one-time fee is for joining; anyone who has been a member before
        # pays the yearly subscription instead.
        from .billing import annual_fee

        prior = await self.db.select(
            """
            SELECT 1 FROM account_memberships
            WHERE account_id = $1::uuid
              AND LOWER(COALESCE(status, '')) IN ('active', 'paid', 'expired', 'suspended')
            LIMIT 1
            """,
            (str(account_id),),
        )
        is_renewal = bool(prior)
        if is_renewal:
            from .renewal_settings import get_renewal_settings

            if not (await get_renewal_settings(self.db)).get("payments_enabled", True):
                raise Error("The annual subscription isn't open for payment yet. Please check back soon.", 400)
            yearly = annual_fee(plan)
            if yearly is None:
                raise Error(
                    "This plan has no annual subscription. Please contact the club.", 400
                )
            final_price = yearly

        payment_provider = str(
            data.get("provider") or data.get("payment_provider") or "paystack"
        ).strip().lower()
        payment_metadata = {
            "membership_plan_id": membership_plan_id,
            "account_id": account_id,
            "subscription_type": "membership",
            "auto_renewal": auto_renewal,
            "renewal_amount": renewal_fee,
            "provider": payment_provider,
            "coverage_year": coverage_year,
            "fee_kind": "annual" if is_renewal else "joining",
        }

        # Resolve payment_type_id for split rules, regardless of provider. The
        # yearly subscription has its own payment type (so its money can go to a
        # different bank account than the joining fee); until the club has set
        # up that split, yearly payments are refused.
        payment_type_id = await self._payment_type_id_for_fee(is_renewal)

        if payment_provider == "wallet":
            # A wallet balance was already split 90/10 when it was topped up, so
            # paying from it would leave AIQ's share of the subscription mixed in
            # with tee-time money. The subscription goes through Paystack with its
            # own `membership` split, so its 10% is recorded on its own.
            raise Error(
                "The annual subscription is paid by card, bank transfer or USSD, not from the wallet.",
                400,
            )

        if payment_provider == "apple_iap":
            payment_init = await self.payment_manager.create_external_payment(
                amount=final_price,
                email=account["email"],
                currency="NGN",
                gateway_name="apple_iap",
                method="apple_iap",
                payment_type_id=payment_type_id,
                metadata=payment_metadata,
            )
        else:
            payment_init = await self.payment_manager.initialize_payment(
                amount=final_price,
                email=account["email"],
                currency="NGN",
                gateway_name="paystack",
                metadata=payment_metadata,
                callback_url=data.get("callback_url"),
                payment_type_id=payment_type_id,
            )

        form_url = data.get("form_url") or await cache.get(
            f"membership:form:{account_id}"
        )
        if form_url:
            await cache.delete(f"membership:form:{account_id}")

        async with self.db.transaction():
            # No TYBID here: starting a checkout doesn't make anyone a member.
            # Activation issues it once the payment succeeds.
            # Always a NEW pending row for the covered year; the period is
            # fixed when the payment is confirmed.
            membership_id = await create_pending_membership(
                self.db,
                account_id=account_id,
                membership_plan_id=membership_plan_id,
                year=coverage_year,
                today=today,
                auto_renewal=bool(auto_renewal),
                payment_id=payment_init["payment_id"],
                form_url=form_url,
            )

        result = payment_init.copy()
        result.pop("payment", None)
        result["membership_id"] = str(membership_id)
        result["total_amount"] = result.pop("amount")
        result["plan_name"] = plan.get("plan_name", "")
        result["provider"] = payment_provider
        result["coverage_year"] = coverage_year

        logger.info(f"Subscription result for {account_id}: membership_id={membership_id}, total_amount={result.get('total_amount')}")
        return result

    async def confirm_payment_and_activate(
        self,
        membership_id: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_product_id: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify payment and activate membership."""
        m_data = await self.get_data(
            "account_memberships", filters={"id": membership_id}
        )
        if not m_data:
            raise Error("Not found", 404)

        p_data = await self.get_data(
            "payments", filters={"id": m_data.get("payment_id")}
        )
        if not p_data:
            raise Error("Payment not found", 404)

        provider = (provider or "paystack").strip().lower()
        p_verified = None
        if provider == "apple_iap":
            if not receipt_data:
                raise Error("receipt_data is required for apple_iap confirmation", 400)
            p_verified = await self.payment_manager.verify_payment(
                p_data["reference"],
                provider=provider,
                receipt_data=receipt_data,
                expected_bundle_id=expected_bundle_id,
                expected_product_id=expected_product_id,
            )
            p_status = p_verified.get("status")
            if p_status not in ["completed", "success"]:
                return {
                    "status": p_status,
                    "membership": m_data,
                    "payment": p_verified,
                }
        else:
            try:
                p_verified = await self.payment_manager.verify_payment(
                    p_data["reference"]
                )
                if p_verified["status"] not in ["completed", "success"]:
                    return {
                        "status": p_verified["status"],
                        "membership": m_data,
                        "payment": p_verified,
                    }
            except Exception:
                if p_data["status"] not in ["completed", "success"]:
                    return {
                        "status": p_data["status"],
                        "membership": m_data,
                        "payment": p_data,
                    }
                p_verified = p_data

        # Paystack recurring billing is off: each year's membership is a
        # one-off payment, so no Paystack subscription is created here (the
        # member renews in the app from 1 November).
        extra: Dict[str, Any] = {}
        if provider == "apple_iap":
            verification = p_verified.get("verification") or {}
            extra["apple_original_transaction_id"] = verification.get(
                "original_transaction_id"
            )
            extra["apple_product_id"] = verification.get("product_id")
            extra["apple_environment"] = verification.get("environment")
            expires_iso = verification.get("expires_date")
            if expires_iso:
                try:
                    # Kept for the App Store record only: the membership
                    # itself runs for the calendar year like every other one.
                    extra["apple_expires_at"] = datetime.fromisoformat(
                        expires_iso.replace("Z", "+00:00")
                    )
                except Exception:
                    pass
            if verification.get("original_transaction_id"):
                extra["auto_renewal"] = m_data.get("auto_renewal", True)

        # The period (calendar year; from today if joining mid-year, from
        # 1 Jan for a renewal) is fixed now, at activation.
        try:
            async with self.db.transaction():
                update = await activate_membership_row(
                    self.db, m_data, club_today(), extra
                )
        except MembershipYearAlreadyCovered as dup:
            # Double checkout: the year is already covered. The payment is
            # refunded to the payer's wallet (never moved to another year).
            refund = await self.payment_manager.refund_duplicate_membership_payment(
                dict(m_data), str(m_data.get("payment_id")), dup.year
            )
            await self._push_dashboard_refresh(
                ["memberships", "overview", "payments", "revenue"]
            )
            return {
                "status": "refunded",
                "reason": "duplicate_membership_payment",
                "message": (
                    f"You already have an active membership for {dup.year}. "
                    "This payment has been refunded to your wallet."
                ),
                "membership": {**m_data, "status": "cancelled"},
                "payment": p_data,
                "refund": refund,
            }
        if not update:
            update = {"status": "active"}

        plan_name = None
        try:
            plan_res = await self.get_data(
                "membership_plans",
                filters={"id": m_data.get("membership_plan_id")},
            )
            if isinstance(plan_res, dict) and "data" in plan_res:
                plan_row = plan_res["data"][0] if plan_res["data"] else None
            else:
                plan_row = plan_res
            if isinstance(plan_row, dict):
                plan_name = plan_row.get("plan_name")
        except Exception:
            plan_name = None

        try:
            await self.notification_service.publish_user_notification(
                user_id=m_data["account_id"],
                notification_type="membership_activated",
                title="Annual subscription paid" if _is_annual(p_data) else "Membership active",
                message=(
                    "Your annual subscription is paid and your membership is active."
                    if _is_annual(p_data)
                    else "Your payment is confirmed and your membership is active."
                ),
                data={
                    "membership_id": membership_id,
                    "amount": p_data["amount"],
                    "payment_reference": p_data["reference"],
                    "membership_status": "Active",
                    "end_date": str(
                        update.get("coverage_end_date")
                        or update.get("end_date")
                        or m_data.get("end_date")
                        or ""
                    ),
                    "plan_name": plan_name,
                },
                send_email=True,
                idempotency_key=f"membership_activated:{membership_id}:{p_data.get('reference')}",
            )
        except:
            pass

        await self._push_dashboard_refresh(
            ["memberships", "overview", "payments", "revenue"]
        )
        return {
            "status": "success",
            "membership": {**m_data, **update},
            "payment": p_data,
        }

    async def send_membership_expiry_reminders(self) -> Dict[str, Any]:
        offsets = config("MEMBERSHIP_EXPIRY_REMINDER_DAYS", default="30,7,1")
        days_list = sorted(
            {
                int(x.strip())
                for x in offsets.split(",")
                if x.strip().isdigit() and int(x.strip()) >= 0
            },
            reverse=True,
        )
        if not days_list:
            days_list = [30, 7, 1]

        rows = await self.db.select(
            """
            SELECT
                am.id,
                am.account_id,
                am.end_date,
                am.auto_renewal,
                mp.plan_name
            FROM account_memberships am
            LEFT JOIN membership_plans mp ON mp.id = am.membership_plan_id
            WHERE LOWER(am.status) IN ('active', 'new', 'paid')
              AND am.end_date IS NOT NULL
            """,
            (),
        )
        if not rows:
            return {"sent": 0, "total": 0}

        from .active import claim_once, club_today

        today = club_today()
        sent = 0

        for row in rows:
            end_date = row.get("end_date")
            if not end_date:
                continue
            days_left = (end_date - today).days
            if days_left not in days_list:
                continue

            account_id = str(row.get("account_id"))
            # DB claim (not a Redis best-effort dedupe): with several workers
            # running this loop, exactly one sends each (membership, offset)
            # reminder. If the claim can't be made, skip rather than risk a
            # duplicate.
            dedupe_key = f"{row.get('id')}:{days_left}:{end_date}"
            try:
                if not await claim_once(
                    self.db, "membership_expiry_reminder", dedupe_key
                ):
                    continue
            except Exception as exc:
                logger.error("Membership reminder claim failed key=%s error=%s", dedupe_key, exc)
                continue

            try:
                await self.notification_service.publish_user_notification(
                    user_id=account_id,
                    notification_type="membership_expiry_reminder",
                    title="Membership Expiry Reminder",
                    message=(
                        f"Your membership expires in {days_left} day(s). Pay your annual subscription to avoid interruption."
                    ),
                    data={
                        "days_left": days_left,
                        "end_date": str(end_date),
                        "plan_name": row.get("plan_name"),
                        "auto_renewal_label": "Enabled" if row.get("auto_renewal") else "Disabled",
                    },
                    send_email=True,
                    idempotency_key=f"membership_expiry_reminder:{row.get('id')}:{days_left}",
                    idempotency_ttl_seconds=172800,
                )
                sent += 1
            except Exception as exc:
                logger.error(
                    "Failed membership expiry reminder for membership=%s account=%s error=%s",
                    row.get("id"),
                    account_id,
                    exc,
                )

        return {"sent": sent, "total": len(rows), "offsets": days_list}

    async def _adopt_or_issue_membership_number(
        self, account_id: str, proposed: Optional[str] = None
    ) -> str:
        rows = await self.db.select(
            "SELECT membership_number FROM accounts WHERE id = $1",
            (str(account_id),),
        )
        current = ((rows[0].get("membership_number") if rows else None) or "").strip()
        if current:
            return current
        proposed = (proposed or "").strip()
        if proposed:
            claimed = await self.db.select(
                """
                UPDATE accounts
                SET membership_number = $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
                  AND membership_number IS NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM accounts other
                      WHERE other.membership_number = $1 AND other.id <> $2
                  )
                RETURNING membership_number
                """,
                (proposed, str(account_id)),
            )
            if claimed:
                return claimed[0]["membership_number"]
        return await ensure_account_membership_number(self.db, account_id)

    async def create_member_with_account(
        self, data: Dict[str, Any], auth_service
    ) -> Dict[str, Any]:
        """Manually create member, account, and memberships."""
        if not data:
            raise Error("Payload required", 400)
        f_name, l_name = (
            data.get("first_name", "").strip(),
            (data.get("last_name") or data.get("surname", "")).strip(),
        )
        m_plan_id = data.get("membership_plan_id")
        if not f_name or not l_name or not m_plan_id:
            raise Error("Names and Plan ID required", 400)

        plan = await self.get_data(
            "membership_plans", filters={"id": m_plan_id}
        )
        if not plan or not plan.get("is_active", True):
            raise Error("Invalid plan", 400)

        email = data.get("email")
        if email:
            existing_account = await self.get_data(
                "accounts", filters={"email": email}
            )
            if (
                existing_account
                and isinstance(existing_account, dict)
                and existing_account.get("data")
            ):
                raise Error(f"Account with email {email} already exists", 409)

        account = await self.find_or_create_account(data, auth_service)
        aid = account["id"]

        # Account updates
        updates = {
            k: v
            for k, v in data.items()
            if k
            in [
                "gender",
                "profile_image_url",
                "address",
                "is_active",
                "is_verified",
            ]
        }
        if data.get("date_of_birth"):
            updates["date_of_birth"] = to_date(data["date_of_birth"], "dob")
        if updates:
            await self.update_data("accounts", aid, updates)

        # Golfer record
        g_updates = {}
        if data.get("handicap"):
            handicap_value = float(data["handicap"])
            # Validate against settings
            try:
                handicap_settings = (
                    await settings_service.get_handicap_settings()
                )
                min_hcp = handicap_settings.get("min_handicap", 0.0)
                max_hcp = handicap_settings.get("max_handicap", 54.0)
                if handicap_value < min_hcp or handicap_value > max_hcp:
                    raise Error(
                        f"Handicap must be between {min_hcp} and {max_hcp}",
                        400,
                    )
            except Error:
                raise
            except Exception:
                pass  # If settings unavailable, allow the update
            g_updates["handicap"] = handicap_value
        if data.get("club_id"):
            g_updates["club_id"] = data["club_id"]

        golfer = await self.repository.get_golfer_details(aid)
        if golfer:
            if g_updates:
                await self.update_data("golfers", golfer["id"], g_updates)
        else:
            await self.create_data("golfers", {"account_id": aid, **g_updates})

        # Process memberships
        m_list = (
            data.get("memberships")
            if isinstance(data.get("memberships"), list)
            else [data]
        )
        processed = []
        for m in m_list:
            pid = m.get("membership_plan_id") or m.get("plan_id") or m_plan_id
            # Calendar-year periods: default to joining today, covered to
            # 31 Dec of that year (explicit dates from staff win).
            start = to_date(m.get("start_date"), "start") or club_today()
            end = to_date(m.get("end_date"), "end") or calendar_period(
                start.year, start
            )[1]
            processed.append(
                {
                    "plan_id": pid,
                    "start_date": start,
                    "end_date": end,
                    "status": (m.get("status") or "active").lower(),
                    "auto_renewal": bool(m.get("auto_renewal")),
                    "membership_number": m.get("membership_number"),
                    "form_url": m.get("form_url"),
                    "payment_id": m.get("payment_id"),
                }
            )

        processed.sort(key=lambda x: x["end_date"], reverse=True)
        latest = processed[0]
        # One permanent number per person: the account's own number, else
        # the number staff typed (club register) if nobody else holds it,
        # else a newly generated one.
        person_number = await self._adopt_or_issue_membership_number(
            aid, latest["membership_number"]
        )

        async with self.db.transaction():
            m_ids = []
            for m in processed:
                num = person_number
                p = {
                    "account_id": aid,
                    "membership_plan_id": m["plan_id"],
                    "membership_number": num,
                    "status": m["status"],
                    "start_date": m["start_date"],
                    "end_date": m["end_date"],
                    "auto_renewal": m["auto_renewal"],
                    "renewal_date": to_date(m.get("renewal_date"), "renewal"),
                    "form_url": m["form_url"],
                    "payment_id": m["payment_id"],
                    "updated_at": datetime.now(),
                }

                exist_id = await self.repository.find_membership_history(
                    aid, m["plan_id"], m["start_date"], m["end_date"]
                )
                if exist_id:
                    await self.update_data("account_memberships", exist_id, p)
                    m_ids.append(exist_id)
                else:
                    res = await self.create_data("account_memberships", p)
                    m_ids.append(res["id"])

            # Map the latest membership ID for return
            mid = m_ids[0]

        return await self.get_data("account_memberships", filters={"id": mid})

    async def generate_members_report(
        self,
        format: str = "pdf",
        status_filter: Optional[str] = None,
        title: str = "TYB-IGRCC MEMBERS LIST",
        exclude_members: Optional[List[str]] = None,
        exclude_fields: Optional[List[str]] = None,
        sort_by: str = "last_name",
        sort_order: str = "asc",
        use_na: bool = True,
        exclude_initials: bool = True,
        empty_status_text: Optional[str] = "Unpaid",
        text_align: str = "center",
        exclude_status: Optional[List[str]] = None,
        list_filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Generate members report in specified format (pdf, excel, csv, json).
        `list_filters` (the Memberships page's year / status / plan / search /
        sort) picks and orders the members exactly as the page shows them.
        Returns file metadata with MinIO URL.
        """
        import csv
        import json
        import tempfile
        from collections import defaultdict
        from datetime import datetime
        from pathlib import Path

        format = format.lower()
        if format not in ["pdf", "excel", "csv", "json"]:
            raise Error(
                f"Unsupported format: {format}. Supported: pdf, excel, csv, json",
                400,
            )

        # Normalize text alignment
        text_align = text_align.lower().strip()
        if text_align not in ["left", "center", "right"]:
            text_align = "center"

        # Map alignment values for ReportLab and Excel
        align_map = {
            "left": ("LEFT", "left"),
            "center": ("CENTER", "center"),
            "right": ("RIGHT", "right"),
        }
        reportlab_align, excel_align = align_map[text_align]

        # Use repository to fetch the earliest membership year
        earliest_year = await self.repository.get_earliest_membership_year()
        if not earliest_year:
            earliest_year = datetime.now().year

        current_year = datetime.now().year
        year_range = list(range(earliest_year, current_year + 1))

        # Fetch members data using the updated repository method
        filters = {
            "status": status_filter,
            "exclude_members": exclude_members,
            "exclude_status": exclude_status,
            "sort_by": sort_by,
            "sort_order": sort_order,
        }

        # Note: The repository already handles some filtering and basic sorting.
        # We'll re-apply some if needed or trust the repository logic.
        members_data = await self.repository.get_report_data(filters)
        if list_filters:
            # Same query as the Memberships page, so the file matches the screen.
            listed = await self.repository.get_all_members_with_filters(
                {**list_filters, "members_only": True, "page": 1, "page_size": 100000}
            )
            rank = {str(m.get("account_id")): i for i, m in enumerate(listed.get("members", []))}
            # One row per membership year: keep them all, in the page's order.
            members_data = sorted(
                (m for m in members_data or [] if str(m.get("id")) in rank),
                key=lambda m: rank[str(m.get("id"))],
            )

        if not members_data:
            raise Error("No members found", 404)

        # Filter out members with digits in their names and initials if needed
        filtered_members_data = []
        for member in members_data:
            first_name = str(member.get("first_name") or "").strip()
            last_name = str(member.get("last_name") or "").strip()
            middle_name = str(member.get("middle_name") or "").strip()

            if (
                (first_name and re.search(r"\d", first_name))
                or (last_name and re.search(r"\d", last_name))
                or (middle_name and re.search(r"\d", middle_name))
            ):
                continue

            if exclude_initials:
                if is_initial_only(first_name) or is_initial_only(last_name):
                    continue

            filtered_members_data.append(member)

        if not filtered_members_data:
            raise Error("No members found after filtering", 404)

        # Group memberships by account
        account_memberships = defaultdict(list)
        account_info = {}

        for member in filtered_members_data:
            account_id = member.get("id")
            if account_id not in account_info:
                dob = member.get("date_of_birth")
                dob_str = dob.strftime("%Y-%m-%d") if dob else ""
                account_info[account_id] = {
                    "title": member.get("title") or "",
                    "first_name": member.get("first_name") or "",
                    "middle_name": member.get("middle_name") or "",
                    "last_name": member.get("last_name") or "",
                    "email": member.get("email") or "",
                    "phone": member.get("phone_number") or "",
                    "date_of_birth": dob_str,
                    "tybid": member.get("tybid") or "",
                    "handicap": member.get("handicap"),
                    "playing_hcp": member.get("playing_hcp"),
                }

            if member.get("membership_id"):
                membership_data = {
                    "membership_id": member.get("membership_id"),
                    "membership_number": member.get("membership_number") or "",
                    "plan_name": member.get("plan_name") or "",
                    "status": member.get("membership_status") or "",
                    "start_date": member.get("start_date"),
                    "end_date": member.get("end_date"),
                }
                account_memberships[account_id].append(membership_data)

        # Normalize empty_status_text
        if empty_status_text is not None:
            empty_status_text = empty_status_text.strip()
            if not empty_status_text:
                empty_status_text = None
        else:
            empty_status_text = "Unpaid"

        # Export data preparation
        export_data = []
        export_ids = []
        empty_value = "N/A" if use_na else ""

        for account_id, info in account_info.items():
            memberships = account_memberships.get(account_id, [])

            def get_sort_key(m):
                start = m.get("start_date")
                if start:
                    y = extract_year(start)
                    return y if y else 0
                return 0

            latest_membership = (
                sorted(memberships, key=get_sort_key, reverse=True)[0]
                if memberships
                else {}
            )

            plan_name = latest_membership.get("plan_name") or ""
            normalized_plan_name = normalize_plan_name(plan_name)

            row_data = {
                "title": info["title"],
                "first_name": info["first_name"],
                "middle_name": info["middle_name"],
                "last_name": info["last_name"],
                "email": info["email"],
                "phone": info["phone"],
                "date_of_birth": info["date_of_birth"],
                "tybid": info["tybid"],
                "membership_number": latest_membership.get("membership_number")
                or "",
                "membership_plan": normalized_plan_name,
                "exact": (
                    None
                    if info.get("handicap") == 0.0
                    else (
                        info.get("handicap")
                        if info.get("handicap") is not None
                        else None
                    )
                ),
                "playing": (
                    None
                    if info.get("playing_hcp") == 0.0
                    else (
                        info.get("playing_hcp")
                        if info.get("playing_hcp") is not None
                        else None
                    )
                ),
            }

            year_statuses = {}
            for year in year_range:
                status = get_status_for_year(
                    memberships, year, empty_status_text
                )
                if not status and not empty_status_text:
                    year_statuses[year] = empty_value
                else:
                    year_statuses[year] = status

            earliest_new_year = None
            for year in year_range:
                if year_statuses.get(year, "").lower() == "new":
                    earliest_new_year = year
                    break

            if earliest_new_year is not None:
                if format == "pdf":
                    for year in year_range:
                        if year <= earliest_new_year:
                            year_statuses[year] = "New"
                elif format == "excel":
                    for year in year_range:
                        if year < earliest_new_year:
                            year_statuses[year] = ""

            for year in year_range:
                row_data[f"status_{year}"] = year_statuses.get(
                    year,
                    (
                        empty_value
                        if not empty_status_text
                        else empty_status_text
                    ),
                )

            export_data.append(row_data)
            export_ids.append(str(account_id))

        # Family / corporate members sit right under their main member (/1, /2, ...).
        links = await self.db.select(
            "SELECT id, primary_account_id, tybid FROM accounts WHERE primary_account_id IS NOT NULL", ()
        )
        export_data = attach_linked_members(export_data, export_ids, links or [])

        # Field mapping and exclusion logic
        field_definitions = {
            "title": ("Title", 1),
            "first_name": ("First Name", 3),
            "last_name": ("Last Name", 2),
            "middle_name": ("Middle Name", 4),
            "email": ("Email", 5),
            "phone": ("Phone", 6),
            "date_of_birth": ("Date of Birth", 7),
            "tybid": ("TYB Number", 8),
            "membership_number": ("Membership No", 9),
            "membership_plan": ("Membership Plan", 10),
            "exact": ("Exact", 11),
            "playing": ("Playing", 12),
        }

        excluded_fields_set = set()
        if exclude_fields:
            field_mapping = {
                "title": "title",
                "first name": "first_name",
                "first_name": "first_name",
                "last name": "last_name",
                "last_name": "last_name",
                "middle name": "middle_name",
                "middle_name": "middle_name",
                "email": "email",
                "phone": "phone",
                "phone number": "phone",
                "phone_number": "phone",
                "date_of_birth": "date_of_birth",
                "date of birth": "date_of_birth",
                "dob": "date_of_birth",
                "dateofbirth": "date_of_birth",
                "tyb id": "tybid",
                "tybid": "tybid",
                "tyb_id": "tybid",
                "membership no": "membership_number",
                "membership_number": "membership_number",
                "membership_no": "membership_number",
                "membership plan": "membership_plan",
                "membership_plan": "membership_plan",
                "membership status": "membership_status",
                "membership_status": "membership_status",
                "exact": "exact",
                "playing handicap": "playing",
                "playing_hcp": "playing",
                "playing": "playing",
                "s/n": "sn",
                "s_n": "sn",
                "sn": "sn",
            }
            for field in exclude_fields:
                field_lower = field.lower().strip()
                if field_lower == "handicap":
                    excluded_fields_set.add("exact")
                    excluded_fields_set.add("playing")
                elif field_lower in field_mapping:
                    excluded_fields_set.add(field_mapping[field_lower])

        exclude_sn = "sn" in excluded_fields_set
        exclude_membership_status = "membership_status" in excluded_fields_set
        if not exclude_membership_status:
            year_order = 13  # Adjusted for email, phone, date_of_birth, and handicap fields
            for year in year_range:
                field_definitions[f"status_{year}"] = (str(year), year_order)
                year_order += 1
        else:
            for row in export_data:
                for year in year_range:
                    year_field = f"status_{year}"
                    if year_field in row:
                        del row[year_field]

        if excluded_fields_set:
            for row in export_data:
                for field in excluded_fields_set:
                    if field in row:
                        del row[field]

        available_fields = [
            (key, field_definitions[key][0], field_definitions[key][1])
            for key in sorted(
                field_definitions.keys(), key=lambda x: field_definitions[x][1]
            )
            if key not in excluded_fields_set
        ]

        # File generation
        format_extensions = {
            "pdf": "pdf",
            "excel": "xlsx",
            "csv": "csv",
            "json": "json",
        }
        file_extension = format_extensions.get(format, format)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        display_name = f"tyb-igcc_members_list_{timestamp}.{file_extension}"

        content_types = {
            "pdf": "application/pdf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "csv": "text/csv",
            "json": "application/json",
        }
        content_type = content_types.get(
            file_extension, "application/octet-stream"
        )

        with tempfile.NamedTemporaryFile(
            delete=False, suffix=f".{file_extension}"
        ) as tmp_file:
            tmp_path = tmp_file.name

        try:
            if format == "pdf":
                # CPU-heavy (~30 s for every member on production): run it in a
                # thread so the worker keeps answering uvicorn's health check,
                # which otherwise kills it mid-export (502).
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self._generate_pdf_legacy(
                    tmp_path,
                    title,
                    export_data,
                    available_fields,
                    year_range,
                    text_align,
                    empty_status_text,
                    use_na,
                    exclude_sn=exclude_sn,
                    ),
                )
            elif format == "excel":
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self._generate_excel_legacy(
                        tmp_path,
                        export_data,
                        available_fields,
                        year_range,
                        text_align,
                        empty_status_text,
                        use_na,
                        exclude_sn=exclude_sn,
                    ),
                )
            elif format == "csv":
                with open(tmp_path, "w", newline="") as f:
                    writer = csv.DictWriter(
                        f, fieldnames=[f[1] for f in available_fields]
                    )
                    writer.writeheader()
                    for row in export_data:
                        csv_row = {
                            f[1]: row.get(f[0], "") for f in available_fields
                        }
                        writer.writerow(csv_row)
            elif format == "json":
                with open(tmp_path, "w") as f:
                    json.dump(export_data, f, default=str)

            with open(tmp_path, "rb") as f:
                content = f.read()

            media_service.ensure_bucket_exists("membership")
            obj = media_service._generate_object_name(display_name)

            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: media_service.client.put_object(
                    "membership",
                    obj,
                    BytesIO(content),
                    len(content),
                    content_type=content_type,
                ),
            )

            # Same public URL rules as every other upload (scheme, /s3 proxy path).
            file_url = media_service._build_public_object_url("membership", obj)

            return {
                "file_url": file_url,
                "file_name": display_name,
                "format": format,
                "content_type": content_type,
                "file_size_bytes": len(content),
            }
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def _generate_pdf_legacy(
        self,
        path,
        title,
        export_data,
        available_fields,
        year_range,
        text_align,
        empty_status_text,
        use_na,
        exclude_sn: bool = False,
    ):
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate,
                                        Spacer, Table, TableStyle)

        styles = getSampleStyleSheet()
        alignment_map = {"left": 0, "center": 1, "right": 2}
        header_align = alignment_map.get(text_align, 1)

        # Pre-create styles for better performance
        title_style = ParagraphStyle(
            "Title",
            parent=styles["Heading1"],
            fontSize=24,
            textColor=colors.HexColor("#1a472a"),
            spaceAfter=30,
            alignment=1,
        )
        header_style = ParagraphStyle(
            "Header",
            parent=styles["Normal"],
            fontSize=6.5,
            leading=7.5,
            fontName="Helvetica-Bold",
            textColor=colors.white,
            alignment=header_align,
        )
        cell_style = ParagraphStyle(
            "Cell",
            parent=styles["Normal"],
            fontSize=5.75,
            leading=6.5,
            fontName="Helvetica",
            alignment=header_align,
        )
        empty_status_style = ParagraphStyle(
            "EmptyStatus",
            parent=cell_style,
            textColor=colors.red,
            alignment=header_align,
        )
        new_status_style = ParagraphStyle(
            "NewStatus",
            parent=cell_style,
            textColor=colors.green,
            alignment=header_align,
        )

        active_status_style = ParagraphStyle(
            "ActiveStatus",
            parent=cell_style,
            textColor=colors.HexColor("#15803d"),
            fontName="Helvetica-Bold",
            alignment=header_align,
        )
        id_style = ParagraphStyle(
            "MembershipId", parent=cell_style, fontName="Helvetica-Bold", alignment=header_align
        )
        # The Membership ID columns are printed in bold.
        id_fields = {"tybid", "membership_number"}

        # Pre-create common paragraph objects to avoid repeated object creation
        empty_val = "N/A" if use_na else ""
        empty_paragraph = Paragraph(empty_val, cell_style)
        empty_status_paragraph = Paragraph(empty_val, empty_status_style)

        # Separate fields into regular, handicap, and year status fields
        regular_fields = [
            f
            for f in available_fields
            if not f[0].startswith("status_")
            and f[0] not in ["exact", "playing"]
        ]
        handicap_fields = [
            f for f in available_fields if f[0] in ["exact", "playing"]
        ]
        year_fields = [
            f for f in available_fields if f[0].startswith("status_")
        ]

        # Construct headers
        h1_parts = []
        if not exclude_sn:
            h1_parts.append(Paragraph("S/N", header_style))
        
        h1_parts.extend([
            Paragraph(f[1], header_style) for f in regular_fields
        ])
        
        h2_parts = [Paragraph("", header_style)] * (
            (1 if not exclude_sn else 0) + len(regular_fields)
        )  # For S/N and regular fields

        if handicap_fields:
            h1_parts.append(Paragraph("Handicap", header_style))
            for _ in range(len(handicap_fields) - 1):
                h1_parts.append(Paragraph("", header_style))
            h2_parts.extend(
                [Paragraph(f[1], header_style) for f in handicap_fields]
            )

        if year_fields:
            h1_parts.append(
                Paragraph("Membership Payment Status", header_style)
            )
            for _ in range(len(year_fields) - 1):
                h1_parts.append(Paragraph("", header_style))
            h2_parts.extend(
                [Paragraph(f[1], header_style) for f in year_fields]
            )

        table_data = [h1_parts, h2_parts]

        # Calculate column widths
        width_map = {
            "title": 0.55,
            "first_name": 0.95,
            "last_name": 0.95,
            "middle_name": 0.9,
            "email": 1.35,
            "phone": 1.15,
            "date_of_birth": 0.95,
            "tybid": 0.85,
            "membership_number": 1.05,
            "membership_plan": 0.95,
            "exact": 0.65,
            "playing": 0.65,
        }
        col_widths = []
        if not exclude_sn:
            col_widths.append(0.35 * inch)
            
        col_widths.extend([
            width_map.get(f[0], 0.8) * inch for f in regular_fields
        ])
        if handicap_fields:
            col_widths.extend(
                [width_map.get(f[0], 0.5) * inch for f in handicap_fields]
            )
        if year_fields:
            col_widths.extend([0.5 * inch for _ in year_fields])

        required_width = sum(col_widths)
        layout = self._resolve_members_report_pdf_layout(
            required_width,
            has_status_columns=bool(year_fields),
            total_columns=len(col_widths),
        )
        col_widths = [w * layout["scale"] for w in col_widths]
        title_style.fontSize = layout["title_font_size"]
        header_style.fontSize = layout["header_font_size"]
        header_style.leading = layout["header_leading"]
        cell_style.fontSize = layout["cell_font_size"]
        cell_style.leading = layout["cell_leading"]

        # Optimized paragraph creation - avoid repeated string operations
        def get_paragraph(text, is_status=False):
            if text is None or text == "":
                return Paragraph(empty_val, cell_style)
            else:
                s = str(text).strip()
                if is_status:
                    s_lower = s.lower()
                    if s_lower == "new":
                        return Paragraph(s, new_status_style)
                    elif s_lower == "active":
                        return Paragraph(s, active_status_style)
                    elif s_lower not in ["paid", "new", "cancelled", ""]:
                        return Paragraph(s, empty_status_style)
                    else:
                        return Paragraph(s, cell_style)
                else:
                    return Paragraph(s, cell_style)

        # Build table data more efficiently
        for idx, row in enumerate(export_data, 1):
            line = []
            if not exclude_sn:
                line.append(get_paragraph(str(idx)))
            
            line.extend([
                Paragraph(str(row.get(f[0]) or "").strip() or empty_val, id_style)
                if f[0] in id_fields
                else get_paragraph(row.get(f[0], ""))
                for f in regular_fields
            ])
            line.extend(
                [get_paragraph(row.get(f[0], "")) for f in handicap_fields]
            )

            # Process year fields with optimized spanning preparation
            prev_new = False
            for f in year_fields:
                val = row.get(f[0], "")
                val_str = str(val).lower()
                if val_str == "new":
                    line.append(get_paragraph("" if prev_new else val, True))
                    prev_new = True
                else:
                    line.append(get_paragraph(val, True))
                    prev_new = False
            table_data.append(line)

        # Pre-build table style with batch operations
        ts_base = [
            ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#2d5016")),
            ("TEXTCOLOR", (0, 0), (-1, 1), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), layout["cell_font_size"]),
            ("LEADING", (0, 0), (-1, -1), layout["cell_leading"]),
            ("LEFTPADDING", (0, 0), (-1, -1), layout["padding"]),
            ("RIGHTPADDING", (0, 0), (-1, -1), layout["padding"]),
            ("TOPPADDING", (0, 0), (-1, -1), layout["padding"]),
            ("BOTTOMPADDING", (0, 0), (-1, -1), layout["padding"]),
            (
                "ROWBACKGROUNDS",
                (0, 2),
                (-1, -1),
                [colors.white, colors.HexColor("#f5f5f0")],
            ),
            ("ALIGN", (0, 0), (0, -1), "CENTER" if not exclude_sn else text_align.upper()),
        ]

        # Batch header spanning operations
        span_operations = []
        if not exclude_sn:
            span_operations.append(("SPAN", (0, 0), (0, 1)))  # S/N column
        
        current_col = 1 if not exclude_sn else 0
        # Add spans for regular fields
        for i in range(len(regular_fields)):
            span_operations.append(
                ("SPAN", (current_col + i, 0), (current_col + i, 1))
            )

        current_col += len(regular_fields)

        # Add handicap header span if needed
        if handicap_fields:
            handicap_start_col = current_col
            handicap_end_col = current_col + len(handicap_fields) - 1
            span_operations.append(
                ("SPAN", (handicap_start_col, 0), (handicap_end_col, 0))
            )
            current_col = handicap_end_col + 1

        if year_fields:
            status_start_col = current_col
            status_end_col = current_col + len(year_fields) - 1
            span_operations.append(("SPAN", (status_start_col, 0), (status_end_col, 0)))
            current_col = status_end_col + 1

            # Optimized "New" spanning - single pass through data
            year_field_start_idx_in_row = (
                (1 if not exclude_sn else 0) + len(regular_fields) + len(handicap_fields)
            )

            # Pre-calculate all spans in a single pass
            spans_to_add = []
            for r_idx, row_data in enumerate(export_data, 2):
                new_start_col_in_table = None
                for c_idx_in_year_fields, f in enumerate(year_fields):
                    val = str(row_data.get(f[0], "")).lower()
                    current_col_in_table = (
                        year_field_start_idx_in_row + c_idx_in_year_fields
                    )
                    if val == "new":
                        if new_start_col_in_table is None:
                            new_start_col_in_table = current_col_in_table
                    else:
                        if (
                            new_start_col_in_table is not None
                            and current_col_in_table - 1
                            > new_start_col_in_table
                        ):
                            spans_to_add.append(
                                (
                                    "SPAN",
                                    (new_start_col_in_table, r_idx),
                                    (current_col_in_table - 1, r_idx),
                                )
                            )
                        new_start_col_in_table = None

                # Handle case where "new" extends to end of row
                if (
                    new_start_col_in_table is not None
                    and year_field_start_idx_in_row + len(year_fields) - 1
                    > new_start_col_in_table
                ):
                    spans_to_add.append(
                        (
                            "SPAN",
                            (new_start_col_in_table, r_idx),
                            (
                                year_field_start_idx_in_row
                                + len(year_fields)
                                - 1,
                                r_idx,
                            ),
                        )
                    )

            # Add all spans at once
            span_operations.extend(spans_to_add)

        # One page of members per table (header on top, then a page break)
        # instead of one table of everyone: ReportLab lays a huge table out
        # slowly and in lots of memory, which crashed the 1 GB production box.
        header_rows, body_rows = table_data[:2], table_data[2:]
        header_spans = [op for op in span_operations if op[1][1] < 2]
        row_spans = [op for op in span_operations if op[1][1] >= 2]
        per_page = 48
        tables = []
        for start in range(0, max(len(body_rows), 1), per_page):
            shifted = [
                (op[0], (op[1][0], op[1][1] - start), (op[2][0], op[2][1] - start))
                for op in row_spans
                if start + 2 <= op[1][1] < start + 2 + per_page
            ]
            page = Table(header_rows + body_rows[start:start + per_page], colWidths=col_widths, repeatRows=2)
            page.setStyle(TableStyle(ts_base + header_spans + shifted))
            if tables:
                tables.append(PageBreak())
            tables.append(page)
        doc = SimpleDocTemplate(
            path,
            pagesize=layout["pagesize"],
            rightMargin=layout["right_margin"] * inch,
            leftMargin=layout["left_margin"] * inch,
            topMargin=layout["top_margin"] * inch,
            bottomMargin=layout["bottom_margin"] * inch,
        )
        story = [Paragraph(title, title_style), Spacer(1, 0.3 * inch), *tables]
        doc.build(story)

    def _generate_excel_legacy(
        self,
        path,
        export_data,
        available_fields,
        year_range,
        text_align,
        empty_status_text,
        use_na,
        exclude_sn: bool = False,
    ):
        import pandas as pd
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        regular_fields = [
            f
            for f in available_fields
            if not f[0].startswith("status_")
            and f[0] not in ["exact", "playing"]
        ]
        handicap_fields = [
            f for f in available_fields if f[0] in ["exact", "playing"]
        ]
        year_fields = [
            f for f in available_fields if f[0].startswith("status_")
        ]
        empty_val = "N/A" if use_na else ""

        wb = Workbook()
        ws = wb.active

        # Headers
        header_fill = PatternFill(
            start_color="2d5016", end_color="2d5016", fill_type="solid"
        )
        header_font = Font(bold=True, color="FFFFFF", size=10)
        center_align = Alignment(horizontal="center", vertical="center")
        custom_align = Alignment(horizontal=text_align, vertical="center")

        if year_fields or handicap_fields:
            col_idx = 1
            if not exclude_sn:
                ws.cell(1, col_idx, "S/N")
                ws.merge_cells(
                    start_row=1, start_column=1, end_row=2, end_column=1
                )
                col_idx += 1
 
            for f in regular_fields:
                ws.cell(1, col_idx, f[1])
                ws.merge_cells(
                    start_row=1,
                    start_column=col_idx,
                    end_row=2,
                    end_column=col_idx,
                )
                col_idx += 1

            if handicap_fields:
                ws.cell(1, col_idx, "Handicap")
                ws.merge_cells(
                    start_row=1,
                    start_column=col_idx,
                    end_row=1,
                    end_column=col_idx + len(handicap_fields) - 1,
                )
                for f in handicap_fields:
                    ws.cell(2, col_idx, f[1])
                    col_idx += 1

            if year_fields:
                ws.cell(1, col_idx, "Membership Payment Status")
                ws.merge_cells(
                    start_row=1,
                    start_column=col_idx,
                    end_row=1,
                    end_column=col_idx + len(year_fields) - 1,
                )
                for f in year_fields:
                    ws.cell(2, col_idx, f[1])
                    col_idx += 1

            for cell in ws[1]:
                cell.fill, cell.font, cell.alignment = (
                    header_fill,
                    header_font,
                    center_align,
                )
            for cell in ws[2]:
                cell.fill, cell.font, cell.alignment = (
                    header_fill,
                    header_font,
                    center_align,
                )
            data_start = 3
        else:
            col_idx = 1
            if not exclude_sn:
                ws.cell(1, col_idx, "S/N")
                col_idx += 1
            
            for i, f in enumerate(regular_fields, col_idx):
                ws.cell(1, i, f[1])
            for cell in ws[1]:
                cell.fill, cell.font, cell.alignment = (
                    header_fill,
                    header_font,
                    center_align,
                )
            data_start = 2

        # Data
        red_font = Font(color="FF0000")
        green_font = Font(color="00AA00")
        active_font = Font(color="15803D", bold=True)
        id_font = Font(bold=True)

        for r_idx, row in enumerate(export_data, data_start):
            col_idx = 1
            if not exclude_sn:
                ws.cell(r_idx, col_idx, r_idx - data_start + 1).alignment = center_align
                col_idx += 1
 
            for f in regular_fields:
                val = row.get(f[0], "")
                cell = ws.cell(r_idx, col_idx, val if val else empty_val)
                cell.alignment = custom_align
                if f[0] in ("tybid", "membership_number"):
                    cell.font = id_font
                col_idx += 1

            for f in handicap_fields:
                val = row.get(f[0], "")
                ws.cell(
                    r_idx, col_idx, val if val else empty_val
                ).alignment = custom_align
                col_idx += 1

            for f in year_fields:
                val = row.get(f[0], "")
                cell = ws.cell(
                    r_idx,
                    col_idx,
                    (
                        val
                        if val
                        else (empty_val if not empty_status_text else "")
                    ),
                )
                cell.alignment = custom_align
                val_lower = str(val).lower()
                if val_lower == "new":
                    cell.font = green_font
                elif val_lower == "active":
                    cell.font = active_font
                # Apply red color to any status NOT in the whitelist
                elif val_lower not in ["paid", "new", "cancelled", ""]:
                    cell.font = red_font
                col_idx += 1

        # Spanning for "New" in Excel
        if year_fields:
            year_start_col_idx = 2 + len(regular_fields) + len(handicap_fields)
            for r_idx in range(data_start, ws.max_row + 1):
                new_start_col = None
                for i in range(len(year_fields)):
                    current_col = year_start_col_idx + i
                    val = str(ws.cell(r_idx, current_col).value).lower()
                    if val == "new":
                        if new_start_col is None:
                            new_start_col = current_col
                    else:
                        if (
                            new_start_col is not None
                            and current_col - 1 > new_start_col
                        ):
                            ws.merge_cells(
                                start_row=r_idx,
                                start_column=new_start_col,
                                end_row=r_idx,
                                end_column=current_col - 1,
                            )
                        new_start_col = None
                if (
                    new_start_col is not None
                    and year_start_col_idx + len(year_fields) - 1
                    > new_start_col
                ):
                    ws.merge_cells(
                        start_row=r_idx,
                        start_column=new_start_col,
                        end_row=r_idx,
                        end_column=year_start_col_idx + len(year_fields) - 1,
                    )

        # Widths
        for col in range(1, ws.max_column + 1):
            max_len = 0
            column_letter = get_column_letter(col)

            # Header handling
            if year_fields or handicap_fields:
                # 2-row header structure
                val2 = ws.cell(2, col).value
                if val2:
                    # Sub-header present (e.g. "Exact", "2022") -> Use it, ignore Row 1 group header
                    max_len = max(max_len, len(str(val2)))
                else:
                    # No sub-header value -> likely vertically merged regular field -> Use Row 1
                    val1 = ws.cell(1, col).value
                    if val1:
                        max_len = max(max_len, len(str(val1)))

                current_start_row = 3
            else:
                # 1-row header
                val1 = ws.cell(1, col).value
                if val1:
                    max_len = max(max_len, len(str(val1)))
                current_start_row = 2

            # Data handling
            for row in range(current_start_row, ws.max_row + 1):
                cell = ws.cell(row, col)
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))

            # Ensure a sensible minimum width even if data is short
            width = min(max_len + 2, 50)
            if width < 10:
                width = 10  # Minimum reasonable width
            ws.column_dimensions[column_letter].width = width

        wb.save(path)

    async def sync_paystack_plan(
        self, plan_id: str, force: bool = False
    ) -> Dict[str, Any]:
        """Sync plan to Paystack."""
        plan = await self.get_data("membership_plans", filters={"id": plan_id})
        if isinstance(plan, dict) and "data" in plan:
            plan = plan["data"][0] if plan["data"] else None
        if not plan:
            raise Error("Not found", 404)
        # Naira: PaystackService.create_plan converts to kobo itself.
        amount = float(plan.get("recurring_fee") or plan.get("base_price"))
        res = await self.paystack.create_plan(
            name=plan["plan_name"], amount=amount, interval="annually"
        )
        code = res.get("plan_code") or res.get("code")
        await self.update_data(
            "membership_plans", plan_id, {"paystack_plan_code": code}
        )
        return {"plan_code": code}

    async def upload_membership_form(
        self, account_id: str, file, original_name: str
    ) -> Dict[str, Any]:
        """Upload membership form."""
        res = await media_service.save_upload(
            file=file,
            original_name=original_name,
            save_to_db=True,
            db=self.db,
            uploaded_by=account_id,
            bucket_name="membership",
        )
        await cache.set(
            f"membership:form:{account_id}", res["file_url"], expire=604800
        )
        return {"form_url": res["file_url"]}

    async def sync_all_plans_to_paystack(self) -> Dict[str, Any]:
        """Sync all active plans."""
        plans = await self.get_data(
            "membership_plans", filters={"is_active": True}
        )
        if isinstance(plans, dict) and "data" in plans:
            plans = plans["data"]
        for p in plans:
            await self.sync_paystack_plan(p["id"])
        return {"status": "success"}

    async def _infer_membership_plan_id(
        self,
        title: Optional[str],
        cached_plans: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ) -> Optional[str]:
        """Infer membership plan ID based on title field."""
        title_lower = str(title).strip().lower() if title else ""
        if "family" in title_lower:
            plans = (
                cached_plans.get("family")
                if cached_plans
                else (
                    await self.get_data(
                        "membership_plans",
                        filters={
                            "is_active": True,
                            "membership_type": "family",
                        },
                    )
                ).get("data", [])
            )
            return str(plans[0]["id"]) if plans else None

        normalized = title_lower.replace(".", "").strip()
        base = (
            normalized.split("(")[0].strip().split()[0].strip()
            if normalized
            else ""
        )
        plans = (
            cached_plans.get("individual")
            if cached_plans
            else (
                await self.get_data(
                    "membership_plans",
                    filters={
                        "is_active": True,
                        "membership_type": "individual",
                    },
                )
            ).get("data", [])
        )

        target = "female" if base in ["mrs", "miss"] else "male"
        for p in plans:
            name = p.get("plan_name", "").lower()
            if target in name and (target != "male" or "female" not in name):
                return str(p["id"])
        return None

    async def import_existing_members(
        self,
        members_data: List[Dict[str, Any]],
        update_existing: bool = True,
        default_plan_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Bulk import members and their history."""
        import uuid
        from src.utils.identifiers import (
            generate_membership_number_batch,
            generate_golfer_username_batch,
        )
        from .util import build_tybid_prefix

        results = {
            "total": len(members_data),
            "created": 0,
            "updated": 0,
            "errors": [],
            "created_memberships": 0,
            "updated_memberships": 0,
        }

        if not members_data:
            return results

        # Sort data by last name/surname to ensure sequential IDs (e.g. A001, A002)
        def get_sort_key(d):
            # Try common variations
            val = (d.get("last_name") or d.get("Last Name") or d.get("surname") or d.get("Surname") or "")
            return str(val).lower()
        
        members_data.sort(key=get_sort_key)

        plans = await self.repository.get_active_membership_plans()
        cached_plans = {
            "family": [p for p in plans if p["membership_type"] == "family"],
            "individual": [
                p for p in plans if p["membership_type"] == "individual"
            ],
        }

        # 1. Pre-fetch existing accounts to resolve duplicates
        emails = [d.get("email") for d in members_data if d.get("email")]
        tybids = [
            d.get("tybid") or d.get("tyb_id") or d.get("TYB Number")
            for d in members_data
            if d.get("tybid") or d.get("tyb_id") or d.get("TYB Number")
        ]
        
        existing_map = {} # Key: email or tybid -> Account Dict
        
        async with self.db.transaction() as conn:
            # Fetch by email
            if emails:
                res = await conn.fetch("SELECT * FROM accounts WHERE email = ANY($1)", emails)
                for r in res:
                    existing_map[r["email"]] = dict(r)
            
            # Fetch by TYBID
            if tybids:
                res = await conn.fetch("SELECT * FROM accounts WHERE tybid = ANY($1)", tybids)
                for r in res:
                    existing_map[r["tybid"]] = dict(r)

            # Rows with neither (the club list) match an existing member by
            # name, so uploading the same list again creates nobody. Each row
            # takes one account off its name's pool: two members with the same
            # name in the list match the two existing accounts, not one twice.
            name_pool: Dict[str, List[Dict[str, Any]]] = {}
            for r in await conn.fetch(
                "SELECT * FROM accounts WHERE tybid IS NOT NULL AND anonymized_at IS NULL ORDER BY tybid"
            ):
                name_pool.setdefault(member_name_key(r["first_name"], r["last_name"]), []).append(dict(r))
            matched_ids = {str(a["id"]) for a in existing_map.values()}

            # 2. Prepare batches
            new_accounts = []
            new_golfers = []
            account_updates = [] # Handicap updates mostly
            
            # Mappings to track which row corresponds to which account ID
            row_account_map = {} # idx -> account_id
            
            # Temporary list to hold data for ID generation
            pending_accounts_data = [] # List of dicts for ID generation
            
            for idx, data in enumerate(members_data):
                # Ensure names are not None/empty for DB constraints and ID generation
                f_name = (data.get("first_name") or "").strip()
                l_name = (data.get("last_name") or "").strip()
                m_name = (data.get("middle_name") or "").strip()
                
                # If all names are empty, skip this row
                if not f_name and not l_name and not m_name:
                    results["errors"].append({"row": idx+1, "error": "Member has no names provided"})
                    continue

                # Refine fallbacks to avoid generic placeholders like "Member"
                if not l_name:
                    if f_name:
                        if " " in f_name:
                            parts = f_name.split()
                            f_name = parts[0]
                            l_name = " ".join(parts[1:])
                        else:
                            l_name = f_name # Use first name as last name fallback
                    elif m_name:
                        l_name = m_name
                
                if not f_name:
                    if l_name: # Might have been set by fallback above
                        f_name = l_name
                    elif m_name:
                        f_name = m_name

                # Update data back to ensure batch generators and inserts use consistent names
                data["first_name"] = f_name
                data["last_name"] = l_name
                data["middle_name"] = m_name

                email = data.get("email")
                tybid = data.get("tybid") or data.get("tyb_id") or data.get("TYB Number")
                
                existing = existing_map.get(email) or existing_map.get(tybid)
                if not existing:
                    pool = name_pool.get(member_name_key(f_name, l_name)) or []
                    while pool and str(pool[0]["id"]) in matched_ids:
                        pool.pop(0)
                    if pool:
                        existing = pool.pop(0)
                if existing:
                    matched_ids.add(str(existing["id"]))

                if existing:
                    aid = existing["id"]
                    results["updated"] += 1
                    
                    # Store for membership processing
                    row_account_map[idx] = aid
                    
                    # Update TYBID if missing
                    if tybid and not existing.get("tybid"):
                        await self.update_data("accounts", aid, {"tybid": tybid})
                else:
                    # New Account
                    aid = str(uuid.uuid4())
                    row_account_map[idx] = aid
                    results["created"] += 1
                    
                    pending_accounts_data.append({
                        "idx": idx,
                        "data": data,
                        "id": aid
                    })


            # 3. Generate IDs for new accounts
            if pending_accounts_data:
                # Prepare lists for batch generators
                gen_input = []
                for item in pending_accounts_data:
                    d = item["data"]
                    gen_input.append({
                        "first_name": d.get("first_name"),
                        "last_name": d.get("last_name"),
                        "middle_name": d.get("middle_name"),
                    })
                
                existing_tybid_rows = await conn.fetch(
                    "SELECT tybid FROM accounts WHERE tybid IS NOT NULL"
                )
                used_tybids = set()
                max_by_prefix = {}
                for row in existing_tybid_rows:
                    value = row.get("tybid")
                    if not value:
                        continue
                    used_tybids.add(value)
                    prefix = "".join(ch for ch in value if ch.isalpha())[:1] or "X"
                    digits = "".join(ch for ch in value if ch.isdigit())
                    if digits:
                        num = int(digits)
                        if num > max_by_prefix.get(prefix, 0):
                            max_by_prefix[prefix] = num

                gen_usernames = await generate_golfer_username_batch(self.db, gen_input)
                
                # Assemble insert data
                for i, item in enumerate(pending_accounts_data):
                    idx = item["idx"]
                    data = item["data"]
                    aid = item["id"]
                    
                    provided_tybid = data.get("tybid") or data.get("tyb_id") or data.get("TYB Number")
                    if provided_tybid and provided_tybid not in used_tybids:
                        final_tybid = provided_tybid
                    else:
                        prefix = build_tybid_prefix(
                            data.get("last_name"),
                            data.get("first_name"),
                            data.get("middle_name"),
                        )
                        next_num = max_by_prefix.get(prefix, 0) + 1
                        final_tybid = f"{prefix}{next_num:03d}"
                        while final_tybid in used_tybids:
                            next_num += 1
                            final_tybid = f"{prefix}{next_num:03d}"
                        max_by_prefix[prefix] = next_num
                    used_tybids.add(final_tybid)
                    
                    # Parse date_of_birth safely
                    dob_raw = data.get("date_of_birth") or None
                    dob_val = None
                    if dob_raw:
                        try:
                            dob_val = to_date(dob_raw, "date_of_birth")
                        except Exception:
                            dob_val = None

                    new_accounts.append((
                        aid,
                        data.get("first_name"),
                        data.get("last_name"),
                        data.get("middle_name"),
                        data.get("email"),
                        data.get("phone") or None,
                        dob_val,
                        gen_usernames[i], # username
                        final_tybid,      # tybid
                        data.get("title"),
                        True,  # is_active
                        False, # is_verified
                        datetime.now(), # created_at
                        datetime.now(), # updated_at
                        "golfer" # account_type
                    ))
                    
                    # Prepare golfer record
                    handicap = data.get("exact")
                    playing = data.get("playing")
                    try:
                         h_val = float(handicap) if handicap is not None else 0.0
                    except: h_val = 0.0
                    try:
                         p_val = float(playing) if playing is not None else 0.0
                    except: p_val = 0.0

                    new_golfers.append((
                        str(uuid.uuid4()),
                        aid,
                        h_val, # handicap
                        p_val, # playing_hcp
                        datetime.now(),
                        datetime.now()
                    ))

            # 4. Insert New Accounts & Golfers
            if new_accounts:
                acct_query = """
                    INSERT INTO accounts (
                        id, first_name, last_name, middle_name, email, phone_number, date_of_birth,
                        username, tybid, title, is_active, is_verified, created_at, updated_at, account_type
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                """
                for account_row in new_accounts:
                    row = list(account_row)
                    inserted = False
                    for _ in range(5):
                        try:
                            async with conn.transaction():
                                await conn.execute(acct_query, *row)
                            inserted = True
                            break
                        except Exception as e:
                            if "accounts_tybid_key" not in str(e):
                                raise
                            prefix = "".join(ch for ch in (row[8] or "") if ch.isalpha())[:1] or "X"
                            regex = f"^{prefix}[0-9]+$"
                            max_seq = await conn.fetchval(
                                """
                                SELECT COALESCE(MAX(CAST(SUBSTRING(tybid FROM 2) AS INT)), 0)
                                FROM accounts
                                WHERE tybid ~ $1
                                """,
                                regex,
                            )
                            row[8] = f"{prefix}{int(max_seq) + 1:03d}"
                    if not inserted:
                        raise Error("Failed to generate unique TYB ID", 409)
                
            if new_golfers:
                golfer_query = """
                    INSERT INTO golfers (
                        id, account_id, handicap, playing_hcp, created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6)
                """
                await conn.executemany(golfer_query, new_golfers)

            # 5. Process Memberships
            # We need to scan all rows for membership years/status and create records
            new_memberships = []
            
            # Need a total count of memberships to generate
            # First pass: collect all membership requests
            membership_requests = {} # (account_id, plan_id, start_date, end_date) -> RequestDict
            
            current_year = datetime.now().year

            for idx, data in enumerate(members_data):
                aid = row_account_map.get(idx)
                if not aid:
                    continue # Skip membership if account was not created (likely due to name error)
                
                # Resolve plan
                title = get_value_by_variations(data, "title", "prefix")
                plan_id = (
                    data.get("membership_plan_id")
                    or await self._infer_membership_plan_id(title, cached_plans)
                    or default_plan_id
                )
                if not plan_id:
                    results["errors"].append({"row": idx+1, "error": "Plan not found"})
                    continue

                # Find years
                years_found = []
                for key, value in data.items():
                    if isinstance(key, int) and 2000 <= key <= 2100:
                        years_found.append((key, value))
                    elif isinstance(key, str) and key.isdigit() and 2000 <= int(key) <= 2100:
                        years_found.append((int(key), value))
                
                row_requests = []
                if not years_found:
                    # Current year fallback
                    start_date_raw = data.get("start_date")
                    c_year = extract_year(start_date_raw) or current_year
                    # Status normalization
                    status_raw = data.get("status")
                    # ... simple normalization ...
                    status_norm = str(status_raw).lower().strip() if status_raw else "active" # default to active?
                    if status_norm in ["nan", "none", "null", ""]: status_norm = None
                    elif status_norm in ["ok", "yes"]: status_norm = "active"
                    elif status_norm in ["debt", "no", "owing"]: status_norm = "unpaid"
                    
                    row_requests.append((c_year, status_norm))
                else:
                    for year, status_raw in years_found:
                         status_norm = str(status_raw).lower().strip()
                         if status_norm in ["nan", "none", "null", ""]: status_norm = None
                         elif status_norm in ["active", "ok", "yes"]: status_norm = "active"
                         elif status_norm in ["debt", "no", "owing"]: status_norm = "unpaid"
                         row_requests.append((year, status_norm))
                
                for yr, st in row_requests:
                    # Calculate dates
                    start_d = date(yr, 1, 1)
                    end_d = date(yr, 12, 31) # Simplify for bulk (assume 12 months)
                    
                    m_key = (str(aid), str(plan_id), start_d, end_d)
                    
                    # Deduplicate within the same import file
                    if m_key in membership_requests:
                        # If we have multiple entries for the same year, prioritize 'active'
                        if st == "active":
                             membership_requests[m_key]["status"] = "active"
                        continue

                    membership_requests[m_key] = {
                        "aid": aid,
                        "pid": plan_id,
                        "status": st,
                        "start": start_d,
                        "end": end_d,
                        "auto": False
                    }

            # 6. Check existing memberships to avoid duplicates
            insert_memberships = []
            update_memberships = [] # (status, updated_at, id)

            if membership_requests:
                # Fetch existing memberships for these accounts
                req_list = list(membership_requests.values())
                relevant_aids = list({r["aid"] for r in req_list})
                
                # We need to match on (account_id, membership_plan_id, start_date, end_date)
                m_query = """
                    SELECT id, account_id, membership_plan_id, start_date, end_date
                    FROM account_memberships 
                    WHERE account_id = ANY($1)
                """
                existing_m_rows = await conn.fetch(m_query, relevant_aids)
                
                # Map: (account_id, plan_id, start_date, end_date) -> id
                existing_m_map = {}
                for row in existing_m_rows:
                    # Ensure types match for key comparison
                    key = (str(row["account_id"]), str(row["membership_plan_id"]), row["start_date"], row["end_date"])
                    existing_m_map[key] = row["id"]
                
                # Determine Insert vs Update
                requests_to_insert = []
                
                for key, req in membership_requests.items():
                    if key in existing_m_map:
                         mid = existing_m_map[key]
                         update_memberships.append((req["status"], datetime.now(), mid))
                    else:
                         requests_to_insert.append(req)
                
                # Generate IDs for inserts
                if requests_to_insert:
                     gen_mem_nums = await generate_membership_number_batch(self.db, len(requests_to_insert))
                     for i, req in enumerate(requests_to_insert):
                         insert_memberships.append((
                            str(uuid.uuid4()),
                            req["aid"],
                            req["pid"],
                            req["status"],
                            req["start"],
                            req["end"],
                            req["auto"],
                            gen_mem_nums[i],
                            datetime.now(),
                            datetime.now()
                         ))

            if insert_memberships:
                mem_insert_query = """
                    INSERT INTO account_memberships (
                        id, account_id, membership_plan_id, status, start_date, end_date, 
                        auto_renewal, membership_number, created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                """
                await conn.executemany(mem_insert_query, insert_memberships)
                results["created_memberships"] += len(insert_memberships)

            if update_memberships:
                mem_update_query = """
                    UPDATE account_memberships 
                    SET status = $1, updated_at = $2 
                    WHERE id = $3
                """
                await conn.executemany(mem_update_query, update_memberships)
                results["updated_memberships"] += len(update_memberships)

        await self._push_dashboard_refresh()
        return results

    async def import_existing_members_from_excel(
        self,
        file,
        default_plan_id: Optional[str] = None,
        update_existing: bool = True,
    ) -> Dict[str, Any]:
        """Import members from Excel file."""
        from src.services.excel import ExcelService

        excel_service = ExcelService()
        data, stats = await excel_service.read_excel_file(file)
        return await self.import_existing_members(
            data, update_existing, default_plan_id
        )

    async def import_existing_members_from_pdf(
        self,
        file,
        default_plan_id: Optional[str] = None,
        update_existing: bool = True,
    ) -> Dict[str, Any]:
        """Import members from PDF file containing tabular data."""
        from src.services.excel import ExcelService

        data, stats = await ExcelService.read_pdf_file(file)
        return await self.import_existing_members(
            data, update_existing, default_plan_id
        )

    async def update_public_member_data(
        self, tyb_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Update member data from public endpoint with sanitization."""
        if "tyb_id" in payload:
            del payload["tyb_id"]

        unique_fields = ["email", "phone_number", "phoneNumber", "username"]
        for field in unique_fields:
            if field in payload and payload[field] == "":
                payload[field] = None

        field_mapping = {
            "firstName": "first_name",
            "lastName": "last_name",
            "middleName": "middle_name",
            "phoneNumber": "phone_number",
            "tybId": "tybid",
        }
        for camel, snake in field_mapping.items():
            if camel in payload:
                payload[snake] = payload.pop(camel)

        handicap_value = payload.pop("handicap", None)

        # Only plain profile fields; never role, status, credentials, email or
        # the TYBID itself.
        editable = {
            "first_name", "last_name", "middle_name", "title", "gender",
            "date_of_birth", "address", "phone_number",
        }
        payload = {k: v for k, v in payload.items() if k in editable}

        result = await self.update_data(
            "accounts", tyb_id, payload, record_field="tybid", returning=["id"]
        )

        if handicap_value is not None and handicap_value != "":
            try:
                handicap_float = float(handicap_value)
                account_id = (
                    result.get("id") if isinstance(result, dict) else None
                )
                if account_id:
                    golfer = await self.repository.get_golfer_details(
                        account_id
                    )
                    if golfer:
                        await self.update_data(
                            "golfers",
                            golfer["id"],
                            {"handicap": handicap_float},
                        )
                    else:
                        await self.create_data(
                            "golfers",
                            {
                                "account_id": account_id,
                                "handicap": handicap_float,
                            },
                        )
            except (TypeError, ValueError):
                pass
        return result

    async def _set_person_membership_number(
        self, account_id: str, number: str
    ) -> None:
        """Staff changing someone's permanent number: unique per person, and
        copied onto every one of their rows."""
        if not number:
            return
        taken = await self.db.select(
            "SELECT id FROM accounts WHERE membership_number = $1 AND id <> $2 LIMIT 1",
            (number, str(account_id)),
        )
        if taken:
            raise Error(
                f"Membership number {number} already belongs to another member", 409
            )
        await self.db.commit(
            "UPDATE accounts SET membership_number = $1, updated_at = CURRENT_TIMESTAMP WHERE id = $2",
            (number, str(account_id)),
        )
        await self.db.commit(
            "UPDATE account_memberships SET membership_number = $1, updated_at = CURRENT_TIMESTAMP WHERE account_id = $2",
            (number, str(account_id)),
        )

    async def _assert_no_active_overlap(
        self, account_id: str, start: Any, end: Any, exclude_id: Optional[str] = None
    ) -> None:
        from .period import overlapping_active_rows

        start_d, end_d = to_date(start, "start"), to_date(end, "end")
        if not start_d or not end_d:
            return
        rows = await self.db.select(
            """
            SELECT id, status, start_date, end_date FROM account_memberships
            WHERE account_id = $1 AND LOWER(COALESCE(status, '')) = 'active'
            """,
            (str(account_id),),
        )
        clashes = overlapping_active_rows(
            [dict(r) for r in rows or []], start_d, end_d, exclude_id=exclude_id
        )
        if clashes:
            c = clashes[0]
            raise Error(
                f"This member already has an active membership for "
                f"{c.get('start_date')} - {c.get('end_date')}; active periods cannot overlap.",
                409,
            )

    async def update_account_membership(
        self,
        membership_id: str,
        payload: Dict[str, Any],
        year: Optional[int] = None,
        *,
        edited_by_admin: bool = False,
    ) -> List[Dict[str, Any]]:
        """Process complex membership and account updates."""
        if "plan_id" in payload and "membership_plan_id" not in payload:
            payload["membership_plan_id"] = payload.pop("plan_id")

        # Dates the caller actually sent (the calendar-year defaults below
        # must not overwrite the real period of a row addressed by its id).
        caller_dates = {
            k for k in ("start_date", "end_date") if payload.get(k) is not None
        }

        if year is None:
            year = date.today().year

        if year:
            if "start_date" not in payload:
                payload["start_date"] = f"{year}-01-01"
            if "end_date" not in payload:
                payload["end_date"] = f"{year}-12-31"

        try:
            # First try to resolve as membership_id. get_data(filters={"id": ...})
            # raises a 404 itself when the id doesn't exist (via _verify_record),
            # so check existence with a non-raising lookup first -- otherwise the
            # "else, try as account_id" branch below is unreachable and this call
            # 404s for every account that doesn't already have a membership.
            is_existing_membership = await self.repository.record_exists(
                "account_memberships", membership_id
            )

            if is_existing_membership:
                row = await self.repository.get_data(
                    "account_memberships",
                    filters={"id": membership_id},
                    enrich=False,
                )
                # It's a membership_id
                account_id = row["account_id"]
                is_membership_id = True
            else:
                # Try to resolve as account_id
                is_existing_account = await self.repository.record_exists(
                    "accounts", membership_id
                )
                if not is_existing_account:
                    raise Error("Membership record or account not found", 404)

                # It's an account_id
                account_id = membership_id
                is_membership_id = False

            async with self.db.transaction():
                # Update Account
                if "account" in payload and isinstance(
                    payload["account"], dict
                ):
                    allowed_profile_fields = {
                        "first_name", "middle_name", "last_name", "title", "email", "phone_number",
                        "gender", "date_of_birth", "address", "profile_image_url", "handicap",
                    }
                    if edited_by_admin:
                        allowed_profile_fields.update({"is_active", "is_verified"})
                    else:
                        accounts = await self.db.select(
                            "SELECT account_type FROM accounts WHERE id = $1::uuid", (account_id,)
                        )
                        if not accounts or accounts[0]["account_type"] not in {"golfer", "guest"}:
                            raise Error("Only admins may edit staff accounts", 403)
                    acc_payload = {
                        key: value for key, value in payload["account"].items() if key in allowed_profile_fields
                    }
                    handicap_val = acc_payload.pop("handicap", None)

                    if "date_of_birth" in acc_payload:
                        acc_payload["date_of_birth"] = to_date(
                            acc_payload["date_of_birth"], "dob"
                        )

                    if acc_payload:
                        await self.update_data("accounts", account_id, acc_payload)

                    if handicap_val is not None and handicap_val != "":
                        h_float = float(handicap_val)
                        golfer = await self.repository.get_golfer_details(
                            account_id
                        )
                        # Staff-set handicap (this route is staff-only).
                        staff_hcp = {
                            "handicap": h_float,
                            "handicap_source": "staff",
                            "handicap_confirmed_at": datetime.now(timezone.utc),
                        }
                        if golfer:
                            await self.update_data(
                                "golfers",
                                golfer["id"],
                                staff_hcp,
                            )
                        else:
                            await self.create_data(
                                "golfers",
                                {"account_id": account_id, **staff_hcp},
                            )

                # Process Memberships
                updated_records = []

                # The membership number belongs to the person, not a row.
                if payload.get("membership_number"):
                    await self._set_person_membership_number(
                        account_id, str(payload["membership_number"]).strip()
                    )
                
                # Parse dates from payload
                start_date = to_date(payload.get("start_date"), "start") or date(year, 1, 1)
                end_date = to_date(payload.get("end_date"), "end") or date(year, 12, 31)
                membership_plan_id = payload.get("membership_plan_id")
                
                # Check for existing membership with same plan and date range
                existing_id = await self.repository.find_membership_history(
                    account_id, membership_plan_id, start_date, end_date
                )

                # The admin list passes the member's latest membership row id,
                # together with the year picked in the dialog. When that year
                # isn't the addressed row's year, the caller means "set this
                # other year", not "rewrite this row": otherwise marking e.g.
                # 2026 paid would overwrite the 2025 row and leave 2026 Unpaid.
                addressed_year = None
                if is_membership_id:
                    _row_start = to_date(row.get("start_date"), "start")
                    addressed_year = _row_start.year if _row_start else None
                year_mismatch = (
                    is_membership_id
                    and year is not None
                    and addressed_year is not None
                    and addressed_year != year
                )

                if not existing_id and is_membership_id and not year_mismatch:
                    # The caller addressed one specific membership row: update
                    # it in place. Falling through to "create new history"
                    # here made e.g. {"status": "active"} insert a second row
                    # for the same person (or 409 against the row itself).
                    existing_id = membership_id
                    for k in ("start_date", "end_date"):
                        if k not in caller_dates:
                            payload.pop(k, None)
                    start_date = to_date(row.get("start_date"), "start") or start_date
                    end_date = to_date(row.get("end_date"), "end") or end_date

                if existing_id:
                    # Update existing record
                    allowed_fields = [
                        "membership_plan_id",
                        "status",
                        "start_date",
                        "end_date",
                        "renewal_date",
                        "auto_renewal",
                        "form_url",
                        "payment_id",
                        "paystack_subscription_code",
                    ]
                    m_update = {
                        k: v for k, v in payload.items() if k in allowed_fields
                    }
                    for k in ["start_date", "end_date", "renewal_date"]:
                        if k in m_update:
                            m_update[k] = to_date(m_update[k], k)
                    if str(m_update.get("status") or "").lower() == "active":
                        await self._assert_no_active_overlap(
                            account_id,
                            m_update.get("start_date") or start_date,
                            m_update.get("end_date") or end_date,
                            exclude_id=existing_id,
                        )

                    res = await self.update_data(
                        "account_memberships", existing_id, m_update
                    )
                    updated_records.append(res)
                else:
                    # Check if there are any existing records for this year
                    existing_records = (
                        await self.repository.get_memberships_by_year(
                            account_id, year, "account_memberships"
                        )
                    )

                    if existing_records and (not is_membership_id or year_mismatch):
                        # Update existing records for this year
                        allowed_fields = [
                            "membership_plan_id",
                            "status",
                            "start_date",
                            "end_date",
                            "renewal_date",
                            "auto_renewal",
                            "form_url",
                            "payment_id",
                            "paystack_subscription_code",
                        ]
                        # Re-targeting a different year by row id: change only
                        # status/plan, keep each found row's own period.
                        if year_mismatch:
                            for k in ("start_date", "end_date"):
                                if k not in caller_dates:
                                    payload.pop(k, None)
                        m_update = {
                            k: v for k, v in payload.items() if k in allowed_fields
                        }
                        for k in ["start_date", "end_date", "renewal_date"]:
                            if k in m_update:
                                m_update[k] = to_date(m_update[k], k)

                        for rec in existing_records:
                            res = await self.update_data(
                                "account_memberships", rec["id"], m_update
                            )
                            updated_records.append(res)
                    else:
                        # Create new history
                        if not membership_plan_id:
                            curr = await self.repository.get_data(
                                "account_memberships",
                                filters={"account_id": account_id},
                                enrich=False,
                            )
                            if isinstance(curr, dict) and curr.get("data"):
                                membership_plan_id = curr["data"][0]["membership_plan_id"]

                        if not membership_plan_id:
                            raise Error("membership_plan_id is required", 400)

                        m_num = await self._adopt_or_issue_membership_number(
                            account_id, payload.get("membership_number")
                        )
                        if str(payload.get("status", "active")).lower() == "active":
                            await self._assert_no_active_overlap(
                                account_id, start_date, end_date
                            )

                        h_rec = {
                            "account_id": account_id,
                            "membership_plan_id": membership_plan_id,
                            "membership_number": m_num,
                            "status": payload.get("status", "active"),
                            "start_date": start_date,
                            "end_date": end_date,
                            "form_url": payload.get("form_url"),
                            "payment_id": payload.get("payment_id"),
                            "updated_at": datetime.now(),
                        }
                        res = await self.create_data("account_memberships", h_rec)
                        updated_records.append(res)

                return updated_records

        except Exception as e:
            if isinstance(e, Error):
                raise e
            raise Error(f"Failed to update membership: {e}", 500)

    async def delete_account_membership_history(
        self, membership_id: str, years: List[int]
    ) -> Dict[str, Any]:
        """Delete membership records for specified years."""
        row = await self.repository.get_data(
            "account_memberships",
            filters={"id": membership_id},
            enrich=False,
        )
        if not row:
            raise Error("Membership record not found", 404)

        account_id = row["account_id"]
        deleted_years, skipped_years = [], []

        # History is the past years; deleting every year would end the membership.
        remaining = await self.db.select(
            "SELECT 1 FROM account_memberships WHERE account_id = $1 "
            "AND NOT (EXTRACT(YEAR FROM start_date)::int = ANY($2::int[])) LIMIT 1",
            (account_id, list(years)),
        )
        if not remaining:
            raise Error(
                "That would delete every year, which removes the membership itself. "
                "Keep at least one year, or use Remove membership on their account page.",
                400,
            )

        async with self.db.transaction():
            for year in years:
                deleted = await self.repository.delete_memberships_by_year(
                    account_id, year
                )
                if deleted > 0:
                    deleted_years.append(year)
                else:
                    skipped_years.append(year)

        return {
            "accountId": account_id,
            "deletedYears": deleted_years,
            "skippedYears": skipped_years,
            "totalDeleted": len(deleted_years),
        }

    async def extract_handicaps(self, file: Any) -> Dict[str, Any]:
        """
        Process PDF file to extract handicaps and update accounts.
        """
        file_content = await file.read()
        records = pdf_service.extract_handicap_table(file_content)

        results = {
            "total_records": len(records),
            "processed": 0,
            "updated": 0,
            "not_found_count": 0,
            "not_found": [],
            "fallback_matches": [],
            "errors": [],
        }

        logger.info(
            f"PDF Processing started: Found {len(records)} valid records"
        )

        for idx, row in enumerate(records):
            results["processed"] += 1
            try:
                raw_name = row.get("NAME", "").strip()
                if not raw_name:
                    continue

                # Normalize name: Split concatenated initials
                normalized_name = self._normalize_search_name(raw_name)

                # Use search logic to find member
                members_resp = await self.repository.search_members(
                    normalized_name, page=1, page_size=5
                )
                members = members_resp.get("members", [])

                member = members[0] if members else None
                fallback_used = False

                if not member:
                    # Fallback logic: Try searching by individual name parts
                    # We look for parts that aren't just initials or too short
                    name_parts = [
                        p.strip() for p in normalized_name.split() if p.strip()
                    ]
                    for part in name_parts:
                        if is_initial_only(part) or len(part) < 2:
                            continue

                        part_resp = await self.repository.search_members(
                            part, page=1, page_size=2
                        )
                        part_members = part_resp.get("members", [])

                        # Only accept if EXACTLY one member is found for this part
                        if len(part_members) == 1:
                            member = part_members[0]
                            fallback_used = True
                            break

                if not member:
                    results["not_found"].append(raw_name)
                    results["not_found_count"] += 1
                    logger.warning(
                        f"Row {idx+1}: No match found for '{raw_name}' (normalized: {normalized_name})"
                    )
                    continue

                if fallback_used:
                    results["fallback_matches"].append(
                        {
                            "raw_name": raw_name,
                            "matched_part": part,
                            "found_member": f"{member.get('first_name')} {member.get('last_name')}",
                        }
                    )
                    logger.info(
                        f"Row {idx+1}: Fallback match for '{raw_name}' matched unique part '{part}' -> '{member.get('first_name')} {member.get('last_name')}'"
                    )

                account_id = member.get("account_id")

                # Extract handicap values using variation matching to handle different PDF header names
                handicap_str = get_value_by_variations(
                    row,
                    "EXACT",
                    "EXACT HCP",
                    "HANDICAP",
                    "EXACT HANDICAP",
                    "HCP",
                )
                playing_hcp_str = get_value_by_variations(
                    row, "PLAYING", "PLAYING HCP", "PHCP", "PLAYING HANDICAP"
                )

                handicap = self._parse_decimal(
                    handicap_str if handicap_str else "0"
                )
                playing_hcp = self._parse_decimal(
                    playing_hcp_str if playing_hcp_str else "0"
                )

                # Check if golfer record exists
                golfer = await self.repository.get_golfer_details(account_id)

                if golfer:
                    # Update existing golfer record
                    await self.db.commit(
                        "UPDATE golfers SET handicap = $1, playing_hcp = $2, updated_at = NOW() WHERE account_id = $3",
                        (handicap, playing_hcp, account_id),
                    )
                    action = "Updated"
                else:
                    # Create new golfer record
                    await self.db.commit(
                        "INSERT INTO golfers (account_id, handicap, playing_hcp, created_at, updated_at) VALUES ($1, $2, $3, NOW(), NOW())",
                        (account_id, handicap, playing_hcp),
                    )
                    action = "Created Golfer & Updated"

                results["updated"] += 1
                logger.info(
                    f"Row {idx+1}: Processed '{raw_name}' -> {action} {member.get('first_name')} {member.get('last_name')} (HCP: {handicap}, PHCP: {playing_hcp})"
                )

            except Exception as e:
                logger.error(
                    f"Row {idx+1}: Error processing '{row.get('NAME')}': {e}"
                )
                results["errors"].append(
                    {"row": idx + 1, "name": row.get("NAME"), "error": str(e)}
                )

        await self._push_dashboard_refresh(["memberships", "overview"])

        # Final check: Get summary of members still with 0.0 handicap
        zero_res = await self.db.select(
            """
            SELECT a.first_name, a.last_name, a.tybid, COALESCE(g.handicap, 0.0) as handicap
            FROM accounts a
            LEFT JOIN golfers g ON a.id = g.account_id
            WHERE (g.handicap IS NULL OR g.handicap = 0.0)
            AND a.account_type = 'golfer'
            AND a.is_active = true
            ORDER BY a.last_name ASC
        """
        )
        results["zero_handicap_members"] = [
            f"{r['first_name']} {r['last_name']}" for r in zero_res
        ]
        results["zero_handicap_count"] = len(zero_res)

        return results

    def _normalize_search_name(self, name: str) -> str:
        """
        Splits concatenated initials in name.
        Example: BF AJAYI -> B F AJAYI, AA JEKENNU -> A A JEKENNU
        """
        parts = name.split()
        normalized_parts = []
        for part in parts:
            # If part is all uppercase and looks like 2-letter initials (e.g., "BF" or "AA")
            if part.isupper() and len(part) == 2:
                if part.isalpha():
                    normalized_parts.append(" ".join(list(part)))
                else:
                    normalized_parts.append(part)
            else:
                normalized_parts.append(part)

        return " ".join(normalized_parts)

    def _parse_decimal(self, value: str) -> float:
        """Helper to parse decimal strings from PDF."""
        try:
            clean_val = "".join(c for c in value if c.isdigit() or c == ".")
            return float(clean_val) if clean_val else 0.0
        except:
            return 0.0
