from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock

from starlette.requests import Request

from src.core import web_session
from src.core.auth import auth


def _db(row):
    db = Mock()
    db.select = AsyncMock(return_value=[row] if row else [])
    db.commit = AsyncMock()
    return db


def _row(**over):
    now = datetime.now(timezone.utc)
    row = {
        "id": "11111111-1111-1111-1111-111111111111", "account_id": "a1", "status": "active",
        "expires_at": now + timedelta(hours=5), "last_seen_at": now - timedelta(minutes=5),
        "refresh_token_hash": web_session._verified_session_hash("s3cret", auth.hash_token), "account_type": "admin", "is_active": True,
    }
    row.update(over)
    return row


async def test_valid_cookie_resolves_to_the_user():
    user = await web_session.resolve_session_cookie(_db(_row()), "11111111-1111-1111-1111-111111111111.s3cret")
    assert user["sub"] == "a1" and user["account_type"] == "admin" and user["platform"] == "web"


async def test_wrong_secret_ended_idle_or_expired_cookie_is_refused():
    sid = "11111111-1111-1111-1111-111111111111"
    now = datetime.now(timezone.utc)
    assert await web_session.resolve_session_cookie(_db(_row()), f"{sid}.guess") is None
    assert await web_session.resolve_session_cookie(_db(_row(status="revoked")), f"{sid}.s3cret") is None
    assert await web_session.resolve_session_cookie(_db(_row(last_seen_at=now - timedelta(minutes=61))), f"{sid}.s3cret") is None
    assert await web_session.resolve_session_cookie(_db(_row(expires_at=now - timedelta(seconds=1))), f"{sid}.s3cret") is None
    assert await web_session.resolve_session_cookie(_db(_row(refresh_token_hash=auth.hash_token("s3cret"))), f"{sid}.s3cret") is None
    assert await web_session.resolve_session_cookie(_db(_row()), sid) is None
    assert await web_session.resolve_session_cookie(_db(None), f"{sid}.s3cret") is None


def _req(headers):
    return Request({"type": "http", "method": "POST", "path": "/", "headers": [(k.encode(), v.encode()) for k, v in headers.items()]})


def test_same_origin_check():
    assert web_session.same_origin(_req({"host": "admin.tybigrcc.ng", "origin": "https://admin.tybigrcc.ng"}))
    assert not web_session.same_origin(_req({"host": "admin.tybigrcc.ng", "origin": "https://evil.example"}))
    assert not web_session.same_origin(_req({"host": "admin.tybigrcc.ng"}))


async def test_web_login_returns_a_cookie_not_tokens():
    from src.modules.authentication.service import AuthenticationService
    repo = Mock()
    repo.create_session = AsyncMock()
    service = AuthenticationService(repo)
    service._get_membership_info = AsyncMock(return_value={"is_member": False, "membership_number": None})
    result = await service._issue_session({"id": "a1", "account_type": "admin"}, {"platform_type": "web"}, web_email_verified=True)
    assert "access_token" not in result and "refresh_token" not in result
    sid, _, secret = result["web_session_cookie"].partition(".")
    stored = repo.create_session.await_args.args[0]
    assert stored["id"] == sid and stored["refresh_token_hash"] == web_session._verified_session_hash(secret, auth.hash_token)
    assert stored["expires_at"] <= (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()


def test_middleware_cookie_auth_and_csrf(monkeypatch):
    from fastapi import FastAPI, Request as FRequest
    from fastapi.testclient import TestClient
    from src.core.middleware import AuthMiddleware

    app = FastAPI()

    @app.api_route("/api/v1/me/", methods=["GET", "POST"])
    async def me(request: FRequest):
        return {"sub": request.state.current_user.get("sub")}

    app.add_middleware(AuthMiddleware, bypass_auth=False, public_routes=[])

    async def fake_resolve(db, value):
        return {"sub": "a1", "session_id": "s1", "platform": "web"} if value == "good" else None

    monkeypatch.setattr(web_session, "resolve_session_cookie", fake_resolve)

    async def fake_access(db, account_id):
        return {"account_type": "staff", "permissions": {"accounts": "view"}}

    monkeypatch.setattr("src.core.middleware.load_access", fake_access)
    client = TestClient(app, base_url="https://admin.tybigrcc.ng")
    client.cookies.set(web_session.COOKIE_NAME, "good")
    assert client.get("/api/v1/me/").json() == {"sub": "a1"}
    assert client.post("/api/v1/me/", headers={"origin": "https://admin.tybigrcc.ng"}).json() == {"sub": "a1"}
    assert client.post("/api/v1/me/", headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/v1/me/").status_code == 403
    client.cookies.set(web_session.COOKIE_NAME, "bad")
    r = client.get("/api/v1/me/")
    assert r.status_code == 401 and web_session.COOKIE_NAME in r.headers.get("set-cookie", "")
