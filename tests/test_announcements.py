"""Jadvalli e'lonlar — service birligi."""

from datetime import UTC, datetime, timedelta

import pytest

from vectorguard.modules.announcements.application.announcements import (
    MAX_PER_GROUP,
    clamp_interval,
    next_run,
)
from vectorguard.modules.announcements.infrastructure.announcements import (
    count_announcements,
    due_announcements,
    list_announcements,
    remove_announcement,
    toggle_announcement,
)
from vectorguard.modules.announcements.presentation.add import add_announcement

GID = -1001234567890


def test_clamp_interval():
    assert clamp_interval(0) == 1
    assert clamp_interval(5) == 5
    assert clamp_interval(10**9) == 720


@pytest.mark.asyncio
async def test_add_list_count(session):
    a = await add_announcement(session, GID, "Salom", 6, 777)
    assert a is not None and a.interval_hours == 6 and a.enabled is True
    assert a.next_run_at > datetime.now(UTC)  # kelajakda
    assert await count_announcements(session, GID) == 1
    assert len(await list_announcements(session, GID)) == 1


@pytest.mark.asyncio
async def test_interval_clamped_on_add(session):
    a = await add_announcement(session, GID, "X", 0, 1)
    assert a.interval_hours == 1
    b = await add_announcement(session, GID, "Y", 99999, 1)
    assert b.interval_hours == 720


@pytest.mark.asyncio
async def test_limit(session):
    for i in range(MAX_PER_GROUP):
        assert await add_announcement(session, GID, f"a{i}", 1, 1) is not None
    assert await add_announcement(session, GID, "over", 1, 1) is None


@pytest.mark.asyncio
async def test_toggle_remove(session):
    a = await add_announcement(session, GID, "T", 3, 1)
    assert await toggle_announcement(session, a.id, GID) is False
    assert await toggle_announcement(session, a.id, GID) is True
    # boshqa guruh id bilan tegmaydi
    assert await toggle_announcement(session, a.id, -999) is None
    assert await remove_announcement(session, a.id, -999) is False
    assert await remove_announcement(session, a.id, GID) is True
    assert await count_announcements(session, GID) == 0


@pytest.mark.asyncio
async def test_due_and_reschedule(session):
    a = await add_announcement(session, GID, "D", 2, 1)
    # hali muddati kelmagan
    assert a not in await due_announcements(session, datetime.now(UTC))
    # muddatni o'tmishga surib — due bo'ladi
    a.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    await session.commit()
    due = await due_announcements(session, datetime.now(UTC))
    assert any(x.id == a.id for x in due)
    # reschedule -> kelajakka
    a.next_run_at = next_run(a.interval_hours)
    assert a.next_run_at > datetime.now(UTC)


@pytest.mark.asyncio
async def test_disabled_not_due(session):
    a = await add_announcement(session, GID, "Off", 1, 1)
    a.enabled = False
    a.next_run_at = datetime.now(UTC) - timedelta(hours=1)
    await session.commit()
    assert all(x.id != a.id for x in await due_announcements(session, datetime.now(UTC)))
