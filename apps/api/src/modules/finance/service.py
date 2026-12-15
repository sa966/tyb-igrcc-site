"""
Financial report: cash received, revenue earned, wallet movement, tee times,
memberships, tournaments, settlement and the full ledgers for a range of club
days (Africa/Lagos).

Definitions used throughout:
- Collected payment: one whose money was taken (completed / success / paid),
  including ones later refunded to a wallet (the money still came in).
- Channel: paystack, manual (cash / transfer recorded by staff), wallet (paid from a TYB wallet), wallet_credit (staff added wallet
  credit; no money taken through the system).
- Cash received: collected payments by paystack and manual.
App Store payments aren't used by the club and are left out.
- Revenue earned: collected payments for goods and services (everything but
  wallet top-ups), whichever channel paid them, wallet included, less refunds.
  Wallet top-ups are money held for members until they spend it.
Payments are dated by when they were paid (paid_at, else created_at); wallet
movements by when they happened; tee times by the day of play.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence

from decouple import config
from oguild.response import Error

from src.core.manager import BaseManager

TZ = config("CLUB_TIMEZONE", default="Africa/Lagos")
COLLECTED = ("completed", "success", "successful", "paid", "refunded", "partially_refunded", "refund_pending")
UNCONFIRMED = ("pending", "processing", "ongoing")
CHANNELS = ("paystack", "manual", "wallet", "wallet_credit")
# Joining fees and yearly subscriptions are both membership money in the reports.
MEMBERSHIP_TYPE_CODES = ("membership", "annual_subscription")
CASH_CHANNELS = ("paystack", "manual")
CHANNEL_LABELS = {
    "paystack": "Paystack",
    "manual": "Cash / transfer (recorded by staff)",
    "wallet": "TYB wallet",
    "wallet_credit": "Wallet credit by staff",
}
MAX_DAYS = 366
ALL_TIME_MAX_DAYS = 3660

# One row per payment with the fields every section needs.
PAYMENTS_SQL = f"""
SELECT p.id, p.reference, p.amount, LOWER(COALESCE(p.status, '')) AS status, p.method,
       COALESCE(pt.code, p.metadata->>'payment_type', 'unknown') AS type_code,
       COALESCE(pt.name, INITCAP(REPLACE(COALESCE(p.metadata->>'payment_type', 'Unknown'), '_', ' '))) AS type_name,
       COALESCE(p.paid_at, p.created_at) AS paid_ts,
       (COALESCE(p.paid_at, p.created_at) AT TIME ZONE '{TZ}')::date AS day,
       CASE
           WHEN LOWER(g.name) = 'paystack' THEN 'paystack'
           WHEN LOWER(g.name) = 'wallet' AND LOWER(COALESCE(p.method, '')) = 'wallet' THEN 'wallet'
           WHEN LOWER(g.name) = 'wallet' THEN 'wallet_credit'
           ELSE 'manual'
       END AS channel,
       p.gateway_response->>'channel' AS card_channel,
       CASE WHEN COALESCE(p.gateway_response->>'fees', '') ~ '^[0-9]+$'
            THEN ROUND((p.gateway_response->>'fees')::numeric / 100, 2) END AS fee,
       CASE WHEN COALESCE(p.gateway_response->>'amount', '') ~ '^[0-9]+$'
            THEN ROUND((p.gateway_response->>'amount')::numeric / 100, 2) END AS charged,
       p.metadata->>'account_id' AS account_id,
       p.metadata->>'entry_mode' AS entry_mode,
       p.metadata->>'fee_kind' AS fee_kind,
       -- When one member pays another's annual subscription the payment carries
       -- the beneficiary and payer, not account_id (see membership.pay_for_member).
       (COALESCE(p.metadata->>'paid_for_other', '') IN ('true', 'True', '1')) AS paid_for_other,
       p.metadata->>'beneficiary_account_id' AS beneficiary_account_id,
       p.metadata->>'payer_account_id' AS payer_account_id,
       mh.account_id AS member_account_id,
       a.title, a.first_name, a.last_name, a.membership_number,
       b.title AS b_title, b.first_name AS b_first_name, b.last_name AS b_last_name,
       b.membership_number AS b_membership_number,
       pyr.title AS pyr_title, pyr.first_name AS pyr_first_name, pyr.last_name AS pyr_last_name,
       pyr.membership_number AS pyr_membership_number,
       mem.title AS mem_title, mem.first_name AS mem_first_name, mem.last_name AS mem_last_name,
       mem.membership_number AS mem_membership_number
