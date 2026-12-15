"""
Client-approved membership rules: calendar-year periods, renewal from 1 Nov,
a new row per paid year, no overlapping active rows, one permanent
membership number per person, and "Expired (2025)" labels for lapsed years.
"""
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.membership.period import (MembershipYearAlreadyCovered,
                                           activate_membership_row,
                                           activation_period,
                                           apple_renewal_period,
                                           calendar_period,
                                           join_bonus_period,
                                           create_pending_membership,
                                           ensure_account_membership_number,
                                           history_status_sql,
                                           membership_display_status,
                                           resolve_coverage_year)
from src.modules.membership.util import get_status_for_year

pytestmark = pytest.mark.asyncio


def _row(start, end, status="active", rid="r1", plan="p1"):
    return {"id": rid, "status": status, "start_date": start, "end_date": end,
            "membership_plan_id": plan}


# --- calendar periods -------------------------------------------------------


async def test_period_is_the_calendar_year():
    assert calendar_period(2026) == (date(2026, 1, 1), date(2026, 12, 31))


async def test_joining_mid_year_starts_on_join_date_and_ends_31_dec():
    assert calendar_period(2026, date(2026, 3, 15)) == (date(2026, 3, 15), date(2026, 12, 31))
    # A join date outside the year doesn't move the start.
    assert calendar_period(2027, date(2026, 11, 20)) == (date(2027, 1, 1), date(2027, 12, 31))


# --- which year a subscription pays for -------------------------------------


async def test_non_member_pays_for_this_year():
    assert resolve_coverage_year(date(2026, 3, 5), []) == 2026


async def test_active_member_cannot_renew_before_1_november():
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31))]
    with pytest.raises(HTTPException) as exc:
        resolve_coverage_year(date(2026, 10, 31), rows)
    assert exc.value.status_code == 400
    assert "1 November 2026" in str(exc.value.detail)


async def test_renewal_opens_1_november_for_next_year():
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31))]
    assert resolve_coverage_year(date(2026, 11, 1), rows) == 2027


async def test_already_renewed_is_blocked():
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31)),
            _row(date(2027, 1, 1), date(2027, 12, 31), rid="r2")]
    with pytest.raises(HTTPException) as exc:
        resolve_coverage_year(date(2026, 11, 20), rows)
    assert "already renewed for 2027" in str(exc.value.detail)


async def test_overlap_blocked_across_plans():
    # Active on a different plan still blocks a second active row.
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31), plan="other-plan")]
    with pytest.raises(HTTPException):
        resolve_coverage_year(date(2026, 6, 1), rows, requested_year=2026)


async def test_legacy_30x_months_row_running_into_next_year_blocks_renewal():
    rows = [_row(date(2026, 3, 1), date(2027, 2, 24))]
    with pytest.raises(HTTPException):
        resolve_coverage_year(date(2026, 11, 10), rows)


async def test_pending_and_expired_rows_do_not_block():
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31), status="pending"),
            _row(date(2025, 1, 1), date(2025, 12, 31), status="expired")]
    assert resolve_coverage_year(date(2026, 4, 1), rows) == 2026


async def test_requested_year_rules():
    assert resolve_coverage_year(date(2026, 11, 2), [], requested_year=2027) == 2027
    with pytest.raises(HTTPException):
        resolve_coverage_year(date(2026, 10, 2), [], requested_year=2027)
    with pytest.raises(HTTPException):
        resolve_coverage_year(date(2026, 11, 2), [], requested_year=2028)
    with pytest.raises(HTTPException):
        resolve_coverage_year(date(2026, 11, 2), [], requested_year=2025)


# --- period fixed at activation ---------------------------------------------


async def test_renewal_paid_in_november_starts_1_jan_next_year():
    pending = _row(date(2027, 1, 1), date(2027, 12, 31), status="pending", rid="new")
    current = _row(date(2026, 1, 1), date(2026, 12, 31), rid="old")
    assert activation_period(pending, date(2026, 11, 10), [current]) == (
        date(2027, 1, 1), date(2027, 12, 31))


