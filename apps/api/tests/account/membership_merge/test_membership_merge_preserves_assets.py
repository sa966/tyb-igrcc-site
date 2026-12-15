"""
Tests for membership merge behavior.

The merge must be non-destructive: wallets, wallet_transactions, and
tee_time_bookings belonging to the surviving account must never be deleted.
"""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from src.modules.account.service import AccountService
from src.core.database import Database


pytestmark = [pytest.mark.asyncio, pytest.mark.unit]


def _make_account(account_id: str, **overrides):
    base = {
        "id": account_id,
        "email": f"{account_id[:8]}@example.com",
        "password_hash": "hash",
        "username": "user",
        "phone_number": None,
        "profile_image_url": None,
        "is_verified": True,
        "is_active": True,
        "account_type": "golfer",
        "tybid": None,
        "membership_sync_completed": False,
        "membership_synced_at": None,
    }
    base.update(overrides)
    return base


async def _run_merge(current_overrides, legacy_overrides):
    """Drive a merge and return (service, db, result, current_id, legacy_id)."""
    db = AsyncMock(spec=Database)
    service = AccountService(db=db)

    current_id = str(uuid4())
    legacy_id = str(uuid4())

    current = _make_account(current_id, **current_overrides)
    legacy = _make_account(legacy_id, **legacy_overrides)

    service.get_account = AsyncMock(side_effect=[current, legacy])
    service._is_synced = MagicMock(return_value=False)

    # Membership rows exist on the legacy account.
    db.select = AsyncMock(side_effect=[[{"id": str(uuid4())}]])

    db.transaction = AsyncMock()
    db.transaction.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
    db.transaction.return_value.__aexit__ = AsyncMock(return_value=None)

    service.auth = MagicMock()
    service.auth.refresh_token_expire_days = 30
    service.auth.generate_token_pair = MagicMock(
        return_value={"access_token": "a", "refresh_token": "r", "token_type": "bearer"}
    )
    service.auth.hash_token = MagicMock(return_value="hash")

    service.repository = MagicMock()
    service.repository.create_data = AsyncMock()
    service.get_account_profile = AsyncMock(return_value={"id": current_id})

    result = await service._perform_membership_merge(
        current_account_id=current_id,
        target_account_id=legacy_id,
        enforce_email_match=False,
    )
    return service, db, result, current_id, legacy_id


def _assert_merge_preserves_assets(db, result, current_id, legacy_id):
    """Assert the invariants that hold for every TYBID branch.

    Kept separate from the merge driver so both the with-TYBID and
    without-TYBID code paths are held to the same standard. Both paths bind
    `membership_synced_at`, and an ISO string there fails at runtime with
    "invalid input for query argument", so it is checked in both.
    """
    assert result["account"]["id"] == current_id
    assert "merge" in result

    statements = [
        (c.args[0] if c.args else "").strip().upper() for c in db.commit.call_args_list
    ]
    assert statements, "merge issued no statements - test is vacuous"

    # The whole point of the rewrite: no account row is ever destroyed.
    deletes = [s for s in statements if s.startswith("DELETE")]
    assert deletes == [], f"merge issued destructive DELETEs: {deletes}"

    # Wallet and booking assets must never be written to during a merge.
    for table in ("WALLET", "WALLET_TRANSACTIONS", "TEE_TIME_BOOKINGS"):
        touched = [s for s in statements if table in s]
        assert touched == [], f"merge touched {table}: {touched}"

    # Memberships move to the surviving account.
    membership_updates = [s for s in statements if s.startswith("UPDATE ACCOUNT_MEMBERSHIPS")]
    assert len(membership_updates) == 1, membership_updates
    assert str(current_id) in str(db.commit.call_args_list[0].args[1])
    assert str(legacy_id) in str(db.commit.call_args_list[0].args[1])

    # asyncpg binds a timestamptz strictly: an ISO string here raises
    # "invalid input for query argument", which only surfaced in production.
    # Find the UPDATE that sets membership_synced_at and check that slot.
    synced_calls = [
        c for c in db.commit.call_args_list if "MEMBERSHIP_SYNCED_AT = $" in c.args[0].upper()
    ]
    assert len(synced_calls) == 1, "expected one membership_synced_at write"
    sql = synced_calls[0].args[0].upper()
    placeholder = "$1" if "MEMBERSHIP_SYNCED_AT = $1" in sql else "$2"
    bound = synced_calls[0].args[1]
    index = 0 if placeholder == "$1" else 1
    assert isinstance(bound[index], datetime), (
        f"expected datetime bound for membership_synced_at, got {bound[index]!r}"
    )

    # The legacy row is deactivated rather than removed.
    legacy_deactivated = [
        c
        for c in db.commit.call_args_list
        if "UPDATE ACCOUNTS" in c.args[0].upper()
        and "IS_ACTIVE = FALSE" in c.args[0].upper()
        and c.args[1] == (str(legacy_id),)
    ]
    assert len(legacy_deactivated) == 1, "legacy account not deactivated exactly once"

    # Active sessions on the legacy account are revoked.
    session_updates = [s for s in statements if s.startswith("UPDATE SESSIONS")]
    assert len(session_updates) == 1
    assert "REVOKED" in session_updates[0]


