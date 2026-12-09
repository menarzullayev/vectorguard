"""Kanal oq ro'yxati — origin aniqlash + istisno + /allowchannel komandasi."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.allowlist.application.allowlist import origin_channel_id
from vectorguard.modules.antiad.presentation import handlers as antiad
from vectorguard.shared.infrastructure.allowlist import allowed_channel_cache, is_allowed_origin
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import AllowedChannel

GID = -1009990
CHAN = -1001234567


def _msg(sender_chat=None, forward_from_chat=None, forward_origin=None, chat_id=GID):
    return SimpleNamespace(
        chat=SimpleNamespace(id=chat_id),
        sender_chat=sender_chat,
        forward_from_chat=forward_from_chat,
        forward_origin=forward_origin,
    )


# ── origin_channel_id ────────────────────────────────────────────────────────────
def test_origin_sender_chat():
    assert origin_channel_id(_msg(sender_chat=SimpleNamespace(id=CHAN))) == CHAN


def test_origin_forward_from_chat():
    assert origin_channel_id(_msg(forward_from_chat=SimpleNamespace(id=CHAN))) == CHAN


def test_origin_forward_origin_chat():
    fo = SimpleNamespace(chat=SimpleNamespace(id=CHAN))
    assert origin_channel_id(_msg(forward_origin=fo)) == CHAN


def test_origin_anon_admin_is_none():
    # sender_chat == guruh (anonim admin) → kanal EMAS → None
    assert origin_channel_id(_msg(sender_chat=SimpleNamespace(id=GID))) is None


def test_origin_plain_none():
    assert origin_channel_id(_msg()) is None


# ── is_allowed_origin (DB) ───────────────────────────────────────────────────────
async def test_is_allowed_origin(session: AsyncSession):
    session.add(AllowedChannel(group_id=GID, chat_id=CHAN, title="Kanal"))
    await session.commit()
    allowed_channel_cache.invalidate(GID)
    fwd = _msg(forward_from_chat=SimpleNamespace(id=CHAN))
    assert (
        await is_allowed_origin(
            session, GID, origin_channel_id(_msg(sender_chat=SimpleNamespace(id=CHAN)))
        )
        is True
    )
    assert await is_allowed_origin(session, GID, origin_channel_id(fwd)) is True
    assert (
        await is_allowed_origin(
            session, GID, origin_channel_id(_msg(sender_chat=SimpleNamespace(id=-777)))
        )
        is False
    )
    assert await is_allowed_origin(session, GID, origin_channel_id(_msg())) is False


# ── /allowchannel komandasi ──────────────────────────────────────────────────────
def _cmd(text, uid=1):
    return SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        reply_to_message=None,
        answer=AsyncMock(),
    )


async def test_allowchannel_adds(session: AsyncSession, mock_bot, monkeypatch):
    monkeypatch.setattr(admin_cache, "is_admin", AsyncMock(return_value=True))
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    mock_bot.get_chat = AsyncMock(return_value=SimpleNamespace(id=CHAN, title="AYT Ishnik"))
    allowed_channel_cache.invalidate(GID)
    await antiad.cmd_allowchannel(_cmd("/allowchannel @IamAYTIshnik"), mock_bot, session)
    row = (
        await session.execute(select(AllowedChannel).where(AllowedChannel.chat_id == CHAN))
    ).scalar_one_or_none()
    assert row is not None and row.group_id == GID


async def test_disallowchannel_removes(session: AsyncSession, mock_bot, monkeypatch):
    monkeypatch.setattr(admin_cache, "is_admin", AsyncMock(return_value=True))
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    session.add(AllowedChannel(group_id=GID, chat_id=CHAN, title="x"))
    await session.commit()
    mock_bot.get_chat = AsyncMock(return_value=SimpleNamespace(id=CHAN, title="x"))
    await antiad.cmd_disallowchannel(_cmd("/disallowchannel @IamAYTIshnik"), mock_bot, session)
    allowed_channel_cache.invalidate(GID)
    assert (
        await is_allowed_origin(
            session, GID, origin_channel_id(_msg(sender_chat=SimpleNamespace(id=CHAN)))
        )
        is False
    )
