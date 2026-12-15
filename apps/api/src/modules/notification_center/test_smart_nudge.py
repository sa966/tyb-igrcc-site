from datetime import date, time

from src.modules.notification_center import templates as T
from src.modules.notification_center.smart_nudge import display_name, pick_message, without_pidgin

TOMORROW = date(2026, 10, 24)  # a Saturday


def sheet(open_times, full_times=()):
    rows = [{"tee_time": t, "open": True} for t in open_times] + [{"tee_time": t, "open": False} for t in full_times]
    return sorted(rows, key=lambda r: r["tee_time"])


def test_display_name_uses_title_and_surname_for_honorifics():
    assert display_name("Chief", "Ade", "Adeyemi") == "Chief Adeyemi"
    assert display_name("Maj Gen (Rtd)", "Tukur", "Buratai") == "Maj Gen Buratai"
    assert display_name("Dr.", "Ngozi", "Okafor") == "Dr Okafor"
    assert display_name("Mr", "Ade", "Adeyemi") == "Ade"
    assert display_name(None, "", "") == "Golfer"


def test_usual_time_open_wins():
    key, v = pick_message(name="Chief Adeyemi", usual=time(6, 30), balance=500,
                          sheet=sheet([time(6, 30), time(6, 40), time(14, 0)]), tomorrow=TOMORROW)
    assert key == "booking_nudge_usual"
    assert v["usual_time"] == "6:30am" and v["slots_left"] == 2 and v["period_text"] == "tomorrow morning"
    assert v["availability"] == "Only 2 tee times left tomorrow morning."
    plenty = pick_message(name="A", usual=time(6, 0), balance=None, tomorrow=TOMORROW,
                          sheet=sheet([time(5, 30 + i) for i in range(20)] + [time(6, 0)]))[1]
    assert plenty["availability"] == "Tee times are open tomorrow morning."  # no "only 21 left"


def test_usual_time_taken_falls_through_to_scarce_only_when_true():
    few = sheet([time(7, 0), time(7, 10)], full_times=[time(6, 30)])
    assert pick_message(name="A", usual=time(6, 30), sheet=few, balance=None, tomorrow=TOMORROW)[0] == "booking_nudge_scarce"
    many = sheet([time(9, i) for i in range(10)], full_times=[time(6, 30)])
    assert pick_message(name="A", usual=time(6, 30), sheet=many, balance=None, tomorrow=TOMORROW)[0] == "booking_nudge"


def test_prime_slot_offered_when_no_usual_time():
    key, v = pick_message(name="Chief Adeyemi", usual=None, balance=None, tomorrow=TOMORROW,
                          sheet=sheet([time(5, 30), time(6, 0), time(6, 30), time(6, 40)] + [time(9, i) for i in range(10)]))
    assert key == "booking_nudge_suggest" and v["suggested_time"] == "6:30am"


def test_wallet_low_only_for_wallet_users_then_generic():
    afternoon = sheet([time(14, i) for i in range(10)] + [time(9, i) for i in range(10)])  # no 6-8am slot open
    assert pick_message(name="A", usual=None, sheet=afternoon, balance=2000, tomorrow=TOMORROW, uses_wallet=True)[0] == "booking_nudge_wallet"
    assert pick_message(name="A", usual=None, sheet=afternoon, balance=0, tomorrow=TOMORROW, uses_wallet=False)[0] == "booking_nudge"
    assert pick_message(name="A", usual=None, sheet=afternoon, balance=50000, tomorrow=TOMORROW, uses_wallet=True)[0] == "booking_nudge"
    # A closed day (no tee times) is never "filling up".
    assert pick_message(name="A", usual=None, sheet=[], balance=None, tomorrow=TOMORROW)[0] == "booking_nudge"


def test_pidgin_variants_only_when_on():
    tpl = T.DEFAULT_TEMPLATES["booking_nudge_usual"]
    assert any(v["tone"] == "pidgin" for v in tpl["variants"])
    assert all(v["tone"] != "pidgin" for v in without_pidgin(tpl)["variants"])
    assert T.category_for_type("booking_nudge_wallet") == "bookings"  # golfers can switch it off
