"""Tests for achievement share codes and the public verify endpoint."""
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from src.services.achievement import (
    SHARE_CODE_ALPHABET,
    qr_matrix,
    SHARE_CODE_LENGTH,
    AchievementService,
    generate_share_code,
)

pytestmark = pytest.mark.asyncio

EARNED_AT = datetime(2026, 10, 1, 9, 30, tzinfo=timezone.utc)


def _service(select_side_effect):
    service = AchievementService.__new__(AchievementService)
    service.db = AsyncMock()
    service.db.select = AsyncMock(side_effect=select_side_effect)
    return service


async def test_share_codes_are_unambiguous_and_unique_enough():
    codes = {generate_share_code() for _ in range(500)}
    assert len(codes) == 500
    for code in codes:
        assert len(code) == SHARE_CODE_LENGTH
        assert set(code) <= set(SHARE_CODE_ALPHABET)
        assert not set(code) & set("ILOU")


async def test_earned_achievements_carry_share_url_and_locked_do_not():
    rows = [
        {"id": "a1", "key": "first_round", "name": "First Tee", "account_achievement_id": "aa1",
         "earned_at": EARNED_AT, "share_code": "ABC123DEF4"},
        {"id": "a2", "key": "rounds_10", "name": "Regular", "account_achievement_id": None,
         "earned_at": None, "share_code": None},
    ]
    service = _service([rows])
    with patch("src.services.achievement.config", return_value="https://club.example/"):
        result = await service.get_account_achievements("acc1")
    earned, locked = result["achievements"]
    assert earned["share_url"] == "https://club.example/a/ABC123DEF4"
    qr = earned["share_qr"]
    assert len(qr) == len(qr[0]) >= 21 and set("".join(qr)) <= {"0", "1"}
    assert locked["share_qr"] is None
    assert "account_achievement_id" not in earned
    assert locked["share_code"] is None and locked["share_url"] is None
    assert result["earned_count"] == 1


async def test_missing_share_code_is_assigned_lazily():
    rows = [{"id": "a1", "key": "first_round", "name": "First Tee", "account_achievement_id": "aa1",
             "earned_at": EARNED_AT, "share_code": None}]
    service = _service([rows, [{"share_code": "NEWCODE123"}]])
    with patch("src.services.achievement.config", return_value="https://club.example"):
        result = await service.get_account_achievements("acc1")
    assert result["achievements"][0]["share_url"] == "https://club.example/a/NEWCODE123"


async def test_public_achievement_shows_only_first_name_and_initial():
    row = {"key": "hole_in_one", "name": "Hole in One", "description": "Ace", "icon_name": "Target",
           "category": "skill", "earned_at": EARNED_AT, "share_code": "ABC123DEF4",
           "first_name": "Ada", "last_name": "Lovelace"}
    service = _service([[row]])
    with patch("src.services.achievement.config", return_value="https://club.example"), patch(
        "src.services.achievement.settings_service.get_app_name", new_callable=AsyncMock, return_value="TYB Golf"
    ):
        result = await service.get_public_achievement(" abc123def4 ")
    assert result["player_name"] == "Ada L."
    assert "last_name" not in result and "first_name" not in result
    assert result["club_name"] == "TYB Golf"
    assert service.db.select.call_args[0][1] == ("ABC123DEF4",)


async def test_public_achievement_unknown_or_bad_code():
    service = _service([[]])
    assert await service.get_public_achievement("NOPE") is None
    assert await service.get_public_achievement("") is None
    assert await service.get_public_achievement("X" * 40) is None


async def test_public_endpoint_404s_unknown_code():
    from src.modules.public.router import get_public_achievement

    with patch(
        "src.modules.public.router.achievement_service.get_public_achievement",
        new_callable=AsyncMock,
        return_value=None,
    ):
        with pytest.raises(HTTPException) as exc:
            await get_public_achievement("NOPE")
    assert exc.value.status_code == 404


