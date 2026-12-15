"""Request checks: no unknown query parameters, a body size limit and fixed error replies."""

from fastapi import HTTPException, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src import config


def no_query_parameters(request: Request) -> None:
    """Refuse a request that carries any query parameter (for endpoints that take none)."""
    if request.query_params:
        raise HTTPException(status_code=400, detail="unknown_query_parameter")


class BodySizeLimit:
    """ASGI middleware that answers 413 when a request body exceeds the configured limit."""

    def __init__(self, app: ASGIApp, max_bytes: int = config.API_MAX_BODY_BYTES) -> None:
        """Wrap the app and keep the limit."""
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check the declared and the streamed body size before the app reads it."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length" and (not value.isdigit() or int(value) > self.max_bytes):
                await _too_large(send)
                return
        received = 0

        async def limited_receive() -> Message:
            """Count the streamed body and stop once it passes the limit."""
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await _too_large(send)


class _BodyTooLarge(Exception):
    """Raised inside the middleware when a streamed body passes the limit."""


async def _too_large(send: Send) -> None:
    """Send a fixed 413 reply."""
    body = b'{"detail":"request_too_large"}'
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
