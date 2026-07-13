"""Kontent filtrlari — FilterCache + _has_link."""

from datetime import UTC, datetime

from aiogram.types import Chat, Message, MessageEntity
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.handlers.filters import FilterCache, _has_link
from vectorguard.db.models import BlacklistWord, Group, Note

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


def _msg(**kw) -> Message:  # type: ignore[no-untyped-def]
    base = dict(
        message_id=1, date=datetime.now(UTC), chat=Chat(id=-1, type="supergroup"),
        from_user=TgUser(id=1, is_bot=False, first_name="U"),
    )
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

    assert hit("bu spam xabar")        # butun so'z
    assert hit("SPAM!")                # punktuatsiya bilan ham
    assert not hit("class assistant")  # 'ass' 'class'/'assistant' ichida — O'CHIRMAYDI
    assert not hit("toza xabar")


async def test_scan_hash_whitespace_no_crash(session: AsyncSession, mock_bot):  # type: ignore[no-untyped-def]
    """'# ' (hash + bo'shliq) IndexError bermasligi kerak (log-flood oldini)."""
    import types

    from vectorguard.bot.handlers.filters import scan

    for text in ("#  ", "#\t", "# x"):
        msg = types.SimpleNamespace(
            text=text, caption=None, document=None, entities=None, caption_entities=None,
            chat=types.SimpleNamespace(id=-7770),
            from_user=types.SimpleNamespace(id=1, username=None, full_name='U'), message_id=1,
        )
        await scan(msg, mock_bot, session)  # crash bo'lmasligi kerak


async def test_scan_trigger_replies(session: AsyncSession, mock_bot):  # type: ignore[no-untyped-def]
    import types

    from vectorguard.bot.handlers.filters import filter_cache, scan

    session.add(Group(id=-7780, title="T"))
    session.add(Note(group_id=-7780, trigger="rules", content="Iltimos qoidalarga rioya"))
    await session.commit()
    filter_cache.invalidate(-7780)
    answered: list[str] = []

    async def answer(text: str) -> None:
        answered.append(text)

    msg = types.SimpleNamespace(
        text="#rules", caption=None, document=None, entities=None, caption_entities=None,
        chat=types.SimpleNamespace(id=-7780), message_id=1, answer=answer,
        from_user=types.SimpleNamespace(id=1, username=None, full_name="U"),
    )
    await scan(msg, mock_bot, session)
    assert answered and "qoidalarga" in answered[0]
