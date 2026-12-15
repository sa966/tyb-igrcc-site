"""Smart booking reminders: the most relevant true message for one golfer.

Chosen from real data, in this order:
  1. their usual tee time is open tomorrow  -> booking_nudge_usual
  2. tomorrow morning is nearly full        -> booking_nudge_scarce
  3. a prime early tee time is open for them -> booking_nudge_suggest
     (no usual time yet: tomorrow's first open slot from 6:30am)
  4. they use the wallet and it can't cover a round -> booking_nudge_wallet
  5. otherwise the existing booking_nudge
Nothing here invents scarcity or a reservation: every number is counted.
"""

from datetime import date, time
from typing import Any, Dict, List, Optional, Tuple

# Honorifics that read naturally with the surname ("Chief Adeyemi").
_HONORIFICS = (
    "chief", "dr", "prof", "engr", "alhaji", "alh", "hon", "barr", "pastor", "rev", "sir",
    "gen", "brig", "maj", "col", "capt", "cdr", "cdre", "avm", "air", "lt", "r/adm", "radm", "gp", "wg", "sqn",
)
# A morning with this many open tee times or fewer is "filling up".
SCARCE_MORNING_SLOTS = 5
# Only quote "N left" when it's genuinely few; otherwise just say it's open.
QUOTE_COUNT_AT_MOST = 8
# The early tee time to offer someone with no usual time yet.
PRIME_FROM = time(6, 30)
PRIME_UNTIL = time(8, 0)
# Wallets below this can't cover a round (non-member weekday green fee).
WALLET_LOW_BELOW = 10000


def display_name(title: Optional[str], first: Optional[str], last: Optional[str]) -> str:
    """"Chief Adeyemi" for honorific titles, else the first name."""
    t = (title or "").strip()
    first_word = t.split(" ")[0].strip(".").lower() if t else ""
    if first_word in _HONORIFICS and (last or "").strip():
        # Keep the full title ("Brig Gen", "Maj Gen (Rtd)" minus the brackets).
        clean = t.split("(")[0].strip().rstrip(".")
        return f"{clean} {last.strip()}"
    return (first or "").strip() or "Golfer"


def _clock(t: time) -> str:
    """6:00 -> "6:00am", 6:30 -> "6:30am"."""
    return t.strftime("%-I:%M%p").lower()


def period_of(t: time) -> str:
    return "morning" if t.hour < 12 else "afternoon" if t.hour < 16 else "evening"


def pick_message(
    *,
    name: str,
    usual: Optional[time],
    sheet: List[Dict[str, Any]],
    balance: Optional[float],
    tomorrow: date,
    uses_wallet: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    """(template key, values). `sheet` is tomorrow's tee times as
    {tee_time: time, open: bool}."""
    when, when_title = "tomorrow", tomorrow.strftime("%A")
    open_slots = [s for s in sheet if s["open"]]
    if usual and any(s["tee_time"] == usual for s in open_slots):
        period = period_of(usual)
        left = sum(1 for s in open_slots if period_of(s["tee_time"]) == period)
        few = left <= QUOTE_COUNT_AT_MOST
        return "booking_nudge_usual", {
            "name": name,
            "usual_time": _clock(usual),
            "when": when,
            "slots_left": left,
            "period_text": f"{when} {period}",
            "availability": f"Only {left} tee times left {when} {period}." if few else f"Tee times are open {when} {period}.",
            "availability_pcm": f"Na only {left} tee time remain {when} {period}." if few else f"Tee time still dey {when} {period}.",
        }
    morning_left = sum(1 for s in open_slots if period_of(s["tee_time"]) == "morning")
    if sheet and 0 < morning_left <= SCARCE_MORNING_SLOTS:
        return "booking_nudge_scarce", {"name": name, "when_title": when_title, "slots_left": morning_left}
    if not usual:
        prime = next((s["tee_time"] for s in open_slots if PRIME_FROM <= s["tee_time"] < PRIME_UNTIL), None)
        if prime:
            return "booking_nudge_suggest", {"name": name, "when": when, "suggested_time": _clock(prime)}
    if uses_wallet and balance is not None and balance < WALLET_LOW_BELOW:
        return "booking_nudge_wallet", {"name": name, "balance": f"₦{balance:,.0f}"}
    return "booking_nudge", {}


def without_pidgin(template: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The template with its Pidgin variants removed (when Pidgin is off)."""
    if not template:
        return template
    variants = [v for v in template.get("variants") or [] if (v or {}).get("tone") != "pidgin"]
    return {**template, "variants": variants or template.get("variants")}
