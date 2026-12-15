"""
Tests for the notification center: templates, preferences, reminders,
booking nudge eligibility. Club news is covered in test_news.py.
"""
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException

from src.modules.notification_center import templates as T
from src.modules.notification_center.prefs import category_preference
from src.modules.notification_center.service import NotificationCenterService, is_nudge_due

pytestmark = pytest.mark.asyncio

ACCOUNT = "550e8400-e29b-41d4-a716-446655440033"


# ---------------------------------------------------------------- templates


async def test_category_for_type():
    assert T.category_for_type("tee_time_reminder") == "bookings"
    assert T.category_for_type("booking_nudge") == "bookings"
    assert T.category_for_type("round_invitation") == "rounds"
    assert T.category_for_type("tournament_live_score") == "tournaments"
    assert T.category_for_type("club_news") == "club_news"
    assert T.category_for_type("achievement_earned") == "achievements"
    assert T.category_for_type("wallet_debit") == "account"
    # Unknown types fall back to a category the golfer can mute.
    assert T.category_for_type("something_new") == "club_news"
    assert T.category_for_type("something_new") not in T.ALWAYS_DELIVERED_CATEGORIES
    assert T.category_for_type("watch_companion_awareness") == "club_news"
    assert T.category_for_type("general") == "club_news"
    assert T.category_for_type("handicap_request_approved") == "account"
    assert T.category_for_type("handicap_request_rejected") == "account"
    assert T.category_for_type("refund") == "bookings"
    assert T.category_for_type("membership_expiry_reminder") == "account"
    # Staff/ops alerts never land in "club news".
    assert T.category_for_type("paystack_recurring_cancel_issues") == "account"
    assert T.category_for_type("recurring_charge_unmatched") == "account"
    assert T.category_for_type("apple_membership_purchase_rejected") == "account"


async def test_default_booking_nudge_has_six_distinct_tones():
    tones = {v["tone"] for v in T.DEFAULT_TEMPLATES["booking_nudge"]["variants"]}
    assert len(tones) >= 6


async def test_render_fills_placeholders_and_blanks_unknown():
    tpl = {"variants": [{"tone": "friendly", "title": "Hi {{first_name}}", "body": "Book {{day}} {{missing}}"}]}
    out = T.render(tpl, {"first_name": "Ada", "day": "Friday"})
    assert out == {"title": "Hi Ada", "body": "Book Friday", "tone": "friendly"}


async def test_render_falls_back_without_template():
    assert T.render(None, {})["title"] == T.FALLBACK_COPY["title"]
    assert T.render({"variants": []}, {})["body"] == T.FALLBACK_COPY["body"]


async def test_variant_rotation_differs_on_consecutive_days_and_is_stable():
    tpl = T.DEFAULT_TEMPLATES["booking_nudge"]
    day = date(2026, 10, 10)
    a = T.render(tpl, {"first_name": "A"}, seed=ACCOUNT, on=day)
    again = T.render(tpl, {"first_name": "A"}, seed=ACCOUNT, on=day)
    nxt = T.render(tpl, {"first_name": "A"}, seed=ACCOUNT, on=day + timedelta(days=1))
    assert a == again
    assert a["tone"] != nxt["tone"]


async def test_variant_rotation_spreads_recipients():
    day = date(2026, 10, 10)
    picks = {T.pick_variant_index(6, f"acct-{i}", day) for i in range(30)}
    assert len(picks) > 1


async def test_validate_variants():
    with pytest.raises(ValueError):
        T.validate_variants([])
    with pytest.raises(ValueError):
        T.validate_variants([{"tone": "x", "title": "", "body": "b"}])
    assert T.validate_variants([{"title": " T ", "body": " B "}]) == [{"tone": "friendly", "title": "T", "body": "B"}]


async def test_list_templates_merges_defaults_with_saved(mock_db):
    mock_db.select = AsyncMock(
        return_value=[
            {
                "key": "booking_nudge",
                "category": "bookings",
                "name": "Custom",
                "variants": '[{"tone": "short", "title": "T", "body": "B"}]',
                "channels": '{"push": true, "in_app": true, "email": false}',
                "is_active": False,
                "updated_at": None,
            }
        ]
    )
    templates = {t["key"]: t for t in await NotificationCenterService(mock_db).list_templates()}
    assert templates["booking_nudge"]["name"] == "Custom"
    assert templates["booking_nudge"]["is_active"] is False
    assert templates["booking_reminder"]["is_default"] is True
    assert "club_news" in templates


