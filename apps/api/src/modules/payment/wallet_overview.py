"""
Club-wide wallet reporting for the admin Wallet page: headline stats, the
top holders, and a searchable/sortable list of every member's wallet.

Read-only. `wallets.balance` is the cached balance; per-account top-up and
spend totals come from `wallet_transactions`. A top-up counts as Paystack
only when its linked payment went through the Paystack gateway and was not
recorded manually; anything else (admin credit, manual gateway/method, no
linked payment) is a manual top-up. Spend is the `debit` transactions.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from oguild.response import Error

from src import Database
from src.modules.membership.active import CLUB_TIMEZONE

# Whitelisted ORDER BY clauses -- the `sort` query param only ever selects
# one of these keys, it is never interpolated itself.
SORTS: Dict[str, str] = {
    "balance_desc": "w.balance DESC, LOWER(a.first_name), LOWER(a.last_name), w.account_id",
    "balance_asc": "w.balance ASC, LOWER(a.first_name), LOWER(a.last_name), w.account_id",
    "name_asc": "LOWER(a.first_name), LOWER(a.last_name), w.account_id",
    "last_activity_desc": "tx.last_activity_at DESC NULLS LAST, w.balance DESC, w.account_id",
}
DEFAULT_SORT = "balance_desc"
TOP_HOLDERS_LIMIT = 10


def classify_topup(
    gateway_name: Optional[str], is_manual: Optional[bool], method: Optional[str]
) -> str:
    """'paystack' for a top-up paid through Paystack, else 'manual'."""
    if (gateway_name or "").strip().lower() != "paystack":
        return "manual"
    if is_manual:
        return "manual"
    if (method or "").strip().lower() == "manual":
        return "manual"
    return "paystack"


def club_month_start(now: Optional[datetime] = None) -> datetime:
    """Start of the current calendar month at the club, as an aware datetime."""
    try:
        tz = ZoneInfo(CLUB_TIMEZONE)
    except Exception:
        tz = ZoneInfo("Africa/Lagos")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(tz)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _money(value: Any) -> float:
    if value is None:
        return 0.0
    return float(round(Decimal(str(value)), 2))


def _name(row: Dict[str, Any]) -> str:
    return " ".join(
        p for p in ((row.get("first_name") or "").strip(), (row.get("last_name") or "").strip()) if p
    )


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


class WalletOverview:
    def __init__(self, db: Database):
        self.db = db

    async def summary(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        month_start = club_month_start(now)

        stats_rows = await self.db.select(
            """
            SELECT
                COALESCE(SUM(balance), 0) AS total_balance,
                COUNT(*) AS total_wallets,
                COUNT(*) FILTER (WHERE balance > 0) AS funded_wallets,
                COALESCE(AVG(balance) FILTER (WHERE balance > 0), 0) AS average_balance
            FROM wallets
            """,
            (),
        )
        stats = dict(stats_rows[0]) if stats_rows else {}

        # Aggregated per (type, gateway, manual flag, method, this month) so
        # classification happens in classify_topup, in one place.
        flow_rows = await self.db.select(
            """
            SELECT
                wt.type,
                pg.name AS gateway_name,
                p.is_manual,
                p.method,
                (wt.created_at >= $1) AS this_month,
                COALESCE(SUM(wt.amount), 0) AS amount
            FROM wallet_transactions wt
            LEFT JOIN payments p ON p.id = wt.payment_id
            LEFT JOIN payment_gateways pg ON pg.id = p.gateway_id
            WHERE wt.type IN ('topup', 'debit')
            GROUP BY 1, 2, 3, 4, 5
            """,
            (month_start,),
        )

        topups_month = {"paystack": Decimal(0), "manual": Decimal(0)}
        topups_all = {"paystack": Decimal(0), "manual": Decimal(0)}
        spend_month = Decimal(0)
        spend_all = Decimal(0)
        for r in flow_rows or []:
            amount = Decimal(str(r.get("amount") or 0))
            this_month = bool(r.get("this_month"))
            if r.get("type") == "topup":
                kind = classify_topup(r.get("gateway_name"), r.get("is_manual"), r.get("method"))
                topups_all[kind] += amount
                if this_month:
                    topups_month[kind] += amount
            elif r.get("type") == "debit":
                spend_all += amount
                if this_month:
                    spend_month += amount

        holder_rows = await self.db.select(
            """
            SELECT w.account_id, w.balance, a.first_name, a.last_name, a.email,
                   a.tybid, a.membership_number
            FROM wallets w
            JOIN accounts a ON a.id = w.account_id
            WHERE w.balance > 0
            ORDER BY w.balance DESC, LOWER(a.first_name), LOWER(a.last_name), w.account_id
            LIMIT $1
            """,
            (TOP_HOLDERS_LIMIT,),
        )

        def split(d: Dict[str, Decimal]) -> Dict[str, float]:
            return {
                "paystack": _money(d["paystack"]),
                "manual": _money(d["manual"]),
                "total": _money(d["paystack"] + d["manual"]),
            }

        return {
            "total_balance": _money(stats.get("total_balance")),
            "funded_wallets": int(stats.get("funded_wallets") or 0),
            "total_wallets": int(stats.get("total_wallets") or 0),
            "average_balance": _money(stats.get("average_balance")),
            "topups_this_month": split(topups_month),
            "topups_all_time": split(topups_all),
            "spend_this_month": _money(spend_month),
            "spend_all_time": _money(spend_all),
            "month_start": month_start.isoformat(),
            "top_holders": [
                {
                    "account_id": str(r["account_id"]),
                    "name": _name(r),
                    "email": r.get("email"),
                    "tybid": r.get("tybid"),
                    "membership_number": r.get("membership_number"),
                    "balance": _money(r.get("balance")),
                }
                for r in holder_rows or []
            ],
        }

    @staticmethod
    def _filters(q: Optional[str], funded_only: bool) -> Tuple[str, List[Any]]:
        conditions: List[str] = []
        params: List[Any] = []
        term = (q or "").strip()
        if term:
            params.append(f"%{term}%")
            i = len(params)
            conditions.append(
                f"""(
                    CONCAT_WS(' ', a.first_name, a.last_name) ILIKE ${i}
                    OR a.email ILIKE ${i}
                    OR a.phone_number ILIKE ${i}
                    OR a.tybid ILIKE ${i}
                    OR a.membership_number ILIKE ${i}
                )"""
            )
        if funded_only:
            conditions.append("w.balance > 0")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        return where, params

    async def list_accounts(
        self,
        q: Optional[str] = None,
        sort: str = DEFAULT_SORT,
        funded_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        sort = sort or DEFAULT_SORT
        if sort not in SORTS:
            raise Error(f"Invalid sort. Use one of: {', '.join(SORTS)}", 400)
        page = max(1, int(page))
        page_size = max(1, min(int(page_size), 100))
        offset = (page - 1) * page_size
        where, params = self._filters(q, funded_only)
        n = len(params)

        rows = await self.db.select(
            f"""
            WITH tx AS (
                SELECT account_id,
                       SUM(amount) FILTER (WHERE type = 'topup') AS topups_total,
                       SUM(amount) FILTER (WHERE type = 'debit') AS spend_total,
                       MAX(created_at) AS last_activity_at
                FROM wallet_transactions
                GROUP BY account_id
            )
            SELECT w.account_id, w.balance, a.first_name, a.last_name, a.email,
                   a.phone_number, a.tybid, a.membership_number,
                   COALESCE(tx.topups_total, 0) AS topups_total,
                   COALESCE(tx.spend_total, 0) AS spend_total,
                   tx.last_activity_at
            FROM wallets w
            JOIN accounts a ON a.id = w.account_id
            LEFT JOIN tx ON tx.account_id = w.account_id
            {where}
            ORDER BY {SORTS[sort]}
            LIMIT ${n + 1} OFFSET ${n + 2}
            """,
            (*params, page_size, offset),
        )
        # Totals cover the whole filtered set, not just this page.
        total_rows = await self.db.select(
            f"""
            SELECT COUNT(*) AS count, COALESCE(SUM(w.balance), 0) AS balance
            FROM wallets w
            JOIN accounts a ON a.id = w.account_id
            {where}
            """,
            tuple(params),
        )
        totals_row = dict(total_rows[0]) if total_rows else {}
        total = int(totals_row.get("count") or 0)

        return {
            "data": [
                {
                    "account_id": str(r["account_id"]),
                    "name": _name(r),
                    "email": r.get("email"),
                    "phone": r.get("phone_number"),
                    "tybid": r.get("tybid"),
                    "membership_number": r.get("membership_number"),
                    "balance": _money(r.get("balance")),
                    "last_activity_at": _iso(r.get("last_activity_at")),
                    "topups_total": _money(r.get("topups_total")),
                    "spend_total": _money(r.get("spend_total")),
                }
                for r in rows or []
            ],
            "meta": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size if total else 0,
            },
            "totals": {"balance": _money(totals_row.get("balance")), "count": total},
        }
