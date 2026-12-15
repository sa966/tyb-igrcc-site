import asyncio
import json
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import uvicorn
from decouple import config
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from oguild.middleware import ErrorMiddleware
try:
    from prometheus_fastapi_instrumentator import Instrumentator
except Exception:  # pragma: no cover - optional dependency in some envs
    Instrumentator = None
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from src import database, logger
from src.core import rate_limit
from src.core.middleware import AuthMiddleware
from src.core.websocket import manager
from src.modules.membership.manager import MembershipManager, sync_membership_plans
from src.modules.config.router import public_config
from src.modules.payment.manager import sync_payment_accounts
from src.modules.round.manager import RoundManager
from src.modules.tee_time.manager import TeeTimeManager
from src.modules.round.follow_view import render_follow_page
from src.services.cache import cache
from src.services.media import media_service
from src.services.notification import notification_service
from src.services.pubsub import redis_pubsub
from src.services.settings_service import settings_service

from .modules.account.router import account, notification
from .modules.public.router import public as public_router
from .modules.authentication.router import auth
from .modules.collection.router import collection
from .modules.dashboard.router import dashboard
from .modules.media.router import media
from .modules.membership.router import membership
from .modules.messaging.router import messaging
from .modules.mail.router import mail
from .modules.website_cms.router import website_cms_admin, website_cms_public
from .modules.notification_center.router import club_news, notification_center
from .modules.notification_center.service import NotificationCenterService
from .modules.notification_center.news import ClubNewsService
from .modules.payment.router import payment
from .modules.profile_completion.router import account_contacts, profile_completion
from .modules.account_deletion.router import account_deletion
from .modules.legal.router import legal
from .modules.access.router import access
from .modules.support.router import support
from .modules.round.router import round
from .modules.scorecard.router import scorecard
from .modules.tee_box.router import tee_box
from .modules.tee_time.router import tee_time
from .modules.tournament.router import tournament
from .modules.finance.router import finance
from .modules.websocket.router import websocket

env = config("ENV", default="prod")
is_prod = env == "prod"


async def membership_expiry_reminder_worker():
    interval_hours = config("MEMBERSHIP_REMINDER_INTERVAL_HOURS", default=24, cast=int)
    if interval_hours <= 0:
        interval_hours = 24

    while True:
        try:
            manager_instance = MembershipManager(database)
            result = await manager_instance.service.send_membership_expiry_reminders()
            logger.info("Membership reminder worker executed: %s", result)
        except Exception as exc:
            logger.error("Membership reminder worker failed: %s", exc)
        await asyncio.sleep(interval_hours * 3600)


async def membership_expiry_sweep_worker():
    """Marks memberships past their end_date as expired. Runs in every
    uvicorn worker, but the sweep is claimed once per club day in the DB
    (scheduled_job_runs), so only one worker actually does it."""
    from src.modules.membership.active import run_daily_expiry_sweep

    interval_minutes = config(
        "MEMBERSHIP_EXPIRY_SWEEP_INTERVAL_MINUTES", default=30, cast=int
    )
    while True:
        try:
            result = await run_daily_expiry_sweep(database)
            if result.get("claimed"):
                logger.info("Membership expiry sweep executed: %s", result)
        except Exception as exc:
            logger.error("Membership expiry sweep failed: %s", exc)
        await asyncio.sleep(max(interval_minutes, 5) * 60)


async def membership_billing_worker():
    """Recurring billing off (one-time Paystack subscription cancellation),
    the one-time legacy Apple notice and the 1 Nov / 1 Dec / 15 Dec renewal
    reminders. Every unit of work is claimed in scheduled_job_runs, so every
    uvicorn worker can run this loop."""
    from src.modules.membership.billing import run_billing_pass

    interval_minutes = config(
        "MEMBERSHIP_BILLING_INTERVAL_MINUTES", default=60, cast=int
    )
    while True:
        try:
            result = await run_billing_pass(database)
            logger.info("Membership billing pass: %s", result)
        except Exception as exc:
            logger.error("Membership billing pass failed: %s", exc)
        await asyncio.sleep(max(interval_minutes, 5) * 60)


