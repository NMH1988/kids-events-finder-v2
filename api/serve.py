"""Starts the API with uvicorn: one worker, local only, no access log (LEGAL 2.7, 2.10)."""

import uvicorn

from src import config

# No access log: request lines would hold query strings such as ?age=; no Server header.
UVICORN_SETTINGS = {
    "host": config.API_HOST,
    "port": config.API_PORT,
    "workers": 1,
    "access_log": False,
    "server_header": False,
    "proxy_headers": False,
    # No WebSocket protocol: it logs an upgrade's path with its query string.
    "ws": "none",
}


def main() -> None:
    """Run the API in this process."""
    uvicorn.run("api.app.main:app", **UVICORN_SETTINGS)


if __name__ == "__main__":
    main()
