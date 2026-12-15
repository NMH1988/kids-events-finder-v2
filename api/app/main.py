"""The FastAPI app factory: middleware, routers under /api/v1 and the lifespan."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.app.routers import meta
from api.app.security.requests import BodySizeLimit
from src import config

logger = logging.getLogger(__name__)
_STATUS_ERRORS = {404: "not_found", 405: "method_not_allowed"}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start and stop the app; later slices open the graph, the index and the cleaner here."""
    logger.info("api_started")
    yield
    logger.info("api_stopped")


def create_app() -> FastAPI:
    """Build the API: no docs pages (they would load scripts from another host), fixed errors."""
    app = FastAPI(
        title="Kids Outing Finder API",
        version=config.APP_VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(BodySizeLimit)
    app.include_router(meta.router, prefix=config.API_PREFIX)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Reply with a fixed error type only, never request details."""
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail.isidentifier() else None
        error = detail or _STATUS_ERRORS.get(exc.status_code, "error")
        return JSONResponse({"detail": error}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Reply with a fixed message; the invalid values are never echoed back."""
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        """Log only the error type and reply with a fixed message (no stack trace, no URL)."""
        logger.error("api_error type=%s", type(exc).__name__)
        return JSONResponse({"detail": "internal_error"}, status_code=500)

    return app


app = create_app()