async def tournament_waitlist_refund_worker():
    """At each tournament's registration close, refunds paid waitlisted
    entries that never got a place to the golfer's wallet. Every worker
    sweeps; each entry is claimed once in scheduled_job_runs."""
    from src.modules.tournament.manager import TournamentManager

    interval_minutes = config(
        "TOURNAMENT_WAITLIST_REFUND_INTERVAL_MINUTES", default=15, cast=int
    )
    while True:
        try:
            result = await TournamentManager(database).service.refund_unplaced_waitlist()
            if result.get("refunded") or result.get("failed"):
                logger.info("Tournament waitlist refund sweep: %s", result)
        except Exception as exc:
            logger.error("Tournament waitlist refund sweep failed: %s", exc)
        await asyncio.sleep(max(interval_minutes, 5) * 60)


async def tee_time_reminder_worker():
    interval_minutes = config(
        "TEE_TIME_REMINDER_SWEEP_INTERVAL_MINUTES", default=20, cast=int
    )
    if interval_minutes <= 0:
        interval_minutes = 20

    while True:
        try:
            manager_instance = TeeTimeManager(database)
            result = await manager_instance.send_upcoming_tee_time_reminders()
            logger.info("Tee time reminder worker executed: %s", result)
        except Exception as exc:
            logger.error("Tee time reminder worker failed: %s", exc)
        await asyncio.sleep(interval_minutes * 60)


async def resolve_live_score_audience(
    scope: str, round_data: Optional[Dict[str, Any]] = None
) -> List[str]:
    """
    Resolve the set of account ids that should receive live-score broadcasts.

    scope == 'all'  -> every active, non-guest account.
    scope == 'club' -> accounts sharing the home club of the round's creator
                       (golfers.club_id). When the creator has no club on file
                       (or no creator), falls back to all active accounts.
    """
    if scope == "club":
        club_id = None
        created_by = (round_data or {}).get("created_by")
        if created_by:
            rows = await database.select(
                "SELECT club_id FROM golfers WHERE account_id = $1",
                (str(created_by),),
            )
            if rows:
                club_id = rows[0].get("club_id")
        if club_id:
            rows = await database.select(
                """
                SELECT a.id
                FROM accounts a
                JOIN golfers g ON g.account_id = a.id
                WHERE a.is_active = true
                  AND COALESCE(a.is_guest, false) = false
                  AND g.club_id = $1
                """,
                (str(club_id),),
            )
            return [str(r["id"]) for r in rows] if rows else []

    rows = await database.select(
        "SELECT id FROM accounts WHERE is_active = true AND COALESCE(is_guest, false) = false"
    )
    return [str(r["id"]) for r in rows] if rows else []


async def dispatch_live_score_notifications(
    audience_scope: str = "all", round_limit: int = 20
) -> Dict[str, Any]:
    """
    One pass of the live-score broadcaster: discover ongoing rounds, snapshot
    their standings, resolve the target audience, and fan a throttled push out
    to each recipient.
    """
    result = {"rounds": 0, "notified": 0}
    manager_instance = RoundManager(database)
    rounds = await manager_instance.repository.get_ongoing_rounds(limit=round_limit)
    if not rounds:
        return result

    for round_row in rounds:
        round_id = str(round_row["id"])
        try:
            standings = await manager_instance.repository.get_round_live_standings(
                round_id
            )
            audience = await resolve_live_score_audience(audience_scope, round_row)
            if not audience and not standings:
                continue
            broadcast = await notification_service.notify_live_score_broadcast(
                round_id=round_id,
                round_name=round_row.get("name") or "Round in progress",
                standings=standings,
                audience_account_ids=audience,
            )
            result["rounds"] += 1
            result["notified"] += broadcast.get("sent", 0)
        except Exception as exc:
            logger.error(
                f"live score dispatch failed for round {round_id}: {exc}"
            )

    logger.info(f"live score notifications pass complete: {result}")
    return result


async def live_score_notification_worker():
    interval_minutes = config(
        "LIVE_SCORE_NOTIFICATION_INTERVAL_MINUTES", default=10, cast=int
    )
    if interval_minutes <= 0:
        interval_minutes = 10
    audience_scope = (
        config("LIVE_SCORE_NOTIFICATION_SCOPE", default="all") or "all"
    ).lower()
    round_limit = config("LIVE_SCORE_NOTIFICATION_ROUND_LIMIT", default=20, cast=int)

    while True:
        try:
            await dispatch_live_score_notifications(
                audience_scope=audience_scope, round_limit=round_limit
            )
        except Exception as exc:
            logger.error("live score notification worker failed: %s", exc)
        await asyncio.sleep(interval_minutes * 60)


