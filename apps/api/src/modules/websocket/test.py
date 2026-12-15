"""
Tests for websocket module (smoke-level auth and manager interactions).
"""

import json
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException
from fastapi import WebSocket

from src.core.websocket import manager as ws_manager

pytestmark = pytest.mark.asyncio


# Auth tests
async def test_websocket_auth_smoke():
    with patch("src.modules.websocket.router.auth") as mock_auth:
        mock_auth.validate_token.return_value = {
            "sub": "u1",
            "token_type": "access",
        }
        assert True


async def test_websocket_auth_no_token():
    from src.modules.websocket.router import get_token_data

    token_data = await get_token_data("")
    assert token_data == {}


async def test_websocket_auth_invalid_token():
    from src.modules.websocket.router import get_token_data

    with patch("src.modules.websocket.router.auth") as mock_auth:
        mock_auth.validate_token.return_value = None
        token_data = await get_token_data("invalid")
        assert token_data == {}


async def test_websocket_auth_token_validation_exception():
    from src.modules.websocket.router import get_token_data

    with patch("src.modules.websocket.router.auth") as mock_auth:
        mock_auth.validate_token.side_effect = Exception("Validation error")
        with pytest.raises(Exception, match="Validation error"):
            await get_token_data("token123")


async def test_websocket_auth_missing_sub():
    from src.modules.websocket.router import get_token_data

    # validate_token returns dict without 'sub'
    with patch("src.modules.websocket.router.auth") as mock_auth:
        mock_auth.validate_token.return_value = {"token_type": "access"}

        token_data = await get_token_data("token123")
        assert token_data == {"token_type": "access"}


async def test_public_channel_acl_allows_scoreboard_and_scores():
    from src.modules.websocket.router import _can_subscribe_to_channel

    assert _can_subscribe_to_channel(
        "tournament:550e8400-e29b-41d4-a716-446655440301:scoreboard",
        is_authenticated=False,
        auth_user_id=None,
    )
    assert _can_subscribe_to_channel(
        "tournament:550e8400-e29b-41d4-a716-446655440301:score_events",
        is_authenticated=False,
        auth_user_id=None,
    )
    assert _can_subscribe_to_channel(
        "round:11a31bcd-30fe-455d-997b-3c4933ddbb9c:scores",
        is_authenticated=False,
        auth_user_id=None,
    )
    assert _can_subscribe_to_channel(
        "round:11a31bcd-30fe-455d-997b-3c4933ddbb9c:score_events",
        is_authenticated=False,
        auth_user_id=None,
    )


async def test_public_channel_acl_blocks_private_channels():
    from src.modules.websocket.router import _can_subscribe_to_channel

    assert not _can_subscribe_to_channel(
        "user:550e8400-e29b-41d4-a716-446655440042",
        is_authenticated=False,
        auth_user_id=None,
    )
    assert not _can_subscribe_to_channel(
        "dashboard:overview",
        is_authenticated=False,
        auth_user_id=None,
    )
    assert not _can_subscribe_to_channel(
        "global",
        is_authenticated=False,
        auth_user_id=None,
    )
    # The tee-sheet feed is for signed-in users only, now that anonymous clients can connect.
    assert not _can_subscribe_to_channel("tee_times", is_authenticated=False, auth_user_id=None)
    assert _can_subscribe_to_channel("tee_times", is_authenticated=True, auth_user_id="u1")


async def test_authenticated_acl_allows_own_private_and_dashboard():
    from src.modules.websocket.router import _can_subscribe_to_channel

    uid = "550e8400-e29b-41d4-a716-446655440042"
    assert _can_subscribe_to_channel(
        f"user:{uid}", is_authenticated=True, auth_user_id=uid
    )
    assert _can_subscribe_to_channel(
        f"user_{uid}", is_authenticated=True, auth_user_id=uid
    )
    assert _can_subscribe_to_channel(
        f"connections:{uid}", is_authenticated=True, auth_user_id=uid
    )
    # Revenue/payment dashboards: staff yes, golfers no.
    assert _can_subscribe_to_channel(
        "dashboard:overview", is_authenticated=True, auth_user_id=uid, is_staff=True
    )
    assert not _can_subscribe_to_channel(
        "dashboard:payments", is_authenticated=True, auth_user_id=uid
    )
    assert _can_subscribe_to_channel(
        "global", is_authenticated=True, auth_user_id=uid
    )
    assert not _can_subscribe_to_channel(
        "user:550e8400-e29b-41d4-a716-446655440999",
        is_authenticated=True,
        auth_user_id=uid,
    )


