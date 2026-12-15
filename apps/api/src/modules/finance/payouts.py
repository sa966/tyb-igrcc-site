"""
Payouts: what Paystack paid out (settled) to each bank account in a range of
club days: the split accounts (payment_accounts with a Paystack subaccount)
and the main Paystack balance (money not split). Also a reconciliation of
Paystack's successful transactions against our payment records, reference by
reference. Amounts from Paystack are in kobo and converted to Naira here.
"""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from oguild.response import Error

from src.core.manager import BaseManager

from .service import COLLECTED, TZ, parse_filters

MAIN = "main"
MAIN_LABEL = "Main Paystack balance (not split)"
MAX_SETTLEMENT_DETAILS = 200


def _naira(kobo: Any) -> Decimal:
    try:
        return (Decimal(str(kobo or 0)) / 100).quantize(Decimal("0.01"))
    except Exception:
        return Decimal("0.00")


def _bounds(start: date, end: date) -> Dict[str, str]:
    """Club-day range as UTC timestamps for Paystack's from / to."""
    tz = ZoneInfo(TZ)
    utc = ZoneInfo("UTC")
    begin = datetime.combine(start, time.min, tz).astimezone(utc)
    finish = datetime.combine(end + timedelta(days=1), time.min, tz).astimezone(utc)
    return {"from": begin.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "to": finish.strftime("%Y-%m-%dT%H:%M:%S.000Z")}


