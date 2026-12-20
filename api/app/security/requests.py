"""Request checks: no unknown query parameters, a body size limit and fixed error replies."""

import logging

from fastapi import HTTPException, Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src import config

logger = logging.getLogger(__name__)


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
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await _too_large(send)


class _BodyTooLarge(HTTPException):
    """Raised when a streamed body passes the limit; FastAPI passes an HTTPException on as 413."""

    def __init__(self) -> None:
        """Carry the fixed 413 status and error type."""
        super().__init__(status_code=413, detail="request_too_large")


async def _too_large(send: Send) -> None:
    """Send a fixed 413 reply."""
    await _send_json(send, 413, b'{"detail":"request_too_large"}')


async def _send_json(send: Send, status: int, body: bytes) -> None:
    """Send a fixed JSON reply with the given status."""
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class QuietErrors:
    """Outermost ASGI middleware: an unhandled error is logged by type only, with a fixed 500."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the app."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Run the app; on an error, log its type, reply 500 if nothing was sent, never re-raise."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracked_send(message: Message) -> None:
            """Note when the response has started, so a 500 is not sent after it."""
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:  # noqa: BLE001 - every error gets the same quiet handling
            # Only the type: the message or traceback could hold a URL with a key (rule 2).
            logger.error("api_error type=%s", type(exc).__name__)
            if not started:
                await _send_json(send, 500, b'{"detail":"internal_error"}')