async def test_upsert_template_rejects_bad_input(mock_db):
    service = NotificationCenterService(mock_db)
    mock_db.select = AsyncMock(return_value=[])
    with pytest.raises(HTTPException) as exc:
        await service.upsert_template("Bad Key", {"category": "bookings", "variants": [{"title": "a", "body": "b"}]}, None)
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        await service.upsert_template("new_key", {"category": "nope", "variants": [{"title": "a", "body": "b"}]}, None)
    assert exc.value.status_code == 400


# -------------------------------------------------------------- preferences


async def test_category_preference_defaults_on_and_account_locked(mock_db):
    mock_db.select = AsyncMock(return_value=[])
    assert await category_preference(mock_db, ACCOUNT, "booking_nudge") == {"push": True, "in_app": True}
    mock_db.select = AsyncMock(return_value=[{"push": False, "in_app": True}])
    assert await category_preference(mock_db, ACCOUNT, "club_news") == {"push": False, "in_app": True}
    # Account/security is always delivered and doesn't even look the row up.
    mock_db.select = AsyncMock(return_value=[{"push": False, "in_app": False}])
    assert await category_preference(mock_db, ACCOUNT, "wallet_debit") == {"push": True, "in_app": True}
    mock_db.select.assert_not_called()


async def test_publish_user_notification_honours_category_switches(mock_db):
    from src.services.notification import NotificationService

    service = NotificationService()
    service._save_notification_to_db = AsyncMock(return_value={"id": "n1"})
    service._record_delivery = AsyncMock()
    with patch("src.services.notification.settings_service.get_user_notification_settings", new_callable=AsyncMock, return_value={}), patch(
        "src.modules.notification_center.prefs.category_preference",
        new_callable=AsyncMock,
        return_value={"push": False, "in_app": False},
    ), patch("src.services.notification.push_service.send_user_push", new_callable=AsyncMock) as push:
        await service.publish_user_notification(
            user_id=ACCOUNT, notification_type="club_news", title="t", message="m", use_redis=False
        )
    push.assert_not_called()
    service._save_notification_to_db.assert_not_called()


async def test_get_preferences_shape(mock_db):
    async def select(query, params=None):
        if "notification_preferences" in query:
            return [{"category": "club_news", "push": False, "in_app": True}, {"category": "account", "push": False, "in_app": False}]
        if "booking_nudge_preferences" in query:
            return [{"enabled": False, "nudge_time": None}]
        return []

    mock_db.select = AsyncMock(side_effect=select)
    with patch(
        "src.modules.notification_center.service.settings_service.get_booking_nudge_settings",
        new_callable=AsyncMock,
        return_value={"enabled_globally": True, "default_time": "07:30", "lookahead_days": 7},
    ):
        prefs = await NotificationCenterService(mock_db).get_preferences(ACCOUNT)
    cats = {c["key"]: c for c in prefs["categories"]}
    assert set(cats) == T.CATEGORY_KEYS
    assert {"key", "label", "description", "push", "in_app"} <= set(cats["bookings"])
    assert cats["club_news"]["push"] is False and cats["club_news"]["in_app"] is True
    assert cats["account"]["push"] is True  # locked on
    assert prefs["booking_nudge"] == {"enabled": False, "time": "07:30"}


async def test_update_preferences_validates(mock_db):
    service = NotificationCenterService(mock_db)
    with pytest.raises(HTTPException):
        await service.update_preferences(ACCOUNT, {"categories": [{"key": "nope", "push": False}]})
    with pytest.raises(HTTPException):
        await service.update_preferences(ACCOUNT, {"booking_nudge": {"time": "25:00"}})


# ---------------------------------------------------------------- reminders


NOW = datetime(2026, 10, 10, 9, 0, tzinfo=timezone.utc)


