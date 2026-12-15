"""What the public website reads from the membership module: plans, and the join note."""
import pytest
from fastapi import HTTPException

from .change_requests import JOIN_FIELDS, clean_changes, plan_benefits, public_plan


def test_benefits_are_normalised_to_plain_sentences():
    assert plan_benefits(["Play the course", " Clubhouse "]) == ["Play the course", "Clubhouse"]
    assert plan_benefits('["A", "B"]') == ["A", "B"]
    assert plan_benefits([{"text": "One"}, {"title": "Two"}, {"x": 1}, None, ""]) == ["One", "Two"]
    assert plan_benefits({"Locker": True, "Parking": False}) == ["Locker"]
    assert plan_benefits(None) == [] and plan_benefits("") == []


def test_public_plan_exposes_only_the_public_fields():
    row = {
        "id": "p1", "plan_name": "Family", "membership_type": "family", "description": "Up to four",
        "duration_months": 12, "final_price": 1500000, "base_price": 1500000, "benefits": ["x"],
        "recurring_fee": 70000, "paystack_plan_code": "PLN_secret",
    }
    out = public_plan(row)
    assert set(out) == {"id", "plan_name", "membership_type", "description", "duration_months", "final_price", "base_price", "benefits"}
    assert "recurring_fee" not in out and "paystack_plan_code" not in out


def test_join_note_is_kept_trimmed_and_bounded():
    assert "note" in JOIN_FIELDS
    assert clean_changes({"note": "  Introduced by Col. Musa  "}, JOIN_FIELDS)["note"] == "Introduced by Col. Musa"
    assert "note" not in clean_changes({"note": "   "}, JOIN_FIELDS)
    with pytest.raises(HTTPException):
        clean_changes({"note": "x" * 501}, JOIN_FIELDS)
    with pytest.raises(HTTPException):
        clean_changes({"note": "<script>alert(1)</script>"}, JOIN_FIELDS)


def test_note_is_not_accepted_where_it_is_not_allowed():
    assert "note" not in clean_changes({"note": "hello", "first_name": "Ada"}, ("first_name",))