async def test_mid_year_join_period_starts_on_activation_not_subscribe_date():
    pending = _row(date(2026, 3, 1), date(2026, 12, 31), status="pending", rid="new")
    assert activation_period(pending, date(2026, 3, 5), []) == (
        date(2026, 3, 5), date(2026, 12, 31))


async def test_checkout_started_in_december_paid_in_january_covers_new_year():
    pending = _row(date(2026, 12, 20), date(2026, 12, 31), status="pending", rid="new")
    assert activation_period(pending, date(2027, 1, 3), []) == (
        date(2027, 1, 3), date(2027, 12, 31))


async def test_second_paid_checkout_for_a_covered_year_is_not_moved_to_next_year():
    pending = _row(date(2026, 5, 1), date(2026, 12, 31), status="pending", rid="new")
    current = _row(date(2026, 2, 1), date(2026, 12, 31), rid="old")
    with pytest.raises(MembershipYearAlreadyCovered) as exc:
        activation_period(pending, date(2026, 5, 2), [current])
    assert exc.value.year == 2026 and exc.value.covering_ids == ["old"]


async def test_duplicate_renewal_for_an_already_renewed_year_is_flagged():
    pending = _row(date(2027, 1, 1), date(2027, 12, 31), status="pending", rid="new")
    renewed = _row(date(2027, 1, 1), date(2027, 12, 31), rid="renewed")
    with pytest.raises(MembershipYearAlreadyCovered) as exc:
        activation_period(pending, date(2026, 11, 20), [renewed])
    assert exc.value.year == 2027


# --- joining from 1 November -------------------------------------------------


async def test_new_member_joining_in_november_also_gets_next_year():
    pending = _row(date(2026, 11, 3), date(2026, 12, 31), status="pending", rid="new")
    assert activation_period(pending, date(2026, 11, 5), []) == (
        date(2026, 11, 5), date(2026, 12, 31))
    assert join_bonus_period(pending, date(2026, 11, 5), []) == (
        date(2027, 1, 1), date(2027, 12, 31))


async def test_checkout_in_october_confirmed_on_1_november_gets_next_year():
    pending = _row(date(2026, 10, 30), date(2026, 12, 31), status="pending", rid="new")
    assert join_bonus_period(pending, date(2026, 11, 1), []) == (
        date(2027, 1, 1), date(2027, 12, 31))


async def test_joining_before_november_gets_no_bonus_year():
    pending = _row(date(2026, 10, 30), date(2026, 12, 31), status="pending", rid="new")
    assert join_bonus_period(pending, date(2026, 10, 31), []) is None


async def test_renewal_in_november_is_unchanged_and_gets_no_bonus():
    pending = _row(date(2027, 1, 1), date(2027, 12, 31), status="pending", rid="new")
    current = _row(date(2026, 1, 1), date(2026, 12, 31), rid="old")
    assert activation_period(pending, date(2026, 11, 10), [current]) == (
        date(2027, 1, 1), date(2027, 12, 31))
    assert join_bonus_period(pending, date(2026, 11, 10), [current]) is None


async def test_november_joiner_already_holding_next_year_gets_no_second_copy():
    pending = _row(date(2026, 11, 3), date(2026, 12, 31), status="pending", rid="new")
    next_year = _row(date(2027, 1, 1), date(2027, 12, 31), rid="ny")
    assert join_bonus_period(pending, date(2026, 11, 5), [next_year]) is None


async def test_november_join_rows_keep_active_today_rule():
    from src.modules.membership.active import membership_row_is_active

    this_year = _row(date(2026, 11, 5), date(2026, 12, 31))
    next_year = _row(date(2027, 1, 1), date(2027, 12, 31))
    assert membership_row_is_active(this_year, date(2026, 11, 5))
    assert not membership_row_is_active(next_year, date(2026, 11, 5))
    assert membership_row_is_active(next_year, date(2027, 6, 1))
    assert membership_display_status(next_year, date(2026, 11, 5)) == "Upcoming (2027)"


