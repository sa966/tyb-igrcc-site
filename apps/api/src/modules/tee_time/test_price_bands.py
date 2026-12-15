"""
Tee time price bands + Thursday Ladies' morning: band matching and
validation, women-only booking rules, bulk re-pricing, generation.
"""
from datetime import date, time
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.tee_time.manager import TeeTimeManager
from src.services.settings_service import (
    DEFAULT_SETTINGS,
    SettingsService,
    SettingsValidationError,
    _coerce_bands,
    match_price_band,
)

pytestmark = pytest.mark.asyncio

LADIES = {
    "start": "05:30", "end": "12:50", "member_price": 3000.0,
    "non_member_price": 13000.0, "label": "Ladies' morning", "women_only": True,
}


def _tx_db(mock_db):
    tx = AsyncMock()
    tx.__aenter__ = AsyncMock(return_value=None)
    tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=tx)
    return mock_db


def _day_pricing(thursday_bands):
    pricing = {
        key: {**value, "bands": list(value["bands"])}
        for key, value in DEFAULT_SETTINGS["tee_time_pricing"].items()
    }
    pricing["thursday"]["bands"] = thursday_bands
    return pricing


# ------------------------------------------------------------ band matching


async def test_band_match_inclusive_end_and_outside():
    assert match_price_band([LADIES], time(5, 30)) is LADIES
    assert match_price_band([LADIES], time(12, 50)) is LADIES
    assert match_price_band([LADIES], time(12, 50, 0)) is LADIES
    assert match_price_band([LADIES], time(5, 20)) is None
    assert match_price_band([LADIES], time(13, 0)) is None
    assert match_price_band([], time(9, 0)) is None


async def test_band_match_first_wins():
    first = {**LADIES, "label": "first"}
    second = {**LADIES, "label": "second"}
    assert match_price_band([first, second], time(9, 0))["label"] == "first"


KITTY = [
    {"start": "05:30", "end": "12:00", "member_price": 3000.0, "non_member_price": 13000.0,
     "label": "Ladies Kitty", "women_only": True, "last_of_month": False},
    {"start": "05:30", "end": "12:00", "member_price": 5000.0, "non_member_price": 15000.0,
     "label": "Ladies Kitty", "women_only": True, "last_of_month": True},
]


async def test_default_thursday_band():
    assert DEFAULT_SETTINGS["tee_time_pricing"]["thursday"]["bands"] == KITTY
    assert DEFAULT_SETTINGS["tee_time_pricing"]["friday"]["bands"] == []


# --------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "band,fragment",
    [
        ({**LADIES, "start": "5h30"}, "bands[0].start"),
        ({**LADIES, "end": "24:00"}, "bands[0].end"),
        ({**LADIES, "start": "13:00", "end": "12:00"}, "must be before"),
        ({**LADIES, "start": "12:00", "end": "12:00"}, "must be before"),
        ({**LADIES, "member_price": -1}, "bands[0].member_price"),
        ({**LADIES, "non_member_price": "abc"}, "bands[0].non_member_price"),
        ({**LADIES, "label": "x" * 61}, "bands[0].label"),
        ({**LADIES, "women_only": "maybe"}, "bands[0].women_only"),
    ],
)
async def test_band_validation_errors(band, fragment):
    with pytest.raises(SettingsValidationError) as exc:
        _coerce_bands("tee_time_pricing.thursday.bands", [band])
    assert fragment in str(exc.value)


async def test_band_validation_rejects_overlap_including_shared_end():
    later = {**LADIES, "start": "12:50", "end": "14:00"}
    with pytest.raises(SettingsValidationError) as exc:
        _coerce_bands("tee_time_pricing.thursday.bands", [LADIES, later])
    assert "overlap" in str(exc.value)
    ok = _coerce_bands(
        "tee_time_pricing.thursday.bands", [{**LADIES, "start": "13:00", "end": "14:00"}, LADIES]
    )
    assert len(ok) == 2


async def test_patch_settings_validates_bands_with_field_path():
    service = SettingsService(db=Mock())
    with pytest.raises(SettingsValidationError) as exc:
        await service.patch_system_settings(
            {"tee_time_pricing": {"thursday": {"bands": [{**LADIES, "end": "05:00"}]}}}
        )
    assert "tee_time_pricing.thursday.bands[0]" in str(exc.value)


