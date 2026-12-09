"""Audit C13/C14/C15 — xavfsizlik response header'lari."""

from __future__ import annotations

import httpx2
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from vectorguard.shared.presentation.security_headers import SecurityHeadersMiddleware


async def test_health_has_security_headers(client: httpx2.AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert "content-security-policy" in r.headers  # C14
    assert "strict-transport-security" in r.headers  # C15
    assert r.headers["x-content-type-options"] == "nosniff"  # C15
    assert r.headers["referrer-policy"] == "no-referrer"  # C15


async def test_csp_frame_ancestors_allows_telegram(client: httpx2.AsyncClient) -> None:
    # C13 — Mini App Telegram WebView'da freymlanadi, lekin boshqa saytda emas.
    csp = (await client.get("/health")).headers["content-security-policy"]
    assert "frame-ancestors" in csp
    assert "https://telegram.org" in csp
    assert "https://web.telegram.org" in csp
    # X-Frame-Options ATAYLAB yo'q (telegram.org'ni bloklamasin).
    assert "x-frame-options" not in {k.lower() for k in (await client.get("/health")).headers}


async def test_webapp_page_carries_csp(client: httpx2.AsyncClient) -> None:
    r = await client.get("/webapp/dashboard.html")
    assert r.status_code == 200
    assert "content-security-policy" in r.headers


# ── Negative: middleware'siz header YO'Q (guard'ni olib tashlab tushishini ko'rsatadi) ──


def _bare_app() -> Starlette:
    return Starlette(routes=[Route("/x", lambda req: PlainTextResponse("ok"))])


async def test_without_middleware_no_csp() -> None:
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=_bare_app()), base_url="http://test"
    ) as c:
        assert "content-security-policy" not in (await c.get("/x")).headers


async def test_with_middleware_adds_csp() -> None:
    app = _bare_app()
    app.add_middleware(SecurityHeadersMiddleware)
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.get("/x")
        assert "content-security-policy" in r.headers
        assert r.headers["x-content-type-options"] == "nosniff"
