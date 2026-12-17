"""W2 Locks — aniqlash, cache, enforcement + SkipHandler (filters.scan yutilmasin)."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Chat, Message, MessageEntity
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.locks.presentation.handlers import _message_locks, _parse_types, lock_scan
from vectorguard.shared.domain.locks import LOCK_TYPES
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, Lock
from vectorguard.shared.infrastructure.lock_cache import LockCache, lock_cache


def _m(**kw) -> Message:
    base = {
        "message_id": 1,
        "date": datetime.now(UTC),
        "chat": Chat(id=-1, type="supergroup"),
        "from_user": TgUser(id=5, is_bot=False, first_name="U"),
    }
    base.update(kw)
    return Message.model_construct(**base)


# ── Aniqlash (sof funksiya) ───────────────────────────────────────────────────


def test_detect_sticker_is_media_and_all():
    h = _message_locks(_m(sticker=object()))
    assert "sticker" in h and "media" in h and "all" in h
    assert "url" not in h


def test_detect_url_and_text():
    h = _message_locks(
        _m(text="see http://x.com", entities=[MessageEntity(type="url", offset=4, length=12)])
    )
    assert {"url", "text", "all"} <= h and "media" not in h


def test_detect_invitelink():
    h = _message_locks(
        _m(text="join t.me/+AbCd", entities=[MessageEntity(type="url", offset=5, length=10)])
    )
    assert "invitelink" in h and "url" in h


def test_detect_cyrillic_forward():
    h = _message_locks(_m(text="привет", forward_origin=object()))
    assert {"cyrillic", "forward", "text", "all"} <= h


def test_detect_plain_text_no_url():
    h = _message_locks(_m(text="just plain latin text"))
    assert h == {"text", "all"}


def test_parse_types_valid_unknown():
    valid, unknown = _parse_types(["url", "#Sticker", "bogus", "ALL"])
    assert valid == ["url", "sticker", "all"] and unknown == ["bogus"]


# ── Cache ─────────────────────────────────────────────────────────────────────


async def test_lock_cache_loads_and_invalidates(session: AsyncSession):
    gid = -9100
    session.add(Group(id=gid, title="T", lock_action="ban"))
    session.add(Lock(group_id=gid, lock_type="url"))
    await session.commit()
    lc = LockCache(ttl=60)
    locks, action = await lc.get(session, gid)
    assert locks == frozenset({"url"}) and action == "ban"
    assert (await lc.get(session, gid))[0] is locks  # cache hit (o'sha obyekt)
    lc.invalidate(gid)
    assert (await lc.get(session, gid))[0] is not locks


async def test_lock_cache_defaults_delete(session: AsyncSession):
    locks, action = await LockCache().get(session, -9199)
    assert locks == frozenset() and action == "delete"


# ── Enforcement + SkipHandler ─────────────────────────────────────────────────


def _live_msg(gid: int, uid: int = 5, **content) -> Message:
    return _m(
        chat=Chat(id=gid, type="supergroup"),
        from_user=TgUser(id=uid, is_bot=False, first_name="U"),
        **content,
    )


async def test_no_locks_skips(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9200
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    with pytest.raises(SkipHandler):  # qulf yo'q → filters.scan ishlashi uchun skip
        await lock_scan(_live_msg(gid, sticker=object()), mock_bot, session)
    mock_bot.delete_message.assert_not_called()


async def test_locked_type_deleted(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9201
    session.add(Group(id=gid, title="T"))
    session.add(Lock(group_id=gid, lock_type="sticker"))
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])  # a'zo admin emas

    await lock_scan(_live_msg(gid, sticker=object()), mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()


async def test_admin_exempt_skips(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9202
    session.add(Group(id=gid, title="T"))
    session.add(Lock(group_id=gid, lock_type="sticker"))
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)

    adm = type("M", (), {"user": TgUser(id=5, is_bot=False, first_name="A")})()
    mock_bot.get_chat_administrators = AsyncMock(return_value=[adm])  # sender=5 admin
    with pytest.raises(SkipHandler):
        await lock_scan(_live_msg(gid, uid=5, sticker=object()), mock_bot, session)
    mock_bot.delete_message.assert_not_called()


async def test_unmatched_type_skips(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9203
    session.add(Group(id=gid, title="T"))
    session.add(Lock(group_id=gid, lock_type="url"))  # faqat url qulflangan
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])

    with pytest.raises(SkipHandler):  # oddiy matn — url yo'q → skip
        await lock_scan(_live_msg(gid, text="just text"), mock_bot, session)
    mock_bot.delete_message.assert_not_called()


def test_lock_types_complete():
    assert {"url", "forward", "media", "sticker", "all", "invitelink", "rtl"} <= LOCK_TYPES
    assert len(LOCK_TYPES) >= 30


# ── Verify regressiyalari (W2) ────────────────────────────────────────────────


def _cmd_msg(gid: int, text: str = "/stats") -> Message:
    return _m(
        chat=Chat(id=gid, type="supergroup"),
        from_user=TgUser(id=5, is_bot=False, first_name="U"),
        text=text,
        entities=[MessageEntity(type="bot_command", offset=0, length=len(text))],
    )


async def test_text_lock_does_not_touch_commands(session: AsyncSession, mock_bot: AsyncMock):
    """HIGH regressiya: 'text' qulf /stats ni o'chirmasin/ban qilmasin (keyingi router)."""
    gid = -9300
    session.add(Group(id=gid, title="T", lock_action="ban"))
    session.add(Lock(group_id=gid, lock_type="text"))
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    with pytest.raises(SkipHandler):
        await lock_scan(_cmd_msg(gid, "/stats"), mock_bot, session)
    mock_bot.delete_message.assert_not_called()
    mock_bot.ban_chat_member.assert_not_called()


