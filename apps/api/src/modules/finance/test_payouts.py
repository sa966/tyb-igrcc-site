"""Payouts per account from Paystack settlements, reconciliation against our
records, and the report search."""
from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.modules.finance.export import render_pdf, render_xlsx
from src.modules.finance.payouts import Payouts, payout_info, payout_sections, _bounds
from src.modules.finance.service import matches

pytestmark = pytest.mark.asyncio
D = Decimal


class _DB:
    def __init__(self, answers):
        self.answers = answers

    async def select(self, sql, params=(), format=True):
        for fragment, rows in self.answers:
            if fragment in sql:
                return rows
        return []


class _Paystack:
    def __init__(self, settlements, txns, settlement_txns=None):
        self.settlements, self.txns, self.settlement_txns = settlements, txns, settlement_txns or {}
        self.calls = []

    async def list_all(self, endpoint, params=None, max_pages=50):
        self.calls.append((endpoint, params))
        if endpoint == "/settlement":
            return self.settlements.get(params["subaccount"], [])
        if endpoint == "/transaction":
            return self.txns
        return self.settlement_txns.get(endpoint, [])


ACCOUNTS = [{"id": "aiq", "account_name": "AIQ Limited", "bank_name": "Stanbic", "account_number": "006", "paystack_subaccount_code": "ACCT_aiq"},
            {"id": "kitty", "account_name": "Kitty", "bank_name": "Ecobank", "account_number": "169", "paystack_subaccount_code": "ACCT_kitty"}]


def _db(ours=()):
    return _DB([("FROM payment_accounts", ACCOUNTS), ("WHERE p.reference = ANY", list(ours)), ("LOWER(g.name) = 'paystack'", [])])


async def test_payouts_are_totalled_per_account_including_the_main_balance():
    paystack = _Paystack({
        "ACCT_aiq": [{"id": 1, "settlement_date": "2026-10-21T10:00:00Z", "status": "success", "total_processed": 3,
                      "total_amount": 300000, "total_fees": 0, "deductions": 0, "effective_amount": 300000}],
        "ACCT_kitty": [{"id": 2, "settlement_date": "2026-10-21T10:00:00Z", "status": "pending", "total_processed": 3,
                        "total_amount": 2700000, "total_fees": 0, "deductions": 0, "effective_amount": 2700000}],
        "none": [{"id": 3, "settlement_date": "2026-10-20T10:00:00Z", "status": "success", "total_processed": 2,
                  "total_amount": 4000000, "total_fees": 60000, "deductions": 0, "effective_amount": 3940000}],
    }, txns=[])
    report = await Payouts(_db(), paystack).build({"start": "2026-10-21", "end": "2026-10-22"})
    by = {s["account"]: s for s in report["summary"]}
    assert by["AIQ Limited"]["net"] == D("3000.00") and by["Kitty"]["pending"] == D("27000.00")
    assert by["Main Paystack balance (not split)"]["fees"] == D("600.00")
    assert [p["id"] for p in report["payouts"]] == [1, 2, 3]  # newest first
    one = await Payouts(_db(), _Paystack(paystack.settlements, [])).build({"start": "2026-10-21", "end": "2026-10-22", "account": "aiq"})
    assert [s["account"] for s in one["summary"]] == ["AIQ Limited"] and one["reconciliation"] is None


async def test_reconciliation_sorts_every_paystack_transaction():
    txns = [
        {"reference": "PAY_A", "amount": 2000000, "fees": 30000, "paid_at": "2026-10-20T09:00:00Z", "customer": {"email": "a@x.com"}},
        {"reference": "PAY_B", "amount": 1000000, "fees": 15000, "paid_at": "2026-10-20T09:00:00Z", "customer": {"email": "b@x.com"}},
        {"reference": "PAY_C", "amount": 500050, "fees": 7501, "paid_at": "2026-10-20T09:00:00Z", "customer": {"email": "c@x.com"}},
    ]
    ours = [{"reference": "PAY_A", "gateway_transaction_id": None, "amount": D(20000), "status": "completed", "type_name": "Wallet Top-up", "payer": "Ada"},
            {"reference": "PAY_B", "gateway_transaction_id": None, "amount": D(10000), "status": "abandoned", "type_name": "Tee Time", "payer": "Bo"}]
    report = await Payouts(_db(ours), _Paystack({}, txns)).build({"start": "2026-10-21", "end": "2026-10-21"})
    rec = report["reconciliation"]
    assert rec["paystack"] == {"count": 3, "gross": D("35000.50"), "fees": D("525.01"), "net": D("34475.49")}
    assert rec["matched"] == {"count": 1, "amount": D("20000.00")}
    assert [m["reference"] for m in rec["missing_from_ours"]] == ["PAY_C"]
    assert [m["reference"] for m in rec["status_differs"]] == ["PAY_B"]
    content = render_xlsx("Payouts", payout_info(report), payout_sections(report))
    assert content[:2] == b"PK" and render_pdf("Payouts", payout_info(report), payout_sections(report))[:4] == b"%PDF"


def test_paystack_range_is_whole_club_days():
    assert _bounds(date(2026, 10, 20), date(2026, 10, 20)) == {"from": "2026-10-19T23:00:00.000Z", "to": "2026-10-20T23:00:00.000Z"}


def test_search_matches_text_and_amounts():
    assert matches("obi", "PAY_1", "Mr Ada Obi", amount=20000)
    assert matches("TYB/O001", "PAY_1", "", "TYB/O001", amount=1)
    assert matches("₦20,000", "PAY_1", amount=D("20000.00"))
    assert matches("20000", "PAY_1", amount=D("120000.00"))
    assert not matches("15000", "PAY_1", "Ada", amount=D("20000.00"))
    assert matches(None, amount=1)
