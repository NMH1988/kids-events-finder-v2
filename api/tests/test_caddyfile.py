"""The Caddy files keep the exact security headers, the body limit and quiet logs (T6.1)."""

import re

from src import config

CADDYFILE = (config.ROOT / "Caddyfile").read_text(encoding="utf-8")
SNIPPETS = (config.ROOT / "caddy" / "snippets.caddy").read_text(encoding="utf-8")
PRODUCTION = (config.ROOT / "caddy" / "production.Caddyfile").read_text(encoding="utf-8")
ALL = (CADDYFILE, SNIPPETS, PRODUCTION)

CSP = (
    "default-src 'self'; script-src 'self' {args[0]}; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'self'; object-src 'none'; trusted-types kof; "
    "require-trusted-types-for 'script'; upgrade-insecure-requests"
)
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": (
        "accelerometer=(), autoplay=(), camera=(), display-capture=(), geolocation=(), "
        "gyroscope=(), magnetometer=(), microphone=(), midi=(), payment=(), "
        "publickey-credentials-get=(), usb=(), xr-spatial-tracking=()"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def code_lines(text: str) -> list[str]:
    """Return the non-comment lines of a Caddy file, stripped."""
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def test_security_headers_have_the_exact_values():
    """Every header of TARGET_ARCHITECTURE 7.2 is set with its exact value."""
    lines = code_lines(SNIPPETS)
    for name, value in HEADERS.items():
        assert f'{name} "{value}"' in lines, name


def test_hsts_only_in_the_production_site():
    """No developer's browser pins localhost: HSTS is sent only by the production file."""
    assert "Strict-Transport-Security" not in "\n".join(
        code_lines(CADDYFILE) + code_lines(SNIPPETS)
    )
    assert 'header Strict-Transport-Security "max-age=31536000; includeSubDomains"' in code_lines(
        PRODUCTION
    )


def test_no_access_log_and_no_error_lines_with_the_uri():
    """No site has a log directive; the default logger drops handler errors, which carry the URI."""
    for text in ALL:
        site_logs = [
            line
            for line in code_lines(text)
            if re.match(r"^log(\s|$)", line) and not line.startswith("log default")
        ]
        assert site_logs == [], site_logs
        assert "format filter" not in text
    for text in (CADDYFILE, PRODUCTION):
        lines = code_lines(text)
        assert "log default {" in lines
        assert "exclude http.log.error" in lines


def test_the_body_limit_matches_the_api():
    """Caddy and FastAPI refuse the same body size on /api (LEGAL 2.9)."""
    assert config.API_MAX_BODY_BYTES == 64 * 1024
    assert "max_size 64KiB" in code_lines(SNIPPETS)


def test_local_site_uses_the_internal_ca_on_localhost_only():
    """Local runs and CI use tls internal on localhost and do not touch the system trust store."""
    lines = code_lines(CADDYFILE)
    assert "https://localhost:8443 {" in lines
    assert "tls internal" in lines
    assert "skip_install_trust" in lines
    assert "admin off" in lines


def test_the_api_is_reached_only_through_the_local_worker():
    """/api goes to the one uvicorn worker on the local address."""
    assert f"reverse_proxy {config.API_HOST}:{config.API_PORT}" in code_lines(SNIPPETS)