async def test_activation_in_november_inserts_linked_next_year_row():
    db = _db([
        _LOCK,                               # per-person advisory lock
        [{"status": "pending"}],             # fresh status
        [],                                  # other active rows
        [{"membership_number": "R100"}],     # number (activation)
        [{"id": "new"}],                     # UPDATE ... RETURNING
        [{"membership_number": "R100"}],     # number (linked row)
        [{"id": "linked"}],                  # INSERT ... RETURNING
    ])
    pending = {**_row(date(2026, 11, 3), date(2026, 12, 31), status="pending", rid="new"),
               "account_id": "a1", "payment_id": "pay1", "auto_renewal": False}
    result = await activate_membership_row(db, pending, date(2026, 11, 5))
    assert (result["start_date"], result["end_date"]) == (date(2026, 11, 5), date(2026, 12, 31))
    assert result["coverage_end_date"] == date(2027, 12, 31)
    assert result["linked_membership_id"] == "linked"
    insert_sql, params = db.select.await_args_list[6].args
    assert insert_sql.strip().startswith("INSERT INTO account_memberships")
    assert "ON CONFLICT DO NOTHING" in insert_sql
    assert params[3] == "active" and params[4:6] == (date(2027, 1, 1), date(2027, 12, 31))
    assert params[8] == "pay1"  # linked to the same payment


async def test_activation_redelivery_does_not_insert_linked_row_twice():
    db = _db([
        _LOCK,
        [{"status": "pending"}],
        [],
        [{"membership_number": "R100"}],
        [],                                  # UPDATE matched nothing (already active)
    ])
    pending = {**_row(date(2026, 11, 3), date(2026, 12, 31), status="pending", rid="new"),
               "account_id": "a1", "payment_id": "pay1"}
    result = await activate_membership_row(db, pending, date(2026, 11, 5))
    assert "linked_membership_id" not in result
    assert db.select.await_count == 5


# --- Apple renewals -----------------------------------------------------------


async def test_apple_renewal_in_new_year_creates_that_years_row():
    last_year = [_row(date(2026, 3, 5), date(2026, 12, 31))]
    # get_active_rows only returns rows ending this year or later
    assert apple_renewal_period(date(2027, 3, 5), []) == (date(2027, 1, 1), date(2027, 12, 31))
    assert apple_renewal_period(date(2026, 12, 1), last_year) == (
        date(2027, 1, 1), date(2027, 12, 31))


async def test_apple_renewal_extends_to_next_uncovered_year():
    # Legacy Apple renewals land on Apple's anniversary (any month): the
    # member has paid, so cover moves to the next free calendar year even
    # before the 1 November renewal window opens.
    rows = [_row(date(2026, 1, 1), date(2026, 12, 31))]
    assert apple_renewal_period(date(2026, 6, 1), rows) == (
        date(2027, 1, 1), date(2027, 12, 31))
    both = rows + [_row(date(2027, 1, 1), date(2027, 12, 31), rid="r2")]
    assert apple_renewal_period(date(2026, 11, 5), both) == (
        date(2028, 1, 1), date(2028, 12, 31))


async def test_apple_renewal_ignores_non_active_rows_and_has_a_horizon():
    cancelled = [_row(date(2026, 1, 1), date(2026, 12, 31), status="cancelled")]
    assert apple_renewal_period(date(2026, 6, 1), cancelled) == (
        date(2026, 1, 1), date(2026, 12, 31))
    many = [
        _row(date(y, 1, 1), date(y, 12, 31), rid=f"r{y}") for y in range(2026, 2032)
    ]
    assert apple_renewal_period(date(2026, 6, 1), many) is None


# --- DB helpers ---------------------------------------------------------------


def _db(select_side_effect):
    db = Mock()
    db.select = AsyncMock(side_effect=select_side_effect)
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    db.transaction = Mock(return_value=tx)
    return db


_LOCK = [{"pg_advisory_xact_lock": ""}]


async def test_existing_person_number_is_reused():
    db = _db([[{"membership_number": "R100"}]])
    assert await ensure_account_membership_number(db, "a1") == "R100"
    assert db.select.await_count == 1


async def test_membership_number_is_tyb_slash_tybid():
    db = _db([[{"membership_number": "TYB000000042", "tybid": "E118"}]])
    assert await ensure_account_membership_number(db, "a1") == "TYB/E118"