def _when(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class Payouts(BaseManager):
    def __init__(self, db, paystack=None):
        super().__init__(db)
        if paystack is None:
            from src.services.payment import PaystackService

            paystack = PaystackService()
        self.paystack = paystack

    async def accounts(self) -> List[Dict[str, Any]]:
        """The payout destinations: each split account, then the main balance."""
        rows = await self.db.select(
            """
            SELECT id, account_name, bank_name, account_number, paystack_subaccount_code
            FROM payment_accounts WHERE paystack_subaccount_code IS NOT NULL ORDER BY account_name
            """,
            (),
        )
        out = [{"key": str(r["id"]), "name": r["account_name"], "bank": r["bank_name"] or "",
                "account_number": r["account_number"] or "", "code": r["paystack_subaccount_code"]} for r in rows or []]
        out.append({"key": MAIN, "name": MAIN_LABEL, "bank": "", "account_number": "", "code": "none"})
        return out

    async def build(self, options: Dict[str, Any]) -> Dict[str, Any]:
        from .service import resolve_all_time

        options = await resolve_all_time(self.db, options)
        f = parse_filters(options)
        start, end = f["start"], f["end"]
        wanted = str(options.get("account") or "all").strip() or "all"
        destinations = await self.accounts()
        if wanted != "all":
            destinations = [d for d in destinations if d["key"] == wanted]
            if not destinations:
                raise Error("Unknown payout account", 400)

        bounds = _bounds(start, end)
        payouts: List[Dict[str, Any]] = []
        for dest in destinations:
            settlements = await self.paystack.list_all("/settlement", {**bounds, "subaccount": dest["code"]})
            for st in settlements:
                payouts.append({
                    "id": st.get("id"),
                    "account_key": dest["key"],
                    "account": dest["name"],
                    "bank": " ".join(p for p in (dest["bank"], dest["account_number"]) if p),
                    "date": _when(st.get("settlement_date") or st.get("settled_at") or st.get("createdAt")),
                    "status": str(st.get("status") or "").replace("_", " ").capitalize(),
                    "transactions": int(st.get("total_processed") or 0),
                    "gross": _naira(st.get("total_amount")),
                    "fees": _naira(st.get("total_fees")),
                    "deductions": _naira(st.get("deductions")),
                    "net": _naira(st.get("effective_amount")),
                })
        payouts.sort(key=lambda p: (p["date"] or datetime.min.replace(tzinfo=ZoneInfo("UTC"))), reverse=True)

        summary: Dict[str, Dict[str, Any]] = {}
        for dest in destinations:
            summary[dest["key"]] = {"key": dest["key"], "account": dest["name"], "bank": " ".join(p for p in (dest["bank"], dest["account_number"]) if p),
                                    "payouts": 0, "transactions": 0, "gross": Decimal("0"), "fees": Decimal("0"),
                                    "deductions": Decimal("0"), "net": Decimal("0"), "pending": Decimal("0")}
        for p in payouts:
            s = summary[p["account_key"]]
            s["payouts"] += 1
            s["transactions"] += p["transactions"]
            for k in ("gross", "fees", "deductions", "net"):
                s[k] += p[k]
            if p["status"].lower() not in ("success", "processed"):
                s["pending"] += p["net"]

        details: List[Dict[str, Any]] = []
        if options.get("details") in ("1", "true", True):
            details = await self._payout_transactions(payouts[:MAX_SETTLEMENT_DETAILS])

        return {
            "filters": {"start": start.isoformat(), "end": end.isoformat(), "account": wanted,
                        "account_name": destinations[0]["name"] if wanted != "all" else None},
            "accounts": [{"key": d["key"], "name": d["name"]} for d in await self.accounts()],
            "summary": list(summary.values()),
            "payouts": payouts,
            "payout_transactions": details,
            "reconciliation": (await self.reconcile(start, end, bounds)
                               if wanted == "all" and options.get("reconcile", True) not in (False, "0", "false") else None),
        }

    async def payout_transactions(self, settlement_id: str) -> List[Dict[str, Any]]:
        return await self._payout_transactions([{"id": settlement_id, "account": "", "date": None}])

    async def _payout_transactions(self, payouts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for p in payouts:
            if not p.get("id"):
                continue
            for t in await self.paystack.list_all(f"/settlement/{p['id']}/transactions"):
                rows.append({
                    "payout_id": p["id"],
                    "payout_date": p.get("date"),
                    "account": p.get("account", ""),
                    "reference": t.get("reference") or "",
                    "paid_at": _when(t.get("paid_at") or t.get("paidAt")),
                    "customer": ((t.get("customer") or {}).get("email") or ""),
                    "channel": str(t.get("channel") or "").replace("_", " "),
                    "amount": _naira(t.get("amount")),
                    "fees": _naira(t.get("fees")),
                })
        await self._attach_our_records(rows)
        return rows

    async def _attach_our_records(self, rows: List[Dict[str, Any]]) -> None:
        refs = [r["reference"] for r in rows if r["reference"]]
        ours = await self._our_payments_by_reference(refs)
        for r in rows:
            mine = ours.get(r["reference"])
            r["type"] = mine["type_name"] if mine else "Not in our records"
            r["payer"] = mine["payer"] if mine else ""
            r["account_id"] = mine.get("account_id") if mine else None

    async def _our_payments_by_reference(self, refs: List[str]) -> Dict[str, Dict[str, Any]]:
        if not refs:
            return {}
        rows = await self.db.select(
            """
            SELECT p.reference, p.gateway_transaction_id, p.amount, LOWER(COALESCE(p.status, '')) AS status,
                   COALESCE(pt.name, INITCAP(REPLACE(COALESCE(p.metadata->>'payment_type', 'Unknown'), '_', ' '))) AS type_name,
                   a.id AS account_id, TRIM(CONCAT_WS(' ', a.title, a.first_name, a.last_name)) AS payer
            FROM payments p
            LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
            LEFT JOIN accounts a ON a.id::text = COALESCE(p.metadata->>'payer_account_id', p.metadata->>'account_id')
            WHERE p.reference = ANY($1::text[]) OR p.gateway_transaction_id = ANY($1::text[])
            """,
            (refs,),
        )
        out: Dict[str, Dict[str, Any]] = {}
        for r in rows or []:
            for key in (r["reference"], r["gateway_transaction_id"]):
                if key:
                    out[key] = dict(r)
        return out

    async def reconcile(self, start: date, end: date, bounds: Dict[str, str]) -> Dict[str, Any]:
        """Paystack's successful transactions in the range against our records."""
        txns = await self.paystack.list_all("/transaction", {**bounds, "status": "success"})
        ours = await self._our_payments_by_reference([t.get("reference") or "" for t in txns])
        matched = {"count": 0, "amount": Decimal("0")}
        missing: List[Dict[str, Any]] = []
        status_differs: List[Dict[str, Any]] = []
        gross = fees = Decimal("0")
        seen = set()
        for t in txns:
            amount, fee = _naira(t.get("amount")), _naira(t.get("fees"))
            gross += amount
            fees += fee
            ref = t.get("reference") or ""
            seen.add(ref)
            line = {"reference": ref, "paid_at": _when(t.get("paid_at") or t.get("paidAt")),
                    "customer": (t.get("customer") or {}).get("email") or "", "amount": amount, "fees": fee}
            mine = ours.get(ref)
            if not mine:
                missing.append(line)
            elif mine["status"] not in COLLECTED:
                status_differs.append({**line, "our_status": mine["status"].replace("_", " ").capitalize(), "payer": mine["payer"], "account_id": mine.get("account_id")})
            else:
                matched["count"] += 1
                matched["amount"] += amount
        # Our Paystack payments marked paid that Paystack doesn't list as successful.
        rows = await self.db.select(
            f"""
            SELECT p.reference, p.amount, COALESCE(p.paid_at, p.created_at) AS paid_at, LOWER(COALESCE(p.status, '')) AS status
            FROM payments p JOIN payment_gateways g ON g.id = p.gateway_id
            WHERE LOWER(g.name) = 'paystack' AND NOT COALESCE(p.is_manual, FALSE)
              AND LOWER(COALESCE(p.status, '')) = ANY($3::text[])
              AND (COALESCE(p.paid_at, p.created_at) AT TIME ZONE '{TZ}')::date BETWEEN $1 AND $2
            """,
            (start, end, list(COLLECTED)),
        )
        not_at_paystack = [{"reference": r["reference"], "paid_at": r["paid_at"], "amount": Decimal(str(r["amount"])),
                            "our_status": r["status"].capitalize()} for r in rows or [] if r["reference"] not in seen]
        return {
            "paystack": {"count": len(txns), "gross": gross, "fees": fees, "net": gross - fees},
            "matched": matched,
            "missing_from_ours": missing,
            "status_differs": status_differs,
            "not_at_paystack": not_at_paystack,
        }


def summary_by_account_rows(report: Dict[str, Any]) -> List[List[Any]]:
    rows = [[s["account"], s["bank"], s["payouts"], s["transactions"], s["gross"], s["fees"], s["deductions"], s["net"], s["pending"]]
            for s in report["summary"]]
    if len(rows) > 1:
        rows.append(["Total", "", sum(r[2] for r in rows), sum(r[3] for r in rows),
                     *[sum((r[i] for r in rows), Decimal("0")) for i in range(4, 9)]])
    return rows


def payout_sections(report: Dict[str, Any]):
    from .export import _when as when

    out = [
        ("By account", ["Account", "Bank", "Payouts", "Transactions", "Gross (NGN)", "Fees", "Deductions", "Net paid", "Not yet paid"],
         summary_by_account_rows(report), {4, 5, 6, 7, 8}, len(report["summary"]) > 1),
        ("Payouts", ["Date", "Account", "Bank", "Status", "Transactions", "Gross (NGN)", "Fees", "Deductions", "Net paid"],
         [[when(p["date"]), p["account"], p["bank"], p["status"], p["transactions"], p["gross"], p["fees"], p["deductions"], p["net"]]
          for p in report["payouts"]], {5, 6, 7, 8}, False),
    ]
    if report["payout_transactions"]:
        out.append(("Payout transactions", ["Payout date", "Account", "Reference", "Paid at", "Customer", "Type", "Payer", "Channel", "Amount (NGN)", "Fees"],
                    [[when(t["payout_date"]), t["account"], t["reference"], when(t["paid_at"]), t["customer"], t["type"], t["payer"],
                      t["channel"], t["amount"], t["fees"]] for t in report["payout_transactions"]], {8, 9}, False))
    rec = report.get("reconciliation")
    if rec:
        ps = rec["paystack"]
        out.append(("Paystack reconciliation", ["Item", "Count", "Amount (NGN)"], [
            ["Successful transactions at Paystack", ps["count"], ps["gross"]],
            ["  Paystack fees", None, ps["fees"]],
            ["  Net after fees", None, ps["net"]],
            ["Matched to our records", rec["matched"]["count"], rec["matched"]["amount"]],
            ["At Paystack, not in our records", len(rec["missing_from_ours"]), sum((m["amount"] for m in rec["missing_from_ours"]), Decimal("0"))],
            ["At Paystack, not marked paid in our records", len(rec["status_differs"]), sum((m["amount"] for m in rec["status_differs"]), Decimal("0"))],
            ["Marked paid by us, not successful at Paystack", len(rec["not_at_paystack"]), sum((m["amount"] for m in rec["not_at_paystack"]), Decimal("0"))],
        ], {2}, False))
        lines = ([["Not in our records", when(m["paid_at"]), m["reference"], m["customer"], "", m["amount"]] for m in rec["missing_from_ours"]]
                 + [["Not marked paid by us", when(m["paid_at"]), m["reference"], m["customer"], m["our_status"], m["amount"]] for m in rec["status_differs"]]
                 + [["Not successful at Paystack", when(m["paid_at"]), m["reference"], "", m["our_status"], m["amount"]] for m in rec["not_at_paystack"]])
        if lines:
            out.append(("Differences", ["Difference", "Date", "Reference", "Customer", "Our status", "Amount (NGN)"], lines, {5}, False))
    return out


def payout_info(report: Dict[str, Any]) -> List[str]:
    from .export import _period

    f = report["filters"]
    lines = [f"Period: {_period(f)}"]
    lines.append(f"Account: {f['account_name']}" if f.get("account_name") else "Accounts: all")
    return lines