async def booking_nudge_worker():
    """Daily "book a round" nudges: each golfer gets at most one a day, at or
    after their chosen time, while they have nothing booked soon."""
    interval_seconds = config("BOOKING_NUDGE_INTERVAL_SECONDS", default=300, cast=int)
    while True:
        try:
            sent = await NotificationCenterService(database).run_booking_nudges()
            if sent:
                logger.info("booking nudges sent: %s", sent)
        except Exception as exc:
            logger.error("booking nudge worker failed: %s", exc)
        await asyncio.sleep(max(interval_seconds, 30))


async def account_anonymisation_worker():
    """Anonymises accounts whose in-app deletion is 30+ days old. Claimed
    once per club day in scheduled_job_runs, so every worker can loop."""
    from src.modules.account_deletion.service import run_daily_anonymisation

    interval_minutes = config("ACCOUNT_ANONYMISATION_INTERVAL_MINUTES", default=60, cast=int)
    while True:
        try:
            result = await run_daily_anonymisation(database)
            if result.get("claimed"):
                logger.info("Account anonymisation executed: %s", result)
        except Exception as exc:
            logger.error("Account anonymisation failed: %s", exc)
        await asyncio.sleep(max(interval_minutes, 5) * 60)


async def club_news_worker():
    """Publishes scheduled club news when due and sends event reminders
    (24h / 2h before). Every claim is in the DB, so all uvicorn workers can
    run this loop safely."""
    interval_seconds = config("CLUB_NEWS_WORKER_INTERVAL_SECONDS", default=60, cast=int)
    while True:
        try:
            result = await ClubNewsService(database).run_worker_pass()
            if any(result.values()):
                logger.info("club news worker: %s", result)
        except Exception as exc:
            logger.error("club news worker failed: %s", exc)
        await asyncio.sleep(max(interval_seconds, 15))


async def booking_reminder_worker():
    """Sends golfers' own "remind me to book" reminders when they fall due."""
    interval_seconds = config("BOOKING_REMINDER_INTERVAL_SECONDS", default=60, cast=int)
    while True:
        try:
            sent = await NotificationCenterService(database).send_due_reminders()
            if sent:
                logger.info("booking reminders sent: %s", sent)
        except Exception as exc:
            logger.error("booking reminder worker failed: %s", exc)
        await asyncio.sleep(max(interval_seconds, 15))


async def daily_reports_worker():
    """Emails the daily financial and app statistics reports (System Settings
    -> Reports). Checks every few minutes; each report is claimed once per
    club day in the DB, so only one worker sends it."""
    from src.modules.finance.daily import run_daily_reports

    interval_seconds = config("DAILY_REPORTS_INTERVAL_SECONDS", default=300, cast=int)
    while True:
        try:
            sent = await run_daily_reports(database)
            if sent:
                logger.info("daily reports sent: %s", sent)
        except Exception as exc:
            logger.error("daily reports worker failed: %s", exc)
        await asyncio.sleep(max(interval_seconds, 60))


async def ensure_system_logo_setting():
    try:
        logo_url = await media_service.ensure_app_logo_uploaded()
        if not logo_url:
            return
        await settings_service.set_system_logo_url_if_empty(logo_url)
        logger.info("System logo URL synchronized to settings: %s", logo_url)
    except Exception as exc:
        logger.error("Failed to synchronize system logo setting: %s", exc)


