"""The launch settings keep logs quiet: no access log, one worker, local only (T6.1)."""

import socket
import threading
import time

import uvicorn

from api import serve
from api.app.main import create_app
from src import config


def test_uvicorn_runs_without_access_log():
    """Request lines (with query strings such as ?age=) are never logged by uvicorn."""
    assert serve.UVICORN_SETTINGS["access_log"] is False
    assert serve.UVICORN_SETTINGS["server_header"] is False
    assert serve.UVICORN_SETTINGS["ws"] == "none"


def test_uvicorn_runs_one_local_worker():
    """One worker, bound to the local address only; Caddy is the only way in."""
    assert serve.UVICORN_SETTINGS["workers"] == 1
    assert serve.UVICORN_SETTINGS["host"] == "127.0.0.1"
    assert serve.UVICORN_SETTINGS["port"] == config.API_PORT


def test_a_websocket_upgrade_leaves_no_query_string_in_the_logs(caplog):
    """uvicorn's WebSocket protocol logs the path with its query, access log off or not."""
    settings = {**serve.UVICORN_SETTINGS, "port": 0, "log_config": None}
    server = uvicorn.Server(uvicorn.Config(create_app(), **settings))
    caplog.set_level("DEBUG")
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        with socket.create_connection((config.API_HOST, port), timeout=5) as client:
            client.sendall(
                b"GET /api/v1/meta?age=3-5 HTTP/1.1\r\nHost: localhost\r\n"
                b"Connection: Upgrade\r\nUpgrade: websocket\r\n"
                b"Sec-WebSocket-Version: 13\r\n"
                b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n"
            )
            assert client.recv(1024).startswith(b"HTTP/1.1 ")
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    assert "Unsupported upgrade request" in caplog.text  # the log is captured
    assert "age=" not in caplog.text