async def test_day_pricing_defaults_bands_for_days_saved_before_bands():
    stored = {"tee_time_pricing": {"thursday": {"is_open": True, "member_price": 3000, "non_member_price": 13000}}}
    pricing = SettingsService._day_pricing_from(stored)
    assert pricing["thursday"]["bands"] == KITTY
    stored["tee_time_pricing"]["thursday"]["bands"] = []
    assert SettingsService._day_pricing_from(stored)["thursday"]["bands"] == []


# ------------------------------------------------------- women-only booking


def _booking_manager(mock_db, booker, tee_time_row, player_accounts=()):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.get_data = AsyncMock(return_value=booker)
    repo.get_tee_time_for_update = AsyncMock(return_value=tee_time_row)
    repo.atomic_reserve_slots = AsyncMock(return_value=True)
    repo.get_accounts_for_gender_check = AsyncMock(return_value=list(player_accounts))
    repo.count_active_bookings_for_account_on_date = AsyncMock(return_value=0)
    manager.service._ensure_course_open = AsyncMock()
    manager.service._ensure_booking_open = AsyncMock()
    manager.service._ensure_tee_time_not_past = Mock()
    return manager


def _ladies_slot(**over):
    return {
        "id": "tt1", "tee_date": date(2030, 1, 3), "tee_time": time(7, 0),
        "is_available": True, "is_cancelled": False, "current_players": 0,
        "max_players": 4, "member_base_price": Decimal("3000"),
        "non_member_base_price": Decimal("13000"), "discount_percentage": Decimal("0"),
        "women_only": True, "band_label": "Ladies' morning", **over,
    }


def _booker(gender):
    return {"id": "acc-1", "email": "a@b.c", "is_verified": True, "gender": gender}


async def _book(manager, **data):
    return await manager.book_tee_time(
        {"tee_time_id": "tt1", "account_id": "acc-1", "players_count": 1, **data}
    )


@pytest.mark.parametrize("gender", [None, "", "  "])
async def test_women_only_requires_gender(mock_db, gender):
    manager = _booking_manager(mock_db, _booker(gender), _ladies_slot())
    with pytest.raises(HTTPException) as exc:
        await _book(manager)
    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "gender_required"
    manager.service.repository.atomic_reserve_slots.assert_not_awaited()


async def test_women_only_rejects_male_booker(mock_db):
    manager = _booking_manager(mock_db, _booker("male"), _ladies_slot())
    with pytest.raises(HTTPException) as exc:
        await _book(manager)
    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "ladies_only"
    assert exc.value.detail["message"] == "This tee time is reserved for Ladies' morning."


async def test_women_only_rejects_non_female_named_players(mock_db):
    players = [
        {"id": "p2", "first_name": "Ada", "last_name": "L", "gender": "female"},
        {"id": "p3", "first_name": "Bob", "last_name": "K", "gender": "male"},
        {"id": "p4", "first_name": "Cy", "last_name": "N", "gender": None},
    ]
    manager = _booking_manager(mock_db, _booker("female"), _ladies_slot(), players)
    with pytest.raises(HTTPException) as exc:
        await _book(
            manager,
            players_count=4,
            players=[{"account_id": "p2"}, {"account_id": "p3"}, {"account_id": "p4"}],
        )
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "ladies_only_players"
    assert exc.value.detail["player_names"] == ["Bob K", "Cy N"]


@pytest.mark.parametrize(
    "players,players_count",
    [([{"name": "Guest One"}], 2), ([], 2)],
)
async def test_women_only_guests_need_confirmation(mock_db, players, players_count):
    manager = _booking_manager(mock_db, _booker("female"), _ladies_slot())
    with pytest.raises(HTTPException) as exc:
        await _book(manager, players_count=players_count, players=players)
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "ladies_only_guests"


async def test_women_only_passes_checks_when_all_women_and_guests_confirmed(mock_db):
    players = [{"id": "p2", "first_name": "Ada", "last_name": "L", "gender": "Female"}]
    manager = _booking_manager(mock_db, _booker("female"), _ladies_slot(), players)
    # Stop right after the women-only checks: the slot reservation.
    manager.service.repository.atomic_reserve_slots = AsyncMock(return_value=False)
    with pytest.raises(HTTPException) as exc:
        await _book(
            manager,
            players_count=3,
            players=[{"account_id": "p2"}, {"name": "Guest"}],
            guests_confirmed_women=True,
        )
    assert exc.value.status_code == 409
    manager.service.repository.atomic_reserve_slots.assert_awaited_once()