async def test_new_member_without_tybid_is_given_one():
    db = _db([[{"membership_number": None, "tybid": None, "last_name": "Edoka"}], [{"tybid": "E120"}]])
    with patch("src.utils.identifiers.generate_tybid_batch", new=AsyncMock(return_value=["E120"])):
        assert await ensure_account_membership_number(db, "a1") == "TYB/E120"
    update_sql = db.select.await_args_list[1].args[0]
    assert "SET tybid" in update_sql and "tybid IS NULL" in update_sql


async def test_subscribing_inserts_a_new_row_and_never_rewrites_history():
    db = _db([
        [{"membership_number": "R100"}],  # person's number
        [],                                # no reusable pending checkout
        [{"id": "new-row"}],               # INSERT ... RETURNING
    ])
    mid = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2027,
        today=date(2026, 11, 3), payment_id="pay1",
    )
    assert mid == "new-row"
    insert_sql, params = db.select.await_args_list[2].args
    assert insert_sql.strip().startswith("INSERT INTO account_memberships")
    assert "'pending'" in insert_sql
    assert params[2] == "R100"
    assert params[3] == date(2027, 1, 1) and params[4] == date(2027, 12, 31)
    assert not any("UPDATE account_memberships" in c.args[0] for c in db.select.await_args_list)


async def test_retrying_checkout_reuses_only_the_unpaid_pending_row():
    db = _db([[{"membership_number": "R100"}], [{"id": "pending-1"}], [{"id": "pending-1"}]])
    mid = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026,
        today=date(2026, 4, 1), payment_id="pay2",
    )
    assert mid == "pending-1"
    reuse_sql = db.select.await_args_list[1].args[0]
    assert "'pending'" in reuse_sql
    assert "UPDATE account_memberships" in db.select.await_args_list[2].args[0]


async def test_activation_writes_calendar_period_and_person_number():
    db = _db([
        _LOCK,
        [{"status": "pending"}],
        [_row(date(2026, 1, 1), date(2026, 12, 31), rid="old")],  # other active rows
        [{"membership_number": "R100"}],
        [{"id": "new"}],
    ])
    pending = {**_row(date(2027, 1, 1), date(2027, 12, 31), status="pending", rid="new"),
               "account_id": "a1"}
    update = await activate_membership_row(db, pending, date(2026, 11, 15))
    assert update["status"] == "active"
    assert (update["start_date"], update["end_date"]) == (date(2027, 1, 1), date(2027, 12, 31))
    assert update["membership_number"] == "R100"
    assert "pg_advisory_xact_lock(hashtext('membership:'" in db.select.await_args_list[0].args[0]
    sql = db.select.await_args_list[4].args[0]
    assert "UPDATE account_memberships" in sql and "<> 'active'" in sql


async def test_activation_is_idempotent_for_already_active_rows():
    db = _db([])
    assert await activate_membership_row(db, {"id": "m", "status": "active"}) == {}
    db.select.assert_not_awaited()


# --- service wiring -----------------------------------------------------------


async def test_subscribe_in_october_with_active_year_is_refused(mock_db):
    from src.modules.membership.service import MembershipService

    svc = MembershipService(mock_db)
    mock_db.select = AsyncMock(return_value=[_row(date(2026, 1, 1), date(2026, 12, 31))])
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 10, 10)):
        with pytest.raises(HTTPException) as exc:
            await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert exc.value.status_code == 400


async def test_subscribe_in_november_books_next_year(mock_db):
    from src.modules.membership.service import MembershipService

    svc = MembershipService(mock_db)
    mock_db.select = AsyncMock(return_value=[_row(date(2026, 1, 1), date(2026, 12, 31))])
    svc.get_data = AsyncMock(side_effect=lambda table, **kw: {
        "membership_plans": {"id": "p1", "plan_name": "Full", "base_price": 100, "recurring_fee": 100,
                             "discount_percentage": 0, "is_active": True},
        "accounts": {"id": "a1", "email": "a@x.com", "tybid": "A001"},
        "payment_types": {"id": "pt"},
    }.get(table))
    svc.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "pay1", "amount": 100, "payment_reference": "ref"})
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.service.create_pending_membership",
               new=AsyncMock(return_value="new-row")) as create:
        cache.get = AsyncMock(return_value=None)
        result = await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert result["membership_id"] == "new-row"
    assert result["coverage_year"] == 2027
    assert create.await_args.kwargs["year"] == 2027