async def test_parse_reminder_ok():
    remind_at, target, note = NotificationCenterService.parse_reminder(
        {"remind_at": "2026-10-11T18:00:00+01:00", "target_date": "2026-10-12", "note": " Sat game "}, NOW
    )
    assert remind_at == datetime(2026, 10, 11, 17, 0, tzinfo=timezone.utc)
    assert target == date(2026, 10, 12)
    assert note == "Sat game"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"remind_at": "not a date"},
        {"remind_at": "2026-10-10T08:00:00Z"},  # past
        {"remind_at": "2027-06-01T08:00:00Z"},  # > 90 days
        {"remind_at": "2026-10-11T08:00:00Z", "target_date": "2026-10-01"},  # past target
        {"remind_at": "2026-10-11T08:00:00Z", "target_date": "12/10/2026"},
    ],
)
async def test_parse_reminder_rejects(payload):
    with pytest.raises(HTTPException) as exc:
        NotificationCenterService.parse_reminder(payload, NOW)
    assert exc.value.status_code == 400


async def test_create_reminder_caps_scheduled_count(mock_db):
    mock_db.select = AsyncMock(return_value=[{"total": 10}])
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    with pytest.raises(HTTPException) as exc:
        await NotificationCenterService(mock_db).create_reminder(ACCOUNT, {"remind_at": future})
    assert "up to 10" in str(exc.value.detail)


async def test_cancel_reminder_404_when_not_owner(mock_db):
    mock_db.commit = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as exc:
        await NotificationCenterService(mock_db).cancel_reminder(ACCOUNT, "550e8400-e29b-41d4-a716-446655440999")
    assert exc.value.status_code == 404


async def test_send_due_reminders_links_to_target_date(mock_db):
    mock_db.commit = AsyncMock(
        return_value={"id": "r1", "account_id": ACCOUNT, "target_date": date(2026, 10, 12), "note": None, "first_name": "Ada"}
    )
    mock_db.select = AsyncMock(return_value=[])
    with patch(
        "src.modules.notification_center.service.notification_service.publish_user_notification",
        new_callable=AsyncMock,
    ) as publish:
        sent = await NotificationCenterService(mock_db).send_due_reminders()
    assert sent == 1
    kwargs = publish.call_args.kwargs
    assert kwargs["action_url"] == "/player/book?date=2026-10-12"
    assert kwargs["notification_type"] == "booking_reminder"


# -------------------------------------------------------------------- nudge


LAGOS_9AM = datetime(2026, 10, 10, 9, 0)


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({}, True),
        ({"enabled": False}, False),
        ({"has_upcoming_booking": True}, False),
        ({"last_nudged_on": date(2026, 10, 10)}, False),
        ({"last_nudged_on": date(2026, 10, 9)}, True),
        ({"nudge_time": "09:30"}, False),
        ({"nudge_time": "bad"}, True),  # falls back to 08:00
    ],
)
async def test_is_nudge_due(kwargs, expected):
    args = {"now_local": LAGOS_9AM, "nudge_time": "08:00", "enabled": True, "last_nudged_on": None, "has_upcoming_booking": False}
    args.update(kwargs)
    assert is_nudge_due(**args) is expected


async def test_run_booking_nudges_marks_then_sends(mock_db):
    service = NotificationCenterService(mock_db)
    service.nudge_candidates = AsyncMock(return_value=[{"id": ACCOUNT, "first_name": "Ada"}])
    service.compose_nudge = AsyncMock(return_value={
        "type": "booking_nudge", "tone": "friendly", "title": "Tee times", "body": "Book",
        "channels": {"push": True, "in_app": True, "email": True},
    })
    mock_db.select = AsyncMock(return_value=[])
    mock_db.commit = AsyncMock(return_value={"account_id": ACCOUNT})  # claim won
    with patch(
        "src.modules.notification_center.service.settings_service.get_booking_nudge_settings",
        new_callable=AsyncMock,
        return_value={"enabled_globally": True, "default_time": "08:00", "lookahead_days": 7},
    ), patch(
        "src.modules.notification_center.service.notification_service.publish_user_notification",
        new_callable=AsyncMock,
    ) as publish:
        assert await service.run_booking_nudges() == 1
    claim_sql = mock_db.commit.call_args.args[0]
    assert "last_nudged_on" in claim_sql and "RETURNING account_id" in claim_sql
    assert "booking_nudge_preferences.last_nudged_on < EXCLUDED.last_nudged_on" in claim_sql
    kwargs = publish.call_args.kwargs
    assert kwargs["channels"] == {"push": True, "in_app": True, "email": False}
    assert kwargs["notification_type"] == "booking_nudge"
    assert kwargs["action_url"] == "/player/book"
    assert kwargs["idempotency_key"].startswith(f"booking_nudge:{ACCOUNT}:")