async def ensure_system_website_link_setting():
    try:
        app_base_url = (config("APP_BASE_URL", default="") or "").strip()
        if not app_base_url:
            return
        await settings_service.set_system_website_link_if_empty(app_base_url)
        logger.info("System website link synchronized to settings: %s", app_base_url)
    except Exception as exc:
        logger.error("Failed to synchronize system website link setting: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing application...")
    await database.initialize()
    await redis_pubsub.connect()
    await cache.connect()

    # Register Redis message handlers
    await redis_pubsub.subscribe_to_pattern("user:*", manager.handle_redis_message)
    await redis_pubsub.subscribe_to_pattern("round:*", manager.handle_redis_message)
    await redis_pubsub.subscribe_to_pattern("tournament:*", manager.handle_redis_message)
    await redis_pubsub.subscribe_to_channel("global", manager.handle_redis_message)
    await redis_pubsub.subscribe_to_pattern("dashboard:*", manager.handle_redis_message)
    await redis_pubsub.subscribe_to_channel("tee_times", manager.handle_redis_message)

    asyncio.create_task(redis_pubsub.start_listening())
    asyncio.create_task(sync_payment_accounts())
    asyncio.create_task(sync_membership_plans())
    await ensure_system_website_link_setting()
    await ensure_system_logo_setting()
    if config("ENABLE_MEMBERSHIP_REMINDER_WORKER", default=False, cast=bool):
        asyncio.create_task(membership_expiry_reminder_worker())
    if config("ENABLE_MEMBERSHIP_EXPIRY_SWEEP", default=True, cast=bool):
        asyncio.create_task(membership_expiry_sweep_worker())
    if config("ENABLE_MEMBERSHIP_BILLING_WORKER", default=True, cast=bool):
        asyncio.create_task(membership_billing_worker())
    if config("ENABLE_LIVE_SCORE_NOTIFICATIONS", default=False, cast=bool):
        asyncio.create_task(live_score_notification_worker())
    if config("ENABLE_TEE_TIME_REMINDER_WORKER", default=True, cast=bool):
        asyncio.create_task(tee_time_reminder_worker())
    if config("ENABLE_TOURNAMENT_WAITLIST_REFUND_WORKER", default=True, cast=bool):
        asyncio.create_task(tournament_waitlist_refund_worker())
    if config("ENABLE_BOOKING_NUDGE_WORKER", default=True, cast=bool):
        asyncio.create_task(booking_nudge_worker())
    if config("ENABLE_BOOKING_REMINDER_WORKER", default=True, cast=bool):
        asyncio.create_task(booking_reminder_worker())
    if config("ENABLE_DAILY_REPORTS_WORKER", default=True, cast=bool):
        asyncio.create_task(daily_reports_worker())
    if config("ENABLE_ACCOUNT_ANONYMISATION_WORKER", default=True, cast=bool):
        asyncio.create_task(account_anonymisation_worker())
    if config("ENABLE_CLUB_NEWS_WORKER", default=True, cast=bool):
        asyncio.create_task(club_news_worker())

    logger.info(f"Application started for process {os.getpid()}")

    yield
    logger.info("Shutting down application...")
    await redis_pubsub.stop_listening()
    await cache.disconnect()
    await redis_pubsub.disconnect()
    await database.close()
    logger.info(f"Application stopped for process {os.getpid()}")


app = FastAPI(
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
    lifespan=lifespan,
)

if Instrumentator and config("ENABLE_METRICS", default=True, cast=bool):
    Instrumentator(
        excluded_handlers=["/metrics", "/docs", "/redoc", "/openapi.json"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):
        return JSONResponse(content=exc.detail, status_code=exc.status_code)
    return JSONResponse(
        content={"message": str(exc.detail)},
        status_code=exc.status_code,
    )


@app.middleware("http")
async def add_trailing_slash_middleware(request: Request, call_next):
    path = request.url.path
    if path in {"/metrics", "/metrics/"}:
        return await call_next(request)
    websocket_http_paths = (
        "/broadcast",
        "/channel/",
        "/user/",
    )
    # Keep websocket companion HTTP routes in their declared form to avoid
    # redirect loops between router normalization and path mutation.
    if (
        path != "/"
        and not path.endswith("/")
        and not path.startswith(websocket_http_paths)
    ):
        request.scope["path"] = request.url.path + "/"

    response = await call_next(request)
    return response


FOLLOW_API_PATH = re.compile(r"^/api/v1/rounds/[^/]+/follow/?$")


@app.middleware("http")
async def add_security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if request.url.path.startswith("/follow/") or (
        FOLLOW_API_PATH.match(request.url.path)
        and response.headers.get("content-type", "").startswith("text/html")
    ):
        # The one actual HTML page this API serves — it needs to run its own
        # inline script and fetch its own JSON endpoint, both of which the
        # blanket "default-src 'none'" API baseline below would silently
        # block in a real browser (curl doesn't enforce CSP, so this only
        # shows up once something actually executes the page).
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
            "frame-ancestors 'none'"
        )
    else:
        # API baseline CSP to reduce content injection exposure on accidental browser rendering.
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'"
        )
    if is_prod:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


