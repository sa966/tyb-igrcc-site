"""Stableford scoring for casual rounds: points per hole, ranking, payloads."""
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from src.modules.round.service import RoundService
from src.modules.round.util import (
    normalize_scoring_format,
    round_scoring_format,
    stableford_countback_key,
    stableford_points,
)



PLAYER = "550e8400-e29b-41d4-a716-446655440001"
OTHER = "550e8400-e29b-41d4-a716-446655440002"


# ---------------------------------------------------------------------------
# Points per hole
# ---------------------------------------------------------------------------


def test_stableford_points_vs_par():
    assert stableford_points(4, 4) == 2  # par
    assert stableford_points(4, 3) == 3  # birdie
    assert stableford_points(5, 3) == 4  # eagle
    assert stableford_points(4, 5) == 1  # bogey
    assert stableford_points(4, 6) == 0  # double bogey
    assert stableford_points(3, 9) == 0  # never negative
    assert stableford_points(None, 4) is None
    assert stableford_points(4, None) is None


def test_scoring_format_normalisation():
    assert normalize_scoring_format("Stableford") == "stableford"
    assert normalize_scoring_format("Stroke Play") == "stroke"
    assert normalize_scoring_format("match") is None
    assert round_scoring_format({}) == "stroke"
    assert round_scoring_format(None) == "stroke"
    assert round_scoring_format({"scoring_format": "stableford"}) == "stableford"


def _enrich_service(mock_db, scores):
    service = RoundService(mock_db)
    service.repository.get_round_scores_enriched = AsyncMock(return_value=scores)
    return service


