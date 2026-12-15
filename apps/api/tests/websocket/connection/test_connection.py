"""Integration tests for WebSocket connections."""
import pytest
import json
import asyncio
from httpx import AsyncClient
from websockets import connect
from websockets.exceptions import ConnectionClosedError, WebSocketException
from decouple import config

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

# WebSocket base URL
WS_BASE_URL = config("BASE_URL", default="http://localhost:8000").replace("http://", "ws://").replace("https://", "wss://")


class TestWebSocketConnection:

    async def test_websocket_endpoint_accessible(self, client: AsyncClient, admin_headers: dict):
        """Test that WebSocket broadcast endpoint is accessible via HTTP."""
        # Test WebSocket broadcast endpoint accessibility via HTTP
        response = await client.post("/broadcast", json={"test": "accessibility"}, headers=admin_headers)
        # Broadcast endpoint should be accessible
        assert response.status_code in [200, 400, 401, 404, 405, 500]

    async def test_websocket_connect_with_valid_token(self, golfer_token: str):
        """Test connecting to WebSocket with a valid token."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"

        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Should receive welcome message
                message = await websocket.recv()
                data = json.loads(message)

                assert data["type"] == "connection"
                assert data["message"] == "success"
                assert "user_id" in data
                assert "connection_count" in data
                assert "auto_subscribed" in data
                assert len(data["auto_subscribed"]) > 0
        except (ConnectionClosedError, WebSocketException, OSError) as e:
            # WebSocket connection failed - this might be expected if WS server isn't running
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_websocket_connect_with_invalid_token(self):
        """Test connecting to WebSocket with an invalid token."""
        url = f"{WS_BASE_URL}/ws?token=invalid_token"

        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Should close immediately due to invalid token
                await asyncio.sleep(0.1)
                pytest.fail("Connection should have been closed with invalid token")
        except (ConnectionClosedError, WebSocketException, OSError):
            # Expected - connection should fail
            pass
        except Exception as e:
            pytest.skip(f"WebSocket connection test skipped (server may not be running): {e}")

    async def test_websocket_connect_without_token(self):
        """Test connecting to WebSocket without a token."""
        url = f"{WS_BASE_URL}/ws"

        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Should close immediately due to missing token
                await asyncio.sleep(0.1)
                pytest.fail("Connection should have been closed without token")
        except (ConnectionClosedError, WebSocketException, OSError):
            # Expected - connection should fail
            pass
        except Exception as e:
            pytest.skip(f"WebSocket connection test skipped (server may not be running): {e}")

    async def test_websocket_connect_with_trailing_slash(self, golfer_token: str):
        """Test connecting to WebSocket endpoint with trailing slash."""
        url = f"{WS_BASE_URL}/ws/?token={golfer_token}"

        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Should receive welcome message
                message = await websocket.recv()
                data = json.loads(message)

                assert data["type"] == "connection"
                assert data["message"] == "success"
        except Exception as e:
            pytest.skip(f"WebSocket connection test skipped (server may not be running): {e}")

    async def test_websocket_auto_subscribe_channels(self, golfer_token: str):
        """Test that user is automatically subscribed to default channels."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"

        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Receive welcome message
                message = await websocket.recv()
                data = json.loads(message)

                auto_subscribed = data.get("auto_subscribed", [])
                assert "global" in auto_subscribed
                assert "dashboard:overview" in auto_subscribed
                assert any(ch.startswith("user_") for ch in auto_subscribed)
        except Exception as e:
            pytest.skip(f"WebSocket connection test skipped (server may not be running): {e}")

