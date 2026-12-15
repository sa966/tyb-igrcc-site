import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.services.email import EMAIL_TEMPLATE_DIR, Email  # noqa: E402

COMMON = {
    "image_tyb": "",
    "product_name": "TYB Golf",
    "team_name": "TYB Golf Team",
    "support_email": "support@example.com",
    "support_id": "support@example.com",
    "app_link": "",
    "website_link": "",
    "current_year": 2026,
    "club_name": "TYB International Golf & Country Club",
}

TEMPLATES = sorted(
    p.name for p in Path(EMAIL_TEMPLATE_DIR).glob("*.html") if not p.name.startswith(("_", "base"))
)


def _sender() -> Email:
    return Email(templates=None, authorization_key="k", url="https://example.com/v1.1/email")


@pytest.mark.parametrize("name", TEMPLATES)
def test_every_template_renders_with_only_the_common_context(name):
    """Optional variables missing must never crash a send or print None."""
    html = _sender().jinja_env.get_template(name).render(**COMMON)
    assert "<html" in html
    assert ">None<" not in html and " None " not in html
    assert "Undefined" not in html


@pytest.mark.parametrize("name", TEMPLATES)
def test_every_template_has_a_subject_title(name):
    sender = _sender()
    rendered = sender.jinja_env.get_template(name).render(**COMMON, subject="Club news")
    title = sender._html_title(rendered)
    assert title and title.lower() != "email"
    assert "&#" not in title and "&amp;" not in title


def test_subject_from_rendered_title_keeps_values_and_unescapes():
    sender = _sender()
    rendered = sender.jinja_env.get_template("membership_expiry_reminder.html").render(
        **COMMON, first_name="Ada", plan_name="Junior", days_left=14, end_date="31 Dec 2026"
    )
    assert "14" in sender._html_title(rendered)
    rendered = sender.jinja_env.get_template("notification.html").render(**COMMON, subject="Captain's Day", message="x")
    assert sender._html_title(rendered) == "Captain's Day"


async def test_email_action_link_mapping():
    sender = _sender()
    assert await sender._email_action_link(None) is None
    assert await sender._email_action_link("https://x.example/a") == "https://x.example/a"
    with patch("src.services.email.config", side_effect=lambda key, default=None: "https://club.example" if key == "APP_BASE_URL" else default):
        assert await sender._email_action_link("/player/news-detail?id=42") == "https://club.example/news/42"
    assert await sender._email_action_link("/player/bookings") is None


async def test_notification_email_uses_the_template_and_subject():
    sender = _sender()
    sender._send_email = AsyncMock(return_value=True)
    sender._email_action_link = AsyncMock(return_value="https://club.example/news/42")
    ok = await sender.send_notification_email(
        "a@example.com", "Adaeze Okafor", "Captain's Day", "Join us.", {"x": 1}, action_url="/player/news-detail?id=42"
    )
    assert ok is True
    kwargs = sender._send_email.await_args.kwargs
    assert kwargs["template_filename"] == "notification.html"
    assert kwargs["use_template_file"] is True
    assert kwargs["merge_info"]["subject"] == "Captain's Day"
    assert kwargs["merge_info"]["recipient_name"] == "Adaeze"
    assert kwargs["merge_info"]["action_link"] == "https://club.example/news/42"


SAMPLE = {
    "first_name": "Ada", "name": "Ada", "username": "ada", "email": "ada@example.com", "password": "Tmp-123",
    "otp": "123456", "payment_amount": "N1", "payment_reference": "R1", "payment_status": "Paid", "payment_date": "today",
    "tee_date": "Thu", "tee_time": "07:30", "time_slot": "Morning", "plan_name": "Junior", "end_date": "31 Dec", "days_left": 3,
    "amount": "N1", "membership_status": "Active", "new_balance": "N2", "invitation_code": "GST-1", "round_name": "Medal",
    "requester_name": "Bo", "inviter_name": "Bo", "recipient_first_name": "Ada", "subject": "Hi", "message": "x",
    "login_url": "https://club.example/login", "login_url_link": "https://club.example/login",
    "app_link": "https://play.google.com/store/apps/details?id=com.tyb.igcc", "website_link": "https://club.example",
    "action_link": "https://club.example/app?to=/player", "green_fee_amount": "N1", "payment_required": True,
}


@pytest.mark.parametrize("name", TEMPLATES)
def test_every_email_button_opens_the_app_not_the_web(name, monkeypatch):
    """Golfer email CTAs go through /app (or a shareable /news link) so they
    open TYB Golf; never the admin web (login pages) or a bare store link."""
    import re as _re

    monkeypatch.setenv("APP_BASE_URL", "https://club.example")
    html = _sender().jinja_env.get_template(name).render(**{**COMMON, **SAMPLE})
    for href in _re.findall(r'href="([^"]+)"', html):
        if href.startswith("mailto:"):
            continue
        assert href.startswith("https://club.example/app?to=/") or href.startswith("https://club.example/news/"), (name, href)


def test_app_open_url(monkeypatch):
    from src.services.email import app_open_url

    monkeypatch.setenv("APP_BASE_URL", "https://club.example/")
    assert app_open_url("/player/news-detail?id=4") == "https://club.example/app?to=/player/news-detail%3Fid%3D4"
    assert app_open_url("javascript:alert(1)") == "https://club.example/app?to=/"
    monkeypatch.delenv("APP_BASE_URL")