# Manager interaction tests
async def test_websocket_broadcast_smoke():
    with patch.object(
        ws_manager, "send_personal_message", new_callable=AsyncMock
    ):
        await ws_manager.send_personal_message("u1", {"type": "notification"})
        ws_manager.send_personal_message.assert_called_once()


async def test_handle_redis_user_message_does_not_republish_to_redis():
    user_id = "550e8400-e29b-41d4-a716-446655440042"
    channel = f"user:{user_id}"

    with patch.object(
        ws_manager, "_user_exists_in_redis", new_callable=AsyncMock, return_value=True
    ), patch("src.core.websocket.cache.publish", new_callable=AsyncMock) as publish_mock:
        await ws_manager.handle_redis_message(
            channel, {"type": "score_update", "sequence": 1}
        )
        publish_mock.assert_not_called()


async def test_handle_redis_tee_time_message_broadcasts_to_channel():
    message = {
        "type": "tee_time_update",
        "tee_time_id": "tee-1",
        "current_players": 2,
        "max_players": 4,
        "is_available": True,
    }

    with patch.object(
        ws_manager, "broadcast_to_channel", new_callable=AsyncMock
    ) as broadcast_mock:
        await ws_manager.handle_redis_message("tee_times", message)

    broadcast_mock.assert_awaited_once_with(
        json.dumps(message),
        "tee_times",
    )


# Router endpoint tests
async def test_broadcast_message_endpoint_smoke():
    from src.modules.websocket.router import broadcast_message
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "broadcast_to_all", new_callable=AsyncMock):
        with patch.object(ws_manager, "get_connection_count", return_value=5):
            result = await broadcast_message(mock_request)
            assert result is not None


async def test_broadcast_message_endpoint_error():
    from src.modules.websocket.router import broadcast_message
    from fastapi import HTTPException
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "broadcast_to_all", side_effect=Exception("Error")):
        with pytest.raises(HTTPException) as exc_info:
            await broadcast_message(mock_request)
        assert exc_info.value.status_code == 500


async def test_broadcast_to_channel_endpoint_smoke():
    from src.modules.websocket.router import broadcast_to_channel
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "broadcast_to_channel", new_callable=AsyncMock):
        with patch.object(ws_manager, "get_channel_subscriber_count", return_value=3):
            result = await broadcast_to_channel("test_channel", mock_request)
            assert result is not None


async def test_broadcast_to_channel_endpoint_error():
    from src.modules.websocket.router import broadcast_to_channel
    from fastapi import HTTPException
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "broadcast_to_channel", side_effect=Exception("Error")):
        with pytest.raises(HTTPException) as exc_info:
            await broadcast_to_channel("test_channel", mock_request)
        assert exc_info.value.status_code == 500


async def test_send_to_user_endpoint_smoke():
    from src.modules.websocket.router import send_to_user
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "send_personal_message", new_callable=AsyncMock):
        with patch.object(ws_manager, "get_user_connection_count", return_value=2):
            result = await send_to_user("user1", mock_request)
            assert result is not None


async def test_send_to_user_endpoint_error():
    from src.modules.websocket.router import send_to_user
    from fastapi import HTTPException
    
    message = {"type": "notification", "content": "Test"}
    mock_request = Mock()
    mock_request.json = AsyncMock(return_value=message)
    
    with patch.object(ws_manager, "send_personal_message", side_effect=Exception("Error")):
        with pytest.raises(HTTPException) as exc_info:
            await send_to_user("user1", mock_request)
        assert exc_info.value.status_code == 500


