"""
Member corrections and family / corporate additions from the public
repository wait for staff; approving applies them.
"""
from unittest.mock import AsyncMock, Mock

import pytest

from src.modules.membership.change_requests import MemberChangeRequests, clean_changes
from src.modules.membership.util import attach_linked_members, member_name_key

pytestmark = pytest.mark.asyncio

PUBLIC_ID = "7b0f5f3e-2c1a-4b8e-9a51-0d4c2f1e9a10"


class _DB:
    """Answers each query by the first matching SQL fragment."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []
        tx = AsyncMock()
        tx.__aenter__ = AsyncMock(return_value=None)
        tx.__aexit__ = AsyncMock(return_value=None)
        self.transaction = Mock(return_value=tx)

    async def select(self, sql, params=(), format=True):
        self.calls.append((sql, params))
        for fragment, rows in self.answers:
            if fragment in sql:
                return rows(params) if callable(rows) else rows
        return []

    async def commit(self, sql, params=()):
        self.calls.append((sql, params))

    def sql(self, fragment):
        return [c for c in self.calls if fragment in c[0]]


def test_clean_changes_keeps_filled_fields_and_validates():
    out = clean_changes(
        {"first_name": "  Ada  ", "last_name": "", "gender": "Female", "handicap": "12.34", "date_of_birth": "1980-02-03"},
        ("first_name", "last_name", "gender", "handicap", "date_of_birth"),
    )
    assert out == {"first_name": "Ada", "gender": "female", "handicap": 12.3, "date_of_birth": "1980-02-03"}
    with pytest.raises(Exception, match="between -10 and 54"):
        clean_changes({"handicap": "99"}, ("handicap",))
    with pytest.raises(Exception, match="plausible"):
        clean_changes({"date_of_birth": "2999-01-01"}, ("date_of_birth",))
    with pytest.raises(Exception, match="aren't allowed"):
        clean_changes({"first_name": "<script>"}, ("first_name",))
    # Fields that aren't allowed for this kind are ignored, not stored.
    assert clean_changes({"tybid": "A001", "first_name": "Bo"}, ("first_name",)) == {"first_name": "Bo"}


def test_member_name_key_ignores_case_spacing_and_punctuation():
    assert member_name_key(" Ibrahim ", "Salau-Ali") == member_name_key("IBRAHIM", "salau ali")
    assert member_name_key("Ada", "Obi") != member_name_key("Obi", "Ada")


FULL_PROFILE = {
    "title": "Mr", "first_name": "Ada", "middle_name": "Chi", "last_name": "Obi", "date_of_birth": "1980-02-03",
    "gender": "male", "handicap": "14", "joined_date": "2001-05-01",
}
FULL_PERSON = {
    "title": "Mrs", "first_name": "Ngozi", "middle_name": "Ada", "last_name": "Obi", "date_of_birth": "1985-01-01",
    "gender": "female", "relationship": "Spouse",
}
CONTACT = {"email": "ada@example.com", "phone": "+234 803 000 0000"}
MEMBER = [{"id": "acc-1", "tybid": "A189", "primary_account_id": None, "profile_image_url": "https://x/old.jpg"}]


async def test_individual_members_cannot_add_people():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("membership_type", [{"membership_type": "individual"}]),
    ])
    with pytest.raises(Exception, match="Only family and corporate"):
        await MemberChangeRequests(db).submit(PUBLIC_ID, "add_member", FULL_PERSON, photo_url="https://x/p.jpg", **CONTACT)
    assert not db.sql("INSERT INTO member_change_requests")


async def test_a_members_own_update_waits_for_review_and_only_once():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("kind = 'profile'", []),
        ("INSERT INTO member_change_requests", [{"id": "req-1", "status": "pending", "created_at": None}]),
    ])
    result = await MemberChangeRequests(db).submit(PUBLIC_ID, "profile", FULL_PROFILE, **CONTACT)
    assert result["status"] == "pending" and result["applied"] is False
    assert not db.sql("UPDATE accounts SET")
    # Contact is kept for staff, never written to the account (it signs people in).
    assert "ada@example.com · +2348030000000" in db.sql("INSERT INTO member_change_requests")[0][1]

    done = _DB([("FROM accounts WHERE public_id", MEMBER), ("kind = 'profile'", [{"?column?": 1}])])
    with pytest.raises(Exception, match="already been updated. Contact the club desk at support@tybigrcc.ng"):
        await MemberChangeRequests(done).submit(PUBLIC_ID, "profile", FULL_PROFILE, **CONTACT)


async def test_only_names_birth_date_and_email_are_compulsory():
    db = _DB([("FROM accounts WHERE public_id", MEMBER)])
    queue = MemberChangeRequests(db)
    with pytest.raises(Exception, match="Fill in: date of birth"):
        await queue.submit(PUBLIC_ID, "profile", {**FULL_PROFILE, "date_of_birth": ""}, **CONTACT)
    with pytest.raises(Exception, match="Fill in: surname"):
        await queue.submit(PUBLIC_ID, "profile", {**FULL_PROFILE, "last_name": ""}, **CONTACT)
    with pytest.raises(Exception, match="valid email"):
        await queue.submit(PUBLIC_ID, "profile", FULL_PROFILE, email="nope", phone=CONTACT["phone"])
    with pytest.raises(Exception, match="valid phone"):
        await queue.submit(PUBLIC_ID, "profile", FULL_PROFILE, email=CONTACT["email"], phone="12")
    assert not db.sql("UPDATE accounts SET")

    ok = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("INSERT INTO member_change_requests", [{"id": "req-9", "status": "pending", "created_at": None}]),
    ])
    minimal = {"first_name": "Ada", "last_name": "Obi", "date_of_birth": "1990-01-01"}
    await MemberChangeRequests(ok).submit(PUBLIC_ID, "profile", minimal, email=CONTACT["email"], phone="")
    assert ok.sql("INSERT INTO member_change_requests")[0][1][4] == "ada@example.com"


async def test_adding_a_family_member_waits_for_review():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("membership_type", [{"membership_type": "family"}]),
        ("COUNT(*) AS n", [{"n": 0}]),
        ("INSERT INTO member_change_requests", [{"id": "req-2", "status": "pending", "created_at": None}]),
    ])
    # No photo: it's optional.
    result = await MemberChangeRequests(db).submit(PUBLIC_ID, "add_member", FULL_PERSON, **CONTACT)
    assert result["applied"] is False and result["status"] == "pending"
    assert not db.sql("INSERT INTO accounts")


async def test_too_many_pending_additions_are_refused():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("membership_type", [{"membership_type": "family"}]),
        ("COUNT(*) AS n", [{"n": 5}]),
    ])
    with pytest.raises(Exception, match="already requests waiting"):
        await MemberChangeRequests(db).submit(PUBLIC_ID, "add_member", FULL_PERSON, photo_url="https://x/p.jpg", **CONTACT)


def _family_db(waiting=0):
    return _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("membership_type", [{"membership_type": "family"}]),
        ("COUNT(*) AS n", [{"n": waiting}]),
        ("INSERT INTO member_change_requests", lambda params: [{"id": f"req-{params[2]}", "status": "pending", "created_at": None}]),
    ])


async def test_adding_several_family_members_queues_one_request_each_with_their_own_photo():
    child = {"first_name": "Tobi", "last_name": "Obi", "date_of_birth": "2012-06-01", "relationship": "Child"}
    db = _family_db()
    results = await MemberChangeRequests(db).submit_members(
        PUBLIC_ID, [FULL_PERSON, child], photo_urls=["https://x/ngozi.jpg", None], **CONTACT
    )
    assert len(results) == 2 and all(r["status"] == "pending" for r in results)
    inserts = db.sql("INSERT INTO member_change_requests")
    assert [p[1] for _, p in inserts] == ["add_member", "add_member"]
    assert [p[3] for _, p in inserts] == ["https://x/ngozi.jpg", None]
    assert '"Tobi"' in inserts[1][1][2]
    db.transaction.assert_called_once()
    assert not db.sql("INSERT INTO accounts")


async def test_a_bulk_addition_is_refused_whole_when_one_person_is_incomplete():
    db = _family_db()
    with pytest.raises(Exception, match="Person 2: Fill in: date of birth"):
        await MemberChangeRequests(db).submit_members(
            PUBLIC_ID, [FULL_PERSON, {"first_name": "Tobi", "last_name": "Obi"}], **CONTACT
        )
    assert not db.sql("INSERT INTO member_change_requests")


async def test_a_bulk_addition_refuses_the_same_person_twice_and_empty_lists():
    queue = MemberChangeRequests(_family_db())
    with pytest.raises(Exception, match="Person 2 is listed twice"):
        await queue.submit_members(PUBLIC_ID, [FULL_PERSON, {**FULL_PERSON, "first_name": " ngozi "}], **CONTACT)
    with pytest.raises(Exception, match="at least one person"):
        await queue.submit_members(PUBLIC_ID, [], **CONTACT)
    with pytest.raises(Exception, match="up to 5 people"):
        await queue.submit_members(PUBLIC_ID, [FULL_PERSON] * 6, **CONTACT)


async def test_a_bulk_addition_only_fits_the_room_left_for_review():
    people = [{**FULL_PERSON, "first_name": name} for name in ("Ada", "Bola", "Chi")]
    db = _family_db(waiting=3)
    with pytest.raises(Exception, match="Only 2 more people can wait for review"):
        await MemberChangeRequests(db).submit_members(PUBLIC_ID, people, **CONTACT)
    assert not db.sql("INSERT INTO member_change_requests")
    await MemberChangeRequests(_family_db(waiting=3)).submit_members(PUBLIC_ID, people[:2], **CONTACT)


async def test_approving_a_profile_request_updates_the_member():
    db = _DB([
        ("FROM member_change_requests WHERE id", [{
            "id": "req-1", "status": "pending", "kind": "profile", "account_id": "acc-1",
            "changes": {"last_name": "Obi", "joined_date": "2001-05-01", "handicap": 14.0}, "photo_url": "https://x/p.jpg",
        }]),
        ("UPDATE golfers", [{"id": "g-1"}]),
    ])
    await MemberChangeRequests(db).approve("req-1", "staff-1", None)
    sql, params = db.sql("UPDATE accounts SET")[0]
    assert "last_name" in sql and "joined_date" in sql and "profile_image_url" in sql
    assert params[0] == "acc-1" and "Obi" in params
    assert db.sql("UPDATE golfers")[0][1] == ("acc-1", 14.0)
    assert "status = 'approved'" in db.sql("UPDATE member_change_requests")[0][0]


async def test_approving_a_family_member_issues_the_next_number_and_copies_the_membership():
    db = _DB([
        ("FROM member_change_requests WHERE id", [{
            "id": "req-2", "status": "pending", "kind": "add_member", "account_id": "main-1",
            "changes": {"first_name": "Ada", "last_name": "Obi", "relationship": "Spouse"}, "photo_url": None,
        }]),
        ("FOR UPDATE", [{"tybid": "A189", "primary_account_id": None}]),
        ("membership_type", [{"membership_type": "family"}]),
        ("tybid LIKE", [{"tybid": "A189/1"}, {"tybid": "A189/2"}]),
        ("SELECT username FROM accounts", []),
        ("INSERT INTO accounts", [{"id": "new-1"}]),
    ])
    result = await MemberChangeRequests(db).approve("req-2", "staff-1", None)
    insert_sql, insert_params = db.sql("INSERT INTO accounts")[0]
    assert "A189/3" in insert_params and "main-1" in insert_params
    copy_sql, copy_params = db.sql("INSERT INTO account_memberships")[0]
    assert "mirrored_from" in copy_sql and copy_params == ("new-1", "main-1")
    assert result["created_account_id"] == "new-1"


async def test_a_reviewed_request_cannot_be_reviewed_again():
    db = _DB([("FROM member_change_requests WHERE id", [{"id": "req-1", "status": "approved", "kind": "profile"}])])
    with pytest.raises(Exception, match="already approved"):
        await MemberChangeRequests(db).reject("req-1", "staff-1", None)


def test_report_lists_linked_members_under_their_main_member_in_number_order():
    rows = ["Ade", "Cole/2", "Bola", "Cole", "Cole/10", "Cole/1", "Orphan/1"]
    ids = ["ade", "c2", "bola", "cole", "c10", "c1", "o1"]
    links = [
        {"id": "c2", "primary_account_id": "cole", "tybid": "V020/2"},
        {"id": "c10", "primary_account_id": "cole", "tybid": "V020/10"},
        {"id": "c1", "primary_account_id": "cole", "tybid": "V020/1"},
        {"id": "o1", "primary_account_id": "not-in-report", "tybid": "X001/1"},
    ]
    assert attach_linked_members(rows, ids, links) == ["Ade", "Bola", "Cole", "Cole/1", "Cole/2", "Cole/10", "Orphan/1"]


PLAN_ID = "11111111-1111-4111-8111-111111111111"


async def test_plan_correction_is_queued_and_approval_changes_the_latest_row():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("FROM membership_plans WHERE id", [{"id": PLAN_ID, "plan_name": "Family", "membership_type": "family"}]),
        ("ORDER BY end_date DESC LIMIT 1", [{"id": "row-9", "membership_plan_id": "other-plan"}]),
        ("COUNT(*) AS n", [{"n": 0}]),
        ("INSERT INTO member_change_requests", [{"id": "req-3", "status": "pending", "created_at": None}]),
    ])
    queue = MemberChangeRequests(db)
    result = await queue.submit(PUBLIC_ID, "plan", {"membership_plan_id": PLAN_ID}, **CONTACT)
    assert result["status"] == "pending"
    assert not db.sql("UPDATE account_memberships")

    db.answers.insert(0, ("FROM member_change_requests WHERE id", [{
        "id": "req-3", "status": "pending", "kind": "plan", "account_id": "acc-1",
        "changes": {"membership_plan_id": PLAN_ID}, "photo_url": None,
    }]))
    await queue.approve("req-3", "staff-1", None)
    assert db.sql("UPDATE account_memberships SET membership_plan_id")[0][1] == ("row-9", PLAN_ID)


async def test_plan_correction_refuses_the_same_plan_and_linked_members():
    db = _DB([
        ("FROM accounts WHERE public_id", MEMBER),
        ("FROM membership_plans WHERE id", [{"id": PLAN_ID, "plan_name": "Family", "membership_type": "family"}]),
        ("ORDER BY end_date DESC LIMIT 1", [{"id": "row-9", "membership_plan_id": PLAN_ID}]),
    ])
    with pytest.raises(Exception, match="already the plan"):
        await MemberChangeRequests(db).submit(PUBLIC_ID, "plan", {"membership_plan_id": PLAN_ID}, **CONTACT)
    linked = _DB([("FROM accounts WHERE public_id", [{**MEMBER[0], "primary_account_id": "main-1"}])])
    with pytest.raises(Exception, match="follows the main member"):
        await MemberChangeRequests(linked).submit(PUBLIC_ID, "plan", {"membership_plan_id": PLAN_ID}, **CONTACT)


async def test_join_request_needs_every_field_and_is_queued():
    db = _DB([
        ("FROM membership_plans WHERE id", [{"id": PLAN_ID, "plan_name": "Individual Male", "membership_type": "individual"}]),
        ("COUNT(*) AS n", [{"n": 0}]),
        ("INSERT INTO member_change_requests", [{"id": "req-4", "status": "pending", "created_at": None}]),
    ])
    queue = MemberChangeRequests(db)
    with pytest.raises(Exception, match="Fill in: membership plan"):
        await queue.submit_join(FULL_PROFILE, **CONTACT)
    result = await queue.submit_join({**FULL_PROFILE, "membership_plan_id": PLAN_ID}, **CONTACT)
    assert result["status"] == "pending"
    sql, params = db.sql("INSERT INTO member_change_requests")[0]
    assert params[0] is None and params[1] == "join" and '"email": "ada@example.com"' in params[2]


async def test_approving_a_join_creates_the_member_with_an_id_and_this_years_plan():
    changes = {**FULL_PROFILE, "handicap": 14.0, "membership_plan_id": PLAN_ID, "email": "ada@example.com", "phone": "+2348030000000"}
    db = _DB([
        ("FROM member_change_requests WHERE id", [{"id": "req-4", "status": "pending", "kind": "join", "account_id": None,
                                                     "changes": changes, "photo_url": None}]),
        ("FROM membership_plans WHERE id", [{"id": PLAN_ID, "plan_name": "Individual Male", "membership_type": "individual"}]),
        ("INSERT INTO accounts", [{"id": "new-9"}]),
        ("SELECT membership_number, tybid, first_name", [{"membership_number": None, "tybid": "O251", "first_name": "Ada", "middle_name": "Chi", "last_name": "Obi"}]),
    ])
    result = await MemberChangeRequests(db).approve("req-4", "staff-1", None)
    assert result["created_account_id"] == "new-9"
    assert db.sql("UPDATE accounts SET email")[0][1] == ("new-9", "ada@example.com")
    sql, params = db.sql("INSERT INTO account_memberships")[0]
    assert "'unpaid'" in sql and params[:2] == ("new-9", PLAN_ID)


async def test_staff_lock_and_unlock_the_repository_profile():
    db = _DB([("UPDATE accounts SET repository_locked", [{"id": "acc-1"}])])
    queue = MemberChangeRequests(db)

    assert await queue.set_repository_lock("acc-1", True) == {"repository_locked": True}
    assert db.sql("UPDATE accounts SET repository_locked")[0][1] == ("acc-1", True)
    assert not db.sql("reopened_at = NOW()")

    assert await queue.set_repository_lock("acc-1", False) == {"repository_locked": False}
    assert db.sql("reopened_at = NOW()")[0][1] == ("acc-1",)
    assert db.sql("UPDATE accounts SET repository_locked")[1][1] == ("acc-1", False)

    # locked = staff lock or an update staff haven't reopened
    locked = _DB([("repository_locked", [{"?column?": 1}])])
    assert await MemberChangeRequests(locked).repository_locked("acc-1")
    sql = locked.calls[0][0]
    assert "repository_locked" in sql and "reopened_at IS NULL" in sql
    assert not await MemberChangeRequests(_DB([])).repository_locked("acc-1")

    with pytest.raises(Exception, match="Account not found"):
        await MemberChangeRequests(_DB([])).set_repository_lock("nope", True)
