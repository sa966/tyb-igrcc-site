"""
Financial report arithmetic: cash and revenue are counted once each; wallet
top-ups are money held (not revenue); staff wallet credits are not cash;
refunds to wallets come off revenue.
"""
from datetime import date
from decimal import Decimal

import pytest

from src.modules.finance.export import sections, summary_rows, to_pdf, to_xlsx
from src.modules.finance.service import FinanceReport, parse_filters

D = Decimal
DAY = date(2026, 10, 20)


def pay(id, amount, type_code, channel, status="completed", fee=None, day=DAY):
    return {"id": id, "reference": f"PAY_{id}", "amount": D(amount), "status": status, "type_code": type_code,
            "type_name": type_code.replace("_", " ").title(), "channel": channel, "day": day, "fee": fee,
            "card_channel": "card" if channel == "paystack" else None, "paid_ts": day, "entry_mode": None,
            "title": "Mr", "first_name": "Ada", "last_name": "Obi", "membership_number": "TYB/O001"}


COLLECTED = [
    pay("t1", 20000, "wallet_topup", "paystack", fee=D("300")),   # money into a wallet
    pay("b1", 12000, "tee_time", "wallet"),                     # spent from that wallet
    pay("b2", 10000, "tee_time", "paystack", fee=D("150")),     # paid directly
    pay("m1", 150000, "membership", "manual"),                  # cash at the office
    pay("c1", 5000, "wallet_topup", "wallet_credit"),           # staff credit: not cash
]
REFUNDS = [{"amount": D(2000), "payment_id": "b2", "day": DAY, "type_code": "tee_time"}]


def test_cash_and_revenue_are_each_counted_once():
    s = FinanceReport._summary(COLLECTED, REFUNDS)
    assert s["cash_total"] == D(180000)            # 20,000 + 10,000 + 150,000; staff credit excluded
    assert s["cash_into_wallets"] == D(20000)
    assert s["cash_for_sales"] == D(160000)
    assert s["paid_from_wallets"] == D(12000)
    assert s["revenue_gross"] == D(172000)         # cash for sales + paid from wallets; top-up excluded
    assert s["refunds"] == D(2000)
    assert s["revenue_net"] == D(170000)
    assert s["paystack_fees"] == D(450)
    assert s["staff_wallet_credits"] == D(5000)
    # Cash for sales plus wallet spend always equals gross revenue.
    assert s["cash_for_sales"] + s["paid_from_wallets"] == s["revenue_gross"]


def test_revenue_by_type_and_daily_agree_with_the_summary():
    s = FinanceReport._summary(COLLECTED, REFUNDS)
    by_type = FinanceReport._by_type(COLLECTED, REFUNDS)
    sales = [r for r in by_type if r["code"] != "wallet_topup"]
    assert sum(r["net"] for r in sales) == s["revenue_net"]
    tee = next(r for r in by_type if r["code"] == "tee_time")
    assert tee["by_channel"] == {"wallet": D(12000), "paystack": D(10000)} and tee["refunds"] == D(2000)
    daily = FinanceReport._daily(DAY, DAY, COLLECTED, REFUNDS)
    assert daily[0]["cash_total"] == s["cash_total"] and daily[0]["revenue"] == s["revenue_gross"]
    assert daily[0]["into_wallets"] == D(20000) and daily[0]["refunds"] == D(2000)


def test_split_accounts_get_their_share_and_the_bearer_pays_the_paystack_fee():
    allocations = {"t1": [{"payment_account_id": "aiq", "account_name": "AIQ", "allocation_amount": D(2000),
                           "allocation_percentage": D(10), "is_primary": True},
                          {"payment_account_id": "kitty", "account_name": "Kitty", "allocation_amount": D(18000),
                           "allocation_percentage": D(90), "is_primary": False}]}
    rows = {r["account"]: r for r in FinanceReport._settlement(COLLECTED, allocations)}
    assert (rows["AIQ"]["amount"], rows["AIQ"]["fees"], rows["AIQ"]["net"]) == (D(2000), D(300), D(1700))
    assert (rows["Kitty"]["amount"], rows["Kitty"]["fees"], rows["Kitty"]["net"]) == (D(18000), D(0), D(18000))
    main = rows["Not split (main Paystack balance)"]
    assert (main["amount"], main["fees"], main["net"]) == (D(10000), D(150), D(9850))