async def test_public_endpoint_returns_achievement():
    from src.modules.public.router import get_public_achievement

    payload = {"name": "Hole in One", "player_name": "Ada L.", "share_code": "ABC123DEF4"}
    with patch(
        "src.modules.public.router.achievement_service.get_public_achievement",
        new_callable=AsyncMock,
        return_value=payload,
    ):
        response = await get_public_achievement("ABC123DEF4")
    assert json.loads(response.body)["data"]["player_name"] == "Ada L."


async def test_public_route_is_unauthenticated():
    # src.main can't be imported in unit tests (startup config checks), so
    # read the registered pattern from its source.
    import pathlib

    from src.core.middleware import AuthMiddleware

    pattern = "^/api/v1/public/achievements/[^/]+/?$"
    main_src = (pathlib.Path(__file__).parents[1] / "main.py").read_text()
    assert f'"{pattern}"' in main_src
    mw = AuthMiddleware.__new__(AuthMiddleware)
    mw.public_routes = {pattern}
    assert mw.is_public_route("/api/v1/public/achievements/ABC123DEF4/")
    assert not mw.is_public_route("/api/v1/accounts/achievements/")


async def test_qr_matrix_round_trips_with_finder_patterns():
    rows = qr_matrix("https://club.example/a/ABC123DEF4")
    n = len(rows)
    assert all(len(r) == n for r in rows) and (n - 21) % 4 == 0
    # Top-left finder pattern: solid 7-module ring.
    assert rows[0][:7] == "1111111" and rows[6][:7] == "1111111"
    assert rows[3][:7] == "1011101"


# ---------------------------------------------------------------------------
# Round-level awards need a full round; Personal Best is the lowest
# full-round total, not the best single hole.
# ---------------------------------------------------------------------------

def _award_service(holes, previous_best=None, total_rounds=5):
    async def select(query, params=None, **kwargs):
        q = " ".join(query.split()).lower()
        if "from account_statistics" in q:
            return [{"total_rounds": total_rounds, "total_eagles": 0}]
        if "from round_scores rs join rounds r" in q and "h.par" in q:
            return holes
        if "min(t.total_strokes)" in q:
            return [{"best_total": previous_best}]
        if "from achievements" in q:
            return [
                {"id": f"id-{k}", "key": k, "name": k, "description": k, "icon_name": None}
                for k in ("under_par", "personal_best", "hole_in_one")
            ]
        if q.startswith("insert into account_achievements"):
            return [{"id": "aa"}]
        return []

    return _service(select)


def _holes(count, strokes, par=4, start=1):
    return [{"hole_number": n, "strokes": strokes, "par": par} for n in range(start, start + count)]


async def _awarded_keys(service, hole_count=18):
    with patch("src.services.achievement.notification_service") as notif:
        notif.publish_user_notification = AsyncMock()
        awarded = await service.evaluate_and_award("acc", "round", hole_count=hole_count)
    return {a["key"] for a in awarded}


async def test_under_par_needs_the_full_round():
    partial = _award_service(_holes(4, 3))  # 4 holes, 4 under
    assert "under_par" not in await _awarded_keys(partial)
    full = _award_service(_holes(18, 3))
    assert "under_par" in await _awarded_keys(full)


async def test_personal_best_beats_previous_full_round_total():
    # 18 x 4 = 72 vs previous best full round of 75 -> personal best.
    assert "personal_best" in await _awarded_keys(_award_service(_holes(18, 4), previous_best=75))
    # Not lower than the previous best -> no award.
    assert "personal_best" not in await _awarded_keys(_award_service(_holes(18, 4), previous_best=72))
    # No previous full round to beat -> no award.
    assert "personal_best" not in await _awarded_keys(_award_service(_holes(18, 4), previous_best=None))
    # Partial round never counts.
    assert "personal_best" not in await _awarded_keys(_award_service(_holes(9, 3), previous_best=75))


async def test_back_nine_round_counts_as_full_nine():
    service = _award_service(_holes(9, 3, start=10), previous_best=40)
    keys = await _awarded_keys(service, hole_count=9)
    assert {"under_par", "personal_best"} <= keys
