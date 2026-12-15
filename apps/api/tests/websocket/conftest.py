"""
WebSocket test setup.

The WebSocket tests open real socket connections (``websockets.connect``), which
an in-process ASGITransport cannot serve. Instead of depending on an externally
started server at BASE_URL (which made every test skip or fail when nothing was
listening), we boot the same FastAPI app with uvicorn in a background thread on
a free local port for the duration of the session and point each test module's
``WS_BASE_URL`` at it.

The /ws endpoint authenticates with a stateless PASETO access token, so tokens
minted by the in-process ``golfer_token`` fixture (inside a rolled-back test
transaction) are accepted by this server too. Lifespan is disabled so no
background workers / DB pool are started by the server thread.

Set ``WS_TEST_BASE_URL`` to target an already-running server instead.
"""

import os
import socket
import threading
import time

import pytest


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def ws_live_base_url():
    override = os.environ.get("WS_TEST_BASE_URL")
    if override:
        yield override.rstrip("/")
        return

    import uvicorn
    from src.main import app

    port = _free_port()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        lifespan="off",
        log_level="warning",
        ws="websockets-sansio",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline or not thread.is_alive():
            server.should_exit = True
            pytest.skip("Could not start in-process uvicorn server for WebSocket tests")
        time.sleep(0.05)

    yield f"ws://127.0.0.1:{port}"

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(autouse=True)
def _point_ws_tests_at_live_server(request, ws_live_base_url, monkeypatch):
    """Rewrite the module-level WS_BASE_URL used by the websocket tests."""
    if hasattr(request.module, "WS_BASE_URL"):
        monkeypatch.setattr(request.module, "WS_BASE_URL", ws_live_base_url)
