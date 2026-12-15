"""
Club news: rich-text sanitizer, permissions, scheduling claims, RSVP
capacity, event reminder claims, push cap / urgent override, media variants.

The RSVP race test runs against a real Postgres when CLUB_NEWS_TEST_PG_DSN
points at a scratch database (it creates and drops its own tables);
otherwise it is skipped.
"""
import asyncio
import io
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.notification_center import news as N
from src.modules.notification_center.news import ClubNewsService
from src.modules.notification_center.rich_text import (
    MAX_TEXT_CHARS,
    RichTextError,
    doc_from_plain_text,
    doc_to_plain_text,
    safe_href,
    sanitize_doc,
)

pytestmark = pytest.mark.asyncio

ADMIN = {"sub": "550e8400-e29b-41d4-a716-446655440001", "account_type": "admin"}
STAFF = {"sub": "550e8400-e29b-41d4-a716-446655440002", "account_type": "staff"}
GOLFER = {"sub": "550e8400-e29b-41d4-a716-446655440003", "account_type": "golfer"}
DEV = {"sub": "550e8400-e29b-41d4-a716-446655440004", "account_type": "dev"}
NEWS_ID = "550e8400-e29b-41d4-a716-446655440777"
PUBLISH = "src.modules.notification_center.news.notification_service.publish_user_notification"


def _doc(*blocks):
    return {"type": "doc", "content": list(blocks)}


def _p(*inline):
    return {"type": "paragraph", "content": list(inline)}


def _t(text, *marks):
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return node


def _link(href):
    return {"type": "link", "attrs": {"href": href, "target": "_blank", "onclick": "alert(1)"}}


def _row(**over):
    base = {
        "id": NEWS_ID,
        "title": "Course open",
        "summary": "Back nine reopened",
        "post_type": "announcement",
        "status": "draft",
        "is_urgent": False,
        "is_pinned": False,
        "gallery": [],
        "show_attendees": True,
        "capacity": None,
        "expires_at": None,
        "event_start": None,
        "event_cancelled_at": None,
    }
    base.update(over)
    return base


# ================================================================ sanitizer


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        " javascript:alert(1)",
        "java\tscript:alert(1)",
        "java\nscript:alert(1)",
        "​javascript:alert(1)",
        "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
        "vbscript:msgbox(1)",
        "file:///etc/passwd",
        "//evil.example/x",
        "/relative/path",
        "evil.example",
        "https://",
        "http:\\\\evil.example",
        'https://ok.example/"onmouseover="alert(1)',
        "https://ok.example/<script>",
        "mailto:",
        "mailto:not-an-address",
        "&#106;avascript:alert(1)",
        "https://" + "a" * 2100 + ".example",
        None,
        42,
    ],
)
async def test_safe_href_rejects_dangerous_urls(href):
    assert safe_href(href) is None


@pytest.mark.parametrize(
    "href",
    ["https://tybgolf.example/news?x=1#y", "http://example.com", "mailto:pro.shop@tybgolf.example", "HTTPS://Example.com/A"],
)
async def test_safe_href_accepts_http_https_mailto(href):
    assert safe_href(href) == href


async def test_sanitize_strips_disallowed_nodes_marks_and_attrs():
    dirty = _doc(
        {"type": "heading", "attrs": {"level": 1, "id": "x", "style": "color:red"}, "content": [_t("Big")]},
        {"type": "heading", "attrs": {"level": 5}, "content": [_t("Small")]},
        _p(
            _t("bold", {"type": "bold", "attrs": {"class": "x"}}),
            _t("under", {"type": "underline"}, {"type": "italic"}),
            _t("code", {"type": "code"}),
            _t("evil", _link("javascript:alert(1)")),
            _t("good", _link("https://ok.example")),
            {"type": "image", "attrs": {"src": "https://x/y.png", "onerror": "alert(1)"}},
            {"type": "hardBreak"},
            {"type": "mention", "attrs": {"id": "1"}},
        ),
        {"type": "codeBlock", "content": [_t("rm -rf /")]},
        {"type": "html", "content": "<script>alert(1)</script>"},
        {"type": "iframe", "attrs": {"src": "https://evil.example"}},
        {"type": "table", "content": [{"type": "tableRow"}]},
        {"type": "horizontalRule"},
        {"type": "blockquote", "attrs": {"onclick": "x"}, "content": [_p(_t("quote"))]},
        {
            "type": "bulletList",
            "content": [
                {"type": "listItem", "content": [_p(_t("one")), {"type": "orderedList", "content": [{"type": "listItem", "content": [_p(_t("nested"))]}]}]},
                {"type": "paragraph", "content": [_t("not an item")]},
            ],
        },
        {"type": "orderedList", "attrs": {"start": 3, "type": "a"}, "content": [{"type": "listItem", "content": [_p(_t("three"))]}]},
    )
    clean = sanitize_doc(dirty)
    assert clean["content"][0] == {"type": "heading", "attrs": {"level": 2}, "content": [_t("Big")]}
    assert clean["content"][1]["attrs"] == {"level": 3}
    para = clean["content"][2]["content"]
    assert para == [
        _t("bold", {"type": "bold"}),
        _t("under", {"type": "italic"}),
        _t("code"),
        _t("evil"),  # link removed, text kept
        _t("good", {"type": "link", "attrs": {"href": "https://ok.example"}}),
    ]  # image / mention dropped, trailing hardBreak trimmed
    types = [b["type"] for b in clean["content"]]
    assert types == ["heading", "heading", "paragraph", "blockquote", "bulletList", "orderedList"]
    assert clean["content"][3] == {"type": "blockquote", "content": [_p(_t("quote"))]}
    bullet = clean["content"][4]
    assert len(bullet["content"]) == 1
    assert bullet["content"][0]["content"][1]["type"] == "orderedList"
    assert clean["content"][5]["attrs"] == {"start": 3}
    blob = repr(clean)
    for bad in ("javascript", "onclick", "onerror", "script", "style", "target", "iframe", "class"):
        assert bad not in blob