# Per client IP, counted across all workers (src/core/rate_limit.py).
RATE_LIMIT_RULES = (
    {
        "/api/v1/auth/login/": (30, 60),
        "/api/v1/auth/login/verify/": (20, 60),
        "/api/v1/auth/google/login/": (30, 60),
        "/api/v1/auth/apple/login/": (30, 60),
        "/api/v1/auth/register/": (10, 600),
        "/api/v1/auth/change-password/": (10, 300),
        "/api/v1/auth/validate-invitation-code/": (20, 300),
        "/api/v1/auth/complete-guest-registration/": (10, 300),
        "/api/v1/auth/refresh/": (120, 60),
        "/api/v1/auth/forgot-password/": (5, 300),
        "/api/v1/auth/reset-password/": (10, 300),
        "/api/v1/auth/send-verification-email/": (5, 300),
        "/api/v1/auth/verify-email/": (10, 300),
        "/api/v1/auth/activate/start/": (10, 300),
        "/api/v1/auth/activate/verify/": (20, 300),
        "/api/v1/auth/activate/complete/": (10, 300),
        "/api/v1/account-deletion/request/": (5, 300),
        "/api/v1/account-deletion/confirm/": (10, 300),
        "/api/v1/account-deletion/public-requests/": (5, 600),
        "/api/v1/payments/webhook/": (300, 60),
        "/api/v1/public/website-cms/verify/": (20, 300),
    }
    if rate_limit.ENABLED
    else {}
)
_get_rate_limit_buckets = defaultdict(deque)
_zero_cursor_buckets = defaultdict(deque)

GET_RATE_LIMIT_RULES = (
    (re.compile(r"^/api/v1/rounds/[^/]+/score-events/$"), "round_score_events", 12, 5),
    (re.compile(r"^/api/v1/tournaments/[^/]+/score-events/$"), "tournament_score_events", 12, 5),
    (re.compile(r"^/api/v1/rounds/[^/]+/scores/$"), "round_scores", 10, 5),
    (re.compile(r"^/api/v1/rounds/[^/]+/participants/$"), "round_participants", 8, 5),
    (re.compile(r"^/api/v1/rounds/[^/]+/$"), "round_detail", 8, 5),
    (re.compile(r"^/api/v1/rounds/$"), "round_list", 8, 5),
    (re.compile(r"^/api/v1/memberships/search/$"), "membership_search", 30, 10),
    (re.compile(r"^/api/v1/config/flags/$"), "feature_flags", 30, 60),
    (re.compile(r"^/api/v1/public/news/$"), "public_news", 60, 60),
    (re.compile(r"^/api/v1/public/news/[0-9a-fA-F-]{36}/$"), "public_news_post", 60, 60),
    (re.compile(r"^/api/v1/memberships/public/plans/$"), "public_plans", 60, 60),
)

ZERO_CURSOR_LIMIT = 4
ZERO_CURSOR_WINDOW_SECONDS = 30


def _consume_rate_token(bucket: deque, limit: int, window_seconds: int, now: float) -> bool:
    cutoff = now - window_seconds
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Match the trailing-slash form the inner middleware routes to, or
    # "/auth/login" (no slash) would skip every rule.
    path = request.url.path if request.url.path.endswith("/") else request.url.path + "/"
    method = request.method.upper()
    if method == "POST" and path in RATE_LIMIT_RULES:
        limit, window_seconds = RATE_LIMIT_RULES[path]
        client_ip = request.client.host if request.client else "unknown"
        if not await rate_limit.hit(f"{path}:{client_ip}", limit, window_seconds):
            return JSONResponse(
                status_code=429,
                content={
                    "message": "Too many requests. Please try again later.",
                    "code": "RATE_LIMITED",
                },
                headers={"Retry-After": str(window_seconds)},
            )
    elif method == "GET":
        now = time.time()
        client_ip = request.client.host if request.client else "unknown"
        current_user = getattr(request.state, "current_user", None) or {}
        user_id = (
            str(current_user.get("sub"))
            if isinstance(current_user, dict) and current_user.get("sub")
            else "anon"
        )

        matched_rule = None
        for path_re, route_key, limit, window_seconds in GET_RATE_LIMIT_RULES:
            if path_re.match(path):
                matched_rule = (route_key, limit, window_seconds)
                break

        if matched_rule:
            route_key, limit, window_seconds = matched_rule
            bucket_key = f"{route_key}:{user_id}:{client_ip}"
            bucket = _get_rate_limit_buckets[bucket_key]
            if not _consume_rate_token(bucket, limit, window_seconds, now):
                return JSONResponse(
                    status_code=429,
                    content={
                        "message": "Too many requests. Please slow down and retry shortly.",
                        "code": "RATE_LIMITED",
                        "retry_after": window_seconds,
                    },
                    headers={"Retry-After": str(window_seconds)},
                )

            if route_key in {"round_score_events", "tournament_score_events"}:
                since_seq_raw = request.query_params.get("since_seq", "0")
                try:
                    since_seq = int(since_seq_raw or 0)
                except (TypeError, ValueError):
                    since_seq = 0

                if since_seq == 0:
                    zero_cursor_key = f"zero_cursor:{route_key}:{user_id}:{client_ip}:{path}"
                    zero_cursor_bucket = _zero_cursor_buckets[zero_cursor_key]
                    if not _consume_rate_token(
                        zero_cursor_bucket,
                        ZERO_CURSOR_LIMIT,
                        ZERO_CURSOR_WINDOW_SECONDS,
                        now,
                    ):
                        return JSONResponse(
                            status_code=429,
                            content={
                                "message": "Too many full-sync score event requests. Use incremental cursor updates.",
                                "code": "RATE_LIMITED_ZERO_CURSOR",
                                "retry_after": ZERO_CURSOR_WINDOW_SECONDS,
                            },
                            headers={"Retry-After": str(ZERO_CURSOR_WINDOW_SECONDS)},
                        )
    return await call_next(request)