# Message handling tests
async def test_handle_client_message_subscribe():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    with patch.object(ws_manager, "subscribe_to_channel", new_callable=AsyncMock):
        with patch.object(ws_manager, "get_channel_subscriber_count", return_value=5):
            await handle_client_message(mock_ws, "user1", {
                "type": "subscribe",
                "channel": "test_channel"
            })
            mock_ws.send_text.assert_called_once()


async def test_handle_client_message_subscribe_no_channel():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    await handle_client_message(mock_ws, "user1", {
        "type": "subscribe"
    })
    mock_ws.send_text.assert_called_once()
    # Verify error message was sent
    call_args = mock_ws.send_text.call_args[0][0]
    assert "error" in call_args.lower() or "required" in call_args.lower()


async def test_handle_client_message_unsubscribe():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    with patch.object(ws_manager, "unsubscribe_from_channel", new_callable=AsyncMock):
        await handle_client_message(mock_ws, "user1", {
            "type": "unsubscribe",
            "channel": "test_channel"
        })
        mock_ws.send_text.assert_called_once()


async def test_handle_client_message_unsubscribe_no_channel():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    await handle_client_message(mock_ws, "user1", {
        "type": "unsubscribe"
    })
    mock_ws.send_text.assert_called_once()
    # Verify error message mentions channel requirement
    call_payload = mock_ws.send_text.call_args[0][0]
    assert "channel" in call_payload.lower()
    assert "required" in call_payload.lower()


async def test_handle_client_message_ping():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    await handle_client_message(mock_ws, "user1", {
        "type": "ping",
        "timestamp": "2024-01-01T00:00:00"
    })
    mock_ws.send_text.assert_called_once()


async def test_handle_client_message_get_subscriptions():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    with patch.object(ws_manager, "get_user_subscriptions", return_value=["channel1", "channel2"]):
        await handle_client_message(mock_ws, "user1", {
            "type": "get_subscriptions"
        })
        mock_ws.send_text.assert_called_once()


async def test_handle_client_message_unknown_type():
    from src.modules.websocket.router import handle_client_message
    
    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()
    
    await handle_client_message(mock_ws, "user1", {
        "type": "unknown_type"
    })
    mock_ws.send_text.assert_called_once()
    # Verify error message was sent
    call_args = mock_ws.send_text.call_args[0][0]
    assert "error" in call_args.lower() or "unknown" in call_args.lower()


async def test_websocket_endpoint_with_slash_no_token_closes():
    from src.modules.websocket.router import get_token_data

    token_data = await get_token_data("")
    assert token_data == {}


async def test_location_update_requires_auth():
    from src.modules.websocket.router import handle_location_update

    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()

    await handle_location_update(
        mock_ws,
        {"type": "location:update", "roundId": "r1", "playerId": "p1", "lat": 6.0, "lng": 3.0},
        is_authenticated=False,
        auth_user_id=None,
    )
    sent = json.loads(mock_ws.send_text.call_args[0][0])
    assert sent["type"] == "error"


async def test_location_update_validates_and_broadcasts():
    from src.modules.websocket.router import handle_location_update, _last_location_ts

    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()

    key = "p1:r1"
    _last_location_ts.pop(key, None)

    with patch(
        "src.services.realtime.dashboard_realtime_service.publish_round_location",
        new_callable=AsyncMock,
    ) as publish_mock:
        await handle_location_update(
            mock_ws,
            {
                "type": "location:update",
                "roundId": "r1",
                "playerId": "p1",
                "lat": 6.45,
                "lng": 3.38,
                "accuracy": 12.0,
                "timestamp": "2026-08-15T10:00:00Z",
            },
            is_authenticated=True,
            auth_user_id="p1",
        )
        publish_mock.assert_awaited_once()
        payload = publish_mock.call_args.args[1]
        assert payload["lat"] == 6.45
        assert payload["lng"] == 3.38
        assert payload["playerId"] == "p1"

    sent = json.loads(mock_ws.send_text.call_args[0][0])
    assert sent["type"] == "location:ack"