def test_split_shares_follow_what_paystack_charged_and_missing_fees_use_the_local_rate():
    from src.modules.finance.service import paystack_fee
    assert paystack_fee(D(2000)) == D("30.00") and paystack_fee(D(20000)) == D("400.00") and paystack_fee(D(500000)) == D("2000")
    passed = {**pay("t9", 20000, "wallet_topup", "paystack"), "charged": D("20400"), "fee": None}
    allocations = {"t9": [{"payment_account_id": "aiq", "account_name": "AIQ", "allocation_amount": D(2000),
                           "allocation_percentage": D(10), "is_primary": True},
                          {"payment_account_id": "kitty", "account_name": "Kitty", "allocation_amount": D(18000),
                           "allocation_percentage": D(90), "is_primary": False}]}
    rows = {r["account"]: r for r in FinanceReport._settlement([passed], allocations)}
    assert rows["Kitty"]["amount"] == D("18360.00")
    assert rows["AIQ"]["amount"] == D("2040.00") and rows["AIQ"]["fees"] == paystack_fee(D("20400")) == D("406.00")


def test_filters_are_validated():
    with pytest.raises(Exception, match="start and end"):
        parse_filters({"start": "nope", "end": "2026-10-01"})
    with pytest.raises(Exception, match="before the start"):
        parse_filters({"start": "2026-11-02", "end": "2026-11-01"})
    with pytest.raises(Exception, match="Unknown channel"):
        parse_filters({"start": "2026-10-21", "end": "2026-10-21", "channels": "cheque"})
    f = parse_filters({"start": "2026-10-01", "end": "2026-10-31", "types": "tee_time,membership", "channels": ["paystack"]})
    assert f["types"] == ["tee_time", "membership"] and f["channels"] == ["paystack"]
    assert f["start"] == date(2026, 10, 1) and f["end"] == date(2026, 10, 31)
    with pytest.raises(Exception, match="366 days or fewer"):
        parse_filters({"start": "2024-01-01", "end": "2026-10-15"})
    # All time may span more than a year.
    assert parse_filters({"start": "2024-01-01", "end": "2026-10-15", "all_time": True})["start"] == date(2024, 1, 1)


@pytest.mark.asyncio
async def test_all_time_starts_on_the_first_payment_day():
    from src.modules.finance.service import resolve_all_time

    class _DB:
        async def select(self, sql, params=(), format=True):
            return [{"first_day": date(2026, 9, 30)}]

    out = await resolve_all_time(_DB(), {"start": "all", "end": "2026-10-22"})
    assert out["start"] == "2026-09-30" and out["all_time"] is True
    assert await resolve_all_time(_DB(), {"start": "2026-10-01"}) == {"start": "2026-10-01"}


