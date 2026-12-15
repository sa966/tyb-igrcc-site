"""The website CMS password: set from the admin, checked by the website's server, hash never exposed."""
import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from src import get_db
from src.modules.website_cms import router as cms


class FakeDB:
    """Holds the single website_cms_access row in memory."""

    def __init__(self):
        self.row = None

    async def select(self, query, params=()):
        if "FROM website_cms_access" in query and self.row:
            return [dict(self.row)]
        return []

    async def commit(self, query, params=()):
        assert "website_cms_access" in query
        self.row = {"password_hash": params[0], "updated_at": "2026-11-09T10:00:00Z", "updated_by": params[1], "updated_by_name": "Ada Admin"}


def make_client(monkeypatch, site_key="site-key-123"):
    db = FakeDB()
    app = FastAPI()
    app.include_router(cms.website_cms_admin, prefix="/settings/website-cms")
    app.include_router(cms.website_cms_public, prefix="/public/website-cms")

    @app.middleware("http")
    async def user(request: Request, call_next):
        raw = request.headers.get("x-test-user")
        request.state.current_user = json.loads(raw) if raw else {}
        return await call_next(request)

    app.dependency_overrides[get_db] = lambda: db
    if site_key is None:
        monkeypatch.delenv("WEBSITE_SITE_KEY", raising=False)
    else:
        monkeypatch.setenv("WEBSITE_SITE_KEY", site_key)
    return TestClient(app), db


ADMIN = {"x-test-user": json.dumps({"sub": "a1", "account_type": "admin"})}
STAFF = {"x-test-user": json.dumps({"sub": "s1", "account_type": "staff"})}
SITE = {"x-site-key": "site-key-123"}


@pytest.fixture(autouse=True)
def no_rate_limit():
    with patch.object(cms.rate_limit, "hit", new=AsyncMock(return_value=True)), patch.object(
        cms.rate_limit, "enforce_identifier", new=AsyncMock()
    ):
        yield


def test_reset_then_verify(monkeypatch):
    c, db = make_client(monkeypatch)
    assert c.get("/settings/website-cms/", headers=ADMIN).json()["data"]["configured"] is False
    r = c.post("/settings/website-cms/reset/", headers=ADMIN)
    assert r.status_code == 200
    password = r.json()["data"]["password"]
    assert len(password) >= 20
    assert db.row["password_hash"] != password and password not in db.row["password_hash"]
    ok = c.post("/public/website-cms/verify/", json={"password": password}, headers=SITE).json()["data"]
    assert ok == {"ok": True, "configured": True}


def test_wrong_and_empty_password_fail(monkeypatch):
    c, _ = make_client(monkeypatch)
    password = c.post("/settings/website-cms/reset/", headers=ADMIN).json()["data"]["password"]
    for bad in ("nope", "", password + "x", password.lower()):
        d = c.post("/public/website-cms/verify/", json={"password": bad}, headers=SITE).json()["data"]
        assert d == {"ok": False, "configured": True}, bad
    assert c.post("/public/website-cms/verify/", json={}, headers=SITE).json()["data"]["ok"] is False


def test_not_configured_is_a_clean_no(monkeypatch):
    c, _ = make_client(monkeypatch)
    d = c.post("/public/website-cms/verify/", json={"password": "anything"}, headers=SITE).json()["data"]
    assert d == {"ok": False, "configured": False}


def test_a_second_reset_replaces_the_first(monkeypatch):
    c, _ = make_client(monkeypatch)
    first = c.post("/settings/website-cms/reset/", headers=ADMIN).json()["data"]["password"]
    second = c.post("/settings/website-cms/reset/", headers=ADMIN).json()["data"]["password"]
    assert first != second
    assert c.post("/public/website-cms/verify/", json={"password": first}, headers=SITE).json()["data"]["ok"] is False
    assert c.post("/public/website-cms/verify/", json={"password": second}, headers=SITE).json()["data"]["ok"] is True


def test_site_key_is_required_and_exact(monkeypatch):
    c, _ = make_client(monkeypatch)
    assert c.post("/public/website-cms/verify/", json={"password": "x"}).status_code == 403
    assert c.post("/public/website-cms/verify/", json={"password": "x"}, headers={"x-site-key": "wrong"}).status_code == 403
    assert c.post("/public/website-cms/verify/", json={"password": "x"}, headers={"x-site-key": "site-key-123 "}).status_code == 403


def test_unset_site_key_means_503(monkeypatch):
    c, _ = make_client(monkeypatch, site_key=None)
    with patch.object(cms, "config", return_value=""):
        assert c.post("/public/website-cms/verify/", json={"password": "x"}, headers=SITE).status_code == 503


def test_admin_routes_are_admin_only(monkeypatch):
    c, db = make_client(monkeypatch)
    for headers in (STAFF, {}):
        assert c.get("/settings/website-cms/", headers=headers).status_code == 403
        assert c.post("/settings/website-cms/reset/", headers=headers).status_code == 403
    assert db.row is None


def test_status_never_contains_the_hash_or_password(monkeypatch):
    c, _ = make_client(monkeypatch)
    password = c.post("/settings/website-cms/reset/", headers=ADMIN).json()["data"]["password"]
    body = c.get("/settings/website-cms/", headers=ADMIN).text
    assert "argon2" not in body and "hash" not in body.lower() and password not in body
    data = json.loads(body)["data"]
    assert set(data) == {"configured", "updated_at", "updated_by_name"} and data["updated_by_name"] == "Ada Admin"


def test_generic_collection_routes_refuse_the_table():
    from fastapi import HTTPException
    from src.modules.collection.router import _guard, _require_read

    with pytest.raises(HTTPException) as e:
        _guard("website_cms_access")
    assert e.value.status_code == 404
    with pytest.raises(HTTPException):
        _require_read("WEBSITE_CMS_ACCESS", {"sub": "a1", "account_type": "admin"})
    _guard("settings")  # other tables are untouched
