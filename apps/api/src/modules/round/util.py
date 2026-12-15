from datetime import date, datetime, time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from uuid import UUID


def serialize_settings_value(value: Any) -> Any:
    """
    Recursively serialize settings values, converting non-JSON-serializable types.
    Handles UUID, date, time, datetime, and other types.
    """
    if value is None:
        return None
    elif isinstance(value, UUID):
        return str(value)
    elif isinstance(value, (date, datetime)):
        return value.isoformat()
    elif isinstance(value, time):
        return value.isoformat()
    elif isinstance(value, dict):
        return {k: serialize_settings_value(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [serialize_settings_value(item) for item in value]
    elif isinstance(value, (str, int, float, bool)):
        return value
    else:
        return str(value)


def round_half_away_from_zero(value: Any) -> int:
    """
    Round a handicap to a whole number the way golf handicap rules do:
    halves go away from zero (12.5 -> 13, -0.5 -> -1). Python's built-in
    round() uses banker's rounding (12.5 -> 12), which under-allocates
    strokes to every player whose playing handicap lands on a .5.
    """
    from decimal import ROUND_HALF_UP, Decimal

    return int(Decimal(str(float(value))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------------------
# Leaderboard ties: standard card countback.
# ---------------------------------------------------------------------------
# Tied players who have finished are separated on the latest round's last 9
# holes, then last 6, last 3, last hole (lowest wins). "Last" is by hole
# number (holes 10-18 are the back 9 even after a shotgun start). Finished
# players are separated among themselves even while others are still out;
# a player still on course can't be separated yet, so they share the
# position of the finished group they are level with ("T3") until they
# finish.
COUNTBACK_SEGMENTS = (9, 6, 3, 1)


def countback_key(hole_values: Iterable[Tuple[int, Any]]) -> Optional[Tuple[int, ...]]:
    """(last 9, last 6, last 3, last 1) totals over (hole_number, score)
    pairs -- net scores in net competitions, gross otherwise. None when
    there are no holes."""
    ordered = [
        int(value or 0)
        for _, value in sorted(hole_values, key=lambda hv: int(hv[0] or 0))
    ]
    if not ordered:
        return None
    return tuple(sum(ordered[-n:]) for n in COUNTBACK_SEGMENTS)


def _set_position(row: Dict[str, Any], position: int, shared: bool, countback: bool) -> None:
    label = f"T{position}" if shared else str(position)
    row["position"] = position
    row["position_label"] = label
    row["position_display"] = label
    row["countback_applied"] = countback


def assign_tied_positions(
    rows: List[Dict[str, Any]],
    score_key: Callable[[Dict[str, Any]], Any],
    is_finished: Callable[[Dict[str, Any]], bool],
    countback: Callable[[Dict[str, Any]], Optional[Tuple[int, ...]]],
) -> None:
    """
    Give `rows` (already sorted best-first by score) their positions, in
    place. Within a group level on `score_key`:

    - finished players (with a countback) are split among themselves by
      countback; identical countbacks share a position;
    - players still on course (or with no countback yet) can't be split, so
      they share the group's top position ("T3") alongside the finished
      player(s) holding it, and are listed right after them;
    - with nobody finished, the whole group shares the position.
    """
    i = 0
    n = len(rows)
    while i < n:
        j = i
        while j + 1 < n and score_key(rows[j + 1]) == score_key(rows[i]):
            j += 1
        group = rows[i : j + 1]
        base = i + 1
        if len(group) == 1:
            _set_position(group[0], base, shared=False, countback=False)
            i = j + 1
            continue

        done = [r for r in group if is_finished(r) and countback(r) is not None]
        out = [r for r in group if not (is_finished(r) and countback(r) is not None)]
        if not done:
            for r in group:
                _set_position(r, base, shared=True, countback=False)
            i = j + 1
            continue

        done.sort(key=countback)
        # Finished players holding the group's top spot (identical best
        # countback) -- the players still out are level with them.
        lead = 1
        while lead < len(done) and countback(done[lead]) == countback(done[0]):
            lead += 1
        split = len(done) > 1
        for r in done[:lead]:
            _set_position(r, base, shared=lead > 1 or bool(out), countback=split)
        for r in out:
            _set_position(r, base, shared=True, countback=False)
        k = lead
        while k < len(done):
            m = k
            while m + 1 < len(done) and countback(done[m + 1]) == countback(done[k]):
                m += 1
            for r in done[k : m + 1]:
                _set_position(r, base + len(out) + k, shared=m > k, countback=True)
            k = m + 1
        rows[i : j + 1] = done[:lead] + out + done[lead:]
        i = j + 1


# ---------------------------------------------------------------------------
# Stableford
# ---------------------------------------------------------------------------
# Casual rounds are scored either as stroke play (lowest wins) or Stableford
# (points per hole, highest wins). The format lives on the round's settings
# as `scoring_format`; anything else is treated as stroke play.
SCORING_FORMATS = ("stroke", "stableford")


def normalize_scoring_format(value: Any) -> Optional[str]:
    """'stroke' / 'stableford' for a recognised value (case/space tolerant,
    'stroke play' and 'strokeplay' accepted), else None."""
    if value is None:
        return None
    text = "".join(ch for ch in str(value).strip().lower() if ch.isalpha())
    if text in {"stroke", "strokeplay"}:
        return "stroke"
    if text == "stableford":
        return "stableford"
    return None


def round_scoring_format(round_settings: Optional[Dict[str, Any]]) -> str:
    """The round's scoring format from its settings; stroke play by default."""
    return normalize_scoring_format((round_settings or {}).get("scoring_format")) or "stroke"


def stableford_points(par: Any, net_strokes: Any) -> Optional[int]:
    """Stableford points for one hole: 2 for a (net) par, one more per stroke
    under, one fewer per stroke over, never below 0 -- max(0, 2 + par - net).
    `net_strokes` is the gross score less the strokes received on the hole
    (just the gross score when handicaps are off). None when the hole's par
    or score is unknown."""
    try:
        par_value = int(par)
        net_value = int(net_strokes)
    except (TypeError, ValueError):
        return None
    if par_value <= 0:
        return None
    return max(0, 2 + par_value - net_value)


def stableford_countback_key(
    hole_points: Iterable[Tuple[int, Any]],
) -> Optional[Tuple[int, ...]]:
    """Countback for Stableford, where more points is better: the last 9 / 6
    / 3 / last-hole point totals, negated so that `assign_tied_positions`
    (which sorts the key ascending) puts the higher total first."""
    key = countback_key(hole_points)
    if key is None:
        return None
    return tuple(-v for v in key)