async def test_open_slot_ignores_gender(mock_db):
    manager = _booking_manager(
        mock_db, _booker(None), _ladies_slot(women_only=False, band_label=None)
    )
    manager.service.repository.atomic_reserve_slots = AsyncMock(return_value=False)
    with pytest.raises(HTTPException) as exc:
        await _book(manager)
    assert exc.value.status_code == 409


async def test_starter_booking_bypasses_women_only(mock_db):
    manager = TeeTimeManager(mock_db)
    manager.service._enforce_women_only = AsyncMock()
    manager.service.repository.get_tee_time_for_update = AsyncMock(return_value=None)
    _tx_db(mock_db)
    with pytest.raises(Exception):
        await manager.service.starter_book_tee_time(
            tee_time_id="tt1", payload={"players_count": 1, "account_id": "acc-1"}, created_by="s1"
        )
    manager.service._enforce_women_only.assert_not_awaited()


# -------------------------------------------------------------- bulk pricing


def _bulk_manager(mock_db, rows):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.find_tee_times_for_bulk_pricing = AsyncMock(return_value=rows)
    repo.apply_bulk_pricing = AsyncMock(return_value=len(rows))
    repo.log_bulk_pricing_audit = AsyncMock()
    return manager


BULK_ROWS = [
    {"id": "t1", "has_bookings": False},
    {"id": "t2", "has_bookings": True},
    {"id": "t3", "has_bookings": False},
]
BULK = {
    "start_date": "2030-01-01", "end_date": "2030-01-31",
    "start_time": "05:30", "end_time": "10:00", "member_price": 5000,
}


async def test_bulk_pricing_dry_run_counts_without_updating(mock_db):
    manager = _bulk_manager(mock_db, BULK_ROWS)
    result = await manager.bulk_update_pricing({**BULK, "dry_run": True}, actor_id="admin")
    assert result == {"matched": 3, "updated": 0, "with_bookings": 1, "dry_run": True}
    manager.service.repository.apply_bulk_pricing.assert_not_awaited()


async def test_bulk_pricing_updates_and_audits(mock_db):
    manager = _bulk_manager(mock_db, BULK_ROWS)
    result = await manager.bulk_update_pricing(
        {**BULK, "weekdays": ["thursday", "Sunday"], "women_only": True, "band_label": " Promo "},
        actor_id="admin",
    )
    assert result == {"matched": 3, "updated": 3, "with_bookings": 1, "dry_run": False}
    repo = manager.service.repository
    args = repo.find_tee_times_for_bulk_pricing.await_args.args
    assert args[0] == date(2030, 1, 1) and args[1] == date(2030, 1, 31)
    assert args[2] == time(5, 30) and args[3].hour == 10 and args[3].minute == 0
    assert args[4] == [4, 0]
    ids, changes = repo.apply_bulk_pricing.await_args.args
    assert ids == ["t1", "t2", "t3"]
    assert changes == {"member_base_price": Decimal("5000"), "women_only": True, "band_label": "Promo"}
    repo.log_bulk_pricing_audit.assert_awaited_once()


@pytest.mark.parametrize(
    "override",
    [
        {"member_price": None},
        {"start_time": "25:00"},
        {"start_date": "2030-02-01"},
        {"weekdays": ["funday"]},
        {"member_price": -5},
        {"band_label": "x" * 61},
    ],
)
async def test_bulk_pricing_validation(mock_db, override):
    manager = _bulk_manager(mock_db, BULK_ROWS)
    with pytest.raises(HTTPException) as exc:
        await manager.bulk_update_pricing({**BULK, **override})
    assert exc.value.status_code == 400


async def test_apply_bulk_pricing_sets_manual_override_sql():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "t1"}, {"id": "t2"}])
    repo = TeeTimeRepository(db)
    updated = await repo.apply_bulk_pricing(["t1", "t2"], {"non_member_base_price": 9000, "band_label": None})
    sql, params = db.select.await_args.args
    assert "is_manual_override = true" in sql
    assert "non_member_base_price = $2" in sql and "band_label = $3" in sql
    assert params == (["t1", "t2"], Decimal("9000"), None)
    assert updated == 2