async def test_confirm_duplicate_membership_payment_refunds_to_wallet(mock_db):
    from src.modules.membership.service import MembershipService

    svc = MembershipService(mock_db)
    m_row = {"id": "m2", "account_id": "a1", "membership_plan_id": "p1", "status": "pending",
             "payment_id": "pay2", "start_date": date(2026, 5, 1), "end_date": date(2026, 12, 31)}
    svc.get_data = AsyncMock(side_effect=lambda table, **kw: {
        "account_memberships": m_row,
        "payments": {"id": "pay2", "reference": "ref2", "status": "completed", "amount": 100},
    }.get(table))
    svc.payment_manager.verify_payment = AsyncMock(return_value={"status": "success"})
    svc.payment_manager.refund_duplicate_membership_payment = AsyncMock(
        return_value={"refund_amount": 100.0})
    svc._push_dashboard_refresh = AsyncMock()
    svc.notification_service.publish_user_notification = AsyncMock()
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    with patch("src.modules.membership.service.activate_membership_row",
               new=AsyncMock(side_effect=MembershipYearAlreadyCovered(2026, ["m1"]))):
        result = await svc.confirm_payment_and_activate("m2")
    assert result["status"] == "refunded"
    assert result["reason"] == "duplicate_membership_payment"
    svc.payment_manager.refund_duplicate_membership_payment.assert_awaited_once()
    assert svc.payment_manager.refund_duplicate_membership_payment.await_args.args[1:] == ("pay2", 2026)
    svc.notification_service.publish_user_notification.assert_not_awaited()


# --- past-year labels -----------------------------------------------------------


async def test_display_status_labels():
    today = date(2026, 10, 10)
    assert membership_display_status(_row(date(2025, 1, 1), date(2025, 12, 31)), today) == "Expired (2025)"
    assert membership_display_status(_row(date(2025, 1, 1), date(2025, 12, 31), status="expired"), today) == "Expired (2025)"
    assert membership_display_status(_row(date(2026, 1, 1), date(2026, 12, 31)), today) == "Active"
    assert membership_display_status(_row(date(2027, 1, 1), date(2027, 12, 31)), today) == "Upcoming (2027)"
    # Imported register markers keep their meaning.
    assert membership_display_status(_row(date(2024, 1, 1), date(2024, 12, 31), status="paid"), today) == "Paid"


async def test_report_year_status_marks_lapsed_years():
    rows = [_row(date(2025, 1, 1), date(2025, 12, 31), status="active"),
            _row(date(2026, 1, 1), date(2026, 12, 31), status="active", rid="r2"),
            _row(date(2024, 1, 1), date(2024, 12, 31), status="paid", rid="r3")]
    today = date(2026, 10, 10)
    assert get_status_for_year(rows, 2025, today=today) == "Expired (2025)"
    assert get_status_for_year(rows, 2026, today=today) == "Active"
    assert get_status_for_year(rows, 2024, today=today) == "Paid"


async def test_history_sql_relabels_only_lapsed_active_or_expired():
    sql = history_status_sql("h", date(2026, 10, 10))
    assert "'2026-10-10'::date" in sql
    assert "('active', 'expired')" in sql and "Expired (" in sql


# --- checkout / activation races ------------------------------------------------