async def test_sanitize_text_cannot_carry_html_semantics():
    clean = sanitize_doc(_doc(_p(_t("<img src=x onerror=alert(1)>\x00‮"))))
    # Text stays text (renderers never interpret it as markup); controls go.
    assert clean["content"][0]["content"][0]["text"] == "<img src=x onerror=alert(1)>"


async def test_sanitize_rejects_non_docs_and_oversize():
    with pytest.raises(RichTextError):
        sanitize_doc("<p>hi</p>")
    with pytest.raises(RichTextError):
        sanitize_doc({"type": "paragraph"})
    with pytest.raises(RichTextError):
        sanitize_doc(_doc(_p(_t("x" * (MAX_TEXT_CHARS + 1)))))
    deep = _p(_t("x"))
    for _ in range(20):
        deep = {"type": "bulletList", "content": [{"type": "listItem", "content": [deep]}]}
    with pytest.raises(RichTextError):
        sanitize_doc(_doc(deep))
    # Nested blockquotes aren't allowed at all: the inner one is dropped.
    nested = {"type": "blockquote", "content": [{"type": "blockquote", "content": [_p(_t("x"))]}]}
    assert sanitize_doc(_doc(nested, _p(_t("y")))) == _doc(_p(_t("y")))
    assert sanitize_doc(None) is None
    assert sanitize_doc(_doc({"type": "paragraph"}, {"type": "image"})) is None


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan"), 1e999, "1e999", "nan", [], {}])
async def test_sanitize_tolerates_non_finite_numeric_attrs(bad):
    items = [{"type": "listItem", "content": [_p(_t("a"))]}]
    clean = sanitize_doc(
        _doc(
            {"type": "heading", "attrs": {"level": bad}, "content": [_t("T")]},
            {"type": "orderedList", "attrs": {"start": bad}, "content": items},
        )
    )
    assert clean["content"][0]["attrs"]["level"] in (2, 3)
    start = (clean["content"][1].get("attrs") or {}).get("start", 1)
    assert isinstance(start, int) and 1 <= start <= 10_000
    # Plain-text rendering of an unsanitized stored doc doesn't crash either.
    doc_to_plain_text(_doc({"type": "orderedList", "attrs": {"start": bad}, "content": items}))


async def test_plain_text_round_trip():
    doc = doc_from_plain_text("First line\nsecond\n\nNew para")
    assert doc["content"][0]["content"][1] == {"type": "hardBreak"}
    text = doc_to_plain_text(
        _doc(
            {"type": "heading", "attrs": {"level": 2}, "content": [_t("Title")]},
            {"type": "bulletList", "content": [{"type": "listItem", "content": [_p(_t("a"))]}, {"type": "listItem", "content": [_p(_t("b"))]}]},
            {"type": "orderedList", "content": [{"type": "listItem", "content": [_p(_t("x"))]}]},
        )
    )
    assert text == "Title\n\n• a\n• b\n\n1. x"


async def test_create_sanitizes_body_on_write(mock_db):
    service = ClubNewsService(mock_db)
    mock_db.commit = AsyncMock(return_value={"id": NEWS_ID})
    service.get_row = AsyncMock(return_value=_row())
    await service.create_news(
        {"title": "T", "body_doc": _doc(_p(_t("hi", _link("javascript:alert(1)"))), {"type": "iframe"})}, STAFF
    )
    sql, params = mock_db.commit.call_args.args
    cols = sql[sql.index("(") + 1: sql.index(")")].split(", ")
    values = dict(zip(cols, params))
    assert values["body_doc"] == _doc(_p(_t("hi")))
    assert values["body"] == "hi"
    assert values["created_by"] == STAFF["sub"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "T", "cta": {"type": "external_url", "label": "Go", "url": "javascript:alert(1)"}},
        {"title": "T", "cta": {"type": "external_url", "url": "mailto:a@b.c"}},
        {"title": "T", "cta": {"type": "run_script"}},
        {"title": "T", "image_url": "javascript:alert(1)"},
        {"title": "T", "gallery": [{"url": "data:image/png;base64,AAA"}]},
        {"title": "T", "gallery": [{"url": f"https://cdn.example/{i}.jpg"} for i in range(11)]},
        {"title": "T", "post_type": "poll"},
        {"title": "T", "capacity": -1},
        {"title": "T", "event_start": "2026-10-20T10:00:00+01:00", "event_end": "2026-10-20T09:00:00+01:00"},
        {"title": ""},
    ],
)
async def test_create_rejects_bad_fields(mock_db, payload):
    with pytest.raises(HTTPException) as exc:
        await ClubNewsService(mock_db).clean_payload(payload, current=None, user=STAFF)
    assert exc.value.status_code == 400


