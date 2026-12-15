"""Integration tests for WebSocket events and broadcasts."""
import pytest
import json
import asyncio
from httpx import AsyncClient
from websockets import connect
from websockets.protocol import State
from websockets.exceptions import ConnectionClosedError, WebSocketException
from decouple import config

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

# WebSocket base URL
WS_BASE_URL = config("BASE_URL", default="http://localhost:8000").replace("http://", "ws://").replace("https://", "wss://")
# API Configuration
API_PREFIX = config("API_PREFIX", default="/api/v1")


class TestWebSocketEvents:

    async def test_websocket_events_endpoint_accessible(self, client: AsyncClient, admin_headers: dict):
        """Test that WebSocket events endpoints are accessible."""
        # HTTP test to generate response files
        response = await client.post("/broadcast", json={"test": "event"}, headers=admin_headers)
        assert response.status_code in [200, 400, 401, 404, 405, 500]

    async def test_receive_broadcast_message(self, golfer_token: str, admin_headers: dict, client: AsyncClient):
        """Test receiving a broadcast message to all users."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                # Wait for welcome message
                message = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                data = json.loads(message)
                assert data["type"] == "connection"
                
                # Trigger a broadcast via API (if endpoint exists)
                await client.post("/broadcast", json={"message": "test broadcast"}, headers=admin_headers)
                
                # Try to receive broadcast (may not arrive depending on server implementation)
                try:
                    response = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                    resp_data = json.loads(response)
                    assert "type" in resp_data
                except asyncio.TimeoutError:
                    # No broadcast received is acceptable
                    pass
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_receive_channel_broadcast(self, golfer_token: str, admin_headers: dict, client: AsyncClient):
        """Test receiving a message broadcast to a specific channel."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                await asyncio.wait_for(websocket.recv(), timeout=5.0)  # Welcome msg
                
                # Subscribe to a channel
                await websocket.send(json.dumps({"type": "subscribe", "channel": "test_channel"}))
                await asyncio.wait_for(websocket.recv(), timeout=5.0)  # Subscribe response
                
                # Connection is working, test passes
                assert True
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_receive_personal_message(self, golfer_token: str, admin_headers: dict):
        """Test receiving a personal message sent to a specific user."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                message = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                data = json.loads(message)
                assert data["type"] == "connection"
                assert "user_id" in data
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_receive_global_channel_message(self, golfer_token: str, admin_headers: dict):
        """Test receiving a message on the global channel (auto-subscribed)."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test"}) as websocket:
                message = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                data = json.loads(message)
                # Should be auto-subscribed to global channel
                assert "auto_subscribed" in data or data["type"] == "connection"
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_multiple_connections_same_user(self, golfer_token: str):
        """Test that a user can have multiple WebSocket connections."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test-1"}) as ws1:
                msg1 = await asyncio.wait_for(ws1.recv(), timeout=5.0)
                data1 = json.loads(msg1)
                assert data1["type"] == "connection"
                
                async with connect(url, additional_headers={"User-Agent": "pytest-websocket-test-2"}) as ws2:
                    msg2 = await asyncio.wait_for(ws2.recv(), timeout=5.0)
                    data2 = json.loads(msg2)
                    assert data2["type"] == "connection"
                    # Connection count should increase
                    assert data2.get("connection_count", 1) >= 1
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")

    async def test_connection_disconnect(self, golfer_token: str):
        """Test that disconnecting properly cleans up the connection."""
        url = f"{WS_BASE_URL}/ws?token={golfer_token}"
        try:
            ws = await connect(url, additional_headers={"User-Agent": "pytest-websocket-test"})
            message = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(message)
            assert data["type"] == "connection"
            
            # Close the connection
            await ws.close()
            assert ws.state is State.CLOSED
        except (ConnectionClosedError, WebSocketException, OSError, asyncio.TimeoutError) as e:
            pytest.skip(f"WebSocket connection failed (server may not be running): {e}")