def _report():
    s = FinanceReport._summary(COLLECTED, REFUNDS)
    zero = {"count": 0, "amount": D(0)}
    return {
        "filters": {"start": "2026-10-20", "end": "2026-10-20", "types": [], "channels": [], "account": None, "account_name": None},
        "summary": s,
        "by_type": FinanceReport._by_type(COLLECTED, REFUNDS),
        "by_channel": FinanceReport._by_channel(COLLECTED),
        "daily": FinanceReport._daily(DAY, DAY, COLLECTED, REFUNDS),
        "settlement": [],
        "received_by_purpose": FinanceReport._received_by_purpose(COLLECTED),
        "split_accounts": [{"key": "aiq", "account": "AIQ", "bank": "Stanbic 006", "share": D(2000), "fees": D(300), "net_share": D(1700), "payments": 1,
                            "payouts": 1, "paid_out": D(2000), "awaiting": D(0)},
                           {"key": "main", "account": "Not split (main Paystack balance)", "bank": "", "share": D(8000), "fees": D(150), "net_share": D(7850),
                            "payments": 1, "payouts": 0, "paid_out": None, "awaiting": None}],
        "payout_list": [],
        "split_accounts_error": None,
        "memberships": [],
        "tournaments": [],
        "tee_times": {"totals": {"bookings": 0, "players": 0, "member_seats": 0, "non_member_seats": 0, "checked_in": 0,
                                 "booked_value": D(0), "refunded": D(0)}, "by_status": [], "confirmed_paid_by": [],
                      "seat_differences": zero},
        "wallet": {"opening": D(0), "topup_paystack": {"count": 1, "amount": D(20000)}, "topup_staff": {"count": 1, "amount": D(5000)},
                   "refunds": {"count": 1, "amount": D(2000)}, "spend": {"count": 1, "amount": D(12000)}, "debit_staff": zero,
                   "closing": D(15000), "difference": D(0), "funded_wallets": 1, "wallets": 1},
        "outstanding": FinanceReport._outstanding(COLLECTED),
        "payments": [FinanceReport._ledger_row(p, REFUNDS) for p in COLLECTED],
        "wallet_ledger": [],
    }


def test_exports_build_and_include_every_section():
    report = _report()
    titles = [s[0] for s in sections(report)]
    assert titles == ["Summary", "Split accounts", "Daily", "Payments", "Payouts", "Wallet ledger"]
    rows = summary_rows(report)
    assert ["Total received", D(180000)] in rows and ["Total revenue", D(170000)] in rows
    # Money received by purpose adds up to the total received.
    purposes = rows[1:rows.index(["Total received", D(180000)])]
    assert sum(r[1] for r in purposes) == D(180000)
    assert to_xlsx(report)[:2] == b"PK"
    assert to_pdf(report)[:4] == b"%PDF"


def test_fees_passed_to_customers_are_not_taken_off_the_club():
    # Paystack charged price + fee (charges passed to the customer).
    passed = {**pay("t9", 20000, "wallet_topup", "paystack", fee=D("300")), "charged": D("20300")}
    absorbed = {**pay("t8", 10000, "tee_time", "paystack", fee=D("150")), "charged": D("10000")}
    s = FinanceReport._summary([passed, absorbed], [])
    assert s["paystack_charged"] == D("30300")
    assert s["fees_paid_by_customers"] == D("300") and s["fees_paid_by_club"] == D("150")
    assert s["net_cash_after_fees"] == D("29850")


@pytest.mark.asyncio
async def test_wallet_balances_tally_with_the_live_wallet_total():
    class _DB:
        async def select(self, sql, params=(), format=True):
            if "FROM wallets" in sql:
                return [{"total": D(438754), "funded": 24, "wallets": 30}]
            if "GROUP BY 1, 2" in sql:
                return [
                    {"kind": "topup_paystack", "after_period": False, "n": 17, "amount": D(528754)},
                    {"kind": "spend", "after_period": False, "n": 25, "amount": D(105000)},
                    {"kind": "topup_paystack", "after_period": True, "n": 1, "amount": D(20000)},
                    {"kind": "spend", "after_period": True, "n": 1, "amount": D(5000)},
                ]
            return [{"funded": 23}]

    w = await FinanceReport(_DB())._wallet(date(2026, 9, 30), date(2026, 10, 21))
    assert w["closing"] == D(438754) - D(20000) + D(5000)          # live total less what moved afterwards
    assert w["opening"] + D(528754) - D(105000) == w["closing"]
    assert w["opening"] == D(0) and w["funded_wallets"] == 23


