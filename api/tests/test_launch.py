"""The launch settings keep logs quiet: no access log, one worker, local only (T6.1)."""

from api import serve
from src import config


def test_uvicorn_runs_without_access_log():
    """Request lines (with query strings such as ?age=) are never logged by uvicorn."""
    assert serve.UVICORN_SETTINGS["access_log"] is False
    assert serve.UVICORN_SETTINGS["server_header"] is False


def test_uvicorn_runs_one_local_worker():
    """One worker, bound to the local address only; Caddy is the only way in."""
    assert serve.UVICORN_SETTINGS["workers"] == 1
    assert serve.UVICORN_SETTINGS["host"] == "127.0.0.1"
    assert serve.UVICORN_SETTINGS["port"] == config.API_PORT
