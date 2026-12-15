import json
import logging
import re
import asyncio
from uuid import uuid4
from collections import defaultdict, deque
from time import monotonic
from typing import Any, Deque, Dict

from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import JSONResponse
from oguild.log import Logger
from oguild.response import Error, Ok
from decouple import config

from src import Database, get_db
from src.core import web_session
from src.core.auth import auth
from src.core.middleware import get_current_user
from src.core.websocket import manager
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, has_access, load_access, require_access
from src.core.bearer_session import resolve_bearer_session

logger = Logger("websocket").get_logger()

websocket = APIRouter()

WS_IDLE_TIMEOUT_SECONDS = config("WS_IDLE_TIMEOUT_SECONDS", default=180, cast=int)
WS_CONNECT_RATE_LIMIT_PER_MIN = config(
    "WS_CONNECT_RATE_LIMIT_PER_MIN", default=30, cast=int
)
WS_SUBSCRIBE_RATE_LIMIT_PER_MIN = config(
    "WS_SUBSCRIBE_RATE_LIMIT_PER_MIN", default=120, cast=int
)

WS_ANONYMOUS_MAX_CHANNELS = config("WS_ANONYMOUS_MAX_CHANNELS", default=6, cast=int)

_ip_connection_events: Dict[str, Deque[float]] = defaultdict(deque)
_connection_subscribe_events: Dict[str, Deque[float]] = defaultdict(deque)

WS_LOCATION_THROTTLE_SECONDS = config(
    "WS_LOCATION_THROTTLE_SECONDS", default=10, cast=float
)
_last_location_ts: Dict[str, float] = {}


PUBLIC_CHANNEL_PATTERNS = (
    re.compile(r"^tournament:[0-9a-fA-F-]+:scoreboard$"),
    re.compile(r"^tournament:[0-9a-fA-F-]+:score_events$"),
    re.compile(r"^round:[0-9a-fA-F-]+:scores$"),
    re.compile(r"^round:[0-9a-fA-F-]+:score_events$"),
)


def _is_public_channel(channel: str) -> bool:
    if not isinstance(channel, str) or not channel:
        return False
    return any(pattern.match(channel) for pattern in PUBLIC_CHANNEL_PATTERNS)


def _can_subscribe_to_channel(
    channel: str, *, is_authenticated: bool, auth_user_id: str | None, is_staff: bool = False
) -> bool:
    # The scoreboard and score-event channels are open to anyone (the public
    # website and scoreboard pages); everything else needs a signed-in user.
    if _is_public_channel(channel):
        return True
    if not is_authenticated or not auth_user_id:
        return False
    if channel in {"tee_times", "global"}:
        return True
    # Dashboard channels carry revenue and payment summaries: console staff only.
    if channel.startswith("dashboard:"):
        return is_staff
    if channel in {f"user:{auth_user_id}", f"user_{auth_user_id}"}:
        return True
    if channel == f"connections:{auth_user_id}":
        return True

    return False


def _allow_rate(
    bucket: Deque[float], limit: int, window_seconds: int = 60
) -> bool:
    now = monotonic()
    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


async def get_token_data(token: str | None = Query(default=None)) -> Dict[str, Any]:
    """
    Validate optional WebSocket token and return token data.
    """
    if not token:
        return {}

    token_data = auth.validate_token(token, required_type="access")
    if not token_data:
        return {}

    return token_data