class _FakeMembershipDB:
    """Tiny in-memory stand-in for the account_memberships queries used by
    period.py, with a real per-account lock emulating pg_advisory_xact_lock
    (held until the outermost transaction() exits)."""

    def __init__(self, rows=None):
        import asyncio
        self.rows = [dict(r) for r in rows or []]
        self._locks = {}
        self._held = {}  # task -> [locks]
        self._depth = {}
        self._asyncio = asyncio
        self._n = 0

    def transaction(self):
        from contextlib import asynccontextmanager
        db = self

        @asynccontextmanager
        async def _tx():
            task = db._asyncio.current_task()
            db._depth[task] = db._depth.get(task, 0) + 1
            try:
                yield
            finally:
                db._depth[task] -= 1
                if db._depth[task] == 0:
                    for lock in db._held.pop(task, []):
                        lock.release()
        return _tx()

    async def select(self, sql, params=()):
        await self._asyncio.sleep(0)  # let concurrent tasks interleave
        sql_n = " ".join(sql.split())
        if "pg_advisory_xact_lock" in sql_n:
            lock = self._locks.setdefault(params[0], self._asyncio.Lock())
            task = self._asyncio.current_task()
            if lock not in self._held.get(task, []):
                await lock.acquire()
                self._held.setdefault(task, []).append(lock)
            return [{"pg_advisory_xact_lock": ""}]
        if sql_n.startswith("SELECT membership_number") and "FROM accounts" in sql_n:
            return [{"membership_number": "R100"}]
        if sql_n.startswith("SELECT status FROM account_memberships WHERE id"):
            return [{"status": r["status"]} for r in self.rows if r["id"] == params[0]]
        if "AND end_date >= $2::date" in sql_n:  # get_active_rows
            return [dict(r) for r in self.rows
                    if r["account_id"] == params[0] and r["status"] == "active"
                    and r["end_date"] >= params[1]]
        if "= 'pending'" in sql_n and sql_n.startswith("SELECT id"):  # reusable pending
            acc, plan, year, pay = params
            return [{"id": r["id"]} for r in reversed(self.rows)
                    if r["account_id"] == acc and r["membership_plan_id"] == plan
                    and r["status"] == "pending" and r["start_date"].year == year
                    and (r["payment_id"] is None or r["payment_id"] == pay)][:1]
        if sql_n.startswith("UPDATE account_memberships SET start_date"):  # reuse claim
            for r in self.rows:
                if (r["id"] == params[0] and r["status"] == "pending"
                        and (r["payment_id"] is None or r["payment_id"] == params[5])):
                    r.update(start_date=params[1], end_date=params[2], payment_id=params[5])
                    return [{"id": r["id"]}]
            return []
        if sql_n.startswith("INSERT INTO account_memberships"):
            cols = sql_n.split("(", 1)[1].split(")", 1)[0].split(", ")
            row = dict(zip(cols, params))
            if "'pending'" in sql_n:
                row = {"account_id": params[0], "membership_plan_id": params[1],
                       "status": "pending", "start_date": params[3], "end_date": params[4],
                       "payment_id": params[7]}
            self._n += 1
            row["id"] = f"m{self._n}"
            self.rows.append(row)
            return [{"id": row["id"]}]
        if sql_n.startswith("UPDATE account_memberships SET status"):
            cols = [c.split(" = ")[0] for c in sql_n.split("SET ", 1)[1].split(", updated_at")[0].split(", ")]
            for r in self.rows:
                if r["id"] == params[0] and r["status"] != "active":
                    r.update(dict(zip(cols, params[1:])))
                    return [{"id": r["id"]}]
            return []
        raise AssertionError(f"unexpected SQL: {sql_n[:80]}")


async def test_abandoned_checkout_completed_after_retry_keeps_both_payments_linked():
    """P1 started and 'abandoned', P2 started for the same plan/year, then
    P1 is actually paid after P2: P1 must still find its own row (not be
    orphaned by P2 re-pointing the pending row)."""
    db = _FakeMembershipDB()
    today = date(2026, 4, 1)
    m1 = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026, today=today,
        payment_id="pay1")
    m2 = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026, today=today,
        payment_id="pay2")
    assert m1 != m2
    by_payment = {r["payment_id"]: r for r in db.rows}
    assert by_payment["pay1"]["id"] == m1 and by_payment["pay2"]["id"] == m2

    # P1's success event arrives after P2 was started: its row is still there.
    p1_row = {**by_payment["pay1"]}
    result = await activate_membership_row(db, p1_row, date(2026, 4, 2))
    assert result["status"] == "active"
    assert next(r for r in db.rows if r["id"] == m1)["status"] == "active"

    # If P2 is paid too, it goes down the duplicate-refund path.
    with pytest.raises(MembershipYearAlreadyCovered):
        await activate_membership_row(db, {**by_payment["pay2"]}, date(2026, 4, 3))