FROM payments p
LEFT JOIN payment_gateways g ON g.id = p.gateway_id
LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
LEFT JOIN accounts a ON a.id::text = p.metadata->>'account_id'
LEFT JOIN accounts b ON b.id::text = p.metadata->>'beneficiary_account_id'
LEFT JOIN accounts pyr ON pyr.id::text = p.metadata->>'payer_account_id'
-- The member actually credited by this payment, from the membership row it
-- booked (reliable even when metadata's beneficiary id is stale/missing).
LEFT JOIN LATERAL (
    SELECT am.account_id FROM account_memberships am
    WHERE am.payment_id = p.id ORDER BY am.created_at LIMIT 1
) mh ON true
LEFT JOIN accounts mem ON mem.id = mh.account_id
WHERE (COALESCE(p.paid_at, p.created_at) AT TIME ZONE '{TZ}')::date BETWEEN $1 AND $2
  AND LOWER(COALESCE(g.name, '')) <> 'apple_iap'
"""


def _d(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def paystack_fee(amount: Decimal) -> Decimal:
    """Paystack's local card fee: 1.5%, plus NGN 100 from NGN 2,500, capped at NGN 2,000."""
    fee = amount * Decimal("0.015") + (Decimal("100") if amount >= 2500 else Decimal("0"))
    return min(fee, Decimal("2000")).quantize(Decimal("0.01"))


def _name(row: Dict[str, Any]) -> str:
    return " ".join(str(p) for p in (row.get("title"), row.get("first_name"), row.get("last_name")) if p) or ""


def _name_at(row: Dict[str, Any], prefix: str) -> str:
    """Name from prefixed columns (e.g. the beneficiary 'b_' or payer 'pyr_' join)."""
    return " ".join(
        str(row.get(prefix + k)) for k in ("title", "first_name", "last_name") if row.get(prefix + k)
    )


def parse_filters(options: Dict[str, Any]) -> Dict[str, Any]:
    """start/end (YYYY-MM-DD, required), types (codes), channels, account (payment account id)."""
    try:
        start = date.fromisoformat(str(options.get("start") or "")[:10])
        end = date.fromisoformat(str(options.get("end") or "")[:10])
    except ValueError:
        raise Error("Choose a start and end date", 400)
    if end < start:
        raise Error("The end date is before the start date", 400)
    if (end - start).days + 1 > (ALL_TIME_MAX_DAYS if options.get("all_time") else MAX_DAYS):
        raise Error(f"Choose a range of {MAX_DAYS} days or fewer", 400)

    def as_list(value: Any) -> List[str]:
        if not value:
            return []
        items = value if isinstance(value, (list, tuple)) else str(value).split(",")
        return [str(i).strip() for i in items if str(i).strip()]

    channels = as_list(options.get("channels"))
    unknown = [c for c in channels if c not in CHANNELS]
    if unknown:
        raise Error(f"Unknown channel: {', '.join(unknown)}", 400)
    return {
        "start": start,
        "end": end,
        "types": as_list(options.get("types")),
        "channels": channels,
        "account": str(options.get("account") or "").strip() or None,
        "q": str(options.get("q") or "").strip()[:100] or None,
    }


def matches(q: Optional[str], *fields: Any, amount: Any = None) -> bool:
    """Search: any text field contains it (case-insensitive), or the amount
    equals / contains the number typed (commas, ₦ and spaces ignored)."""
    if not q:
        return True
    needle = q.lower()
    if any(needle in str(f or "").lower() for f in fields):
        return True
    digits = "".join(ch for ch in q if ch.isdigit() or ch == ".")
    if digits and amount is not None:
        try:
            value = Decimal(str(amount))
            return value == Decimal(digits) or digits.split(".")[0] in str(int(abs(value)))
        except Exception:
            return False
    return False


async def resolve_all_time(db, options: Dict[str, Any]) -> Dict[str, Any]:
    """start=all: from the club day of the first payment or wallet movement."""
    if str(options.get("start") or "").lower() != "all":
        return options
    rows = await db.select(
        f"""
        SELECT LEAST(
          (SELECT MIN((COALESCE(paid_at, created_at) AT TIME ZONE '{TZ}')::date) FROM payments),
          (SELECT MIN((created_at AT TIME ZONE '{TZ}')::date) FROM wallet_transactions)) AS first_day
        """,
        (),
    )
    first = rows[0]["first_day"] if rows and rows[0]["first_day"] else date.today()
    return {**options, "start": first.isoformat(), "all_time": True}


class FinanceReport(BaseManager):
    async def build(self, options: Dict[str, Any]) -> Dict[str, Any]:
        options = await resolve_all_time(self.db, options)
        f = parse_filters(options)
        start, end = f["start"], f["end"]
        payments = [dict(r) for r in await self.db.select(PAYMENTS_SQL + " ORDER BY paid_ts", (start, end)) or []]
        allocations = await self._allocations([p["id"] for p in payments])
        if f["account"]:
            payments = [p for p in payments if any(a["payment_account_id"] == f["account"] for a in allocations.get(str(p["id"]), []))]
        if f["types"]:
            payments = [p for p in payments if p["type_code"] in f["types"]]
        if f["channels"]:
            payments = [p for p in payments if p["channel"] in f["channels"]]
        if f["q"]:
            payments = [p for p in payments if matches(f["q"], p["reference"], _name(p), p.get("membership_number"),
                                                      p["type_name"], p["status"], CHANNEL_LABELS[p["channel"]], amount=p["amount"])]
        filtered = f["types"] or f["channels"] or f["account"] or f["q"]
        refunds = await self._refunds(start, end, {str(p["id"]) for p in payments} if filtered else None)
        collected = [p for p in payments if p["status"] in COLLECTED]

        report = {
            "filters": {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "types": f["types"],
                "channels": f["channels"],
                "account": f["account"],
                "account_name": await self._account_name(f["account"]),
                "q": f["q"],
            },
            "summary": self._summary(collected, refunds),
            "by_type": self._by_type(collected, refunds),
            "by_channel": self._by_channel(collected),
            "daily": self._daily(start, end, collected, refunds),
            "settlement": self._settlement(collected, allocations),
            "received_by_purpose": self._received_by_purpose(collected),
            "memberships": await self._memberships(collected),
            "tournaments": await self._tournaments(collected),
            "tee_times": await self._tee_times(start, end, collected),
            "wallet": await self._wallet(start, end),
            "outstanding": self._outstanding(payments),
            "payments": [self._ledger_row(p, refunds) for p in payments],
        }
        report["split_accounts"], report["payout_list"], report["split_accounts_error"] = await self._split_accounts(
            start, end, report["settlement"])
        ledger = await self._wallet_ledger(start, end)
        if f["q"]:
            ledger = [r for r in ledger if matches(f["q"], r["member"], r["membership_number"], r["movement"],
                                                   r["reference"], r["notes"], amount=r["amount"])]
        report["wallet_ledger"] = ledger
        return report

    async def _allocations(self, payment_ids: Sequence[Any]) -> Dict[str, List[Dict[str, Any]]]:
        if not payment_ids:
            return {}
        rows = await self.db.select(
            """
            SELECT a.payment_id, a.payment_account_id, a.allocation_amount, a.allocation_percentage, a.is_primary, pa.account_name
            FROM payment_account_allocations a JOIN payment_accounts pa ON pa.id = a.payment_account_id
            WHERE a.payment_id = ANY($1::uuid[])
            """,
            ([str(i) for i in payment_ids],),
        )
        out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows or []:
            out[str(r["payment_id"])].append({**dict(r), "payment_account_id": str(r["payment_account_id"])})
        return out

    async def _account_name(self, account_id: Optional[str]) -> Optional[str]:
        if not account_id:
            return None
        rows = await self.db.select("SELECT account_name FROM payment_accounts WHERE id::text = $1", (account_id,))
        return rows[0]["account_name"] if rows else None

    async def _refunds(self, start: date, end: date, only_payments: Optional[set]) -> List[Dict[str, Any]]:
        """Refunds credited to wallets in the period, with the payment refunded
        (a refund with no payment reverses a spend never recorded as revenue)."""
        rows = await self.db.select(
            f"""
            SELECT wt.amount, wt.payment_id, (wt.created_at AT TIME ZONE '{TZ}')::date AS day,
                   COALESCE(pt.code, p.metadata->>'payment_type', 'unknown') AS type_code,
                   p.metadata->>'fee_kind' AS fee_kind
            FROM wallet_transactions wt
            LEFT JOIN payments p ON p.id = wt.payment_id
            LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
            WHERE wt.type = 'refund' AND wt.payment_id IS NOT NULL
              AND (wt.created_at AT TIME ZONE '{TZ}')::date BETWEEN $1 AND $2
            """,
            (start, end),
        )
        out = [dict(r) for r in rows or []]
        if only_payments is not None:
            out = [r for r in out if r["payment_id"] and str(r["payment_id"]) in only_payments]
        return out

    @staticmethod
    def _summary(collected: List[Dict[str, Any]], refunds: List[Dict[str, Any]]) -> Dict[str, Any]:
        cash = defaultdict(Decimal)
        for p in collected:
            if p["channel"] in CASH_CHANNELS:
                cash[p["channel"]] += _d(p["amount"])
        cash_total = sum(cash.values(), Decimal("0"))
        topups_cash = sum((_d(p["amount"]) for p in collected if p["channel"] in CASH_CHANNELS and p["type_code"] == "wallet_topup"), Decimal("0"))
        sales = [p for p in collected if p["type_code"] != "wallet_topup" and p["channel"] != "wallet_credit"]
        gross = sum((_d(p["amount"]) for p in sales), Decimal("0"))
        from_wallet = sum((_d(p["amount"]) for p in sales if p["channel"] == "wallet"), Decimal("0"))
        refunded = sum((_d(r["amount"]) for r in refunds if r["type_code"] != "wallet_topup"), Decimal("0"))
        fees = sum((_d(p["fee"]) for p in collected if p["fee"] is not None), Decimal("0"))
        # When the Paystack account passes charges to customers, Paystack charges
        # price + fee: the club still receives the full price.
        paystack_rows = [p for p in collected if p["channel"] == "paystack"]
        charged = sum((_d(p.get("charged") if p.get("charged") is not None else p["amount"]) for p in paystack_rows), Decimal("0"))
        fees_by_customers = min(fees, sum((max(Decimal("0"), _d(p.get("charged")) - _d(p["amount"]))
                                           for p in paystack_rows if p.get("charged") is not None), Decimal("0")))
        fees_by_club = fees - fees_by_customers
        staff_credit = sum((_d(p["amount"]) for p in collected if p["channel"] == "wallet_credit"), Decimal("0"))
        return {
            "cash_by_channel": [[CHANNEL_LABELS[c], cash.get(c, Decimal("0"))] for c in CASH_CHANNELS],
            "cash_total": cash_total,
            "cash_into_wallets": topups_cash,
            "cash_for_sales": cash_total - topups_cash,
            "paid_from_wallets": from_wallet,
            "revenue_gross": gross,
            "refunds": refunded,
            "revenue_net": gross - refunded,
            "paystack_fees": fees,
            "paystack_charged": charged,
            "fees_paid_by_customers": fees_by_customers,
            "fees_paid_by_club": fees_by_club,
            "net_cash_after_fees": cash_total - fees_by_club,
            "staff_wallet_credits": staff_credit,
            "payments_count": len(collected),
        }

    @staticmethod
    def _by_type(collected: List[Dict[str, Any]], refunds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: Dict[str, Dict[str, Any]] = {}
        for p in collected:
            if p["channel"] == "wallet_credit":
                continue
            r = rows.setdefault(p["type_code"], {"type": p["type_name"], "code": p["type_code"], "count": 0, "gross": Decimal("0"),
                                                 "by_channel": defaultdict(Decimal), "refunds": Decimal("0")})
            r["count"] += 1
            r["gross"] += _d(p["amount"])
            r["by_channel"][p["channel"]] += _d(p["amount"])
        for ref in refunds:
            if ref["type_code"] in rows:
                rows[ref["type_code"]]["refunds"] += _d(ref["amount"])
        out = []
        for r in sorted(rows.values(), key=lambda r: -r["gross"]):
            out.append({**r, "by_channel": dict(r["by_channel"]), "net": r["gross"] - r["refunds"],
                        "average": (r["gross"] / r["count"]).quantize(Decimal("0.01")) if r["count"] else Decimal("0")})
        return out

    @staticmethod
    def _by_channel(collected: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: Dict[str, Dict[str, Any]] = {}
        for p in collected:
            key = p["channel"]
            if key == "paystack" and p.get("card_channel"):
                key = f"paystack:{p['card_channel']}"
            label = CHANNEL_LABELS[p["channel"]] + (f" ({p['card_channel'].replace('_', ' ')})" if key.startswith("paystack:") else "")
            r = rows.setdefault(key, {"channel": label, "count": 0, "amount": Decimal("0"), "fees": Decimal("0")})
            r["count"] += 1
            r["amount"] += _d(p["amount"])
            r["fees"] += _d(p["fee"])
        return sorted(rows.values(), key=lambda r: -r["amount"])

    @staticmethod
    def _daily(start: date, end: date, collected: List[Dict[str, Any]], refunds: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        days = {start + timedelta(days=i): {"day": start + timedelta(days=i), "paystack": Decimal("0"), "manual": Decimal("0"),
                                             "cash_total": Decimal("0"), "into_wallets": Decimal("0"), "from_wallets": Decimal("0"),
                                             "revenue": Decimal("0"), "refunds": Decimal("0"), "count": 0}
                for i in range((end - start).days + 1)}
        for p in collected:
            d = days.get(p["day"])
            if not d or p["channel"] == "wallet_credit":
                continue
            amount = _d(p["amount"])
            d["count"] += 1
            if p["channel"] in CASH_CHANNELS:
                d[p["channel"]] += amount
                d["cash_total"] += amount
            if p["type_code"] == "wallet_topup":
                d["into_wallets"] += amount
            else:
                d["revenue"] += amount
                if p["channel"] == "wallet":
                    d["from_wallets"] += amount
        for r in refunds:
            if r["day"] in days and r["type_code"] != "wallet_topup":
                days[r["day"]]["refunds"] += _d(r["amount"])
        return list(days.values())

    @staticmethod
    def _received_by_purpose(collected: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Money received (Paystack + cash / transfer) by what it was paid for."""
        rows: Dict[str, Dict[str, Any]] = {}
        for p in collected:
            if p["channel"] not in CASH_CHANNELS:
                continue
            name = "Wallet top-ups (held for members)" if p["type_code"] == "wallet_topup" else p["type_name"]
            r = rows.setdefault(name, {"purpose": name, "count": 0, "paystack": Decimal("0"), "manual": Decimal("0"), "amount": Decimal("0")})
            r["count"] += 1
            r[p["channel"]] += _d(p["amount"])
            r["amount"] += _d(p["amount"])
        return sorted(rows.values(), key=lambda r: -r["amount"])

    async def _split_accounts(self, start: date, end: date, settlement: List[Dict[str, Any]]):
        """Each split account (and the unsplit main balance): its share of the
        period's Paystack payments, what Paystack paid out to it in the period,
        and what is still waiting to be paid out. Payouts usually land the next
        working day, so the two need not match within a short period."""
        from .payouts import MAIN, Payouts

        share = {r["key"]: r for r in settlement}
        try:
            payouts = await Payouts(self.db).build({"start": start.isoformat(), "end": end.isoformat(), "reconcile": False})
        except Exception as exc:  # Paystack unreachable: still show the shares.
            payouts, error = None, str(getattr(exc, "detail", exc))
        else:
            error = None
        rows = []
        destinations = payouts["summary"] if payouts else [
            {"key": r["key"], "account": r["account"], "bank": "", "payouts": 0, "net": None, "pending": None} for r in settlement]
        for d in destinations:
            s = share.get(d["key"], {})
            rows.append({
                "key": d["key"],
                "account": d["account"],
                "bank": d.get("bank", ""),
                "share": s.get("amount", Decimal("0")),
                "fees": s.get("fees", Decimal("0")),
                "net_share": s.get("net", Decimal("0")),
                "payments": s.get("count", 0),
                "payouts": d.get("payouts", 0),
                "paid_out": None if d.get("net") is None else d["net"] - d["pending"],
                "awaiting": d.get("pending"),
            })
        rows.sort(key=lambda r: (r["key"] == MAIN, -r["share"]))
        return rows, (payouts["payouts"] if payouts else []), error

    @staticmethod
    def _settlement(collected: List[Dict[str, Any]], allocations: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """Each split account's share of the Paystack payments (its percentage
        of what Paystack charged), the Paystack fees it bears (the split's
        primary account bears them; the main balance for unsplit payments),
        and its share after fees."""
        zero = Decimal("0")
        rows: Dict[str, Dict[str, Any]] = {}
        unsplit = {"key": "main", "account": "Not split (main Paystack balance)", "count": 0,
                   "amount": zero, "fees": zero, "net": zero}
        for p in collected:
            if p["channel"] != "paystack":
                continue
            charged = _d(p.get("charged")) if p.get("charged") is not None else _d(p["amount"])
            fee = _d(p["fee"]) if p.get("fee") is not None else paystack_fee(charged)
            allocs = allocations.get(str(p["id"])) or []
            if not allocs:
                unsplit["count"] += 1
                unsplit["amount"] += charged
                unsplit["fees"] += fee
                continue
            bearer = next((a for a in allocs if a.get("is_primary")), allocs[0])
            for a in allocs:
                r = rows.setdefault(a["payment_account_id"], {"key": a["payment_account_id"], "account": a["account_name"],
                                                             "count": 0, "amount": zero, "fees": zero, "net": zero})
                r["count"] += 1
                r["amount"] += (charged * _d(a["allocation_percentage"]) / 100).quantize(Decimal("0.01"))
                if a is bearer:
                    r["fees"] += fee
        out = sorted(rows.values(), key=lambda r: -r["amount"])
        if unsplit["count"]:
            out.append(unsplit)
        for r in out:
            r["net"] = r["amount"] - r["fees"]
        return out

    async def _memberships(self, collected: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ids = [str(p["id"]) for p in collected if p["type_code"] in MEMBERSHIP_TYPE_CODES]
        if not ids:
            return []
        # One plan per payment (a November joiner's payment covers two rows).
        rows = await self.db.select(
            """
            SELECT DISTINCT ON (am.payment_id) am.payment_id, mp.plan_name
            FROM account_memberships am JOIN membership_plans mp ON mp.id = am.membership_plan_id
            WHERE am.payment_id = ANY($1::uuid[]) ORDER BY am.payment_id, am.start_date
            """,
            (ids,),
        )
        plan_of = {str(r["payment_id"]): r["plan_name"] for r in rows or []}
        out: Dict[str, Dict[str, Any]] = {}
        for p in collected:
            if p["type_code"] not in MEMBERSHIP_TYPE_CODES:
                continue
            plan = plan_of.get(str(p["id"]), "Plan not recorded")
            r = out.setdefault(plan, {"plan": plan, "count": 0, "amount": Decimal("0"), "by_channel": defaultdict(Decimal)})
            r["count"] += 1
            r["amount"] += _d(p["amount"])
            r["by_channel"][p["channel"]] += _d(p["amount"])
        return [{**r, "by_channel": dict(r["by_channel"])} for r in sorted(out.values(), key=lambda r: -r["amount"])]

    async def _tournaments(self, collected: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ids = [str(p["id"]) for p in collected if p["type_code"] == "tournament"]
        if not ids:
            return []
        rows = await self.db.select(
            """
            SELECT DISTINCT ON (r.payment_id) r.payment_id, t.name
            FROM tournament_registrations r JOIN tournaments t ON t.id = r.tournament_id
            WHERE r.payment_id = ANY($1::uuid[]) ORDER BY r.payment_id
            """,
            (ids,),
        )
        name_of = {str(r["payment_id"]): r["name"] for r in rows or []}
        out: Dict[str, Dict[str, Any]] = {}
        for p in collected:
            if p["type_code"] != "tournament":
                continue
            name = name_of.get(str(p["id"]), "Tournament not recorded")
            r = out.setdefault(name, {"tournament": name, "count": 0, "amount": Decimal("0")})
            r["count"] += 1
            r["amount"] += _d(p["amount"])
        return sorted(out.values(), key=lambda r: -r["amount"])

    async def _tee_times(self, start: date, end: date, collected: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Bookings for rounds played in the period (by tee date)."""
        rows = await self.db.select(
            f"""
            SELECT LOWER(COALESCE(b.booking_status, '')) AS status, b.players_count, b.total_price, b.refund_amount,
                   b.cancellation_source, b.price_breakdown->>'member_seats' AS member_seats,
                   b.price_breakdown->>'non_member_seats' AS non_member_seats,
                   b.starter_checked_in_at IS NOT NULL AS checked_in,
                   CASE
                       WHEN p.id IS NULL THEN 'none'
                       WHEN LOWER(g.name) = 'paystack' THEN 'paystack'
                       WHEN LOWER(g.name) = 'wallet' THEN 'wallet'
                       ELSE 'manual'
                   END AS channel,
                   LOWER(COALESCE(p.status, '')) AS payment_status
            FROM tee_time_bookings b
            JOIN tee_times tt ON tt.id = b.tee_time_id
            LEFT JOIN payments p ON p.id = b.payment_id
            LEFT JOIN payment_gateways g ON g.id = p.gateway_id
            WHERE tt.tee_date BETWEEN $1 AND $2
            """,
            (start, end),
        )
        status_rows: Dict[str, Dict[str, Any]] = {}
        paid_by: Dict[str, Dict[str, Any]] = {}
        totals = {"bookings": 0, "players": 0, "member_seats": 0, "non_member_seats": 0, "checked_in": 0,
                  "booked_value": Decimal("0"), "refunded": Decimal("0")}
        for r in rows or []:
            status = {"success": "confirmed"}.get(r["status"], r["status"] or "unknown")
            s = status_rows.setdefault(status, {"status": status.capitalize(), "bookings": 0, "players": 0, "value": Decimal("0"), "refunded": Decimal("0")})
            s["bookings"] += 1
            s["players"] += int(r["players_count"] or 0)
            s["value"] += _d(r["total_price"])
            s["refunded"] += _d(r["refund_amount"])
            totals["refunded"] += _d(r["refund_amount"])
            if status == "confirmed":
                totals["bookings"] += 1
                totals["players"] += int(r["players_count"] or 0)
                totals["member_seats"] += int(r["member_seats"] or 0)
                totals["non_member_seats"] += int(r["non_member_seats"] or 0)
                totals["checked_in"] += 1 if r["checked_in"] else 0
                totals["booked_value"] += _d(r["total_price"])
                c = paid_by.setdefault(r["channel"], {"channel": CHANNEL_LABELS.get(r["channel"], "Not paid"), "bookings": 0, "value": Decimal("0")})
                c["bookings"] += 1
                c["value"] += _d(r["total_price"])
        differences = [p for p in collected if p["type_code"] == "tee_time" and p.get("entry_mode") == "member_rate_difference"]
        return {
            "totals": totals,
            "by_status": sorted(status_rows.values(), key=lambda r: -r["bookings"]),
            "confirmed_paid_by": sorted(paid_by.values(), key=lambda r: -r["value"]),
            "seat_differences": {"count": len(differences), "amount": sum((_d(p["amount"]) for p in differences), Decimal("0"))},
        }

    async def _wallet(self, start: date, end: date) -> Dict[str, Any]:
        """Wallet movement for the period, tallying with the admin Wallet page:
        the closing balance is the wallets' live total less anything that moved
        after the period, and the opening balance is the closing balance less
        the period's movements. (Running balances on old ledger rows can be
        stale where test credits were removed, so they aren't used here.)
        Top-ups count as Paystack by the Wallet page's rule."""
        moves = await self.db.select(
            f"""
            SELECT CASE
                     WHEN wt.type = 'topup' AND LOWER(COALESCE(g.name, '')) = 'paystack'
                          AND NOT COALESCE(p.is_manual, FALSE) AND LOWER(COALESCE(p.method, '')) <> 'manual'
                          THEN 'topup_paystack'
                     WHEN wt.type = 'topup' THEN 'topup_staff'
                     WHEN wt.type = 'debit' AND wt.payment_id IS NOT NULL THEN 'spend'
                     WHEN wt.type = 'debit' THEN 'debit_staff'
                     ELSE 'refund'
                   END AS kind,
                   (wt.created_at AT TIME ZONE '{TZ}')::date > $2 AS after_period,
                   COUNT(*) AS n, COALESCE(SUM(wt.amount), 0) AS amount
            FROM wallet_transactions wt
            LEFT JOIN payments p ON p.id = wt.payment_id
            LEFT JOIN payment_gateways g ON g.id = p.gateway_id
            WHERE (wt.created_at AT TIME ZONE '{TZ}')::date >= $1
            GROUP BY 1, 2
            """,
            (start, end),
        )
        zero = {"count": 0, "amount": Decimal("0")}
        m: Dict[str, Dict[str, Any]] = {}
        later = Decimal("0")
        for r in moves or []:
            signed = _d(r["amount"]) * (-1 if r["kind"] in ("spend", "debit_staff") else 1)
            if r["after_period"]:
                later += signed
            else:
                m[r["kind"]] = {"count": int(r["n"]), "amount": _d(r["amount"])}
        live = await self.db.select(
            "SELECT COALESCE(SUM(balance), 0) AS total, COUNT(*) FILTER (WHERE balance > 0) AS funded, COUNT(*) AS wallets FROM wallets",
            (),
        )
        closing = _d(live[0]["total"]) - later
        money_in = sum((m.get(k, zero)["amount"] for k in ("topup_paystack", "topup_staff", "refund")), Decimal("0"))
        money_out = sum((m.get(k, zero)["amount"] for k in ("spend", "debit_staff")), Decimal("0"))
        if later == 0:
            funded = int(live[0]["funded"] or 0)
        else:
            rows = await self.db.select(
                f"""
                SELECT COUNT(*) FILTER (WHERE balance_after > 0) AS funded FROM (
                  SELECT DISTINCT ON (account_id) balance_after FROM wallet_transactions
                  WHERE (created_at AT TIME ZONE '{TZ}')::date <= $1 ORDER BY account_id, created_at DESC) x
                """,
                (end,),
            )
            funded = int(rows[0]["funded"] or 0) if rows else 0
        return {
            "opening": closing - money_in + money_out,
            "topup_paystack": m.get("topup_paystack", zero),
            "topup_staff": m.get("topup_staff", zero),
            "refunds": m.get("refund", zero),
            "spend": m.get("spend", zero),
            "debit_staff": m.get("debit_staff", zero),
            "closing": closing,
            "difference": Decimal("0"),
            "funded_wallets": funded,
            "wallets": int(live[0]["wallets"] or 0),
        }

    @staticmethod
    def _outstanding(payments: List[Dict[str, Any]]) -> Dict[str, Any]:
        unconfirmed = [p for p in payments if p["status"] in UNCONFIRMED]
        failed = [p for p in payments if p["status"] in ("failed", "abandoned", "cancelled", "reversed")]
        pending_refund = [p for p in payments if p["status"] == "refund_pending"]
        total = lambda rows: sum((_d(p["amount"]) for p in rows), Decimal("0"))  # noqa: E731
        return {
            "unconfirmed": {"count": len(unconfirmed), "amount": total(unconfirmed)},
            "failed": {"count": len(failed), "amount": total(failed)},
            "refund_pending": {"count": len(pending_refund), "amount": total(pending_refund)},
        }

    @staticmethod
    def _ledger_row(p: Dict[str, Any], refunds: List[Dict[str, Any]]) -> Dict[str, Any]:
        refunded = sum((_d(r["amount"]) for r in refunds if r["payment_id"] and str(r["payment_id"]) == str(p["id"])), Decimal("0"))
        return {
            "date": p["paid_ts"],
            "account_id": p.get("payer_account_id") or p.get("account_id"),
            "reference": p["reference"],
            "payer": _name_at(p, "pyr_") or _name(p),
            "membership_number": p.get("membership_number") or "",
            "type": p["type_name"],
            "channel": CHANNEL_LABELS[p["channel"]],
            "card_channel": (p.get("card_channel") or "").replace("_", " "),
            "status": p["status"].replace("_", " ").capitalize(),
            "amount": _d(p["amount"]),
            # Paystack only charges a fee on payments that went through.
            "fee": p["fee"] if p["status"] in COLLECTED else None,
            "refunded": refunded,
        }

    async def _wallet_ledger(self, start: date, end: date) -> List[Dict[str, Any]]:
        rows = await self.db.select(
            f"""
            SELECT wt.created_at, wt.account_id, wt.type, wt.amount, wt.balance_after, wt.notes, wt.payment_id,
                   p.reference, LOWER(COALESCE(g.name, '')) AS gateway,
                   a.title, a.first_name, a.last_name, a.membership_number
            FROM wallet_transactions wt
            LEFT JOIN payments p ON p.id = wt.payment_id
            LEFT JOIN payment_gateways g ON g.id = p.gateway_id
            LEFT JOIN accounts a ON a.id = wt.account_id
            WHERE (wt.created_at AT TIME ZONE '{TZ}')::date BETWEEN $1 AND $2
            ORDER BY wt.created_at
            """,
            (start, end),
        )
        out = []
        for r in rows or []:
            if r["type"] == "topup":
                kind = "Top-up by Paystack" if r["gateway"] == "paystack" else "Credit by staff"
            elif r["type"] == "debit":
                kind = "Payment from wallet" if r["payment_id"] else "Debit by staff"
            else:
                kind = "Refund to wallet"
            sign = Decimal("-1") if r["type"] == "debit" else Decimal("1")
            out.append({
                "date": r["created_at"],
                "account_id": str(r["account_id"]),
                "member": _name(dict(r)),
                "membership_number": r["membership_number"] or "",
                "movement": kind,
                "amount": sign * _d(r["amount"]),
                "balance_after": _d(r["balance_after"]),
                "reference": r["reference"] or "",
                "notes": r["notes"] or "",
            })
        return out


    async def simple(self, options: Dict[str, Any]) -> Dict[str, Any]:
        """Annual subscriptions and tee times only: one row per collected payment
        (date, member, amount) with a total for each, and refunds taken off."""
        options = await resolve_all_time(self.db, options)
        f = parse_filters(options)
        start, end = f["start"], f["end"]
        payments = [dict(r) for r in await self.db.select(
            PAYMENTS_SQL + " ORDER BY paid_ts", (start, end)) or []]
        collected = [p for p in payments if p["status"] in COLLECTED]
        refunds = await self._refunds(start, end, {str(p["id"]) for p in collected})

        def section(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
            out = []
            for p in rows:
                refunded = sum((_d(r["amount"]) for r in refunds if str(r["payment_id"]) == str(p["id"])), Decimal("0"))
                # The member credited by the payment, resolved from the membership
                # row it booked (reliable for both ordinary renewals and
                # 'pay for another member'), then metadata beneficiary, then the
                # account_id payer — never blank.
                holder = _name_at(p, "mem_")
                beneficiary = _name_at(p, "b_")
                payer = _name_at(p, "pyr_")
                member = holder or beneficiary or _name(p) or "Unknown member"
                membership_number = (
                    p.get("mem_membership_number")
                    or (p.get("b_membership_number") if beneficiary else None)
                    or p.get("membership_number")
                    or ""
                )
                # Name the payer only when someone *else* paid (not a member who
                # paid their own, even if the flow tagged it paid_for_other).
                paid_by_member = ""
                if p.get("paid_for_other") and payer and p.get("payer_account_id") \
                        and p.get("payer_account_id") != p.get("member_account_id"):
                    pno = p.get("pyr_membership_number")
                    paid_by_member = f"{payer} ({pno})" if pno else payer
                out.append({
                    "date": p["day"], "reference": p["reference"], "member": member,
                    "membership_number": membership_number, "paid_by_member": paid_by_member,
                    "payer_account_id": p.get("payer_account_id") if paid_by_member else None,
                    "account_id": (p.get("member_account_id") if holder else None)
                    or (p.get("beneficiary_account_id") if beneficiary else None)
                    or p.get("account_id"),
                    "channel": CHANNEL_LABELS[p["channel"]], "amount": _d(p["amount"]), "refunded": refunded,
                })
            amount = sum((r["amount"] for r in out), Decimal("0"))
            refunded = sum((r["refunded"] for r in out), Decimal("0"))
            return {"rows": out, "count": len(out), "amount": amount, "refunded": refunded, "net": amount - refunded}

        annual = section([p for p in collected if p["type_code"] == "annual_subscription" or p.get("fee_kind") == "annual"])
        tee = section([p for p in collected if p["type_code"] == "tee_time"])
        return {
            "filters": {"start": start.isoformat(), "end": end.isoformat()},
            "annual_subscription": annual,
            "tee_time": tee,
            "total": {"amount": annual["amount"] + tee["amount"], "refunded": annual["refunded"] + tee["refunded"],
                      "net": annual["net"] + tee["net"]},
        }
