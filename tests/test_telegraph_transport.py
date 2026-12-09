"""Transport contract of the Telegraph publisher, checked against a real local HTTP server.

The tests do not depend on the HTTP library behind ``publish_pages``.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qsl

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from vectorguard.shared.presentation import telegraph


@pytest.fixture
async def serve(monkeypatch):
    servers = []

    async def start(handler):
        seen = []

        async def record(request):
            body = (await request.read()).decode()
            seen.append(
                {
                    "method": request.method,
                    "path": request.path,
                    "type": request.content_type,
                    "form": dict(parse_qsl(body, keep_blank_values=True)),
                }
            )
            return await handler(request)

        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", record)
        server = TestServer(app)
        await server.start_server()
        servers.append(server)
        monkeypatch.setattr(telegraph, "_API", str(server.make_url("")).rstrip("/"))
        return seen

    yield start
    for server in servers:
        await server.close()


async def _ok(request):
    method = request.path.strip("/")
    if method == "createAccount":
        result = {"access_token": "tok-1"}
    else:
        form = await request.post()
        path = form.get("path") or f"page-{form['title'][:2]}"
        result = {"path": path, "url": f"https://telegra.ph/{path}"}
    return web.Response(text=json.dumps({"ok": True, "result": result}), content_type="text/plain")


async def test_creates_account_then_one_page_per_language(serve):
    seen = await serve(_ok)
    out = await telegraph.publish_pages(None)
    assert out["access_token"] == "tok-1"
    assert list(out["pages"]) == ["uz", "ru", "en"]
    assert [s["path"] for s in seen] == [
        "/createAccount",
        "/createPage",
        "/createPage",
        "/createPage",
    ]
    assert {s["method"] for s in seen} == {"POST"}
    assert {s["type"] for s in seen} == {"application/x-www-form-urlencoded"}
    assert seen[0]["form"] == {
        "short_name": "VectorGuard",
        "author_name": "VectorGuard",
        "author_url": "https://t.me/BugVectorNews",
    }
    page = seen[1]["form"]
    assert page["access_token"] == "tok-1" and page["author_name"] == "VectorGuard"
    assert json.loads(page["content"]) == telegraph.build_content("uz")


async def test_existing_paths_are_edited(serve):
    seen = await serve(_ok)
    out = await telegraph.publish_pages("tok-0", {"ru": {"path": "old-ru", "url": "x"}})
    assert [s["path"] for s in seen] == ["/createPage", "/editPage", "/createPage"]
    assert seen[1]["form"]["path"] == "old-ru"
    assert out["access_token"] == "tok-0"
    assert out["pages"]["ru"] == {"path": "old-ru", "url": "https://telegra.ph/old-ru"}


async def test_api_error_is_a_runtime_error(serve):
    async def handler(_request):
        return web.json_response({"ok": False, "error": "ACCESS_TOKEN_INVALID"})

    await serve(handler)
    with pytest.raises(RuntimeError, match="telegraph createPage failed: ACCESS_TOKEN_INVALID"):
        await telegraph.publish_pages("bad")


@pytest.mark.parametrize("status", [302, 404, 500])
async def test_non_success_status_raises_before_reading_the_envelope(serve, status):
    async def handler(_request):
        return web.Response(
            status=status,
            headers={"Location": "/elsewhere"},
            text=json.dumps({"ok": True, "result": {"access_token": "x"}}),
        )

    seen = await serve(handler)
    with pytest.raises(Exception) as err:
        await telegraph.publish_pages(None)
    assert str(status) in str(err.value)
    assert [s["path"] for s in seen] == ["/createAccount"]


@pytest.mark.parametrize("text", ["", "<html></html>"])
async def test_unreadable_body_raises_value_error(serve, text):
    async def handler(_request):
        return web.Response(text=text)

    await serve(handler)
    with pytest.raises(ValueError):
        await telegraph.publish_pages(None)


async def test_dropped_connection_raises(serve):
    async def handler(request):
        request.transport.close()
        return web.Response()

    await serve(handler)
    with pytest.raises(Exception):
        await telegraph.publish_pages(None)