@websocket.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token_data: Dict[str, Any] = Depends(get_token_data),
    db: Database = Depends(get_db),
):
    """
    WebSocket endpoint for real-time notifications.
    Authentication is handled via dependency.
    """
    cookie = websocket.cookies.get(web_session.COOKIE_NAME)
    bearer = bool(websocket.query_params.get("token"))
    if bearer:
        try:
            token_data = await resolve_bearer_session(db, token_data)
        except Exception:
            token_data = None
    elif cookie:
        token_data = (
            await web_session.resolve_session_cookie(db, cookie)
            if web_session.same_origin(websocket) else None
        )
    else:
        token_data = {}
    if (bearer or cookie) and not token_data:
        await websocket.close(code=1008, reason="Invalid or expired session")
        return

    async def can_read_dashboard():
        if not cookie or bearer:
            return False
        user = await web_session.resolve_session_cookie(db, cookie, touch=False)
        return bool(user and has_access(await load_access(db, user["sub"]), "dashboard", VIEW))

    auth_user_id = token_data.get("sub")
    is_authenticated = bool(auth_user_id)
    is_staff = await can_read_dashboard()
    user_id = str(auth_user_id) if is_authenticated else f"public:{uuid4()}"
    connection_id = str(uuid4())
    client_ip = (
        websocket.client.host
        if getattr(websocket, "client", None) and websocket.client
        else "unknown"
    )

    if not _allow_rate(
        _ip_connection_events[client_ip], WS_CONNECT_RATE_LIMIT_PER_MIN
    ):
        await websocket.close(code=1008, reason="Connection rate limit exceeded")
        return

    await manager.connect(websocket, user_id)

    try:
        auto_subscribed: list[str] = []
        if is_authenticated:
            personal_channel = f"user_{auth_user_id}"
            global_channel = "global"
            for channel in (personal_channel, global_channel):
                await manager.subscribe_to_channel(user_id, channel)
                auto_subscribed.append(channel)
            if is_staff:
                manager.subscribe_dashboard(websocket, "dashboard:overview", can_read_dashboard)
                auto_subscribed.append("dashboard:overview")

        welcome_message = {
            "type": "connection",
            "message": "success",
            "user_id": user_id,
            "is_authenticated": is_authenticated,
            "connection_count": manager.get_user_connection_count(user_id),
            "auto_subscribed": auto_subscribed,
        }
        await websocket.send_text(json.dumps(welcome_message))

        while True:
            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(), timeout=WS_IDLE_TIMEOUT_SECONDS
                )
                message = json.loads(data)

                await handle_client_message(
                    websocket,
                    user_id,
                    message,
                    is_authenticated=is_authenticated,
                    auth_user_id=str(auth_user_id) if auth_user_id else None,
                    connection_id=connection_id,
                    is_staff=is_staff,
                    dashboard_access=can_read_dashboard,
                )

            except WebSocketDisconnect:
                break
            except asyncio.TimeoutError:
                try:
                    await websocket.close(code=1000, reason="Idle timeout")
                finally:
                    break
            except json.JSONDecodeError:
                error_message = {
                    "type": "error",
                    "message": "Invalid JSON format",
                }
                await websocket.send_text(json.dumps(error_message))
            except Exception as e:
                logger.error(f"Error handling WebSocket message: {e}")
                logger.error(f"Exception type: {type(e)}")
                logger.error(f"Exception details: {str(e)}")
                error_message = {
                    "type": "error",
                    "message": "Internal server error",
                }
                try:
                    await websocket.send_text(json.dumps(error_message))
                except Exception as send_error:
                    logger.error(f"Error sending error message: {send_error}")
                    break

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for user {user_id}")
    except Exception as e:
        logger.error(
            f"Unexpected error in WebSocket loop for user {user_id}: {e}"
        )
        logger.error(f"Exception type: {type(e)}")
    finally:
        logger.debug(f"Cleaning up WebSocket connection for user {user_id}")
        _connection_subscribe_events.pop(connection_id, None)
        manager.disconnect(websocket, user_id)


@websocket.websocket("/ws/")
async def websocket_endpoint_with_slash(
    websocket: WebSocket,
    token_data: Dict[str, Any] = Depends(get_token_data),
    db: Database = Depends(get_db),
):
    """
    WebSocket endpoint with trailing slash for compatibility.
    """
    return await websocket_endpoint(websocket, token_data, db)


