"""W1 Mod Completion: promote/demote/pin service helpers + per-group warn config."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.config import settings
from vectorguard.modules.verification.infrastructure.verification import unpin_all
from vectorguard.shared.infrastructure.db.models import Group, ModLog, Warn
from vectorguard.shared.infrastructure.member_actions import (
    demote_member,
    pin_message,
    promote_member,
    unpin_message,
)
from vectorguard.shared.infrastructure.moderation_helpers import _warn_cfg
from vectorguard.shared.presentation.moderation_helpers import _apply_warn

GID = -1002999


# ── Service helperlar (mock bot) ──────────────────────────────────────────────


async def test_promote_no_self_escalation(mock_bot: AsyncMock):
    assert await promote_member(TEST_BOT_ID, GID, 42) is True
    kw = mock_bot.promote_chat_member.await_args.kwargs
    # can_promote_members BERILMASLIGI shart (admin yangi adminlar yaratolmasin)
    assert kw.get("can_promote_members") is not True
    assert kw["can_delete_messages"] is True


async def test_demote_zeroes_all(mock_bot: AsyncMock):
    assert await demote_member(TEST_BOT_ID, GID, 42) is True
    kw = mock_bot.demote = mock_bot.promote_chat_member.await_args.kwargs
    assert all(v is False for k, v in kw.items() if k.startswith("can_"))


async def test_pin_silent_by_default(mock_bot: AsyncMock):
    assert await pin_message(TEST_BOT_ID, GID, 7) is True
    assert mock_bot.pin_chat_message.await_args.kwargs["disable_notification"] is True


async def test_pin_loud(mock_bot: AsyncMock):
    await pin_message(TEST_BOT_ID, GID, 7, notify=True)
    assert mock_bot.pin_chat_message.await_args.kwargs["disable_notification"] is False


async def test_unpin_and_unpin_all(mock_bot: AsyncMock):
    assert await unpin_message(TEST_BOT_ID, GID, 7) is True
    assert await unpin_all(TEST_BOT_ID, GID) is True
    mock_bot.unpin_chat_message.assert_awaited_once()
    mock_bot.unpin_all_chat_messages.assert_awaited_once()


async def test_helpers_return_false_when_bot_missing():
    # registry'da bot yo'q → False (crash emas)
    assert await promote_member(999, GID, 1) is False
    assert await pin_message(999, GID, 1) is False


# ── Per-group warn config ─────────────────────────────────────────────────────


async def test_warn_cfg_falls_back_to_global(session: AsyncSession):
    session.add(Group(id=GID, title="G"))
    await session.commit()
    limit, action, tmin = await _warn_cfg(session, GID)
    assert limit == settings.warn_limit
    assert action == settings.warn_action


async def test_warn_cfg_per_group_override(session: AsyncSession):
    session.add(Group(id=GID, title="G", warn_limit=2, warn_action="ban", warn_time_min=60))
    await session.commit()
    limit, action, tmin = await _warn_cfg(session, GID)
    assert (limit, action, tmin) == (2, "ban", 60)


# ── _apply_warn eskalatsiya per-group config bilan ────────────────────────────


def _fake_msg() -> SimpleNamespace:
    return SimpleNamespace(chat=SimpleNamespace(id=GID), answer=AsyncMock())


async def test_apply_warn_escalates_at_group_limit(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.id = TEST_BOT_ID
    session.add(Group(id=GID, title="G", warn_limit=1, warn_action="kick"))
    await session.commit()
    msg = _fake_msg()
    await _apply_warn(
        session=session, msg=msg, bot=mock_bot, lang="uz", actor=1, uid=42, name="T", reason="spam"
    )
    # 1-warn limitga yetdi → eskalatsiya (ban_chat_member with until=None => kick)
    mock_bot.ban_chat_member.assert_awaited()
    # warn'lar deaktiv qilindi
    remaining = (
        await session.execute(
            Warn.__table__.select().where(
                Warn.group_id == GID, Warn.user_id == 42, Warn.active.is_(True)
            )
        )
    ).all()
    assert remaining == []
    # autowarn modlog yozildi
    logs = (await session.execute(ModLog.__table__.select())).all()
    assert any(row.action == "autowarn" for row in logs)


async def test_apply_warn_below_limit_just_counts(session: AsyncSession, mock_bot: AsyncMock):
    mock_bot.id = TEST_BOT_ID
    session.add(Group(id=GID, title="G", warn_limit=3, warn_action="mute"))
    await session.commit()
    msg = _fake_msg()
    await _apply_warn(
        session=session, msg=msg, bot=mock_bot, lang="uz", actor=1, uid=42, name="T", reason=None
    )
    mock_bot.ban_chat_member.assert_not_awaited()
    msg.answer.assert_awaited_once()  # "warned (1/3)"