async def test_points_use_strokes_received_from_playing_handicap(mock_db, monkeypatch):
    from src.modules.round.service import RoundService

    # Neutral course (slope 113, rating = par): course handicap == index.
    monkeypatch.setattr(
        RoundService,
        "_course_context",
        staticmethod(AsyncMock(return_value={"course_rating": 72, "slope_rating": 113, "par": 72, "nine": False})),
    )
    # Playing handicap 20: 2 strokes on SI 1-2, 1 stroke elsewhere.
    service = _enrich_service(
        mock_db,
        [
            {"hole_number": 1, "strokes": 6, "par": 4, "stroke_index": 1},   # net 4 -> 2
            {"hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 9},   # net 4 -> 2
            {"hole_number": 3, "strokes": 3, "par": 3, "stroke_index": 18},  # net 2 -> 3
            {"hole_number": 4, "strokes": 9, "par": 5, "stroke_index": 4},   # net 8 -> 0
        ],
    )
    participant = {"account_id": PLAYER, "first_name": "A", "last_name": "B", "playing_hcp": 20}
    out = await service._enrich_participant_data(
        "r1",
        participant,
        {"hole_count": 18},
        total_par=72,
        round_settings={"scoring_format": "stableford", "handicap_allowance": 100},
    )
    assert [s["strokes_received"] for s in out["scores"]] == [2, 1, 1, 1]
    assert [s["stableford_points"] for s in out["scores"]] == [2, 2, 3, 0]
    assert out["stableford_total"] == 7
    assert out["scoring_format"] == "stableford"


async def test_points_with_plus_handicap_give_strokes_back(mock_db):
    # +2 gives a stroke back on the two easiest holes (SI 17 and 18).
    service = _enrich_service(
        mock_db,
        [
            {"hole_number": 1, "strokes": 4, "par": 4, "stroke_index": 18},  # net 5 -> 1
            {"hole_number": 2, "strokes": 4, "par": 4, "stroke_index": 17},  # net 5 -> 1
            {"hole_number": 3, "strokes": 4, "par": 4, "stroke_index": 1},   # net 4 -> 2
        ],
    )
    participant = {"account_id": PLAYER, "first_name": "A", "last_name": "B"}
    out = await service._enrich_participant_data(
        "r1",
        participant,
        {"hole_count": 18},
        total_par=72,
        round_settings={"scoring_format": "stableford", "playing_handicaps": {PLAYER: -2}},
    )
    assert out["playing_hcp"] == -2
    assert [s["stableford_points"] for s in out["scores"]] == [1, 1, 2]
    assert out["stableford_total"] == 4


async def test_points_are_gross_when_handicaps_are_off(mock_db):
    service = _enrich_service(
        mock_db,
        [
            {"hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},  # bogey -> 1
            {"hole_number": 2, "strokes": 3, "par": 4, "stroke_index": 2},  # birdie -> 3
        ],
    )
    participant = {"account_id": PLAYER, "first_name": "A", "last_name": "B", "playing_hcp": 18}
    out = await service._enrich_participant_data(
        "r1",
        participant,
        {"hole_count": 18},
        total_par=72,
        round_settings={"scoring_format": "stableford", "handicaps": False},
    )
    assert out["playing_hcp"] == 0
    assert [s["stableford_points"] for s in out["scores"]] == [1, 3]
    assert out["stableford_total"] == 4


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------


def _sf_player(account_id, points, status="active", hole_count=18):
    holes = [
        {"hole_number": i + 1, "strokes": 4, "stableford_points": p}
        for i, p in enumerate(points)
    ]
    return {
        "account_id": account_id,
        "status": status,
        "holes_completed": len(points),
        "score_to_par": 0,
        "stableford_total": sum(points),
        "scores": holes,
        "thru_display": "F" if len(points) >= hole_count else str(len(points)),
    }


def test_stableford_ranks_highest_points_first(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [
            _sf_player("low", [2] * 18),       # 36
            _sf_player("high", [3] + [2] * 17),  # 37
            _sf_player("none", []),
        ],
        scoring_format="stableford",
    )
    assert [(p["account_id"], p["position_display"]) for p in ranked] == [
        ("high", "1"),
        ("low", "2"),
        ("none", "-"),
    ]


def test_stableford_countback_favours_more_points_on_back_nine(mock_db):
    service = RoundService(mock_db)
    a = [3] + [2] * 16 + [1]   # 36, back 9 = 17
    b = [1] + [2] * 16 + [3]   # 36, back 9 = 19
    ranked = service._rank_round_leaderboard(
        [_sf_player("a", a), _sf_player("b", b)], scoring_format="stableford"
    )
    assert [(p["account_id"], p["position_label"], p["countback_applied"]) for p in ranked] == [
        ("b", "1", True),
        ("a", "2", True),
    ]


def test_stableford_countback_down_to_last_hole(mock_db):
    service = RoundService(mock_db)
    # Same back 9 / 6 / 3 totals; last hole decides.
    a = [2] * 15 + [3, 2, 1]
    b = [2] * 15 + [2, 2, 2]
    ranked = service._rank_round_leaderboard(
        [_sf_player("a", a), _sf_player("b", b)], scoring_format="stableford"
    )
    assert [p["account_id"] for p in ranked] == ["b", "a"]


def test_stableford_identical_cards_share_position(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [_sf_player("a", [2] * 18), _sf_player("b", [2] * 18)], scoring_format="stableford"
    )
    assert {p["account_id"]: p["position_display"] for p in ranked} == {"a": "T1", "b": "T1"}


def test_stableford_tie_with_player_still_out_is_shared(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [_sf_player("done", [2] * 18), _sf_player("out", [4] * 9)], scoring_format="stableford"
    )
    assert {p["account_id"]: p["position_display"] for p in ranked} == {"done": "T1", "out": "T1"}


def test_stableford_finished_split_while_level_player_still_out(mock_db):
    service = RoundService(mock_db)
    a = [3] + [2] * 16 + [1]   # 36, back 9 = 17
    b = [1] + [2] * 16 + [3]   # 36, back 9 = 19
    ranked = service._rank_round_leaderboard(
        [_sf_player("a", a), _sf_player("out", [4] * 9), _sf_player("b", b)],
        scoring_format="stableford",
    )
    assert [(p["account_id"], p["position_display"], p["countback_applied"]) for p in ranked] == [
        ("b", "T1", True),
        ("out", "T1", False),
        ("a", "3", True),
    ]


def test_stableford_countback_key_negates_for_higher_is_better():
    assert stableford_countback_key([(n, 2) for n in range(1, 19)]) == (-18, -12, -6, -2)
    assert stableford_countback_key([]) is None


def test_stroke_rounds_still_rank_on_score_to_par(mock_db):
    service = RoundService(mock_db)
    lo = _sf_player("lo", [0] * 18)
    lo["score_to_par"] = -2
    hi = _sf_player("hi", [3] * 18)
    hi["score_to_par"] = 5
    ranked = service._rank_round_leaderboard([hi, lo])
    assert [p["account_id"] for p in ranked] == ["lo", "hi"]


# ---------------------------------------------------------------------------
# Payloads
# ---------------------------------------------------------------------------


def _holes():
    return [{"hole_number": n, "stroke_index": n, "par": 4} for n in range(1, 19)]


async def test_scorecard_payload_has_points(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "scorecard_id": "sc1", "name": "R", "hole_type": "full_18"}
    )
    service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[{"account_id": PLAYER, "handicap": 18, "playing_hcp": None, "status": "active"}]
    )
    service.repository.get_round_settings = AsyncMock(
        return_value={"handicap_allowance": 100, "scoring_format": "stableford"}
    )
    # 18 handicap: one stroke on every hole.
    service.repository.get_round_scores = AsyncMock(
        return_value=[{"hole_number": 1, "strokes": 5}, {"hole_number": 2, "strokes": 4}]
    )
    mock_db.select = AsyncMock(
        return_value=[{**h, "metres_gents": 0, "metres_ladies": 0} for h in _holes()]
    )
    card = await service.get_round_scorecard("r1")
    assert card["scoring_format"] == "stableford"
    (participant,) = card["participants"]
    assert [s["stableford_points"] for s in participant["scores"]] == [2, 3]
    assert participant["stableford_total"] == 5


