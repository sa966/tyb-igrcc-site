"""
Tests for the PATCH-style system settings save (deep merge, optimistic
concurrency, validation) and strict boolean parsing in settings_service.
"""
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from src.services import settings_service as settings_module
from src.services.settings_service import (
    DEFAULT_SETTINGS,
    SettingsConflictError,
    SettingsService,
    SettingsUnavailableError,
    SettingsValidationError,
    deep_merge,
    parse_bool,
    parse_bool_strict,
)

pytestmark = pytest.mark.asyncio

STORED_AT = datetime(2026, 10, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)
NEW_AT = datetime(2026, 10, 2, 9, 30, 0, tzinfo=timezone.utc)

STORED = {
    "general": {"app_name": "TYB Golf", "support_email": "club@example.com"},
    "payment": {
        "green_fee_amount": 12000,
        "green_fee_account_overrides": {"acct-1": 5000.0},
        "tee_time_account_overrides": {"acct-2": 7000.0},
    },
    "cronjobs": {"backup_enabled": False, "backup_interval_hours": 6},
    "legacy_section": {"keep": "me"},
}


def _make_db(stored=STORED, updated_at=STORED_AT, update_returns=True):
    db = AsyncMock()

    async def select(query, params=None):
        if "SELECT id" in query:
            return [{"id": "row-1"}] if stored is not None else []
        if stored is None:
            return []
        return [{"setting_value": json.dumps(stored), "updated_at": updated_at}]

    async def commit(query, params=None):
        if "RETURNING updated_at" in query:
            return {"updated_at": NEW_AT} if update_returns else None
        return None

    db.select = AsyncMock(side_effect=select)
    db.commit = AsyncMock(side_effect=commit)
    return db


def _written_settings(db):
    query, params = db.commit.await_args.args
    return json.loads(params[0])


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch):
    monkeypatch.setattr(settings_module.cache, "get", AsyncMock(return_value=None))
    monkeypatch.setattr(settings_module.cache, "set", AsyncMock(return_value=True))
    monkeypatch.setattr(settings_module.cache, "delete", AsyncMock(return_value=True))


# ---------------------------------------------------------------- booleans


async def test_parse_bool_reads_string_false_as_false():
    assert parse_bool("false", True) is False
    assert parse_bool("False", True) is False
    assert parse_bool("0", True) is False
    assert parse_bool("true", False) is True
    assert parse_bool(None, True) is True
    assert parse_bool("garbage", True) is True


async def test_parse_bool_strict_rejects_garbage():
    assert parse_bool_strict("false", "x") is False
    with pytest.raises(SettingsValidationError):
        parse_bool_strict("maybe", "x")
    with pytest.raises(SettingsValidationError):
        parse_bool_strict(None, "x")


async def test_stored_string_false_closes_day_and_disables_registration():
    stored = {
        "general": {"registration_enabled": "false"},
        "tee_time_pricing": {"tuesday": {"is_open": "false"}},
        "app_update": {"force_ota_updates": "false"},
        "booking_nudge": {"enabled_globally": "false"},
    }
    service = SettingsService(db=_make_db(stored=stored))
    assert await service.is_registration_enabled() is False
    pricing = await service.get_tee_time_day_pricing(force_refresh=True)
    assert pricing["tuesday"]["is_open"] is False
    assert (await service.get_app_update_settings())["force_ota_updates"] is False
    assert (await service.get_booking_nudge_settings())["enabled_globally"] is False


# ------------------------------------------------------------------ merge


async def test_deep_merge_keeps_unsent_nested_keys():
    merged = deep_merge({"a": {"x": 1, "y": {"z": 2}}, "b": 1}, {"a": {"y": {"w": 3}}})
    assert merged == {"a": {"x": 1, "y": {"z": 2, "w": 3}}, "b": 1}