async def test_merge_preserves_wallet_and_bookings():
    # Legacy record holds the club TYBID, which must move to the survivor.
    _, db, result, current_id, legacy_id = await _run_merge(
        {"email": "player@example.com", "tybid": None},
        {"email": "legacy@example.com", "tybid": "TYB123456", "membership_sync_completed": False},
    )
    _assert_merge_preserves_assets(db, result, current_id, legacy_id)

    # The TYBID really is adopted by the surviving account.
    # The TYBID really is adopted, and by the surviving account: the legacy
    # row must only ever be emptied of it, never re-stamped with it.
    adopt = [
        c
        for c in db.commit.call_args_list
        if "SET TYBID = $1" in c.args[0].upper() and c.args[1][0] == "TYB123456"
    ]
    assert len(adopt) == 1, "surviving account did not adopt the legacy TYBID"
    assert adopt[0].args[1][2] == str(current_id), (
        f"TYBID was adopted by the wrong account: {adopt[0].args[1][2]}"
    )
    assert not [
        c
        for c in db.commit.call_args_list
        if "SET TYBID = $1" in c.args[0].upper() and c.args[1][2] == str(legacy_id)
    ], "legacy account was re-stamped with the TYBID instead of surrendering it"


async def test_merge_preserves_assets_when_legacy_has_no_tybid():
    # 949 legacy records have no TYBID at all, so this branch is the common
    # case and must be held to the same non-destructive guarantees.
    _, db, result, current_id, legacy_id = await _run_merge(
        {"email": "player@example.com", "tybid": None},
        {"email": None, "tybid": None, "membership_sync_completed": False},
    )
    _assert_merge_preserves_assets(db, result, current_id, legacy_id)

    # No TYBID to hand over, so nothing should try to adopt one.
    assert not [
        c for c in db.commit.call_args_list if "SET TYBID = $1" in c.args[0]
    ], "adopted a TYBID that did not exist"


async def test_merge_blocks_if_already_synced():
    db = AsyncMock(spec=Database)
    service = AccountService(db=db)

    current_id = str(uuid4())
    legacy_id = str(uuid4())
    current = _make_account(current_id)
    legacy = _make_account(legacy_id, tybid="TYB000001", membership_sync_completed=True)

    service.get_account = AsyncMock(side_effect=[current, legacy])
    service._is_synced = MagicMock(return_value=True)

    # oguild.Error converts itself into a fastapi HTTPException when raised.
    with pytest.raises(HTTPException) as exc:
        await service._perform_membership_merge(current_id, legacy_id, enforce_email_match=False)
    assert exc.value.status_code == 409


# --- Club-register people with no membership rows, numbers, golfer data ------


def _merge_db(golfers):
    db = AsyncMock(spec=Database)
    db.select = AsyncMock(return_value=golfers)
    db.transaction = AsyncMock()
    db.transaction.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
    db.transaction.return_value.__aexit__ = AsyncMock(return_value=None)
    return db


def _merge_service(db, current, legacy):
    service = AccountService(db=db)
    service.get_account = AsyncMock(side_effect=[current, legacy])
    service._is_synced = MagicMock(return_value=False)
    service.auth = MagicMock()
    service.auth.refresh_token_expire_days = 30
    service.auth.generate_token_pair = MagicMock(
        return_value={"access_token": "a", "refresh_token": "r"}
    )
    service.auth.hash_token = MagicMock(return_value="hash")
    service.repository = MagicMock()
    service.repository.create_data = AsyncMock()
    service.get_account_profile = AsyncMock(return_value={"id": current["id"]})
    return service


