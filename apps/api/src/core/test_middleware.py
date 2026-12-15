from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from src.core.middleware import AuthMiddleware


def _request(path="/api/v1/tee_times/starter/bookings/"):
    return SimpleNamespace(
        url=SimpleNamespace(path=path),
        method="GET",
        headers={"Authorization": "Bearer t"},
        state=SimpleNamespace(),
    )


async def test_role_comes_from_the_account_not_the_token():
    """A golfer promoted to starter keeps an old token saying 'golfer';
    role checks must still see 'starter' without a re-login."""
    mw = AuthMiddleware(app=None, public_routes=set())
    req = _request()
    seen = {}

    async def call_next(r):
        seen.update(r.state.current_user)
        return "ok"

    async def select(sql, params):
        if "FROM sessions" in sql:
            return [{"status": "active", "expires_at": None}]
        return [{"account_type": "starter"}]

    with patch("src.core.middleware.auth.validate_token", return_value={"sub": "u1", "account_type": "golfer", "session_id": "s1"}), \
         patch("src.core.middleware.database.select", side_effect=select), \
         patch("src.core.middleware.database.commit", new=AsyncMock()):
        assert await mw.dispatch(req, call_next) == "ok"
    assert seen["account_type"] == "starter"
    assert seen["sub"] == "u1"


async def test_old_bearer_credentials_cannot_authorize_staff():
    mw = AuthMiddleware(app=None)
    req = _request()
    next_handler = AsyncMock()
    claims = {"sub": "u1", "session_id": "s1", "account_type": "golfer"}

    with patch("src.core.middleware.auth.validate_token", return_value=claims), \
         patch("src.core.middleware.database.select", AsyncMock(return_value=[{"status": "active"}])), \
         patch("src.core.middleware.load_access", AsyncMock(return_value={"account_type": "admin", "permissions": "*"})):
        response = await mw.dispatch(req, next_handler)

    assert response.status_code == 401
    next_handler.assert_not_awaited()