async def test_round_with_scores_payload_ranks_stableford(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "name": "R", "hole_count": 18, "is_complete": False}
    )
    service.repository.get_round_settings = AsyncMock(
        return_value={"scoring_format": "stableford", "handicaps": False}
    )
    service._get_round_scoring_mode = AsyncMock(return_value="gross")
    service._get_round_tournament_id = AsyncMock(return_value=None)
    service.get_round_scorecard = AsyncMock(return_value={"holes": _holes()})
    service.repository.get_participants_count = AsyncMock(return_value=2)
    service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[
            {"account_id": PLAYER, "first_name": "Par", "last_name": "Man", "status": "active"},
            {"account_id": OTHER, "first_name": "Birdie", "last_name": "Girl", "status": "active"},
        ]
    )

    async def scores(round_id, account_id):
        strokes = 4 if account_id == PLAYER else 3
        return [{"hole_number": 1, "strokes": strokes, "par": 4, "stroke_index": 1}]

    service.repository.get_round_scores_enriched = AsyncMock(side_effect=scores)

    board = await service.get_round_with_scores("r1")
    assert board["scoring_format"] == "stableford"
    first, second = board["participants"]
    assert (first["account_id"], first["stableford_total"], first["position_display"]) == (OTHER, 3, "1")
    assert (second["account_id"], second["stableford_total"], second["position_display"]) == (PLAYER, 2, "2")
    assert first["scores"][0]["stableford_points"] == 3


async def test_public_follow_view_carries_points():
    from src.modules.round.router import _public_follow_view

    view = _public_follow_view(
        {
            "id": "r1",
            "scoring_format": "stableford",
            "participants": [
                {"name": "A", "stableford_total": 5, "scores": [{"hole_number": 1, "strokes": 4, "stableford_points": 2}]}
            ],
        }
    )
    assert view["scoring_format"] == "stableford"
    assert view["participants"][0]["stableford_total"] == 5
    assert view["participants"][0]["scores"][0]["stableford_points"] == 2


# ---------------------------------------------------------------------------
# Create / update: the format is stored on the round
# ---------------------------------------------------------------------------


def _create_service(mock_db):
    service = RoundService(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    service._process_participants = AsyncMock(return_value=([], []))
    service.repository.get_default_game_format = AsyncMock(return_value={"id": "gf-stroke"})
    service.repository.get_game_format = AsyncMock(
        side_effect=lambda name: {"id": f"gf-{name.lower()}"}
    )
    service.repository.find_matching_scorecard = AsyncMock(return_value="sc-default")
    service.repository.create_round = AsyncMock(return_value={"id": "round-1"})
    service.repository.create_round_participants = AsyncMock()
    service.repository.upsert_round_settings = AsyncMock()
    service._create_round_chat = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    service.account_manager.get_account = AsyncMock(return_value={"id": PLAYER, "gender": "male"})

    async def db_select(query, params=None, **kwargs):
        if "FROM scorecards WHERE id = $1" in query:
            return [{"id": "sc-default", "hole_type": "full_18", "hole_count": 18}]
        return []

    mock_db.select = AsyncMock(side_effect=db_select)
    return service


async def test_create_stableford_round_stores_format_and_links_game_format(mock_db):
    service = _create_service(mock_db)
    await service.create_round(
        {
            "name": "Sunday",
            "hole_type": "full_18",
            "created_by": PLAYER,
            "round_settings": {"scoring_format": "stableford"},
        }
    )
    inserted = service.repository.create_round.await_args.args[0]
    assert inserted["game_format_id"] == "gf-stableford"
    settings = service.repository.upsert_round_settings.await_args.args[1]
    assert settings["scoring_format"] == "stableford"


async def test_create_round_defaults_to_stroke(mock_db):
    service = _create_service(mock_db)
    await service.create_round({"name": "Sunday", "hole_type": "full_18", "created_by": PLAYER})
    inserted = service.repository.create_round.await_args.args[0]
    assert inserted["game_format_id"] == "gf-stroke"
    settings = service.repository.upsert_round_settings.await_args.args[1]
    assert settings["scoring_format"] == "stroke"


async def test_create_round_rejects_unbuilt_formats(mock_db):
    service = _create_service(mock_db)
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            {
                "name": "Sunday",
                "hole_type": "full_18",
                "created_by": PLAYER,
                "round_settings": {"scoring_format": "match"},
            }
        )
    assert exc.value.status_code == 400