async def test_patch_preserves_sections_and_keys_not_submitted():
    db = _make_db()
    service = SettingsService(db=db)

    result = await service.patch_system_settings(
        {"payment": {"green_fee_amount": "15000"}, "general": {"app_name": "TYB"}},
        expected_version=STORED_AT.isoformat(),
        check_version=True,
    )

    written = _written_settings(db)
    assert written["payment"]["green_fee_amount"] == 15000
    # Per-golfer overrides the dialog never renders survive the save.
    assert written["payment"]["green_fee_account_overrides"] == {"acct-1": 5000.0}
    assert written["payment"]["tee_time_account_overrides"] == {"acct-2": 7000.0}
    assert written["cronjobs"]["backup_enabled"] is False
    assert written["cronjobs"]["backup_interval_hours"] == 6
    assert written["general"]["support_email"] == "club@example.com"
    assert written["general"]["app_name"] == "TYB"
    assert written["legacy_section"] == {"keep": "me"}
    assert result["version"] == NEW_AT.isoformat()
    settings_module.cache.delete.assert_awaited()


async def test_patch_does_not_mutate_defaults():
    before = json.loads(json.dumps(DEFAULT_SETTINGS))
    service = SettingsService(db=_make_db(stored={}))
    await service.patch_system_settings({"booking": {"booking_window_days": 10}})
    await service.set_payment_green_fee_override("acct-9", 1234)
    assert json.loads(json.dumps(DEFAULT_SETTINGS)) == before


async def test_patch_coerces_strict_booleans():
    db = _make_db()
    service = SettingsService(db=db)
    await service.patch_system_settings(
        {
            "general": {"registration_enabled": "false"},
            "tee_time_pricing": {"monday": {"is_open": "true", "member_price": "0"}},
        }
    )
    written = _written_settings(db)
    assert written["general"]["registration_enabled"] is False
    assert written["tee_time_pricing"]["monday"]["is_open"] is True
    assert written["tee_time_pricing"]["monday"]["member_price"] == 0


# ------------------------------------------------------------ concurrency


async def test_patch_stale_version_conflicts_without_writing():
    db = _make_db()
    service = SettingsService(db=db)
    with pytest.raises(SettingsConflictError):
        await service.patch_system_settings(
            {"general": {"app_name": "X"}},
            expected_version="2020-01-01T00:00:00+00:00",
            check_version=True,
        )
    db.commit.assert_not_awaited()


async def test_patch_conflicts_when_row_changes_between_read_and_write():
    db = _make_db(update_returns=False)
    service = SettingsService(db=db)
    with pytest.raises(SettingsConflictError):
        await service.patch_system_settings(
            {"general": {"app_name": "X"}},
            expected_version=STORED_AT.isoformat(),
            check_version=True,
        )


async def test_patch_conditional_update_uses_stored_timestamp():
    db = _make_db()
    service = SettingsService(db=db)
    await service.patch_system_settings(
        {"general": {"app_name": "X"}},
        expected_version=STORED_AT.isoformat(),
        check_version=True,
    )
    query, params = db.commit.await_args.args
    assert "AND updated_at = $2" in query
    assert params[1] == STORED_AT


async def test_get_for_edit_returns_version():
    service = SettingsService(db=_make_db())
    result = await service.get_system_settings_for_edit()
    assert result["version"] == STORED_AT.isoformat()
    assert result["settings"]["payment"]["green_fee_account_overrides"] == {"acct-1": 5000.0}


# ------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "sections",
    [
        {"payment": {"green_fee_amount": -1}},
        {"payment": {"green_fee_amount": ""}},
        {"tee_time_pricing": {"friday": {"non_member_price": -5}}},
        {"tee_time_pricing": {"funday": {"is_open": True}}},
        {"handicap": {"min_handicap": 30, "max_handicap": 10}},
        {"booking": {"max_players_per_tee_time": 0}},
        {"booking": {"booking_window_days": "abc"}},
        {"general": {"registration_enabled": "maybe"}},
        {"not_a_section": {"x": 1}},
        {"general": "nope"},
        {},
    ],
)
async def test_patch_rejects_invalid_values(sections):
    db = _make_db()
    service = SettingsService(db=db)
    with pytest.raises(SettingsValidationError):
        await service.patch_system_settings(sections)
    db.commit.assert_not_awaited()


