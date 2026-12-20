"""GET /api/v1/meta: the public texts, refused methods and parameters, fixed errors (T6.1)."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from api.app.main import create_app
from api.app.services.meta import public_meta
from src import config
from src.tools import external

KEY_SHAPED = re.compile(r"sk-[A-Za-z0-9-]{8,}|apikey=|api_key=|Bearer\s", re.IGNORECASE)


@pytest.fixture
def client() -> TestClient:
    """Return a test client of a fresh app."""
    return TestClient(create_app())


def test_meta_returns_the_public_texts(client):
    """The endpoint returns the notice, the badge and warning, the attributions and the version."""
    response = client.get("/api/v1/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["ai_notice"] == config.AI_NOTICE
    assert body["ai_badge"] == config.AI_BADGE
    assert body["ai_warning"] == config.AI_WARNING
    assert body["version"] == config.APP_VERSION
    assert body["attributions"] == {
        "openstreetmap": external.ATTRIBUTION_OSM,
        "ticketmaster": external.ATTRIBUTION_TICKETMASTER,
        "weather": external.ATTRIBUTION_WEATHER,
        "geocoding": external.ATTRIBUTION_GEOCODING,
        "transitous": external.ATTRIBUTION_TRANSITOUS,
    }


def test_the_notice_is_the_streamlit_wording_word_for_word():
    """The notice, badge and warning moved unchanged; the Streamlit view reads the constants."""
    assert config.AI_NOTICE == (
        "🤖 You are chatting with an AI assistant, not a person. Its answers are AI-generated and "
        "can be wrong. Please don't type names, exact ages, health information or contact details."
    )
    view = (config.ROOT / "views" / "chat.py").read_text(encoding="utf-8")
    assert config.AI_BADGE == "AI-generated"
    assert config.AI_WARNING == "This answer can be wrong; check the official websites."
    assert "AI_BADGE = config.AI_BADGE" in view
    assert "AI_WARNING = config.AI_WARNING" in view
    assert "st.info(config.AI_NOTICE)" in view
    assert "You are chatting with an AI assistant" not in view


def test_version_comes_from_the_package_metadata(monkeypatch):
    """The version is pyproject's, with the fixed fallback when the project is not installed."""
    assert config.APP_VERSION == "0.2.0"

    def missing(name: str) -> str:
        """Act as if the project were not installed."""
        raise config.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(config.metadata, "version", missing)
    assert config._package_version() == config.FALLBACK_VERSION


def test_unknown_query_parameters_are_refused(client):
    """A query parameter the endpoint does not take gets a fixed 400 reply."""
    response = client.get("/api/v1/meta?age=3-5")
    assert response.status_code == 400
    assert response.json() == {"detail": "unknown_query_parameter"}
    assert "age" not in response.text


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_other_methods_are_refused(client, method):
    """Only GET is allowed on the endpoint."""
    response = getattr(client, method)("/api/v1/meta")
    assert response.status_code == 405
    assert response.json() == {"detail": "method_not_allowed"}


def test_unknown_paths_and_docs_pages_are_not_served(client):
    """No docs pages (they load scripts from another host) and a fixed 404 reply."""
    for path in ("/docs", "/redoc", "/openapi.json", "/api/v1/openapi.json", "/api/v1/nothing"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json() == {"detail": "not_found"}


def test_large_bodies_are_refused_before_the_app_reads_them(client):
    """A body over the limit gets 413, by its declared length or by what is streamed."""
    big = b"x" * (config.API_MAX_BODY_BYTES + 1)
    response = client.post("/api/v1/meta", content=big)
    assert response.status_code == 413
    assert response.json() == {"detail": "request_too_large"}


def test_streamed_bodies_are_cut_off_at_the_limit():
    """A body without a declared length is stopped once it passes the limit while being read."""
    from fastapi import FastAPI, Request

    from api.app.security.requests import BodySizeLimit

    echo = FastAPI()

    @echo.post("/echo")
    async def read_body(request: Request) -> dict:
        """Read the whole body and report its size."""
        return {"size": len(await request.body())}

    echo.add_middleware(BodySizeLimit, max_bytes=100)
    test = TestClient(echo)

    def chunks(size: int):
        """Stream the body in pieces without a declared length."""
        for _ in range(size // 50):
            yield b"x" * 50

    assert test.post("/echo", content=chunks(100)).json() == {"size": 100}
    cut = test.post("/echo", content=chunks(200))
    assert cut.status_code == 413
    assert cut.json() == {"detail": "request_too_large"}


def test_streamed_bodies_over_the_limit_get_413_on_a_model_endpoint():
    """A streamed body passing the limit on an endpoint with a Pydantic body is a 413, not 400."""
    from fastapi import FastAPI
    from pydantic import BaseModel

    from api.app.security.requests import BodySizeLimit

    class Item(BaseModel):
        """A request body model."""

        text: str

    echo = FastAPI()

    @echo.post("/item")
    async def take(item: Item) -> dict:
        """Report the text length."""
        return {"size": len(item.text)}

    echo.add_middleware(BodySizeLimit, max_bytes=100)

    def chunks():
        """Stream a JSON body of about 200 bytes without a declared length."""
        yield b'{"text":"'
        for _ in range(4):
            yield b"x" * 50
        yield b'"}'

    cut = TestClient(echo).post("/item", content=chunks())
    assert cut.status_code == 413
    assert cut.json() == {"detail": "request_too_large"}


def test_the_response_holds_no_key_or_key_url(client, monkeypatch):
    """Nothing key-shaped or a URL with a key parameter is in the reply, even with keys set."""
    monkeypatch.setattr(config, "get_secret", lambda name: "sk-test-not-a-real-key-123456")
    text = client.get("/api/v1/meta").text
    assert not KEY_SHAPED.search(text)
    assert "sk-test" not in text


def test_internal_errors_reply_with_a_fixed_message_and_log_only_the_type(monkeypatch, caplog):
    """An unexpected error gives a fixed reply, is not raised again, and logs only its type."""
    from api.app.routers import meta as meta_router

    def boom():
        """Fail with a message that must reach neither the client nor the log."""
        raise RuntimeError("secret detail https://example.test/?apikey=x")

    monkeypatch.setattr(meta_router, "public_meta", boom)
    caplog.set_level("DEBUG")
    # The default client raises any error that leaves the app: none may (uvicorn would log it).
    response = TestClient(create_app()).get("/api/v1/meta")
    assert response.status_code == 500
    assert response.json() == {"detail": "internal_error"}
    assert "api_error type=RuntimeError" in caplog.text
    assert "secret detail" not in caplog.text
    assert "apikey" not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_fastapi_telemetry_is_off_even_when_auto_configure_is_set(monkeypatch):
    """No OpenTelemetry tracing, metrics, logs or spans, whatever the environment says (2.10)."""
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    telemetry = create_app()._telemetry
    for name in ("tracing", "metrics", "logs", "operation_spans", "auto_configure"):
        assert telemetry[name] is False, name


def test_the_model_matches_the_endpoint(client):
    """The service's model and the endpoint's reply are the same document."""
    assert client.get("/api/v1/meta").json() == json.loads(public_meta().model_dump_json())


def test_the_fallback_version_is_the_project_version():
    """The version shown when the project is not installed matches pyproject.toml."""
    import tomllib

    pyproject = tomllib.loads((config.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert config.FALLBACK_VERSION == pyproject["project"]["version"]
