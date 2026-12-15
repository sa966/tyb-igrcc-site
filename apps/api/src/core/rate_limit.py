"""Fixed-window request counters shared by every uvicorn worker (Redis),
falling back to this process's memory when Redis is unavailable."""

import time
from collections import defaultdict, deque

from decouple import config
from fastapi import HTTPException

from src import logger
from src.services.cache import cache

# Off outside production so local runs and test suites aren't throttled.
ENABLED = config("ENV", default="prod") == "prod"

_local_buckets = defaultdict(deque)


def _local_hit(key: str, limit: int, window_seconds: int) -> bool:
    now = time.time()
    bucket = _local_buckets[key]
    while bucket and bucket[0] < now - window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


async def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Count one request against `key`; False once it is over `limit`
    within the window."""
    client = cache.client
    if client is not None:
        redis_key = f"ratelimit:{key}"
        try:
            pipe = client.pipeline(transaction=True)
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_seconds, nx=True)
            count, _ = await pipe.execute()
            return int(count) <= limit
        except Exception as exc:
            logger.warning("Rate limit store unavailable, using local counters: %s", exc)
    return _local_hit(key, limit, window_seconds)


def too_many_requests(window_seconds: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail={"message": "Too many requests. Please try again later.", "code": "RATE_LIMITED"},
        headers={"Retry-After": str(window_seconds)},
    )


async def enforce_identifier(action: str, identifier, limit: int, window_seconds: int) -> None:
    """Per-account cap (on top of the per-IP one in main.py), so one email/
    phone/TYBID can't be hammered from many IPs."""
    ident = str(identifier or "").strip().lower()
    if not ENABLED or not ident:
        return
    if not await hit(f"{action}:id:{ident}", limit, window_seconds):
        raise too_many_requests(window_seconds)