async def test_membership_report_counts_joining_fees_and_yearly_subscriptions():
    from unittest.mock import AsyncMock, Mock

    db = Mock()
    db.select = AsyncMock(return_value=[
        {"payment_id": "j1", "plan_name": "Individual Male"},
        {"payment_id": "y1", "plan_name": "Individual Male"},
    ])
    report = FinanceReport(db)
    collected = [
        pay("j1", 1000000, "membership", "paystack"),
        pay("y1", 70000, "annual_subscription", "paystack"),
        pay("t1", 10000, "tee_time", "paystack"),
    ]
    rows = await report._memberships(collected)
    assert len(rows) == 1 and rows[0]["count"] == 2 and rows[0]["amount"] == D(1070000)


@pytest.mark.asyncio
async def test_simple_report_lists_only_annual_subscriptions_and_tee_times(mock_db):
    rows = [
        {**pay("a1", 70000, "annual_subscription", "paystack"), "fee_kind": "annual"},
        {**pay("a2", 70000, "membership", "paystack"), "fee_kind": "annual"},   # paid before the own type
        {**pay("j1", 1000000, "membership", "paystack"), "fee_kind": None},     # joining fee: not listed
        pay("t1", 10000, "tee_time", "wallet"),
        pay("x1", 5000, "wallet_topup", "paystack"),
        pay("f1", 70000, "annual_subscription", "paystack", status="failed"),
    ]
    report = FinanceReport(mock_db)
    report.db.select = pytest.importorskip("unittest.mock").AsyncMock(return_value=rows)
    report._refunds = pytest.importorskip("unittest.mock").AsyncMock(
        return_value=[{"amount": D(2000), "payment_id": "t1", "day": DAY, "type_code": "tee_time"}])
    out = await report.simple({"start": "2026-10-01", "end": "2026-10-31"})
    assert out["annual_subscription"]["count"] == 2 and out["annual_subscription"]["amount"] == D(140000)
    assert out["tee_time"]["amount"] == D(10000) and out["tee_time"]["refunded"] == D(2000)
    assert out["tee_time"]["net"] == D(8000)
    assert out["total"]["net"] == D(148000)


def test_simple_report_downloads_as_pdf_and_excel():
    from src.modules.finance.export import render_pdf, render_xlsx, simple_info, simple_sections

    row = {"date": DAY, "reference": "PAY_1", "member": "Ada Obi", "membership_number": "TYB/O001",
           "channel": "Paystack", "amount": D(70000), "refunded": D(0)}
    section = {"rows": [row], "count": 1, "amount": D(70000), "refunded": D(0), "net": D(70000)}
    report = {"filters": {"start": "2026-01-01", "end": "2026-12-31"}, "annual_subscription": section,
              "tee_time": {**section, "rows": []}, "total": {"amount": D(70000), "refunded": D(0), "net": D(70000)}}
    title = "Annual subscriptions and tee times"
    assert render_pdf(title, simple_info(report), simple_sections(report))[:4] == b"%PDF"
    assert render_xlsx(title, simple_info(report), simple_sections(report))[:2] == b"PK"


def test_simple_report_can_be_one_kind_only():
    from src.modules.finance.export import simple_sections

    empty = {"rows": [], "count": 0, "amount": D(0), "refunded": D(0), "net": D(0)}
    report = {"filters": {"start": "2026-01-01", "end": "2026-12-31"}, "annual_subscription": empty, "tee_time": empty,
              "total": {"amount": D(0), "refunded": D(0), "net": D(0)}}
    assert [s[0] for s in simple_sections(report, "annual_subscription")] == ["Annual subscriptions"]
    assert [s[0] for s in simple_sections(report, "tee_time")] == ["Tee times"]
    assert [s[0] for s in simple_sections(report)] == ["Summary", "Annual subscriptions", "Tee times"]