async def test_tournament_post_defaults_register_cta(mock_db):
    mock_db.select = AsyncMock(return_value=[{"id": "t"}])
    tid = str(uuid.uuid4())
    out = await ClubNewsService(mock_db).clean_payload(
        {"title": "Club champs", "post_type": "tournament", "tournament_id": tid}, current=None, user=STAFF
    )
    assert out["cta"] == {"type": "open_tournament", "label": "Register", "tournament_id": tid}


async def test_csv_export_neutralises_formulas():
    csv_text = ClubNewsService.attendees_csv(
        [{"first_name": "=HYPERLINK(\"http://evil\")", "last_name": "+1", "email": "a@b.c", "phone": "-2", "rsvp_at": None}]
    )
    assert "'=HYPERLINK" in csv_text and "'+1" in csv_text and "'-2" in csv_text


# ============================================================== permissions


async def test_staff_cannot_publish_now(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row())
    with pytest.raises(HTTPException) as exc:
        await service.publish_now(NEWS_ID, STAFF)
    assert exc.value.status_code == 403
    mock_db.commit.assert_not_called()


async def test_staff_cannot_mark_urgent_admin_can(mock_db):
    service = ClubNewsService(mock_db)
    with pytest.raises(HTTPException) as exc:
        await service.clean_payload({"is_urgent": True}, current=_row(), user=STAFF)
    assert exc.value.status_code == 403
    assert (await service.clean_payload({"is_urgent": True}, current=_row(), user=ADMIN))["is_urgent"] is True
    # Staff re-saving an urgent post unchanged is fine.
    assert (await service.clean_payload({"is_urgent": True}, current=_row(is_urgent=True), user=STAFF))["is_urgent"] is True


async def test_staff_schedule_needs_approval_admin_schedule_does_not(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row())
    service._update_columns = AsyncMock(return_value={"id": NEWS_ID})
    when = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

    await service.schedule(NEWS_ID, {"publish_at": when}, STAFF)
    assert service._update_columns.call_args.args[1]["status"] == "pending_approval"
    await service.schedule(NEWS_ID, {"publish_at": when}, ADMIN)
    assert service._update_columns.call_args.args[1]["status"] == "scheduled"

    with pytest.raises(HTTPException) as exc:
        await service.schedule(NEWS_ID, {"publish_at": "2020-01-01T00:00:00Z"}, ADMIN)
    assert exc.value.status_code == 400


async def test_only_admin_approves_and_only_pending(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(status="pending_approval", publish_at=datetime.now(timezone.utc) + timedelta(hours=3)))
    with pytest.raises(HTTPException) as exc:
        await service.approve(NEWS_ID, STAFF)
    assert exc.value.status_code == 403
    mock_db.commit = AsyncMock(return_value=None)  # not pending any more
    with pytest.raises(HTTPException) as exc:
        await service.approve(NEWS_ID, ADMIN)
    assert exc.value.status_code == 409
    sql = mock_db.commit.call_args.args[0]
    assert "status = 'pending_approval'" in sql


async def test_staff_edit_of_approved_schedule_needs_reapproval(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(status="scheduled"))
    service._update_columns = AsyncMock(return_value=_row(status="pending_approval"))
    await service.update_news(NEWS_ID, {"title": "Edited"}, STAFF)
    values = service._update_columns.call_args.args[1]
    assert values["status"] == "pending_approval" and values["approved_by"] is None
    await service.update_news(NEWS_ID, {"title": "Edited"}, ADMIN)
    assert "status" not in service._update_columns.call_args.args[1]


async def test_staff_cannot_delete_or_unpublish_published(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(status="published"))
    with pytest.raises(HTTPException) as exc:
        await service.delete_news(NEWS_ID, STAFF)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await service.unpublish(NEWS_ID, STAFF)
    assert exc.value.status_code == 403
    await service.delete_news(NEWS_ID, ADMIN)


async def test_players_dont_see_drafts_or_expired(mock_db):
    service = ClubNewsService(mock_db)
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    for row in (_row(status="draft"), _row(status="scheduled"), _row(status="published", expires_at=past)):
        service.get_row = AsyncMock(return_value=row)
        with pytest.raises(HTTPException) as exc:
            await service.get_news(NEWS_ID, GOLFER)
        assert exc.value.status_code == 404
    service.get_row = AsyncMock(return_value=_row(status="published", expires_at=past))
    assert (await service.get_news(NEWS_ID, STAFF))["display_status"] == "expired"


async def test_player_feed_filters_visible_only(mock_db):
    mock_db.select = AsyncMock(side_effect=[[], [{"total": 0}]])
    await ClubNewsService(mock_db).list_news(1, 20, staff_view=False, viewer_id=GOLFER["sub"])
    sql = mock_db.select.call_args_list[0].args[0]
    assert "n.status = 'published'" in sql and "expires_at > CURRENT_TIMESTAMP" in sql
    assert "ORDER BY n.is_pinned DESC" in sql


async def test_route_permissions():
    from src.modules.notification_center import router as R

    req = Mock()
    req.state.current_user = GOLFER
    with pytest.raises(HTTPException) as exc:
        await R.create_club_news(req, db=AsyncMock())
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await R.club_news_event_attendees(NEWS_ID, req, format=None, db=AsyncMock())
    assert exc.value.status_code == 403
    staff_req = Mock()
    staff_req.state.current_user = STAFF
    with pytest.raises(HTTPException) as exc:
        await R.rsvp_club_news_event(NEWS_ID, staff_req, db=AsyncMock())
    assert exc.value.status_code == 403


