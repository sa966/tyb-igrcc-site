import json

import pytest
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.requests import Request

import src.main as main
from src.core import rate_limit


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    rate_limit._local_buckets.clear()
    monkeypatch.setattr(rate_limit.cache, "client", None)
    monkeypatch.setattr(rate_limit, "ENABLED", True)


def _post(path: str, ip: str = "203.0.113.7") -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": (ip, 1234),
        "server": ("testserver", 80),
    }
    return Request(scope)


async def _ok(_request):
    return JSONResponse({"ok": True})


@pytest.mark.asyncio
async def test_missing_trailing_slash_does_not_skip_the_limit(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT_RULES", {"/api/v1/auth/login/": (2, 60)})
    codes = [
        (await main.rate_limit_middleware(_post(p), _ok)).status_code
        for p in ["/api/v1/auth/login/", "/api/v1/auth/login", "/api/v1/auth/login"]
    ]
    assert codes == [200, 200, 429]
    other_ip = await main.rate_limit_middleware(_post("/api/v1/auth/login", "198.51.100.1"), _ok)
    assert other_ip.status_code == 200


@pytest.mark.asyncio
async def test_identifier_limit_is_per_account_and_case_insensitive():
    for _ in range(3):
        await rate_limit.enforce_identifier("login", "Golfer@Example.com", 3, 60)
    with pytest.raises(HTTPException) as exc:
        await rate_limit.enforce_identifier("login", " golfer@example.com ", 3, 60)
    assert exc.value.status_code == 429
    assert exc.value.detail["code"] == "RATE_LIMITED"
    # A different account (or action) has its own counter.
    await rate_limit.enforce_identifier("login", "other@example.com", 3, 60)
    await rate_limit.enforce_identifier("forgot-password", "golfer@example.com", 3, 60)


@pytest.mark.asyncio
async def test_identifier_limit_off_when_disabled(monkeypatch):
    monkeypatch.setattr(rate_limit, "ENABLED", False)
    for _ in range(5):
        await rate_limit.enforce_identifier("login", "a@b.c", 1, 60)


class _FakePipe:
    def __init__(self, store):
        self.store, self.ops = store, []

    def incr(self, key):
        self.ops.append(key)

    def expire(self, key, seconds, nx=False):
        assert nx and seconds == 60

    async def execute(self):
        key = self.ops[0]
        self.store[key] = self.store.get(key, 0) + 1
        return [self.store[key], True]


class _FakeRedis:
    def __init__(self):
        self.store = {}

    def pipeline(self, transaction=True):
        return _FakePipe(self.store)


class _BrokenRedis:
    def pipeline(self, transaction=True):
        raise ConnectionError("down")


@pytest.mark.asyncio
async def test_shared_counter_used_when_redis_is_up(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(rate_limit.cache, "client", fake)
    assert [await rate_limit.hit("k", 2, 60) for _ in range(3)] == [True, True, False]
    assert fake.store == {"ratelimit:k": 3}


@pytest.mark.asyncio
async def test_falls_back_to_local_counters_when_redis_fails(monkeypatch):
    monkeypatch.setattr(rate_limit.cache, "client", _BrokenRedis())
    assert [await rate_limit.hit("k", 1, 60) for _ in range(2)] == [True, False]
