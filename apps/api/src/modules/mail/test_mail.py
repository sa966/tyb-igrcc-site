import pytest
from fastapi import HTTPException

from .message import clean_message
from .service import audience_where, clean_audience

GOOD = {"subject": "Hello", "sections": [{"title": "", "body": "Text"}]}


def test_message_accepts_minimal():
    m = clean_message(GOOD)
    assert m["subject"] == "Hello" and m["button"] is None and m["greeting"] is True


@pytest.mark.parametrize(
    "patch",
    [
        {"subject": ""},
        {"subject": "a\nb"},
        {"sections": []},
        {"sections": [{"body": ""}]},
        {"sections": [{"body": "x"}] * 9},
        {"button": {"label": "Go", "url": "http://insecure.example"}},
        {"button": {"label": "Go", "url": "javascript:alert(1)"}},
        {"button": {"label": "", "url": "https://ok.example"}},
    ],
)
def test_message_rejects_bad_input(patch):
    with pytest.raises(HTTPException):
        clean_message({**GOOD, **patch})


def test_message_accepts_https_button():
    m = clean_message({**GOOD, "button": {"label": "Open", "url": "https://tybigrcc.ng/app"}})
    assert m["button"]["url"] == "https://tybigrcc.ng/app"


def test_audience_validation():
    assert clean_audience(None) == {"account_types": [], "plan_ids": [], "membership_status": None}
    for bad in ({"account_types": ["root"]}, {"plan_ids": ["x"]}, {"membership_status": "vip"},
                {"plan_ids": ["3f2b7f1e-1d2c-4a6e-9a5b-0c1d2e3f4a5b"], "membership_status": "none"}):
        with pytest.raises(HTTPException):
            clean_audience(bad)


def test_audience_where_binds_every_value():
    plan = "3f2b7f1e-1d2c-4a6e-9a5b-0c1d2e3f4a5b"
    where, params = audience_where(clean_audience({"account_types": ["golfer"], "plan_ids": [plan], "membership_status": "active"}))
    assert "$1" in where and "$2" in where and "$3" in where
    assert params[0] == ["golfer"] and params[1] == [plan]
    assert plan not in where


def test_audience_none_has_no_params():
    where, params = audience_where(clean_audience({"membership_status": "none"}))
    assert "NOT EXISTS" in where and params == []


def test_template_escapes_html_and_renders_button():
    from src.services.email import sender

    msg = clean_message(
        {
            "subject": "Hi",
            "sections": [{"title": "News", "body": "One\n\nTwo <script>x</script>"}],
            "button": {"label": "Open", "url": "https://x.ng/a"},
        }
    )
    html = sender.jinja_env.get_template("staff_message.html").render(
        subject=msg["subject"], heading="", preheader="", greeting_name="Ada", sections=msg["sections"],
        button=msg["button"], note="", product_name="TYB", team_name="TYB Team", support_email="",
        current_year=2026, club_name="TYB", image_tyb="", app_link="",
    )
    assert "<script>x" not in html and "&lt;script&gt;" in html
    assert "Hi Ada," in html and 'href="https://x.ng/a"' in html
