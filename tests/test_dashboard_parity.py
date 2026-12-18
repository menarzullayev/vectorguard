"""Parite dashboard endpointlari: locks / notes / filters / blocklist CRUD + validatsiya.

Fixture va yordamchilarni characterization moduldan qayta ishlatadi (bir manba).
"""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.characterization.test_dashboard_api_characterization import (
    ADMIN,
    GID,
    PLAIN,
    _group,
    _init,
)
from tests.conftest import TEST_BOT_TOKEN
from vectorguard.config import settings
from vectorguard.modules.dashboard.presentation import routes as dashboard
from vectorguard.shared.infrastructure.filter_cache import filter_cache
from vectorguard.shared.infrastructure.lock_cache import lock_cache


@pytest.fixture(autouse=True)
def _token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "bot_token", TEST_BOT_TOKEN)
    monkeypatch.setattr(dashboard, "_rate_hits", {})
    # Singleton keshlar testlar orasida saqlanadi — GID yozuvini tozalaymiz.
    lock_cache.invalidate(GID)
    filter_cache.invalidate(GID)


@pytest.fixture
def db(session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> AsyncSession:
    @asynccontextmanager
    async def _factory() -> Any:
        yield session

    monkeypatch.setattr(dashboard, "async_session_factory", _factory)
    return session


@pytest.fixture
def admin_bot(mock_bot: AsyncMock) -> AsyncMock:
    async def get_chat_member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    mock_bot.get_chat_member = AsyncMock(side_effect=get_chat_member)
    mock_bot.me = AsyncMock(return_value=SimpleNamespace(username="vg_bot"))
    return mock_bot


async def _call(
    client: httpx2.AsyncClient, path: str, uid: int = ADMIN, **kw: Any
) -> httpx2.Response:
    return await client.post(path, json={"init_data": _init(uid), "group_id": GID, **kw})


async def _json(client: httpx2.AsyncClient, path: str, **kw: Any) -> Any:
    r = await _call(client, path, **kw)
    assert r.status_code == 200, (path, r.status_code)
    return r.json()


# ── locks ─────────────────────────────────────────────────────────────────────
async def test_lock_toggle_list_action_and_bad_type(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    assert (
        await _call(client, "/api/dashboard/lock_toggle", lock_type="url", on=True)
    ).status_code == 200
    assert "url" in (await _json(client, "/api/dashboard/locks"))["active"]
    assert (await _call(client, "/api/dashboard/lock_action", action="ban")).status_code == 200
    assert (await _json(client, "/api/dashboard/locks"))["action"] == "ban"
    assert (
        await _call(client, "/api/dashboard/lock_toggle", lock_type="url", on=False)
    ).status_code == 200
    assert "url" not in (await _json(client, "/api/dashboard/locks"))["active"]
    # bad type / wildcard / bad action rejected
    assert (
        await _call(client, "/api/dashboard/lock_toggle", lock_type="nope", on=True)
    ).status_code == 400
    assert (
        await _call(client, "/api/dashboard/lock_toggle", lock_type="all", on=True)
    ).status_code == 400
    assert (await _call(client, "/api/dashboard/lock_action", action="nope")).status_code == 400


# ── notes ─────────────────────────────────────────────────────────────────────
async def test_note_add_update_list_remove(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    await _json(client, "/api/dashboard/note_add", trigger="#Rules", content="be nice")
    notes = (await _json(client, "/api/dashboard/notes"))["notes"]
    assert len(notes) == 1
    assert notes[0]["trigger"] == "rules" and notes[0]["content"] == "be nice"
    # same trigger upserts content, no duplicate
    await _json(client, "/api/dashboard/note_add", trigger="rules", content="v2")
    notes = (await _json(client, "/api/dashboard/notes"))["notes"]
    assert len(notes) == 1 and notes[0]["content"] == "v2"
    # empty trigger rejected
    assert (
        await _call(client, "/api/dashboard/note_add", trigger="#", content="x")
    ).status_code == 400
    # remove
    assert (await _json(client, "/api/dashboard/note_remove", item_id=notes[0]["id"]))["ok"] is True
    assert (await _json(client, "/api/dashboard/notes"))["notes"] == []


# ── filters ───────────────────────────────────────────────────────────────────
async def test_filter_add_glob_and_remove(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    await _json(client, "/api/dashboard/filter_add", keyword="Spam*", reply="no")
    fs = (await _json(client, "/api/dashboard/filters"))["filters"]
    assert len(fs) == 1
    assert fs[0]["keyword"] == "spam*" and fs[0]["match_mode"] == "glob"
    assert (await _json(client, "/api/dashboard/filter_remove", item_id=fs[0]["id"]))["ok"] is True
    assert (await _json(client, "/api/dashboard/filters"))["filters"] == []


# ── blocklist ───────────────────────────────────────────────────────────────────
async def test_blocklist_add_action_remove(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    await _json(
        client,
        "/api/dashboard/blocklist_add",
        word="BadWord",
        match_mode="substring",
        action="ban",
    )
    body = await _json(client, "/api/dashboard/blocklist")
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["word"] == "badword"
    assert item["match_mode"] == "substring" and item["action"] == "ban"
    assert (
        await _call(client, "/api/dashboard/blocklist_action", action="mute")
    ).status_code == 200
    assert (await _json(client, "/api/dashboard/blocklist"))["action"] == "mute"
    assert (await _json(client, "/api/dashboard/blocklist_remove", item_id=item["id"]))[
        "ok"
    ] is True


# ── auth ──────────────────────────────────────────────────────────────────────
async def test_parity_endpoints_reject_non_admin(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    r = await _call(client, "/api/dashboard/lock_toggle", uid=PLAIN, lock_type="url", on=True)
    assert r.status_code == 403