async def test_set_tee_time_day_pricing_rejects_negative_price():
    service = SettingsService(db=_make_db())
    with pytest.raises(SettingsValidationError):
        await service.set_tee_time_day_pricing({"monday": {"member_price": -10}})


async def test_set_tee_time_day_pricing_reads_string_false():
    db = _make_db()
    service = SettingsService(db=db)
    result = await service.set_tee_time_day_pricing({"tuesday": {"is_open": "false"}})
    assert result["tuesday"]["is_open"] is False


# ------------------------------------------------------- unreadable store


async def test_write_paths_raise_instead_of_writing_defaults_when_db_read_fails():
    db = AsyncMock()
    db.select = AsyncMock(side_effect=RuntimeError("connection refused"))
    db.commit = AsyncMock()
    service = SettingsService(db=db)

    with pytest.raises(SettingsUnavailableError):
        await service.set_payment_green_fee_override("acct-1", 100)
    with pytest.raises(SettingsUnavailableError):
        await service.set_booking_settings({"booking_window_days": 3})
    with pytest.raises(SettingsUnavailableError):
        await service.patch_system_settings({"general": {"app_name": "X"}})
    db.commit.assert_not_awaited()


async def test_reads_still_fall_back_to_defaults_when_db_read_fails():
    db = AsyncMock()
    db.select = AsyncMock(side_effect=RuntimeError("connection refused"))
    service = SettingsService(db=db)
    settings = await service.get_system_settings(force_refresh=True)
    assert settings["general"]["app_name"] == DEFAULT_SETTINGS["general"]["app_name"]


# ------------------------------------------------------------ feature flags


async def test_feature_flags_are_validated():
    db = _make_db()
    service = SettingsService(db=db)
    flag = {"key": "tee_time_booking", "description": "Trial", "enabled": True, "rollout": "20",
            "variants": ["control", "compact"], "platforms": ["ios", "web"], "min_app_version": "1.1.1"}
    await service.patch_system_settings({"feature_flags": {"flags": [flag]}})
    saved = _written_settings(db)["feature_flags"]["flags"]
    assert saved == [{**flag, "rollout": 20, "platforms": ["ios"], "account_types": [], "accounts": []}]


async def test_feature_flag_targeting_is_validated():
    db = _make_db()
    service = SettingsService(db=db)
    account = "1A288990-05D2-410C-A92A-45E9C6121932"
    flag = {"key": "new_auth_screens", "account_types": ["golfer", "nobody"],
            "accounts": [{"id": account, "label": "Ada"}, {"id": account.lower(), "label": "dupe"}]}
    await service.patch_system_settings({"feature_flags": {"flags": [flag]}})
    saved = _written_settings(db)["feature_flags"]["flags"][0]
    assert saved["account_types"] == ["golfer"]
    assert saved["accounts"] == [{"id": account.lower(), "label": "Ada"}]
    with pytest.raises(SettingsValidationError):
        await service.patch_system_settings({"feature_flags": {"flags": [{"key": "stats", "accounts": [{"id": "1; drop"}]}]}})


@pytest.mark.parametrize("flag", [
    {"key": "Bad Key"},
    {"key": "stats", "rollout": 150},
    {"key": "stats", "variants": ["only_one"]},
    {"key": "stats", "min_app_version": "latest"},
    {"key": "not_a_feature"},
])
async def test_feature_flags_reject_bad_values(flag):
    service = SettingsService(db=_make_db())
    with pytest.raises(SettingsValidationError):
        await service.patch_system_settings({"feature_flags": {"flags": [flag]}})


async def test_feature_flag_keys_must_be_unique():
    service = SettingsService(db=_make_db())
    with pytest.raises(SettingsValidationError):
        await service.patch_system_settings({"feature_flags": {"flags": [{"key": "stats"}, {"key": "stats"}]}})