async def test_fixed_club_news_paths_before_detail():
    from src.modules.notification_center.router import club_news

    paths = [r.path for r in club_news.routes]
    detail = paths.index("/{news_id}/")
    assert paths.index("/urgent/") < detail and paths.index("/media/") < detail


# =============================================================== scheduling


async def test_publish_due_claims_with_skip_locked_and_announces_each_once(mock_db):
    service = ClubNewsService(mock_db)
    due = [_row(id=str(uuid.uuid4()), status="published"), _row(id=str(uuid.uuid4()), status="published")]
    mock_db.commit = AsyncMock(return_value=due)
    service.start_announcement = AsyncMock(return_value=10)
    assert await service.publish_due() == 2
    sql = mock_db.commit.call_args.args[0]
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert sql.count("status = 'scheduled'") == 2  # re-checked on the claimed row
    assert service.start_announcement.await_count == 2


async def test_publish_due_nothing_due(mock_db):
    service = ClubNewsService(mock_db)
    mock_db.commit = AsyncMock(return_value=None)
    service.start_announcement = AsyncMock()
    assert await service.publish_due() == 0
    service.start_announcement.assert_not_called()


async def test_announcement_claimed_once(mock_db):
    service = ClubNewsService(mock_db)
    service.announce = AsyncMock(return_value=3)
    mock_db.select = AsyncMock(return_value=[{"total": 3}])
    mock_db.commit = AsyncMock(return_value={"id": NEWS_ID})
    assert await service.start_announcement(_row(), True, background=False) == 3
    mock_db.commit = AsyncMock(return_value=None)  # push_sent_at already set
    assert await service.start_announcement(_row(), True, background=False) == 0
    assert service.announce.await_count == 1


async def test_publish_now_validates_and_dispatches_in_background(mock_db):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(post_type="event"))
    with pytest.raises(HTTPException) as exc:  # event without a start time
        await service.publish_now(NEWS_ID, ADMIN)
    assert exc.value.status_code == 400

    started, release = asyncio.Event(), asyncio.Event()

    async def slow(news, send_push):
        started.set()
        await release.wait()
        return 1

    service.get_row = AsyncMock(return_value=_row())
    service.announce = slow
    mock_db.select = AsyncMock(return_value=[{"total": 5}])
    mock_db.commit = AsyncMock(side_effect=[_row(status="published"), {"id": NEWS_ID}])
    result = await service.publish_now(NEWS_ID, ADMIN)
    assert result["recipients"] == 5
    await asyncio.wait_for(started.wait(), 1)
    release.set()
    await asyncio.sleep(0)


# ============================================================ push cap / urgent


def _announce_db(mock_db, accounts, opted_out, cap_granted):
    async def select(sql, params=None):
        if "FROM notification_preferences" in sql:
            return [{"account_id": a} for a in opted_out]
        if "FROM notification_templates" in sql:
            return []
        return [{"id": a, "first_name": "G"} for a in accounts]

    mock_db.select = AsyncMock(side_effect=select)
    mock_db.commit = AsyncMock(return_value=[{"account_id": a} for a in cap_granted])


async def test_announce_inbox_for_all_push_respects_optout_and_cap(mock_db):
    a, b, c = (str(uuid.uuid4()) for _ in range(3))
    _announce_db(mock_db, [a, b, c], opted_out=[b], cap_granted=[a])  # c pushed < 4h ago
    with patch(PUBLISH, new_callable=AsyncMock) as publish:
        assert await ClubNewsService(mock_db).announce(_row(), send_push=True) == 3
    calls = {c_.kwargs["user_id"]: c_.kwargs for c_ in publish.call_args_list}
    assert set(calls) == {a, b, c}
    assert all(k["force_in_app"] is True and k["force_push"] is False for k in calls.values())
    assert calls[a]["send_push"] is True
    assert calls[b]["send_push"] is False  # opted out
    assert calls[c]["send_push"] is False  # capped
    cap_sql, cap_params = mock_db.commit.call_args.args
    assert "club_news_push_caps" in cap_sql and "make_interval(hours => $3)" in cap_sql
    assert set(cap_params[0]) == {a, c} and cap_params[2] == N.PUSH_CAP_HOURS


async def test_urgent_pushes_everyone_ignoring_optout_and_cap(mock_db):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    _announce_db(mock_db, [a, b], opted_out=[b], cap_granted=[])
    with patch(PUBLISH, new_callable=AsyncMock) as publish:
        await ClubNewsService(mock_db).announce(_row(is_urgent=True, post_type="course_update"), send_push=True)
    for call in publish.call_args_list:
        assert call.kwargs["send_push"] is True
        assert call.kwargs["force_push"] is True
        assert call.kwargs["title"].startswith("Urgent:")
    mock_db.commit.assert_not_called()  # the cap isn't consulted


async def test_silent_publish_sends_inbox_only(mock_db):
    a = str(uuid.uuid4())
    _announce_db(mock_db, [a], opted_out=[], cap_granted=[a])
    with patch(PUBLISH, new_callable=AsyncMock) as publish:
        await ClubNewsService(mock_db).announce(_row(), send_push=False)
    assert publish.call_args.kwargs["send_push"] is False
    assert publish.call_args.kwargs["force_in_app"] is True
    mock_db.commit.assert_not_called()


