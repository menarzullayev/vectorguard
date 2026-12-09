"""Audit C13/C14/C15 — xavfsizlik response header'lari."""

from __future__ import annotations

from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from vectorguard.shared.presentation.security_headers import SecurityHeadersMiddleware


def test_health_has_security_headers(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert "content-security-policy" in r.headers  # C14
    assert "strict-transport-security" in r.headers  # C15
    assert r.headers["x-content-type-options"] == "nosniff"  # C15
    assert r.headers["referrer-policy"] == "no-referrer"  # C15


def test_csp_frame_ancestors_allows_telegram(client: TestClient) -> None:
    # C13 — Mini App Telegram WebView'da freymlanadi, lekin boshqa saytda emas.
    csp = client.get("/health").headers["content-security-policy"]
    assert "frame-ancestors" in csp
    assert "https://telegram.org" in csp
    assert "https://web.telegram.org" in csp
    # X-Frame-Options ATAYLAB yo'q (telegram.org'ni bloklamasin).
    assert "x-frame-options" not in {k.lower() for k in client.get("/health").headers}


def test_webapp_page_carries_csp(client: TestClient) -> None:
    r = client.get("/webapp/dashboard.html")
    assert r.status_code == 200
    assert "content-security-policy" in r.headers


# ── Negative: middleware'siz header YO'Q (guard'ni olib tashlab tushishini ko'rsatadi) ──


def _bare_app() -> Starlette:
    return Starlette(routes=[Route("/x", lambda req: PlainTextResponse("ok"))])


def test_without_middleware_no_csp() -> None:
    with TestClient(_bare_app()) as c:
        assert "content-security-policy" not in c.get("/x").headers


def test_with_middleware_adds_csp() -> None:
    app = _bare_app()
    app.add_middleware(SecurityHeadersMiddleware)
    with TestClient(app) as c:
        r = c.get("/x")
        assert "content-security-policy" in r.headers
        assert r.headers["x-content-type-options"] == "nosniff"