bypass_auth = config("BYPASS_AUTH", default=False, cast=bool)
if is_prod and bypass_auth:
    raise RuntimeError("BYPASS_AUTH cannot be enabled in production")

# Public routes that don't require authentication
public_routes = {
    "/api/v1/ping/",
    "/api/v1/config/public/",
    # Feature flags for this phone; reads a bearer token itself when present.
    "/api/v1/config/flags/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/favicon.ico",
    "/health",
    "/api/v1/auth/login/",
    "/api/v1/auth/login/verify/",
    "/api/v1/auth/google/login/",
    "/api/v1/auth/apple/login/",
    "/api/v1/auth/register/",
    "/api/v1/auth/refresh/",
    "/api/v1/auth/forgot-password/",
    "/api/v1/auth/reset-password/",
    "/api/v1/auth/verify-email/",
    "/api/v1/auth/validate-invitation-code/",
    "/api/v1/auth/complete-guest-registration/",
    "/api/v1/auth/send-verification-email/",
    "/api/v1/auth/activate/start/",
    "/api/v1/auth/activate/verify/",
    "/api/v1/auth/activate/complete/",
    # Account deletion request form for people without the app (creates a
    # pending ticket only; staff verify before anything is deleted).
    "/api/v1/account-deletion/public-requests/",
    # Legal pages (privacy / terms / club rules) are public reads; staff
    # edits live under /legal/manage/ which this pattern never matches.
    "/api/v1/legal/",
    "^/api/v1/legal/(privacy|terms|club_rules|club-rules)/?$",
    # Public membership/golfer repository endpoints
    "/api/v1/memberships/form/",
    # Public member card by opaque public id (UUID only, so the staff-only
    # PUT /memberships/public/update/ is never matched).
    "^/api/v1/memberships/public/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/?$",
    # Repository: active plans, and join requests from people not listed (staff review).
    "/api/v1/memberships/public/plans/",
    "/api/v1/memberships/public/join/",
    # Members' corrections / family additions (one or several) from the repository (queued for staff review).
    "^/api/v1/memberships/public/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/requests(/members)?/?$",
    "/api/v1/memberships/golfers/ranked/",
    "/api/v1/memberships/golfers/compare/",
    "/api/v1/memberships/search/",
    # Public payment endpoints
    "/api/v1/payments/banks/",
    "/api/v1/payments/webhook/",
    "/api/v1/payments/apple/notifications/",
    "/api/v1/payments/deeplink/resolve/",
    # Public tournament scoreboard read endpoints
    "/api/v1/tournaments/scoreboards/all/",
    "^/api/v1/tournaments/[^/]+/scoreboard/?$",
    "^/api/v1/tournaments/[^/]+/scoreboard/schema/?$",
    "^/api/v1/tournaments/[^/]+/scoreboard/players/[^/]+/?$",
    # "Follow my round" spectator link — round UUID is the link's secret,
    # same public-by-ID model as the tournament scoreboard routes above.
    "^/api/v1/rounds/[^/]+/follow/?$",
    "^/api/v1/rounds/[^/]+/follow/scorecard/?$",
    "^/follow/[^/]+/?$",
    # Shared achievement verification — the share code is the secret.
    "^/api/v1/public/achievements/[^/]+/?$",
    # Public tee-sheet availability for the marketing website (open/taken times, no PII).
    "^/api/v1/tee_times/public/availability/?$",
    # Club news for the public website (published, unexpired posts only).
    "^/api/v1/public/news/?$",
    "^/api/v1/public/news/[0-9a-fA-F-]{36}/?$",
    # The website CMS sign-in check (also needs the site key header).
    "/api/v1/public/website-cms/verify/",
    "/api/v1/ws",
    "/api/v1/ws/",
    "/ws",
    "/ws/",
}

