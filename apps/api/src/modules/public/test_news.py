"""The public club news projection: nothing staff, viewer or RSVP related leaves the API."""
from datetime import datetime, timedelta, timezone

from src.modules.notification_center.news import display_status

from .router import _public_post

POST = {
    "id": "n1", "title": "T", "summary": "S", "body": "B", "post_type": "event", "category": "Results",
    "image_url": "https://x/a.jpg", "image_thumb_url": "https://x/a-t.jpg",
    "gallery": [{"url": "https://x/1.jpg", "thumb_url": "t", "caption": "c"}, "https://x/2.jpg", {"url": ""}],
    "is_pinned": 1, "published_at": "2026-11-01T08:00:00Z", "event_start": None, "event_end": None, "location": "Clubhouse",
    # staff / viewer / RSVP fields that must not leak
    "cta": {"x": 1}, "status": "published", "is_urgent": True, "rsvp": {"going": 4, "viewer_going": True},
    "created_by": "a1", "capacity": 40, "push_sent_at": "x", "tournament_id": "t1", "approved_at": "x",
}


def test_projection_has_only_the_contract_fields():
    out = _public_post(POST)
    assert set(out) == {
        "id", "title", "summary", "body", "post_type", "category", "image_url", "image_thumb_url",
        "gallery", "is_pinned", "published_at", "event_start", "event_end", "location",
    }
    assert out["gallery"] == ["https://x/1.jpg", "https://x/2.jpg"]
    assert out["is_pinned"] is True


def test_drafts_and_expired_posts_are_not_published():
    now = datetime.now(timezone.utc)
    assert display_status({"status": "published", "expires_at": None}) == "published"
    assert display_status({"status": "published", "expires_at": now - timedelta(days=1)}) == "expired"
    assert display_status({"status": "draft"}) == "draft"
    assert display_status({"status": "scheduled"}) != "published"