async def test_command_lock_deletes_only_no_ban(session: AsyncSession, mock_bot: AsyncMock):
    """'command' qulf + lock_action=ban → buyruq FAQAT o'chiriladi, ban YO'Q."""
    gid = -9301
    session.add(Group(id=gid, title="T", lock_action="ban"))
    session.add(Lock(group_id=gid, lock_type="command"))
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    await lock_scan(_cmd_msg(gid, "/stats"), mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()
    mock_bot.ban_chat_member.assert_not_called()


def test_invitelink_text_link_detected():
    """MEDIUM regressiya: hyperlink (text_link) ichidagi invite ham aniqlanadi."""
    h = _message_locks(
        _m(
            text="Join us",
            entities=[
                MessageEntity(type="text_link", offset=0, length=7, url="https://t.me/+SecretHash")
            ],
        )
    )
    assert "invitelink" in h and "url" in h


async def test_lock_no_duplicate_rows(session: AsyncSession, mock_bot: AsyncMock):
    """MEDIUM regressiya: /lock photo photo video → har biri BITTA qator."""
    from collections import Counter
    from types import SimpleNamespace

    from sqlalchemy import select

    from vectorguard.modules.locks.presentation.handlers import cmd_lock

    gid = -9302
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="T"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text="/lock photo photo video",
        answer=AsyncMock(),
        message_id=1,
    )
    await cmd_lock(msg, mock_bot, session)
    rows = (await session.execute(select(Lock.lock_type).where(Lock.group_id == gid))).all()
    c = Counter(r[0] for r in rows)
    assert c["photo"] == 1 and c["video"] == 1


# ── P2: per-lock action override + reason ─────────────────────────────────────


async def test_lock_cache_detail_returns_override(session: AsyncSession):
    """lock_cache.detail per-lock (action, reason) ni qaytaradi; yo'q bo'lsa (None, None)."""
    gid = -9150
    session.add(Group(id=gid, title="T"))
    session.add(Lock(group_id=gid, lock_type="url", action="mute", reason="no"))
    await session.commit()
    lc = LockCache()
    assert await lc.detail(session, gid, "url") == ("mute", "no")
    assert await lc.detail(session, gid, "sticker") == (None, None)


async def test_lock_reason_in_modlog(session: AsyncSession, mock_bot: AsyncMock):
    """Per-lock reason enforcement modlog'iga yoziladi (delete yo'li)."""
    from sqlalchemy import select

    from vectorguard.shared.infrastructure.db.models import ModLog

    gid = -9260
    session.add(Group(id=gid, title="T"))  # lock_action default → delete
    session.add(Lock(group_id=gid, lock_type="sticker", reason="stikerlar taqiq"))
    await session.commit()
    lock_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    await lock_scan(_live_msg(gid, sticker=object()), mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()
    ml = (await session.execute(select(ModLog).where(ModLog.group_id == gid))).scalars().first()
    assert ml is not None and ml.action == "lock_del" and ml.reason == "stikerlar taqiq"


# ── P2b: kengaytirilgan lock turlari ──────────────────────────────────────────


def test_detect_p2b_structural_types():
    assert "spoiler" in _message_locks(_m(text="x", has_media_spoiler=True))
    assert "externalreply" in _message_locks(_m(text="x", external_reply=object()))
    assert "paidmedia" in _message_locks(_m(paid_media=object()))
    assert "giveaway" in _message_locks(_m(giveaway=object()))
    assert "checklist" in _message_locks(_m(checklist=object()))
    assert "album" in _message_locks(_m(photo=[object()], media_group_id="mg1"))


def test_detect_cjk_and_zalgo():
    assert "cjk" in _message_locks(_m(text="こんにちは"))  # yapon
    assert "cjk" in _message_locks(_m(text="中文"))  # xitoy
    assert "zalgo" in _message_locks(_m(text="a\u0300\u0301\u0302\u0303"))  # 4 birlashuvchi belgi
    assert "zalgo" not in _message_locks(_m(text="normal latin text"))
    assert "cjk" not in _message_locks(_m(text="normal latin text"))


def test_detect_forward_subtypes():
    from aiogram.types import MessageOriginChannel, MessageOriginUser

    ch = MessageOriginChannel.model_construct(type="channel")
    assert "forwardchannel" in _message_locks(_m(text="x", forward_origin=ch))

    human = MessageOriginUser.model_construct(
        type="user", sender_user=TgUser(id=1, is_bot=False, first_name="A")
    )
    h = _message_locks(_m(text="x", forward_origin=human))
    assert "forwarduser" in h and "forwardbot" not in h

    bot = MessageOriginUser.model_construct(
        type="user", sender_user=TgUser(id=2, is_bot=True, first_name="B")
    )
    assert {"forwarduser", "forwardbot"} <= _message_locks(_m(text="x", forward_origin=bot))