async def test_force_flags_override_preferences_in_publish_user_notification():
    from src.services.notification import NotificationService

    svc = NotificationService.__new__(NotificationService)
    svc.db = AsyncMock()
    svc.redis_pubsub = AsyncMock()
    svc._save_notification_to_db = AsyncMock(return_value={"id": "n1"})
    svc._record_delivery = AsyncMock()
    off = {"notification_push_enabled": False, "notification_in_app_enabled": False}
    with patch("src.services.notification.settings_service.get_user_notification_settings", new_callable=AsyncMock, return_value=off), \
         patch("src.modules.notification_center.prefs.category_preference", new_callable=AsyncMock, return_value={"push": False, "in_app": False}), \
         patch("src.services.notification.push_service.send_user_push", new_callable=AsyncMock, return_value={}) as push:
        # Defaults: gating applies, nothing goes out.
        await svc.publish_user_notification(user_id=GOLFER["sub"], notification_type="club_news", title="t", message="m", use_redis=False)
        push.assert_not_called()
        svc._save_notification_to_db.assert_not_called()
        # Forced: inbox + push regardless of the golfer's switches.
        await svc.publish_user_notification(
            user_id=GOLFER["sub"], notification_type="club_news", title="t", message="m",
            use_redis=False, force_in_app=True, force_push=True,
        )
        push.assert_awaited_once()
        svc._save_notification_to_db.assert_awaited_once()


# ===================================================================== RSVP


def _tx(mock_db):
    @asynccontextmanager
    async def transaction():
        yield None

    mock_db.transaction = transaction


async def test_rsvp_rejects_when_full(mock_db):
    _tx(mock_db)
    service = ClubNewsService(mock_db)
    future = datetime.now(timezone.utc) + timedelta(days=2)
    service.get_row = AsyncMock(return_value=_row(post_type="event", status="published", event_start=future, capacity=2))

    async def select(sql, params=None):
        if "SELECT 1 AS going" in sql:
            return []
        if "COUNT(*)" in sql:
            return [{"total": 2}]
        return []

    mock_db.select = AsyncMock(side_effect=select)
    with pytest.raises(HTTPException) as exc:
        await service.rsvp(NEWS_ID, GOLFER["sub"])
    assert exc.value.status_code == 409
    mock_db.commit.assert_not_called()
    service.get_row.assert_any_await(NEWS_ID, lock=True)


@pytest.mark.parametrize(
    "over, code",
    [
        ({"post_type": "announcement"}, 400),
        ({"status": "draft"}, 404),
        ({"event_cancelled_at": datetime.now(timezone.utc)}, 409),
        ({"event_start": datetime.now(timezone.utc) - timedelta(minutes=5)}, 409),
    ],
)
async def test_rsvp_rejects_closed_events(mock_db, over, code):
    _tx(mock_db)
    service = ClubNewsService(mock_db)
    base = dict(post_type="event", status="published", event_start=datetime.now(timezone.utc) + timedelta(days=1))
    service.get_row = AsyncMock(return_value=_row(**{**base, **over}))
    with pytest.raises(HTTPException) as exc:
        await service.rsvp(NEWS_ID, GOLFER["sub"])
    assert exc.value.status_code == code


async def test_rsvp_already_going_is_idempotent(mock_db):
    _tx(mock_db)
    service = ClubNewsService(mock_db)
    future = datetime.now(timezone.utc) + timedelta(days=2)
    service.get_row = AsyncMock(return_value=_row(post_type="event", status="published", event_start=future, capacity=1))

    async def select(sql, params=None):
        if "SELECT 1 AS going" in sql:
            return [{"going": 1}]
        if "COUNT(*)" in sql:
            return [{"total": 1}]
        return [{"first_name": "Ada", "profile_image_url": None}]

    mock_db.select = AsyncMock(side_effect=select)
    summary = await service.rsvp(NEWS_ID, GOLFER["sub"])
    assert summary["is_going"] is True and summary["is_full"] is True and summary["spots_left"] == 0
    mock_db.commit.assert_not_called()


async def test_rsvp_summary_hides_attendees_when_event_says_so(mock_db):
    service = ClubNewsService(mock_db)
    future = datetime.now(timezone.utc) + timedelta(days=2)
    service.get_row = AsyncMock(return_value=_row(post_type="event", status="published", event_start=future, show_attendees=False))
    mock_db.select = AsyncMock(return_value=[{"total": 4}])
    detail = await service.get_news(NEWS_ID, GOLFER)
    assert "attendees" not in detail["rsvp"] and detail["rsvp"]["going_count"] == 4


async def test_event_time_change_notifies_going(mock_db):
    service = ClubNewsService(mock_db)
    old = datetime(2026, 10, 20, 9, 0, tzinfo=timezone.utc)
    current = _row(post_type="event", status="published", event_start=old, location="Clubhouse")
    service.get_row = AsyncMock(return_value=current)
    service._update_columns = AsyncMock(return_value={**current, "event_start": old + timedelta(hours=2)})
    service._notify_going = AsyncMock(return_value=1)
    service._spawn = Mock(side_effect=lambda coro, label: coro.close())
    moved = {**current, "event_start": old + timedelta(hours=2)}
    service.claim_event_update_notice = AsyncMock(return_value=moved)
    await service.update_news(NEWS_ID, {"event_start": (old + timedelta(hours=2)).isoformat()}, ADMIN)
    service._notify_going.assert_called_once()
    assert service._notify_going.call_args.args[1] == "updated"

    service._notify_going.reset_mock()
    service.claim_event_update_notice.reset_mock()
    service._update_columns = AsyncMock(return_value=current)
    await service.update_news(NEWS_ID, {"title": "Just a typo fix"}, ADMIN)
    service._notify_going.assert_not_called()
    service.claim_event_update_notice.assert_not_called()