app.add_middleware(AuthMiddleware, bypass_auth=bypass_auth, public_routes=public_routes)

app.add_middleware(
    ErrorMiddleware,
    default_error_message="Something went wrong",
    default_error_code=500,
    include_request_info=False,
)

app.add_middleware(SessionMiddleware, secret_key=config("SECRET_KEY"))

origins = [origin.strip() for origin in config("ALLOWED_ORIGINS", default="*").split(",") if origin.strip()]
if is_prod and "*" in origins:
    raise RuntimeError("ALLOWED_ORIGINS cannot include '*' in production")
allow_credentials = True
if "*" in origins:
    # Browsers should not combine wildcard origins with credentialed requests.
    allow_credentials = False
    logger.warning("CORS allow_credentials disabled because ALLOWED_ORIGINS contains '*'")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/ping/")
async def health_check():
    return {"status": "ok"}


@app.get("/follow/{round_id}/", response_class=HTMLResponse)
async def follow_round_page(round_id: str):
    """Spectator page for a "Follow my round" share link — the page itself
    just fetches the public JSON endpoint client-side and polls it."""
    return render_follow_page(round_id)


api = APIRouter(prefix="/api/v1")


api.include_router(auth, prefix="/auth", tags=["Authentication"])
api.include_router(public_config, prefix="/config", tags=["Config"])
api.include_router(account, prefix="/accounts", tags=["Accounts"])
api.include_router(notification, prefix="/notifications", tags=["Notifications"])
# After the account notification router: its fixed paths (unread-count,
# broadcast...) must win over this router's GET /{notification_id}/.
api.include_router(notification_center, prefix="/notifications", tags=["Notifications"])
api.include_router(club_news, prefix="/club-news", tags=["Club News"])
api.include_router(mail, prefix="/mail", tags=["Mail"])
api.include_router(tee_time, prefix="/tee_times", tags=["Tee Times"])
api.include_router(round, prefix="/rounds", tags=["Rounds"])
api.include_router(tournament, prefix="/tournaments", tags=["Tournaments"])
api.include_router(payment, prefix="/payments", tags=["Payments"])
api.include_router(messaging, prefix="/messaging", tags=["Messaging"])
api.include_router(media, prefix="/media", tags=["Media"])
api.include_router(membership, prefix="/memberships", tags=["Memberships"])
api.include_router(dashboard, prefix="/dashboard", tags=["Dashboard"])
api.include_router(scorecard, prefix="/scorecards", tags=["Scorecards"])
api.include_router(tee_box, prefix="/tee_boxes", tags=["Tee Boxes"])
api.include_router(public_router, prefix="/public", tags=["Public"])
api.include_router(website_cms_public, prefix="/public/website-cms", tags=["Public"])
api.include_router(website_cms_admin, prefix="/settings/website-cms", tags=["Settings"])
api.include_router(profile_completion, prefix="/profile-completion", tags=["Profile Completion"])
api.include_router(account_contacts, prefix="/account-contacts", tags=["Account Contacts"])
api.include_router(account_deletion, prefix="/account-deletion", tags=["Account Deletion"])
api.include_router(legal, prefix="/legal", tags=["Legal"])
api.include_router(access, prefix="/access", tags=["Access"])
api.include_router(support, prefix="/support", tags=["Support"])
api.include_router(finance, prefix="/finance", tags=["Finance"])
api.include_router(collection)
app.include_router(api)
app.include_router(websocket, tags=["WebSocket"])


if __name__ == "__main__":
    logger.info("Starting the server")
    port = int(config("APP_PORT", default=8000))
    reload = False if is_prod else True
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=reload)