async def handle_client_message(
    websocket: WebSocket,
    user_id: str,
    message: Dict[str, Any],
    *,
    is_authenticated: bool = False,
    auth_user_id: str | None = None,
    connection_id: str | None = None,
    is_staff: bool = False,
    dashboard_access=None,
):
    """
    Handle messages received from WebSocket clients.
    """
    message_type = message.get("type")

    if message_type in {"subscribe", "unsubscribe"}:
        channel = message.get("channel")
        if isinstance(channel, str) and channel.startswith("dashboard:"):
            if message_type == "subscribe":
                if connection_id and not _allow_rate(
                    _connection_subscribe_events[connection_id], WS_SUBSCRIBE_RATE_LIMIT_PER_MIN,
                ):
                    await websocket.send_text(json.dumps({"type": "error", "message": "Subscribe rate limit exceeded"}))
                    return
                if not dashboard_access or not await dashboard_access():
                    await websocket.send_text(json.dumps({"type": "error", "message": "Not allowed to subscribe to this channel"}))
                    return
                manager.subscribe_dashboard(websocket, channel, dashboard_access)
                await websocket.send_text(json.dumps({"type": "subscription", "channel": channel}))
            else:
                manager.unsubscribe_dashboard(websocket, channel)
                await websocket.send_text(json.dumps({"type": "unsubscription", "channel": channel}))
            return

    if message_type == "subscribe":
        channel = message.get("channel")
        if channel:
            if connection_id:
                if not _allow_rate(
                    _connection_subscribe_events[connection_id],
                    WS_SUBSCRIBE_RATE_LIMIT_PER_MIN,
                ):
                    error_response = {
                        "type": "error",
                        "message": "Subscribe rate limit exceeded",
                    }
                    await websocket.send_text(json.dumps(error_response))
                    return

            if not _can_subscribe_to_channel(
                channel,
                is_authenticated=is_authenticated,
                auth_user_id=auth_user_id,
                is_staff=is_staff,
            ):
                error_response = {
                    "type": "error",
                    "message": "Not allowed to subscribe to this channel",
                    "channel": channel,
                }
                await websocket.send_text(json.dumps(error_response))
                return

            if not is_authenticated and len(manager.get_user_subscriptions(user_id) or []) >= WS_ANONYMOUS_MAX_CHANNELS:
                await websocket.send_text(
                    json.dumps({"type": "error", "message": "Too many channels for an anonymous connection", "channel": channel})
                )
                return

            await manager.subscribe_to_channel(user_id, channel)

            response = {
                "type": "subscription",
                "message": f"Subscribed to channel: {channel}",
                "channel": channel,
                "subscriber_count": manager.get_channel_subscriber_count(
                    channel
                ),
            }
            await websocket.send_text(json.dumps(response))
        else:
            error_response = {
                "type": "error",
                "message": "Channel is required for subscription",
            }
            await websocket.send_text(json.dumps(error_response))

    elif message_type == "unsubscribe":
        channel = message.get("channel")
        if channel:
            if not _can_subscribe_to_channel(
                channel,
                is_authenticated=is_authenticated,
                auth_user_id=auth_user_id,
                is_staff=is_staff,
            ):
                error_response = {
                    "type": "error",
                    "message": "Not allowed to unsubscribe from this channel",
                    "channel": channel,
                }
                await websocket.send_text(json.dumps(error_response))
                return

            await manager.unsubscribe_from_channel(user_id, channel)

            response = {
                "type": "subscription",
                "message": f"Unsubscribed from channel: {channel}",
                "channel": channel,
            }
            await websocket.send_text(json.dumps(response))
        else:
            error_response = {
                "type": "error",
                "message": "Channel is required for unsubscription",
            }
            await websocket.send_text(json.dumps(error_response))

    elif message_type == "ping":
        pong_response = {"type": "pong", "timestamp": message.get("timestamp")}
        await websocket.send_text(json.dumps(pong_response))

    elif message_type == "get_subscriptions":
        subscriptions = manager.get_user_subscriptions(user_id)
        response = {"type": "subscriptions", "subscriptions": subscriptions}
        await websocket.send_text(json.dumps(response))

    elif message_type == "location:update":
        await handle_location_update(
            websocket,
            message,
            is_authenticated=is_authenticated,
            auth_user_id=auth_user_id,
        )

    else:
        error_response = {
            "type": "error",
            "message": f"Unknown message type: {message_type}",
        }
        await websocket.send_text(json.dumps(error_response))