def test_simple_report_files_with_and_without_a_total():
    from src.modules.finance.export import simple_sections

    row = {"date": DAY, "reference": "PAY_1", "member": "Ada Obi", "membership_number": "TYB/O001",
           "channel": "Paystack", "amount": D(70000), "refunded": D(5000)}
    section = {"rows": [row], "count": 1, "amount": D(70000), "refunded": D(5000), "net": D(65000)}
    empty = {"rows": [], "count": 0, "amount": D(0), "refunded": D(0), "net": D(0)}
    report = {"filters": {"start": "2026-01-01", "end": "2026-12-31"}, "annual_subscription": section, "tee_time": empty,
              "total": {"amount": D(70000), "refunded": D(5000), "net": D(65000)}}
    _, header, plain, _, flag = simple_sections(report, "annual_subscription")[0]
    assert header == ["Date", "Member", "Membership no.", "Paid by", "Amount (NGN)", "Paid for by"]   # no reference, no refunded column
    assert len(plain) == 1 and flag is False
    _, _, rows, _, flag = simple_sections(report, "annual_subscription", totals=True)[0]
    assert flag is True
    assert [r[0] for r in rows][1:] == ["Total (1 payments)", "Less refunds", "Total after refunds"]
    assert rows[1][4] == D(70000) and rows[2][4] == D(-5000) and rows[3][4] == D(65000)


@pytest.mark.asyncio
async def test_simple_report_resolves_member_and_payer_for_every_row(mock_db):
    # Member resolves from the credited membership holder (reliable for both
    # ordinary renewals and pay-for-member); the payer is named only when someone
    # else paid; the member column is never blank.
    from unittest.mock import AsyncMock
    base = {"fee_kind": "annual", "title": None, "first_name": None, "last_name": None,
            "membership_number": None, "paid_for_other": True}
    rows = [
        # Pay-for-member: member from the membership holder; payer named.
        {**pay("pm1", 70000, "annual_subscription", "paystack"), **base,
         "member_account_id": "A", "payer_account_id": "B",
         "mem_first_name": "Ada", "mem_last_name": "Obi", "mem_membership_number": "TYB/O001",
         "pyr_title": "Mr", "pyr_first_name": "Ben", "pyr_last_name": "Pay", "pyr_membership_number": "TYB/P009"},
        # Tagged paid_for_other but the payer *is* the credited member: no payer line.
        {**pay("pm2", 70000, "annual_subscription", "paystack"), **base,
         "member_account_id": "C", "payer_account_id": "C",
         "mem_first_name": "Sam", "mem_last_name": "Low", "mem_membership_number": "TYB/L010",
         "pyr_first_name": "Sam", "pyr_last_name": "Low", "pyr_membership_number": "TYB/L010"},
        # Nothing resolves (stale ids): member is never blank.
        {**pay("pm3", 70000, "annual_subscription", "paystack"), **base,
         "member_account_id": None, "payer_account_id": "Z"},
    ]
    report = FinanceReport(mock_db)
    report.db.select = AsyncMock(return_value=rows)
    report._refunds = AsyncMock(return_value=[])
    out = await report.simple({"start": "2026-10-01", "end": "2026-10-31"})
    rr = out["annual_subscription"]["rows"]
    assert rr[0]["member"] == "Ada Obi" and rr[0]["membership_number"] == "TYB/O001"
    assert rr[0]["paid_by_member"] == "Mr Ben Pay (TYB/P009)"
    assert (rr[0]["account_id"], rr[0]["payer_account_id"]) == ("A", "B")
    assert rr[1]["member"] == "Sam Low" and rr[1]["paid_by_member"] == ""     # self-pay: no payer line
    assert rr[1]["account_id"] == "C" and rr[1]["payer_account_id"] is None
    assert rr[2]["member"] == "Unknown member" and not rr[2]["paid_by_member"]
    assert rr[2]["account_id"] is None and rr[2]["payer_account_id"] is None