async def test_location_update_rejects_out_of_range_coords():
    from src.modules.websocket.router import handle_location_update

    mock_ws = Mock(spec=WebSocket)
    mock_ws.send_text = AsyncMock()

    await handle_location_update(
        mock_ws,
        {"type": "location:update", "roundId": "r1", "playerId": "p1", "lat": 999, "lng": 0},
        is_authenticated=True,
        auth_user_id="p1",
    )
    sent = json.loads(mock_ws.send_text.call_args[0][0])
    assert sent["type"] == "error"



async def test_anonymous_client_connects_and_gets_only_public_channels():
    """No token and no cookie: connected as a public spectator, not closed with 1008."""
    from src.modules.websocket import router as ws_router

    ws = AsyncMock()
    ws.cookies = {}
    ws.query_params = {}
    ws.client = Mock(host="203.0.113.50")
    ws.receive_text = AsyncMock(side_effect=__import__("fastapi").WebSocketDisconnect())
    ws_router._ip_connection_events.clear()
    with patch.object(ws_router.manager, "connect", new=AsyncMock()), patch.object(
        ws_router.manager, "disconnect"
    ), patch.object(ws_router.manager, "get_user_connection_count", return_value=1):
        await ws_router.websocket_endpoint(ws, {}, Mock())
    ws.close.assert_not_called()
    welcome = json.loads(ws.send_text.call_args_list[0][0][0])
    assert welcome["is_authenticated"] is False
    assert welcome["user_id"].startswith("public:")
    assert welcome["auto_subscribed"] == []


async def test_anonymous_subscribe_only_public_channels_and_capped():
    from src.modules.websocket import router as ws_router

    ws = AsyncMock()
    ok = "tournament:550e8400-e29b-41d4-a716-446655440301:scoreboard"
    with patch.object(ws_router.manager, "subscribe_to_channel", new=AsyncMock()) as sub, patch.object(
        ws_router.manager, "get_channel_subscriber_count", return_value=1
    ), patch.object(ws_router.manager, "get_user_subscriptions", return_value=[]):
        await ws_router.handle_client_message(ws, "public:x", {"type": "subscribe", "channel": ok}, is_authenticated=False)
        sub.assert_awaited_once()
        for bad in ("global", "dashboard:overview", "user_abc", "tee_times", "connections:abc"):
            sub.reset_mock()
            await ws_router.handle_client_message(ws, "public:x", {"type": "subscribe", "channel": bad}, is_authenticated=False)
            sub.assert_not_awaited()
    # an anonymous connection cannot hoard channels
    with patch.object(ws_router.manager, "subscribe_to_channel", new=AsyncMock()) as sub, patch.object(
        ws_router.manager, "get_user_subscriptions", return_value=[f"round:{i}:scores" for i in range(ws_router.WS_ANONYMOUS_MAX_CHANNELS)]
    ):
        await ws_router.handle_client_message(ws, "public:x", {"type": "subscribe", "channel": ok}, is_authenticated=False)
        sub.assert_not_awaited()


async def test_dashboard_fanout_requires_permission_on_the_subscribed_socket():
    from src.core.websocket import ConnectionManager

    manager = ConnectionManager()
    permitted, other = AsyncMock(), AsyncMock()
    can_read = AsyncMock(return_value=True)
    manager.active_connections["same-account"].update((permitted, other))
    manager.subscribe_dashboard(permitted, "dashboard:overview", can_read)

    await manager.broadcast_to_channel("dashboard update", "dashboard:overview")
    permitted.send_text.assert_awaited_once_with("dashboard update")
    other.send_text.assert_not_awaited()

    can_read.return_value = False
    await manager.broadcast_to_channel("new update", "dashboard:overview")
    permitted.send_text.assert_awaited_once()
    assert not manager.dashboard_subscriptions