async def test_repeated_event_edits_within_window_do_not_push_again(mock_db):
    service = ClubNewsService(mock_db)
    old = datetime(2026, 10, 20, 9, 0, tzinfo=timezone.utc)
    current = _row(post_type="event", status="published", event_start=old, location="Clubhouse")
    service.get_row = AsyncMock(return_value=current)
    service._update_columns = AsyncMock(return_value={**current, "location": "Range"})
    service._notify_going = AsyncMock(return_value=1)
    service._spawn = Mock(side_effect=lambda coro, label: coro.close())
    # Debounce claim refused (a notice went out < 10 min ago): no push now.
    mock_db.commit = AsyncMock(return_value=None)
    await service.update_news(NEWS_ID, {"location": "Range"}, ADMIN)
    service._spawn.assert_not_called()
    claim_sql, claim_params = mock_db.commit.call_args_list[0].args
    assert "event_update_notified_at <= CURRENT_TIMESTAMP - make_interval(secs => $2)" in claim_sql
    assert claim_params[1] == 600
    # ...and the post is flagged so the worker sends the final details later.
    assert "event_update_pending = true" in mock_db.commit.call_args_list[1].args[0]


async def test_pending_event_updates_sent_by_worker_after_window(mock_db):
    service = ClubNewsService(mock_db)
    row = _row(post_type="event", status="published", location="Range")
    mock_db.commit = AsyncMock(return_value=[row])
    service._notify_going = AsyncMock(return_value=3)
    assert await service.send_pending_event_updates() == 3
    sql, params = mock_db.commit.call_args.args
    assert "event_update_pending = true" in sql and "FOR UPDATE SKIP LOCKED" in sql
    assert "event_update_pending = false" in sql and params[0] == 600
    service._notify_going.assert_awaited_once_with(row, "updated")


@pytest.mark.parametrize("who", [STAFF, DEV])
async def test_staff_cannot_edit_published_post(mock_db, who):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(status="published"))
    service._update_columns = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await service.update_news(NEWS_ID, {"title": "Edited"}, who)
    assert exc.value.status_code == 403
    service._update_columns.assert_not_called()


@pytest.mark.parametrize("status", ["draft", "pending_approval"])
async def test_staff_and_dev_can_still_edit_unpublished(mock_db, status):
    service = ClubNewsService(mock_db)
    service.get_row = AsyncMock(return_value=_row(status=status))
    service._update_columns = AsyncMock(return_value=_row(status=status))
    for who in (STAFF, DEV):
        await service.update_news(NEWS_ID, {"title": "Edited"}, who)
    assert service._update_columns.await_count == 2


async def test_is_staff_includes_dev():
    assert N.is_staff(DEV) and N.is_staff(STAFF) and N.is_staff(ADMIN)
    assert not N.is_staff(GOLFER) and not N.is_staff({"account_type": "starter"})


async def test_attendee_preview_hides_deactivated_and_deletion_pending(mock_db):
    service = ClubNewsService(mock_db)
    row = _row(post_type="event", status="published")
    mock_db.select = AsyncMock(return_value=[{"total": 0}])
    await service.rsvp_summary(row, None, include_attendees=True)
    preview_sql = mock_db.select.call_args_list[-1].args[0]
    assert "a.is_active = true" in preview_sql and "a.deletion_requested_at IS NULL" in preview_sql


async def test_cancel_event_notifies_going_with_forced_delivery(mock_db):
    service = ClubNewsService(mock_db)
    cancelled = _row(post_type="event", status="published", event_cancelled_at=datetime.now(timezone.utc), event_cancel_reason="Rain")
    mock_db.commit = AsyncMock(return_value=cancelled)
    service.get_row = AsyncMock(return_value=cancelled)
    mock_db.select = AsyncMock(return_value=[{"account_id": GOLFER["sub"], "first_name": "Ada"}])
    spawned = []
    service._spawn = Mock(side_effect=lambda coro, label: spawned.append(coro))
    await service.cancel_event(NEWS_ID, {"reason": "Rain"}, STAFF)
    with patch(PUBLISH, new_callable=AsyncMock) as publish:
        await spawned[0]
    kwargs = publish.call_args.kwargs
    assert kwargs["notification_type"] == "club_news_event_cancelled"
    assert kwargs["force_push"] is True and "Rain" in kwargs["message"]


# ================================================================ reminders


async def test_reminder_claim_is_insert_once(mock_db):
    mock_db.commit = AsyncMock(return_value=None)
    await ClubNewsService(mock_db).claim_event_reminders("24h")
    sql, params = mock_db.commit.call_args.args
    assert "INSERT INTO club_news_event_reminders" in sql and "ON CONFLICT DO NOTHING" in sql
    assert "event_cancelled_at IS NULL" in sql and "r.created_at <= n.event_start" in sql
    assert params[0] == "24h" and params[1] == 24 * 3600 and params[2] == 4 * 3600