async def test_checkout_reuses_an_unpaid_pending_row_or_its_own():
    db = _FakeMembershipDB()
    m0 = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026,
        today=date(2026, 4, 1), payment_id=None)
    m1 = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026,
        today=date(2026, 4, 1), payment_id="pay1")
    assert m1 == m0 and db.rows[0]["payment_id"] == "pay1"
    again = await create_pending_membership(
        db, account_id="a1", membership_plan_id="p1", year=2026,
        today=date(2026, 4, 1), payment_id="pay1")
    assert again == m1 and len(db.rows) == 1


async def test_concurrent_activations_on_different_plans_cannot_both_win():
    import asyncio

    pending = [
        {"id": "x1", "account_id": "a1", "membership_plan_id": "planA", "status": "pending",
         "start_date": date(2026, 4, 1), "end_date": date(2026, 12, 31), "payment_id": "pA"},
        {"id": "x2", "account_id": "a1", "membership_plan_id": "planB", "status": "pending",
         "start_date": date(2026, 4, 1), "end_date": date(2026, 12, 31), "payment_id": "pB"},
    ]
    db = _FakeMembershipDB(pending)
    results = await asyncio.gather(
        *(activate_membership_row(db, dict(p), date(2026, 4, 2)) for p in pending),
        return_exceptions=True,
    )
    wins = [r for r in results if isinstance(r, dict) and r.get("status") == "active"]
    dups = [r for r in results if isinstance(r, MembershipYearAlreadyCovered)]
    assert len(wins) == 1 and len(dups) == 1
    assert [r["id"] for r in db.rows if r["status"] == "active"].__len__() == 1


async def test_activation_unique_violation_uses_a_savepoint():
    """Inside an outer transaction the failing UPDATE runs in a savepoint, so
    the caller's transaction stays usable; the caller gets a 409."""
    from contextlib import asynccontextmanager

    from src.core.database import current_connection

    entered = []

    class _Conn:
        def is_in_transaction(self):
            return True

        def transaction(self):
            @asynccontextmanager
            async def _sp():
                entered.append("savepoint")
                try:
                    yield
                except Exception:
                    entered.append("rolled back to savepoint")
                    raise
            return _sp()

    class UniqueViolation(Exception):
        pass

    db = _db([
        _LOCK,
        [{"status": "pending"}],
        [],
        [{"membership_number": "R100"}],
        UniqueViolation("duplicate key value violates unique constraint"),
    ])
    token = current_connection.set(_Conn())
    try:
        with pytest.raises(HTTPException) as exc:
            await activate_membership_row(
                db,
                {"id": "m", "status": "pending", "account_id": "a1",
                 "start_date": date(2026, 4, 1), "end_date": date(2026, 12, 31)},
                date(2026, 4, 2),
            )
    finally:
        current_connection.reset(token)
    assert exc.value.status_code == 409
    assert entered == ["savepoint", "rolled back to savepoint"]


async def test_insert_active_row_duplicate_is_on_conflict_not_an_exception():
    from src.modules.membership.period import insert_active_membership_row

    db = _db([[{"membership_number": "R100"}], []])  # INSERT returned nothing
    assert await insert_active_membership_row(
        db, account_id="a1", membership_plan_id="p1",
        start=date(2027, 1, 1), end=date(2027, 12, 31)) is None
    assert "ON CONFLICT DO NOTHING" in db.select.await_args_list[1].args[0]


def _subscribe_svc(mock_db, *, plan, prior):
    from src.modules.membership.service import MembershipService

    svc = MembershipService(mock_db)
    mock_db.select = AsyncMock(side_effect=lambda sql, *a, **k: (
        [{"x": 1}] if "FROM account_memberships" in sql and "LIMIT 1" in sql and prior else []))
    svc.get_data = AsyncMock(side_effect=lambda table, **kw: {
        "membership_plans": plan,
        "accounts": {"id": "a1", "email": "a@x.com", "tybid": "A001"},
        "payment_types": {"id": "pt"},
    }.get(table))
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    return svc


PLAN = {"id": "p1", "plan_name": "Full", "base_price": 1000000, "recurring_fee": 70000,
        "discount_percentage": 0, "is_active": True}