async def test_run_booking_nudges_respects_global_switch(mock_db):
    service = NotificationCenterService(mock_db)
    service.nudge_candidates = AsyncMock()
    with patch(
        "src.modules.notification_center.service.settings_service.get_booking_nudge_settings",
        new_callable=AsyncMock,
        return_value={"enabled_globally": False, "default_time": "08:00", "lookahead_days": 7},
    ):
        assert await service.run_booking_nudges() == 0
    service.nudge_candidates.assert_not_called()


async def test_nudge_candidate_query_excludes_booked_and_nudged(mock_db):
    mock_db.select = AsyncMock(return_value=[])
    await NotificationCenterService(mock_db).nudge_candidates(LAGOS_9AM, "08:00", 7)
    query, params = mock_db.select.call_args.args
    assert "NOT EXISTS" in query and "tee_time_bookings" in query
    assert "last_nudged_on" in query and "account_type = 'golfer'" in query
    assert params[0] == date(2026, 10, 10)
    assert params[3] == ["confirmed", "success"]
    assert params[4] == 7


# -------------------------------------------------------------------- routes


async def test_detail_route_declared_after_fixed_paths():
    from src.modules.notification_center.router import notification_center

    paths = [r.path for r in notification_center.routes]
    detail = paths.index("/{notification_id}/")
    for fixed in ("/templates/", "/preferences/", "/booking-reminders/", "/read-all/"):
        assert paths.index(fixed) < detail






async def test_nudge_candidates_treat_tagged_players_as_booked(mock_db):
    mock_db.select = AsyncMock(return_value=[])
    await NotificationCenterService(mock_db).nudge_candidates(LAGOS_9AM, "08:00", 7)
    query = mock_db.select.call_args.args[0]
    assert "tee_time_booking_players" in query and "bp.account_id = a.id" in query


async def test_claim_nudge_lost_race_skips_send(mock_db):
    service = NotificationCenterService(mock_db)
    service.nudge_candidates = AsyncMock(return_value=[{"id": ACCOUNT, "first_name": "Ada"}])
    mock_db.select = AsyncMock(return_value=[])
    mock_db.commit = AsyncMock(return_value=None)  # another worker already claimed today
    with patch(
        "src.modules.notification_center.service.settings_service.get_booking_nudge_settings",
        new_callable=AsyncMock,
        return_value={"enabled_globally": True, "default_time": "08:00", "lookahead_days": 7},
    ), patch(
        "src.modules.notification_center.service.notification_service.publish_user_notification",
        new_callable=AsyncMock,
    ) as publish:
        assert await service.run_booking_nudges() == 0
    publish.assert_not_called()


async def test_publish_user_notification_honours_template_channels():
    from src.services.notification import NotificationService

    svc = NotificationService.__new__(NotificationService)
    svc.db = AsyncMock()
    svc.redis_pubsub = AsyncMock()
    svc._save_notification_to_db = AsyncMock(return_value={"id": "n1"})
    svc._record_delivery = AsyncMock()
    svc._send_email_notification = AsyncMock()
    with patch("src.services.notification.settings_service.get_user_notification_settings",
               new_callable=AsyncMock, return_value={}), \
         patch("src.modules.notification_center.prefs.category_preference",
               new_callable=AsyncMock, return_value={"push": True, "in_app": True}), \
         patch("src.services.notification.push_service.send_user_push",
               new_callable=AsyncMock, return_value={}) as push:
        await svc.publish_user_notification(
            user_id=ACCOUNT, notification_type="booking_nudge", title="t", message="m",
            use_redis=False, channels={"push": False, "in_app": False, "email": True},
        )
    push.assert_not_called()
    svc._save_notification_to_db.assert_not_called()
    svc._send_email_notification.assert_awaited_once()