async def test_register_person_without_memberships_still_links_identity():
    current_id, legacy_id = str(uuid4()), str(uuid4())
    current = _make_account(current_id, email="p@example.com", membership_number="TYB000000077")
    legacy = _make_account(legacy_id, email=None, tybid="A001", membership_number="R100")
    legacy_golfer = {"id": "g-legacy", "account_id": legacy_id, "handicap": 14.2,
                     "playing_hcp": 15.0, "club_id": None}
    db = _merge_db([legacy_golfer])
    service = _merge_service(db, current, legacy)

    result = await service._perform_membership_merge(current_id, legacy_id, enforce_email_match=False)

    assert result["merge"]["membership_tybid"] == "A001"
    # The register's number becomes the person's permanent number ...
    assert result["merge"]["membership_number"] == "R100"
    assert result["merge"]["superseded_membership_number"] == "TYB000000077"
    sqls = [c.args[0].upper() for c in db.commit.call_args_list]
    adopt = next(c for c in db.commit.call_args_list if "SET TYBID = $1" in c.args[0].upper())
    assert adopt.args[1] == ("A001", adopt.args[1][1], current_id, "R100")
    # ... the legacy row gives up its TYBID and number first (both UNIQUE) ...
    legacy_idx = next(i for i, s in enumerate(sqls) if "MEMBERSHIP_NUMBER = NULL" in s)
    adopt_idx = next(i for i, s in enumerate(sqls) if "SET TYBID = $1" in s)
    assert legacy_idx < adopt_idx
    # ... the survivor's old number is logged for staff ...
    log = next(c for c in db.commit.call_args_list if "MEMBERSHIP_NUMBER_REASSIGNMENTS" in c.args[0].upper())
    assert log.args[1] == (current_id, "TYB000000077", "R100", legacy_id)
    # ... and the survivor (no golfer row) adopts the register golfer/handicap.
    move = next(c for c in db.commit.call_args_list if c.args[0].upper().startswith("UPDATE GOLFERS SET ACCOUNT_ID"))
    assert move.args[1] == (current_id, "g-legacy")
    assert not [s for s in sqls if s.strip().startswith("DELETE")]


async def test_merge_fills_missing_handicap_on_existing_golfer_row():
    current_id, legacy_id = str(uuid4()), str(uuid4())
    current = _make_account(current_id)
    legacy = _make_account(legacy_id, email=None, tybid="B002")
    db = _merge_db([
        {"id": "g-cur", "account_id": current_id, "handicap": 0, "playing_hcp": 0, "club_id": None},
        {"id": "g-leg", "account_id": legacy_id, "handicap": 9.1, "playing_hcp": 10.0, "club_id": "c1"},
    ])
    service = _merge_service(db, current, legacy)
    await service._perform_membership_merge(current_id, legacy_id, enforce_email_match=False)
    fill = next(c for c in db.commit.call_args_list if "COALESCE(HANDICAP, 0) = 0" in c.args[0].upper())
    assert fill.args[1] == ("g-cur", 9.1, 10.0, "c1")


async def test_merge_moves_memberships_idempotently_without_duplicates():
    current_id, legacy_id = str(uuid4()), str(uuid4())
    db = _merge_db([])
    service = _merge_service(db, _make_account(current_id), _make_account(legacy_id, tybid="C003"))
    await service._perform_membership_merge(current_id, legacy_id, enforce_email_match=False)
    move = db.commit.call_args_list[0]
    sql = move.args[0].upper()
    assert sql.strip().startswith("UPDATE ACCOUNT_MEMBERSHIPS")
    # Rows the survivor already holds for the same plan/period stay behind
    # rather than violating the uniqueness index (no 500 on re-links).
    assert "NOT EXISTS" in sql or "AND EXISTS" in sql
    assert move.args[1] == (current_id, legacy_id, None)


async def test_staff_link_without_membership_rows_and_repeat_is_idempotent():
    staff_id, account_id, legacy_id = str(uuid4()), str(uuid4()), str(uuid4())
    db = _merge_db([])
    service = AccountService(db=db)
    service.get_account = AsyncMock(return_value=_make_account(account_id))
    service.repository = MagicMock()
    service.repository.get_account_by_tybid = AsyncMock(
        return_value=_make_account(legacy_id, tybid="D004", email=None)
    )
    service._perform_membership_merge = AsyncMock(return_value={"merge": {"ok": True}})
    res = await service.link_membership_by_staff(staff_id, account_id, "D004")
    assert res["status"] == "approved"
    service._perform_membership_merge.assert_awaited_once()

    # Second click: the TYBID now resolves to the account itself.
    service.repository.get_account_by_tybid = AsyncMock(
        return_value=_make_account(account_id, tybid="D004")
    )
    service._perform_membership_merge.reset_mock()
    res = await service.link_membership_by_staff(staff_id, account_id, "D004")
    assert res["already_linked"] is True
    service._perform_membership_merge.assert_not_awaited()
