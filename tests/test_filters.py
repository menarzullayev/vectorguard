"""Kontent filtrlari — FilterCache + _has_link."""

import types
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Chat, Message, MessageEntity
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.filters.infrastructure.filter_cache import FilterCache
from vectorguard.modules.filters.presentation.handlers import _has_link
from vectorguard.shared.infrastructure.db.models import BlacklistWord, Group, Note

GID = -1003000


async def test_filter_cache_loads_and_invalidates(session: AsyncSession):
    session.add(Group(id=GID, title="T", filter_links=True, blocklist_action="ban"))
    session.add(BlacklistWord(group_id=GID, word="spam"))
    session.add(Note(group_id=GID, trigger="hi", content="hello"))
    await session.commit()
    fc = FilterCache(ttl=60)
    cfg = await fc.get(session, GID)
    assert any(it.pattern == "spam" for it in cfg.block_items)
    assert cfg.blocklist_action == "ban"
    assert cfg.notes["hi"] == "hello"
    assert cfg.filter_links is True
    # kesh hit — o'sha obyekt
    assert await fc.get(session, GID) is cfg
    # invalidatsiya → qayta yuklash
    fc.invalidate(GID)
    assert await fc.get(session, GID) is not cfg


async def test_filter_cache_empty_group(session: AsyncSession):
    fc = FilterCache()
    cfg = await fc.get(session, -999)  # DB'da yo'q
    assert cfg.block_items == []
    assert cfg.blocklist_action == "delete"
    assert cfg.notes == {}
    assert cfg.filter_links is False


def _msg(**kw) -> Message:
    base = {
        "message_id": 1,
        "date": datetime.now(UTC),
        "chat": Chat(id=-1, type="supergroup"),
        "from_user": TgUser(id=1, is_bot=False, first_name="U"),
    }
    base.update(kw)
    return Message.model_construct(**base)


def test_has_link_detects_url_and_forward():
    plain = _msg(text="oddiy xabar")
    linked = _msg(
        text="see http://x.com",
        entities=[MessageEntity(type="url", offset=4, length=12)],
    )
    text_link = _msg(
        text="bu yerda",
        entities=[MessageEntity(type="text_link", offset=0, length=3, url="http://y.com")],
    )
    fwd = _msg(text="x", forward_from=TgUser(id=9, is_bot=False, first_name="F"))
    assert _has_link(plain) is False
    assert _has_link(linked) is True
    assert _has_link(text_link) is True
    assert _has_link(fwd) is True


def test_blacklist_word_boundary():
    import re

    blacklist = {"spam", "ass"}

    def hit(text: str) -> bool:
        low = text.lower()
        return any(re.search(rf"\b{re.escape(w)}\b", low) for w in blacklist)

    assert hit("bu spam xabar")  # butun so'z
    assert hit("SPAM!")  # punktuatsiya bilan ham
    assert not hit("class assistant")  # 'ass' 'class'/'assistant' ichida — O'CHIRMAYDI
    assert not hit("toza xabar")


async def test_scan_hash_whitespace_no_crash(session: AsyncSession, mock_bot):
    """'# ' (hash + bo'shliq) IndexError bermasligi kerak (log-flood oldini)."""
    import types

    from vectorguard.modules.filters.presentation.handlers import scan

    for text in ("#  ", "#\t", "# x"):
        msg = types.SimpleNamespace(
            text=text,
            caption=None,
            document=None,
            entities=None,
            caption_entities=None,
            chat=types.SimpleNamespace(id=-7770),
            from_user=types.SimpleNamespace(id=1, username=None, full_name="U"),
            message_id=1,
        )
        await scan(msg, mock_bot, session)  # crash bo'lmasligi kerak


async def test_scan_trigger_replies(session: AsyncSession, mock_bot):
    import types

    from vectorguard.modules.filters.presentation.handlers import filter_cache, scan

    session.add(Group(id=-7780, title="T"))
    session.add(Note(group_id=-7780, trigger="rules", content="Iltimos qoidalarga rioya"))
    await session.commit()
    filter_cache.invalidate(-7780)
    answered: list[str] = []

    async def answer(text: str) -> None:
        answered.append(text)

    msg = types.SimpleNamespace(
        text="#rules",
        caption=None,
        document=None,
        entities=None,
        caption_entities=None,
        chat=types.SimpleNamespace(id=-7780),
        message_id=1,
        answer=answer,
        from_user=types.SimpleNamespace(id=1, username=None, full_name="U"),
    )
    await scan(msg, mock_bot, session)
    assert answered and "qoidalarga" in answered[0]


async def test_scan_slash_noncommand_still_filtered(session: AsyncSession, mock_bot):
    """ "/" bilan boshlangan (lekin HAQIQIY buyruq EMAS) spam xabar endi filtrdan o'tmaydi.
    Oldin `~F.text.startswith("/")` tufayli butunlay bypass bo'lardi."""
    from vectorguard.modules.filters.presentation.handlers import filter_cache, scan

    session.add(Group(id=-7795, title="T", blocklist_action="delete"))
    session.add(BlacklistWord(group_id=-7795, word="spamword"))
    await session.commit()
    filter_cache.invalidate(-7795)
    mock_bot.get_chat_member = AsyncMock(return_value=types.SimpleNamespace(status="member"))
    mock_bot.delete_message = AsyncMock()
    msg = types.SimpleNamespace(
        text="/ arzon spamword bor",
        caption=None,
        document=None,
        entities=None,
        caption_entities=None,
        chat=types.SimpleNamespace(id=-7795),
        message_id=5,
        from_user=types.SimpleNamespace(id=1, username=None, full_name="U"),
    )
    await scan(msg, mock_bot, session)
    mock_bot.delete_message.assert_awaited()  # bypass yo'q → o'chirildi


async def test_scan_real_command_skipped(session: AsyncSession, mock_bot):
    """HAQIQIY buyruq (bot_command entity, offset 0) skanerdan o'tkazib yuboriladi."""
    from vectorguard.modules.filters.presentation.handlers import scan

    msg = types.SimpleNamespace(
        text="/ban 123",
        caption=None,
        document=None,
        entities=[types.SimpleNamespace(type="bot_command", offset=0, length=4)],
        caption_entities=None,
        chat=types.SimpleNamespace(id=-7796),
        message_id=6,
        from_user=types.SimpleNamespace(id=1, username=None, full_name="U"),
    )
    with pytest.raises(SkipHandler):
        await scan(msg, mock_bot, session)
