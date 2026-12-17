"""P3 Pins — antichannelpin / cleanlinked toggle + linked-post enforcement."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Chat, Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.pins.presentation.handlers import (
    cmd_antichannelpin,
    cmd_cleanlinked,
    on_linked_post,
)
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group


def _toggle_msg(gid: int, text: str) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="T"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text=text,
        answer=AsyncMock(),
        message_id=1,
    )


async def test_cmd_antichannelpin_toggles(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9400
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache.pop(gid, None)
    await cmd_antichannelpin(_toggle_msg(gid, "/antichannelpin on"), mock_bot, session)
    g = await session.get(Group, gid)
    assert g is not None and g.antichannelpin is True
    await cmd_antichannelpin(_toggle_msg(gid, "/antichannelpin off"), mock_bot, session)
    await session.refresh(g)
    assert g.antichannelpin is False


async def test_cmd_cleanlinked_toggles(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9401
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    admin_cache._cache.pop(gid, None)
    await cmd_cleanlinked(_toggle_msg(gid, "/cleanlinked on"), mock_bot, session)
    g = await session.get(Group, gid)
    assert g is not None and g.cleanlinked is True


def _linked_msg(gid: int) -> Message:
    return Message.model_construct(
        message_id=7,
        date=datetime.now(UTC),
        chat=Chat(id=gid, type="supergroup"),
        from_user=None,
        sender_chat=Chat(id=-100999, type="channel"),
        is_automatic_forward=True,
    )


async def test_cleanlinked_deletes_linked_post(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9410
    session.add(Group(id=gid, title="T", cleanlinked=True))
    await session.commit()
    await on_linked_post(_linked_msg(gid), mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()
    mock_bot.unpin_chat_message.assert_not_called()


async def test_antichannelpin_unpins_linked_post(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9411
    session.add(Group(id=gid, title="T", antichannelpin=True))
    await session.commit()
    await on_linked_post(_linked_msg(gid), mock_bot, session)
    mock_bot.unpin_chat_message.assert_awaited_once()
    mock_bot.delete_message.assert_not_called()


async def test_linked_post_skips_when_off(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9412
    session.add(Group(id=gid, title="T"))  # ikkalasi ham o'chiq (default)
    await session.commit()
    with pytest.raises(SkipHandler):
        await on_linked_post(_linked_msg(gid), mock_bot, session)
    mock_bot.delete_message.assert_not_called()
    mock_bot.unpin_chat_message.assert_not_called()