async def handle_location_update(
    websocket: WebSocket,
    message: Dict[str, Any],
    *,
    is_authenticated: bool,
    auth_user_id: str | None,
):
    """
    Accept and fan out a per-player on-course location update.

    Throttled to one accepted update per player per ~10s so a flaky GPS fix
    or a misbehaving watch cannot flood the channel every client is subscribed
    to. Only authenticated users may report location (scores/broadcast are
    already gated; location would otherwise enable open-ended tracking).
    """
    if not is_authenticated or not auth_user_id:
        error_response = {
            "type": "error",
            "message": "Authentication required to report location",
        }
        await websocket.send_text(json.dumps(error_response))
        return

    round_id = message.get("roundId") or message.get("round_id")
    player_id = message.get("playerId") or message.get("player_id")
    lat = message.get("lat")
    lng = message.get("lng")
    accuracy = message.get("accuracy")

    if not round_id or not player_id:
        error_response = {
            "type": "error",
            "message": "roundId and playerId are required for location updates",
        }
        await websocket.send_text(json.dumps(error_response))
        return

    if str(player_id) != auth_user_id:
        await websocket.send_text(json.dumps({"type": "error", "message": "Location must belong to the signed-in player"}))
        return

    try:
        lat = float(lat)
        lng = float(lng)
    except (TypeError, ValueError):
        error_response = {
            "type": "error",
            "message": "lat and lng must be numeric",
        }
        await websocket.send_text(json.dumps(error_response))
        return

    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        error_response = {
            "type": "error",
            "message": "lat/lng out of range",
        }
        await websocket.send_text(json.dumps(error_response))
        return

    key = f"{player_id}:{round_id}"
    now = monotonic()
    last = _last_location_ts.get(key, 0.0)
    if now - last < WS_LOCATION_THROTTLE_SECONDS:
        error_response = {
            "type": "error",
            "message": "Location update throttled",
            "retry_after": round(WS_LOCATION_THROTTLE_SECONDS, 1),
        }
        await websocket.send_text(json.dumps(error_response))
        return
    _last_location_ts[key] = now

    from src.services.realtime import dashboard_realtime_service

    location_payload = {
        "playerId": str(player_id),
        "lat": lat,
        "lng": lng,
        "accuracy": round(float(accuracy or 0.0), 1),
        "timestamp": message.get("timestamp"),
    }
    await dashboard_realtime_service.publish_round_location(
        str(round_id), location_payload
    )

    await websocket.send_text(
        json.dumps({"type": "location:ack", "roundId": str(round_id)})
    )


@websocket.post("/broadcast")
async def broadcast_message(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Broadcast a message to all connected users.
    """
    try:
        if isinstance(current_user, dict):
            require_access(current_user, 'broadcasts', MANAGE)
        message = serialize_request(await request.json())
        message_text = json.dumps(message)
        await manager.broadcast_to_all(message_text)

        return Ok(
            data={
                "message": "Message broadcasted successfully",
                "recipient_count": manager.get_connection_count(),
            }
        )
    except Exception as e:
        logger.error(f"Error broadcasting message: {e}")
        raise Error("Failed to broadcast message", 500)


@websocket.post("/channel/{channel}/broadcast")
async def broadcast_to_channel(
    channel: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Broadcast a message to all users subscribed to a specific channel.
    """
    try:
        if isinstance(current_user, dict):
            require_access(current_user, 'broadcasts', MANAGE)
        message = serialize_request(await request.json())
        message_text = json.dumps(message)
        await manager.broadcast_to_channel(message_text, channel)

        subscriber_count = manager.get_channel_subscriber_count(channel)

        return Ok(
            data={
                "message": f"Message broadcasted to channel: {channel}",
                "channel": channel,
                "subscriber_count": subscriber_count,
            }
        )
    except Exception as e:
        logger.error(f"Error broadcasting to channel {channel}: {e}")
        raise Error(f"Failed to broadcast to channel {channel}", 500)


@websocket.post("/user/{user_id}/send")
async def send_to_user(
    user_id: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Send a message to a specific user.
    """
    try:
        if isinstance(current_user, dict):
            require_access(current_user, 'broadcasts', MANAGE)
        message = serialize_request(await request.json())
        message_text = json.dumps(message)
        await manager.send_personal_message(message_text, user_id)

        connection_count = manager.get_user_connection_count(user_id)

        return Ok(
            data={
                "message": f"Message sent to user: {user_id}",
                "user_id": user_id,
                "connection_count": connection_count,
            }
        )
    except Exception as e:
        logger.error(f"Error sending message to user {user_id}: {e}")
        raise Error(f"Failed to send message to user {user_id}", 500)