async def test_send_event_reminders_only_for_claimed(mock_db):
    service = ClubNewsService(mock_db)
    start = datetime(2026, 10, 20, 9, 0, tzinfo=timezone.utc)
    claimed = {"24h": [{"news_id": NEWS_ID, "account_id": GOLFER["sub"], "kind": "24h", "event_start": start}], "2h": []}
    service.claim_event_reminders = AsyncMock(side_effect=lambda kind: claimed[kind])
    service.get_row = AsyncMock(return_value=_row(post_type="event", title="Quiz night", location="Clubhouse"))
    with patch(PUBLISH, new_callable=AsyncMock) as publish:
        assert await service.send_event_reminders() == 1
    kwargs = publish.call_args.kwargs
    assert kwargs["notification_type"] == "club_news_event_reminder"
    assert kwargs["title"] == "Tomorrow: Quiz night" and "Clubhouse" in kwargs["message"]
    assert kwargs["idempotency_key"].endswith(start.isoformat())


# ==================================================================== media


async def test_build_variants_resizes_strips_and_flattens():
    from PIL import Image

    from src.modules.notification_center.images import ImageProcessingError, build_variants

    src = Image.new("RGBA", (3200, 1600), (0, 128, 0, 128))
    buf = io.BytesIO()
    src.save(buf, format="PNG")
    large, small = build_variants(buf.getvalue())
    assert (large["width"], large["height"]) == (1600, 800)
    assert (small["width"], small["height"]) == (600, 300)
    assert Image.open(io.BytesIO(large["bytes"])).format == "JPEG"

    tiny = io.BytesIO()
    Image.new("RGB", (400, 300)).save(tiny, format="JPEG")
    assert [v["width"] for v in build_variants(tiny.getvalue())] == [400, 400]  # never upscaled

    with pytest.raises(ImageProcessingError):
        build_variants(b"\xff\xd8\xff" + b"not really a jpeg")


async def test_media_upload_route_stores_two_variants(mock_db):
    from PIL import Image
    from starlette.datastructures import UploadFile

    from src.modules.notification_center import router as R

    buf = io.BytesIO()
    Image.new("RGB", (2000, 1000)).save(buf, format="JPEG")
    buf.seek(0)
    req = Mock()
    req.state.current_user = STAFF
    with patch.object(R, "media_service") as media:
        media.save_upload = AsyncMock(side_effect=[{"file_url": "https://cdn/l.jpg"}, {"file_url": "https://cdn/s.jpg"}])
        result = await R.upload_club_news_media(req, file=UploadFile(file=buf, filename="photo.jpg"), db=mock_db)
    body = result.body if hasattr(result, "body") else None
    assert media.save_upload.await_count == 2
    assert b"https://cdn/l.jpg" in body and b"https://cdn/s.jpg" in body and b"1600" in body

    golfer = Mock()
    golfer.state.current_user = GOLFER
    with pytest.raises(HTTPException) as exc:
        await R.upload_club_news_media(golfer, file=UploadFile(file=io.BytesIO(b"x"), filename="a.jpg"), db=mock_db)
    assert exc.value.status_code == 403


# ===================================================== real-Postgres races

PG_DSN = os.environ.get("CLUB_NEWS_TEST_PG_DSN")

RACE_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (id uuid PRIMARY KEY, first_name text, last_name text, email text,
    phone_number text, profile_image_url text, is_active boolean DEFAULT true, is_guest boolean DEFAULT false,
    deletion_requested_at timestamptz,
    account_type text DEFAULT 'golfer');
CREATE TABLE IF NOT EXISTS tournaments (id uuid PRIMARY KEY, name text);
CREATE TABLE IF NOT EXISTS club_news (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), title text, summary text,
    body text, body_doc jsonb, post_type text DEFAULT 'announcement', image_url text, image_thumb_url text,
    gallery jsonb DEFAULT '[]', cta jsonb, category text, is_pinned boolean DEFAULT false, is_urgent boolean DEFAULT false,
    status text DEFAULT 'draft', publish_at timestamptz, published_at timestamptz, expires_at timestamptz,
    tournament_id uuid, valid_until timestamptz, event_start timestamptz, event_end timestamptz, location text,
    capacity int, show_attendees boolean DEFAULT true, event_cancelled_at timestamptz, event_cancel_reason text,
    push_sent_at timestamptz, event_update_notified_at timestamptz, event_update_pending boolean NOT NULL DEFAULT false,
    approved_at timestamptz, approved_by uuid, updated_by uuid, created_by uuid,
    created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now());
CREATE TABLE IF NOT EXISTS club_news_rsvps (id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    news_id uuid REFERENCES club_news(id) ON DELETE CASCADE, account_id uuid REFERENCES accounts(id),
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (news_id, account_id));
CREATE TABLE IF NOT EXISTS club_news_event_reminders (news_id uuid, account_id uuid, kind varchar(10),
    event_start timestamptz, sent_at timestamptz DEFAULT now(), PRIMARY KEY (news_id, account_id, kind, event_start));
