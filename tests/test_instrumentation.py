"""Instrumentation: per-guruh timeout sweep, /verify/opened, retention, flood log, voronka."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID, TEST_BOT_TOKEN, make_init_data
from vectorguard.modules.verification.application.verification import effective_timeout_min
from vectorguard.modules.verification.infrastructure.verification import (
    mark_opened,
    purge_old_modlogs,
    store_join_request,
)
from vectorguard.modules.verification.presentation.sweep import timeout_sweep
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest, ModLog


async def _pending(
    session: AsyncSession,
    gid: int,
    nonce: str,
    minutes_ago: int,
    source: str = "query",
    timeout: int | None = None,
) -> JoinRequest:
    if await session.get(Group, gid) is None:
        session.add(Group(id=gid, title="G", verify_timeout_min=timeout or 5))
    req = await store_join_request(
        session,
        group_id=gid,
        bot_id=TEST_BOT_ID,
        user_id=abs(hash(nonce)) % 10**6,
        username=None,
        full_name="U",
        query_id=None if source == "dm" else nonce,
        nonce=nonce,
        source=source,
    )
    await session.execute(
        update(JoinRequest)
        .where(JoinRequest.id == req.id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=minutes_ago))
    )
    await session.commit()
    return req


async def test_effective_timeout_prefers_group_value():
    assert effective_timeout_min(Group(id=1, title="x", verify_timeout_min=15)) == 15
    assert effective_timeout_min(None) == 5


async def test_sweep_respects_per_group_timeout(session: AsyncSession, mock_bot: AsyncMock):
    long_req = await _pending(session, -2001, "long", minutes_ago=8, timeout=15)
    short_req = await _pending(session, -2002, "short", minutes_ago=8, timeout=5)

    kicked = await timeout_sweep(session)

    await session.refresh(long_req)
    await session.refresh(short_req)
    assert kicked == 1
    assert long_req.status == "pending"  # 15 daqiqali guruhda hali vaqt bor
    assert short_req.status == "timeout"


async def test_sweep_dm_request_declined_without_kick(session: AsyncSession, mock_bot: AsyncMock):
    await _pending(session, -2003, "dm1", minutes_ago=10, source="dm")

    await timeout_sweep(session)

    mock_bot.decline_chat_join_request.assert_awaited_once()
    mock_bot.ban_chat_member.assert_not_awaited()  # DM'da foydalanuvchi guruhda emas


async def test_sweep_ignores_queued(session: AsyncSession, mock_bot: AsyncMock):
    req = await _pending(session, -2004, "q1", minutes_ago=30)
    req.status = "queued"
    await session.commit()

    assert await timeout_sweep(session) == 0
    mock_bot.decline_chat_join_request.assert_not_awaited()


async def test_mark_opened_once_and_only_owner(session: AsyncSession):
    req = await _pending(session, -2005, "op1", minutes_ago=0)

    assert await mark_opened(session, "op1", user_id=999999999) is False  # boshqa user
    assert await mark_opened(session, "op1", user_id=req.user_id) is True
    first = req.opened_at
    assert await mark_opened(session, "op1", user_id=req.user_id) is False  # takror
    assert req.opened_at == first


def _patch_factory(monkeypatch: pytest.MonkeyPatch, target: str, session: AsyncSession) -> None:
    @asynccontextmanager
    async def _ctx():
        yield session

    monkeypatch.setattr(target, _ctx)


async def test_verify_opened_endpoint(
    client, session: AsyncSession, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
):
    from vectorguard.config import settings

    monkeypatch.setattr(settings, "bot_token", TEST_BOT_TOKEN)
    req = await _pending(session, -2006, "op2", minutes_ago=0)
    _patch_factory(
        monkeypatch,
        "vectorguard.modules.verification.presentation.routes.async_session_factory",
        session,
    )

    bad = await client.post(
        "/verify/opened", json={"init_data": "x=1&hash=00", "bot_id": TEST_BOT_ID, "nonce": "op2"}
    )
    assert bad.status_code == 401
    ok = await client.post(
        "/verify/opened",
        json={
            "init_data": make_init_data(TEST_BOT_TOKEN, user_id=req.user_id),
            "bot_id": TEST_BOT_ID,
            "nonce": "op2",
        },
    )
    assert ok.status_code == 200
    await session.refresh(req)
    assert req.opened_at is not None


async def test_purge_old_modlogs(session: AsyncSession):
    session.add_all(
        [
            ModLog(
                group_id=1,
                actor_id=0,
                action="warn",
                created_at=datetime.now(UTC) - timedelta(days=400),
            ),
            ModLog(group_id=1, actor_id=0, action="warn"),
        ]
    )
    await session.commit()

    assert await purge_old_modlogs(session, 0) == 0  # 0 = abadiy saqlash
    assert await purge_old_modlogs(session, 365) == 1
    assert len((await session.execute(select(ModLog))).scalars().all()) == 1


async def test_flood_action_written_to_modlog(session: AsyncSession, monkeypatch):
    from vectorguard.shared.infrastructure import antiflood

    _patch_factory(
        monkeypatch, "vectorguard.shared.infrastructure.db.async_session_factory", session
    )
    await antiflood._record_flood(-3001, 55, "mute", "flood:10/6s 30min")

    (row,) = (await session.execute(select(ModLog))).scalars().all()
    assert (row.action, row.target_id, row.actor_id) == ("flood_mute", 55, 0)


async def test_extended_stats_funnel(session: AsyncSession):
    gid = -2007
    a = await _pending(session, gid, "f1", minutes_ago=0)
    await _pending(session, gid, "f2", minutes_ago=0, source="dm")
    a.opened_at = datetime.now(UTC)
    a.status = "approved"
    session.add(ModLog(group_id=gid, actor_id=0, action="flood_mute"))
    session.add(ModLog(group_id=gid, actor_id=0, action="ad_selfdel"))
    await session.commit()

    s = await extended_stats(session, gid)

    assert (s["opened"], s["via_dm"], s["floods"], s["ads"]) == (1, 1, 1, 1)
    assert s["approved"] == 1 and s["pending"] == 1
