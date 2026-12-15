import pytest
import json
from fastapi.responses import JSONResponse
from starlette.requests import Request

from src.main import (
    _get_rate_limit_buckets,
    _zero_cursor_buckets,
    rate_limit_middleware,
)


def _build_request(path: str, query_string: str = "") -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query_string.encode(),
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request(scope, receive=receive)
    request.state.current_user = {"sub": "user-1"}
    return request


@pytest.mark.asyncio
async def test_round_score_events_zero_cursor_is_rate_limited():
    _get_rate_limit_buckets.clear()
    _zero_cursor_buckets.clear()

    async def call_next(_request: Request):
        return JSONResponse(status_code=200, content={"ok": True})

    path = "/api/v1/rounds/11a31bcd-30fe-455d-997b-3c4933ddbb9c/score-events/"
    query = "since_seq=0&limit=30"

    for _ in range(4):
        request = _build_request(path, query)
        response = await rate_limit_middleware(request, call_next)
        assert response.status_code == 200

    request = _build_request(path, query)
    response = await rate_limit_middleware(request, call_next)
    assert response.status_code == 429
    body = json.loads(response.body.decode())
    assert body.get("code") == "RATE_LIMITED_ZERO_CURSOR"