async def test_sync_pricing_applies_bands_and_skips_manual_overrides():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(side_effect=[[{"id": "a"}], [{"id": "b"}, {"id": "c"}]])
    repo = TeeTimeRepository(db)
    updated = await repo.bulk_update_pricing_for_weekday(4, 3000, 13000, date(2030, 1, 1), [LADIES])
    assert updated == 3
    band_sql, band_params = db.select.await_args_list[0].args
    rest_sql, rest_params = db.select.await_args_list[1].args
    assert "is_manual_override, false) = false" in band_sql
    assert band_params[4] is True and band_params[5] == "Ladies' morning"
    assert band_params[6] == time(5, 30) and band_params[7].hour == 12 and band_params[7].minute == 50
    assert "women_only = false" in rest_sql and "band_label = NULL" in rest_sql
    assert "NOT (tee_time BETWEEN $5 AND $6)" in rest_sql


# ---------------------------------------------------------------- generation


async def test_generation_thursday_full_day_with_ladies_band(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    captured = {}

    async def _capture(rows):
        captured["rows"] = rows
        return len(rows)

    with patch(
        "src.modules.tee_time.service.settings_service.get_tee_time_day_pricing",
        new_callable=AsyncMock,
        return_value=_day_pricing([{**LADIES, "member_price": 4000.0}]),
    ), patch.object(manager.service.repository, "insert_tee_times_skip_existing", side_effect=_capture):
        # 2030-01-03 is a Thursday.
        result = await manager.generate_tee_times({"start_date": "2030-01-03", "end_date": "2030-01-03"})

    rows = {row["tee_time"]: row for row in captured["rows"]}
    assert result["count"] == 73
    assert min(rows) == time(5, 30) and max(rows) == time(17, 30)
    for t in (time(5, 30), time(12, 50)):
        assert rows[t]["women_only"] is True
        assert rows[t]["band_label"] == "Ladies' morning"
        assert rows[t]["member_base_price"] == Decimal("4000.0")
    assert rows[time(13, 0)]["women_only"] is False
    assert rows[time(13, 0)]["band_label"] is None
    assert rows[time(13, 0)]["member_base_price"] == Decimal("3000.0")


async def test_generation_fills_only_missing_times():
    from src.modules.tee_time.repository import TeeTimeRepository
    db = AsyncMock()
    db.select = AsyncMock(return_value=[{"id": "new"}])
    repo = TeeTimeRepository(db)
    rows = [
        {"tee_date": date(2030, 1, 3), "tee_time": time(5, 30), "women_only": True, "band_label": "Ladies' morning"},
        {"tee_date": date(2030, 1, 3), "tee_time": time(13, 0)},
    ]
    created = await repo.insert_tee_times_skip_existing(rows)
    sql, params = db.select.await_args.args
    assert "ON CONFLICT (tee_date, tee_time) DO NOTHING" in sql
    assert "women_only" in sql and "band_label" in sql
    assert True in params and False in params
    assert created == 1


async def test_cron_generates_every_date_in_window():
    from script.cronjob import auto_generate_tee_times as cron

    manager = Mock()
    manager.generate_tee_times = AsyncMock(return_value={"count": 73, "created": 40})
    settings = {"auto_generate_enabled": True, "generate_days_ahead": 2, "member_base_price": 1}
    with patch.object(cron, "TeeTimeManager", return_value=manager), \
            patch.object(cron.database, "initialize", AsyncMock()), \
            patch.object(cron.database, "close", AsyncMock()), \
            patch.object(cron.cache, "connect", AsyncMock()), \
            patch.object(cron.cache, "disconnect", AsyncMock()), \
            patch.object(cron.settings_service, "is_cronjob_enabled", AsyncMock(return_value=True)), \
            patch.object(cron.settings_service, "get_tee_time_generation_settings", AsyncMock(return_value=settings)):
        await cron.auto_generate()
    assert manager.generate_tee_times.await_count == 3
    payload = manager.generate_tee_times.await_args.args[0]
    assert "member_base_price" not in payload and "non_member_base_price" not in payload


# ------------------------------------------------------------- admin edit


async def test_update_tee_time_accepts_women_only_and_band_label(mock_db):
    manager = TeeTimeManager(_tx_db(mock_db))
    repo = manager.service.repository
    repo.lock_tee_time = AsyncMock(return_value={
        "id": "tt1", "tee_date": date(2030, 1, 3), "tee_time": time(7, 0),
        "current_players": 0, "max_players": 4, "women_only": False, "band_label": None,
    })
    repo.update_data = AsyncMock(return_value={"id": "tt1"})
    await manager.update_tee_time("tt1", {"women_only": True, "band_label": " Ladies' morning "})
    sent = repo.update_data.await_args.args[2]
    assert sent["women_only"] is True
    assert sent["band_label"] == "Ladies' morning"
    assert sent["is_manual_override"] is True

    with pytest.raises(HTTPException) as exc:
        await manager.update_tee_time("tt1", {"band_label": "x" * 61})
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        await manager.update_tee_time("tt1", {"women_only": "yes please"})
    assert exc.value.status_code == 400


async def test_list_slot_shape_includes_band_fields():
    from src.modules.tee_time.router import _to_tee_time_slot
    slot = _to_tee_time_slot({"id": "t", "tee_date": date(2030, 1, 3), "tee_time": time(7, 0),
                              "women_only": True, "band_label": "Ladies' morning"})
    assert slot["women_only"] is True and slot["band_label"] == "Ladies' morning"
    slot = _to_tee_time_slot({"id": "t", "tee_date": date(2030, 1, 3), "tee_time": time(14, 0)})
    assert slot["women_only"] is False and slot["band_label"] is None


def test_booking_players_show_the_rate_each_seat_was_charged():
    from src.modules.tee_time.service import TeeTimeService

    breakdown = {
        "non_member_price": 10000,
        "seats": [
            {"position": 1, "kind": "booker", "account_id": "a1", "price_tier": "member", "price": 1000},
            {"position": 2, "kind": "player", "account_id": "a2", "price_tier": "member", "price": 1000,
             "member_difference": {"amount": 9000}},
            {"position": 3, "kind": "player", "account_id": "a3", "price_tier": "non_member", "price": 10000},
            {"position": 4, "kind": "guest", "account_id": None, "price_tier": "non_member", "price": 10000},
        ],
    }
    players = [
        {"account_id": "a1", "position": 1},
        {"account_id": "a2", "position": 2},
        {"account_id": "a3", "position": 3},
        {"account_id": None, "position": 4, "guest_name": "Tolu"},
    ]
    TeeTimeService._attach_seat_rates(players, breakdown)
    assert [p["price_tier"] for p in players] == ["member", "non_member", "non_member", "non_member"]
    assert players[1]["price"] == 10000  # difference collected


def test_last_thursday_band_wins_only_on_the_last_thursday():
    from datetime import date as _date

    from src.services.settings_service import is_last_weekday_of_month

    weekly = {"start": "05:30", "end": "12:00", "member_price": 3000.0, "non_member_price": 13000.0,
              "label": "Ladies Kitty", "women_only": True, "last_of_month": False}
    last = {**weekly, "member_price": 5000.0, "non_member_price": 15000.0, "last_of_month": True}
    bands = _coerce_bands("tee_time_pricing.thursday.bands", [weekly, last])  # overlap allowed across groups
    assert is_last_weekday_of_month(_date(2026, 10, 29)) and not is_last_weekday_of_month(_date(2026, 10, 22))
    assert match_price_band(bands, time(7, 0), _date(2026, 10, 29))["member_price"] == 5000.0
    assert match_price_band(bands, time(7, 0), _date(2026, 10, 22))["member_price"] == 3000.0
    assert match_price_band(bands, time(7, 0))["member_price"] == 3000.0  # no date: weekly band
    assert match_price_band(bands, time(13, 0), _date(2026, 10, 29)) is None
    with pytest.raises(SettingsValidationError):
        _coerce_bands("tee_time_pricing.thursday.bands", [weekly, {**weekly, "start": "11:00", "end": "13:00"}])


async def test_repricing_ignores_cancelled_bookings():
    from datetime import date
    from unittest.mock import AsyncMock, Mock

    from src.modules.tee_time.repository import TeeTimeRepository

    db = Mock()
    db.select = AsyncMock(return_value=[])
    await TeeTimeRepository(db).bulk_update_pricing_for_weekday(6, 10000, 10000, date(2026, 10, 16), [])
    sql = db.select.await_args.args[0]
    assert "NOT IN ('cancelled', 'expired')" in sql
