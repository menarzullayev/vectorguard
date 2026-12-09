"""Characterization of api/app.py: HTTP routes the app serves (webhook, webapp, policy, health).

Pins status codes, secret-token and unknown-bot rejections, the widget_query branch, the
feed_update failure path (200 + admin alert, no retry storm), the gphoto cache and the JSON
shapes. Written before PR2c moves the module.
"""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.api.presentation import routes as app_mod
from vectorguard.config import settings
from vectorguard.modules.dashboard.presentation import widget_query
from vectorguard.shared.infrastructure.db.models import Group

SECRET = "char-webhook-secret"
UPDATE = {
    "update_id": 1,
    "message": {
        "message_id": 1,
        "date": 0,
        "chat": {"id": 5, "type": "private"},
        "from": {"id": 5, "is_bot": False, "first_name": "U"},
        "text": "hi",
    },
}


@pytest.fixture(autouse=True)
def _secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "webhook_secret", SECRET)


async def _hook(
    client: httpx2.AsyncClient, bot_id: int, body: dict, token: str | None = SECRET
) -> object:
    headers = {} if token is None else {"X-Telegram-Bot-Api-Secret-Token": token}
    return await client.post(f"/webhook/{bot_id}", json=body, headers=headers)


async def test_webhook_rejects_bad_or_missing_secret(
    client: httpx2.AsyncClient, mock_bot: AsyncMock
) -> None:
    r = await _hook(client, TEST_BOT_ID, UPDATE, token="wrong")
    assert r.status_code == 403
    assert r.json() == {"detail": "Bad secret token"}
    r2 = await _hook(client, TEST_BOT_ID, UPDATE, token=None)
    assert r2.status_code == 403


async def test_webhook_unknown_bot_is_404(client: httpx2.AsyncClient, mock_bot: AsyncMock) -> None:
    r = await _hook(client, 999999, UPDATE)
    assert r.status_code == 404
    assert r.json() == {"detail": "Unknown bot"}


async def test_webhook_feeds_update_to_dispatcher(
    client: httpx2.AsyncClient, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    feed = AsyncMock()
    monkeypatch.setattr(client.app.state, "dp", AsyncMock(feed_update=feed), raising=False)
    r = await _hook(client, TEST_BOT_ID, UPDATE)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    feed.assert_awaited_once()
    assert feed.await_args.args[0] is mock_bot
    assert feed.await_args.args[1].update_id == 1


async def test_webhook_handler_failure_returns_200_and_alerts_admin(
    client: httpx2.AsyncClient, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    feed = AsyncMock(side_effect=RuntimeError("boom"))
    alert = AsyncMock()
    monkeypatch.setattr(client.app.state, "dp", AsyncMock(feed_update=feed), raising=False)
    monkeypatch.setattr(app_mod, "alert_admin", alert)
    r = await _hook(client, TEST_BOT_ID, UPDATE)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    alert.assert_awaited_once()
    assert alert.await_args.kwargs["dedup_key"] == f"wh:{TEST_BOT_ID}"
    assert "type=Message" in alert.await_args.args[0] or "Message" in alert.await_args.args[0]


async def test_webhook_widget_query_branch_skips_dispatcher(
    client: httpx2.AsyncClient, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:

    handle = AsyncMock()
    monkeypatch.setattr(widget_query, "handle_widget_query", handle)
    feed = AsyncMock()
    monkeypatch.setattr(client.app.state, "dp", AsyncMock(feed_update=feed), raising=False)
    body = {"widget_query": {"id": "q1"}}
    r = await _hook(client, TEST_BOT_ID, body)
    assert r.json() == {"ok": True}
    handle.assert_awaited_once()
    assert handle.await_args.args[0] is mock_bot
    assert handle.await_args.args[1] == {"id": "q1"}
    feed.assert_not_awaited()


async def test_webapp_gphoto_unknown_group_is_404(
    client: httpx2.AsyncClient,
    session: AsyncSession,
    mock_bot: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _factory() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setattr(app_mod, "async_session_factory", _factory)
    r = await client.get("/webapp/gphoto", params={"cid": -100123, "bid": TEST_BOT_ID})
    assert r.status_code == 404
    assert r.json() == {"detail": "unknown group"}


async def test_webapp_gphoto_no_photo_is_404_and_cached(
    client: httpx2.AsyncClient,
    session: AsyncSession,
    mock_bot: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _factory() -> AsyncIterator[AsyncSession]:
        yield session

    monkeypatch.setattr(app_mod, "async_session_factory", _factory)
    session.add(Group(id=-100777, title="Photo", bot_present=True))
    await session.commit()
    mock_bot.get_chat = AsyncMock(return_value=type("Chat", (), {"photo": None})())
    monkeypatch.setattr(app_mod, "_gphoto_cache", {})
    r = await client.get("/webapp/gphoto", params={"cid": -100777, "bid": TEST_BOT_ID})
    assert r.status_code == 404
    assert r.json() == {"detail": "no photo"}
    assert app_mod._gphoto_cache[-100777][1] == b""
    mock_bot.get_chat.reset_mock()
    await client.get("/webapp/gphoto", params={"cid": -100777, "bid": TEST_BOT_ID})
    mock_bot.get_chat.assert_not_awaited()


async def test_api_version_and_policy_shapes(client: httpx2.AsyncClient) -> None:
    assert (await client.get("/api/version")).json() == {"api": "v1", "version": "1.0.0"}
    policy = await client.get("/api/policy")
    assert policy.status_code == 200
    assert set(policy.json()["langs"]) == {"en", "uz", "ru"}
    assert set(policy.json()) == {"headings", "langs", "ui"}


async def test_health_reports_db_and_bot_count(
    client: httpx2.AsyncClient, mock_bot: AsyncMock
) -> None:
    body = (await client.get("/health")).json()
    assert body == {"ok": True, "db": "up", "bots": 1}


async def test_versioned_dashboard_alias_exists(client: httpx2.AsyncClient) -> None:
    r = await client.post("/api/v1/dashboard/groups", json={"init_data": "bad"})
    assert r.status_code == 401
    r2 = await client.post("/api/dashboard/groups", json={"init_data": "bad"})
    assert r2.status_code == r.status_code


async def test_webapp_html_pages_are_served(client: httpx2.AsyncClient) -> None:
    for path, ctype in (
        ("/webapp/dashboard.html", "text/html"),
        ("/webapp/privacy.html", "text/html"),
        ("/webapp/banner.png", "image/png"),
    ):
        r = await client.get(path)
        assert r.status_code == 200, path
        assert r.headers["content-type"].startswith(ctype), path