async def test_returning_member_pays_the_annual_fee_not_the_joining_fee(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=True)
    base = mock_db.select.side_effect
    mock_db.select = AsyncMock(side_effect=lambda sql, *a, **k: (
        [{"id": "annual-type"}] if "annual_subscription" in sql else base(sql, *a, **k)))
    svc.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "pay1", "amount": 70000, "payment_reference": "ref"})
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.service.get_active_rows",
               new=AsyncMock(return_value=[]), create=True), \
         patch("src.modules.membership.service.create_pending_membership",
               new=AsyncMock(return_value="row")):
        cache.get = AsyncMock(return_value=None)
        await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert svc.payment_manager.initialize_payment.await_args.kwargs["amount"] == 70000


async def test_new_member_pays_the_joining_fee(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=False)
    svc.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "pay1", "amount": 1000000, "payment_reference": "ref"})
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.service.create_pending_membership",
               new=AsyncMock(return_value="row")):
        cache.get = AsyncMock(return_value=None)
        await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert svc.payment_manager.initialize_payment.await_args.kwargs["amount"] == 1000000


async def test_the_annual_subscription_cannot_be_paid_from_the_wallet(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=True)
    svc.payment_manager.pay_from_wallet = AsyncMock()
    svc.payment_manager.initialize_payment = AsyncMock()
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache:
        cache.get = AsyncMock(return_value=None)
        with pytest.raises(HTTPException) as exc:
            await svc.subscribe_to_membership(
                {"membership_plan_id": "p1", "account_id": "a1", "provider": "wallet"})
    assert exc.value.status_code == 400
    # Nothing was charged, from the wallet or from Paystack.
    svc.payment_manager.pay_from_wallet.assert_not_called()
    svc.payment_manager.initialize_payment.assert_not_called()


async def test_annual_subscription_uses_its_own_split_once_it_exists(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=True)
    # the yearly payment type has an active Paystack split -> its id is used
    base = mock_db.select.side_effect
    mock_db.select = AsyncMock(side_effect=lambda sql, *a, **k: (
        [{"id": "annual-type"}] if "annual_subscription" in sql else base(sql, *a, **k)))
    svc.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "pay1", "amount": 70000, "payment_reference": "ref"})
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.service.create_pending_membership", new=AsyncMock(return_value="row")):
        cache.get = AsyncMock(return_value=None)
        await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert svc.payment_manager.initialize_payment.await_args.kwargs["payment_type_id"] == "annual-type"


async def test_annual_subscription_is_refused_until_its_own_split_exists(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=True)  # no split rows for annual_subscription
    svc.payment_manager.initialize_payment = AsyncMock()
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache:
        cache.get = AsyncMock(return_value=None)
        with pytest.raises(HTTPException) as exc:
            await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert exc.value.status_code == 400
    # No fallback to the membership split (it points at the tee-time account): nothing charged.
    svc.payment_manager.initialize_payment.assert_not_called()


async def test_annual_payments_can_be_switched_off_by_the_club(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=True)
    svc.payment_manager.initialize_payment = AsyncMock()
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.renewal_settings.get_renewal_settings",
               AsyncMock(return_value={"payments_enabled": False})):
        cache.get = AsyncMock(return_value=None)
        with pytest.raises(HTTPException) as exc:
            await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert exc.value.status_code == 400
    svc.payment_manager.initialize_payment.assert_not_called()


async def test_joining_fee_keeps_the_membership_split(mock_db):
    svc = _subscribe_svc(mock_db, plan=PLAN, prior=False)
    svc.payment_manager.initialize_payment = AsyncMock(return_value={
        "payment_id": "pay1", "amount": 1000000, "payment_reference": "ref"})
    with patch("src.modules.membership.service.club_today", return_value=date(2026, 11, 2)), \
         patch("src.modules.membership.service.cache") as cache, \
         patch("src.modules.membership.service.create_pending_membership", new=AsyncMock(return_value="row")):
        cache.get = AsyncMock(return_value=None)
        await svc.subscribe_to_membership({"membership_plan_id": "p1", "account_id": "a1"})
    assert svc.payment_manager.initialize_payment.await_args.kwargs["payment_type_id"] == "pt"