CREATE TABLE IF NOT EXISTS club_news_push_caps (account_id uuid PRIMARY KEY, last_push_at timestamptz NOT NULL, last_news_id uuid);
"""


@pytest.fixture
async def real_db():
    if not PG_DSN:
        pytest.skip("set CLUB_NEWS_TEST_PG_DSN to run the Postgres race tests")
    from src.core.database import Database

    db = Database(database_url=PG_DSN)
    await db.initialize(retries=1, delay=1)
    async with db.pool.acquire() as conn:
        await conn.execute("DROP TABLE IF EXISTS club_news_push_caps, club_news_event_reminders, club_news_rsvps, club_news, tournaments, accounts CASCADE")
        await conn.execute(RACE_SCHEMA)
    db.pool._maxsize = max(db.pool._maxsize, 25)
    yield db
    await db.close()


async def test_rsvp_capacity_holds_under_concurrency(real_db):
    golfers = [str(uuid.uuid4()) for _ in range(12)]
    for g in golfers:
        await real_db.commit("INSERT INTO accounts (id, first_name) VALUES ($1, 'G')", (g,))
    row = await real_db.commit(
        "INSERT INTO club_news (title, post_type, status, capacity, event_start, published_at) "
        "VALUES ('Quiz', 'event', 'published', 3, now() + interval '2 days', now()) RETURNING id",
    )
    news_id = str(row["id"])

    async def attempt(g):
        try:
            await ClubNewsService(real_db).rsvp(news_id, g)
            return "ok"
        except HTTPException as e:
            return e.status_code

    results = await asyncio.gather(*(attempt(g) for g in golfers))
    assert results.count("ok") == 3
    assert results.count(409) == 9
    total = await real_db.select("SELECT COUNT(*) AS n FROM club_news_rsvps WHERE news_id = $1", (uuid.UUID(news_id),))
    assert total[0]["n"] == 3


async def test_concurrent_claims_happen_once(real_db):
    g = str(uuid.uuid4())
    await real_db.commit("INSERT INTO accounts (id, first_name) VALUES ($1, 'G')", (g,))
    # Scheduled publish: two workers, one publish.
    await real_db.commit(
        "INSERT INTO club_news (title, status, publish_at) VALUES ('Due', 'scheduled', now() - interval '1 minute')"
    )
    service = ClubNewsService(real_db)
    with patch.object(ClubNewsService, "start_announcement", new_callable=AsyncMock) as announce:
        counts = await asyncio.gather(service.publish_due(), ClubNewsService(real_db).publish_due())
    assert sorted(counts) == [0, 1] and announce.await_count == 1

    # Event reminder: claimed once across concurrent workers.
    row = await real_db.commit(
        "INSERT INTO club_news (title, post_type, status, event_start) "
        "VALUES ('Soon', 'event', 'published', now() + interval '23 hours') RETURNING id"
    )
    await real_db.commit(
        "INSERT INTO club_news_rsvps (news_id, account_id, created_at) VALUES ($1, $2, now() - interval '3 days')",
        (row["id"], uuid.UUID(g)),
    )
    claims = await asyncio.gather(*(ClubNewsService(real_db).claim_event_reminders("24h") for _ in range(4)))
    assert sum(len(c) for c in claims) == 1
    assert sum(len(c) for c in [await ClubNewsService(real_db).claim_event_reminders("2h")]) == 0

    # Push cap: second claim within 4h is refused.
    assert await service.claim_push_slots([g], str(row["id"])) == {g}
    assert await service.claim_push_slots([g], str(row["id"])) == set()


async def test_event_update_debounce_claims_once_per_window(real_db):
    row = await real_db.commit(
        "INSERT INTO club_news (title, post_type, status, event_start) "
        "VALUES ('Quiz', 'event', 'published', now() + interval '2 days') RETURNING id"
    )
    news_id = str(row["id"])
    service = ClubNewsService(real_db)
    claims = await asyncio.gather(*(ClubNewsService(real_db).claim_event_update_notice(news_id) for _ in range(5)))
    assert sum(1 for c in claims if c) == 1
    flag = await real_db.select("SELECT event_update_pending FROM club_news WHERE id = $1", (uuid.UUID(news_id),))
    assert flag[0]["event_update_pending"] is True
    with patch.object(ClubNewsService, "_notify_going", new_callable=AsyncMock, return_value=1) as notify:
        # Still inside the window: the worker waits.
        assert await service.send_pending_event_updates() == 0
        await real_db.commit(
            "UPDATE club_news SET event_update_notified_at = now() - interval '11 minutes' WHERE id = $1",
            (uuid.UUID(news_id),),
        )
        assert await service.send_pending_event_updates() == 1
        assert await service.send_pending_event_updates() == 0
    assert notify.await_count == 1


async def test_recipients_query_draft_tournament_targets_registrants_only(mock_db):
    """A post tied to a DRAFT tournament is delivered only to its registrants."""
    service = ClubNewsService(mock_db)
    service.db.select = AsyncMock(return_value=[{"status": "draft"}])
    sql, params = await service._recipients_query({"tournament_id": "t-1"})
    assert sql == N.TOURNAMENT_REGISTRANT_RECIPIENTS_SQL
    assert params == ("t-1",)


async def test_recipients_query_live_tournament_broadcasts_club_wide(mock_db):
    """Once the tournament leaves draft, the post broadcasts to every golfer."""
    service = ClubNewsService(mock_db)
    service.db.select = AsyncMock(return_value=[{"status": "in_progress"}])
    sql, params = await service._recipients_query({"tournament_id": "t-1"})
    assert sql == N.NEWS_RECIPIENTS_SQL and params is None


async def test_recipients_query_no_tournament_broadcasts_club_wide(mock_db):
    """A post with no tournament is a normal club-wide broadcast."""
    service = ClubNewsService(mock_db)
    sql, params = await service._recipients_query({"tournament_id": None})
    assert sql == N.NEWS_RECIPIENTS_SQL and params is None
