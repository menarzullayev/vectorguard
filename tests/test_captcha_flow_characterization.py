"""Characterization of the open-captcha answer flow: repeated and parallel answers,
a kick the bot cannot perform, and the flow counters.

Written against the current module, before the verification split, so the move keeps
the same behaviour.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Chat, ChatMemberLeft, ChatMemberMember, ChatMemberUpdated
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.open_captcha.presentation import captcha
from vectorguard.modules.open_captcha.presentation import handlers as open_captcha
from vectorguard.modules.verification.presentation.sweep import timeout_sweep
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.core.metrics import join_flow_total
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest

GID = -3101
NEW = TgUser(id=601, is_bot=False, first_name="New", language_code="uz")
ADMIN = TgUser(id=910, is_bot=False, first_name="Admin")


@pytest.fixture(autouse=True)
def _not_admin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        admin_cache, "is_admin", AsyncMock(side_effect=lambda b, c, u: u == ADMIN.id)
    )
    open_captcha._wrong.clear()


def _joined(user: TgUser = NEW) -> ChatMemberUpdated:
    return ChatMemberUpdated.model_construct(
        chat=Chat(id=GID, type="supergroup", title="G"),
        from_user=user,
        date=datetime.now(UTC),
        old_chat_member=ChatMemberLeft.model_construct(status="left", user=user),
        new_chat_member=ChatMemberMember.model_construct(status="member", user=user),
    )


def _bot(mock_bot: AsyncMock) -> AsyncMock:
    mock_bot.id = TEST_BOT_ID
    mock_bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=77))
    return mock_bot


async def _group(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G"))
    await session.commit()


async def _req(session: AsyncSession) -> JoinRequest:
    from sqlalchemy import select

    return (
        (await session.execute(select(JoinRequest).where(JoinRequest.source == "open")))
        .scalars()
        .one()
    )


def _cb(req: JoinRequest, value: int, user: TgUser = NEW) -> CallbackQuery:
    q = CallbackQuery.model_construct(
        id="1", from_user=user, chat_instance="x", data=f"oc:{req.id}:{value}"
    )
    object.__setattr__(q, "answer", AsyncMock())
    return q


def _count(stage: str) -> float:
    return join_flow_total.labels(stage=stage)._value.get()


async def _challenged(session: AsyncSession, mock_bot: AsyncMock) -> tuple[AsyncMock, JoinRequest]:
    await _group(session)
    bot = _bot(mock_bot)
    await captcha.maybe_challenge(_joined(), bot, session)
    req = await _req(session)
    mock_bot.restrict_chat_member.reset_mock()
    return bot, req


async def test_repeated_correct_answer_after_pass_is_expired(
    session: AsyncSession, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    welcome = AsyncMock()
    monkeypatch.setattr("vectorguard.shared.presentation.welcome.deliver_welcome", welcome)
    bot, req = await _challenged(session, mock_bot)
    before = _count("open_passed")

    await open_captcha.cb_open_captcha(_cb(req, req.challenge_answer), bot, session)
    second = _cb(req, req.challenge_answer)
    await open_captcha.cb_open_captcha(second, bot, session)

    assert req.status == "approved"
    assert mock_bot.restrict_chat_member.await_count == 1  # unmuted once
    assert _count("open_passed") == before + 1
    welcome.assert_awaited_once()  # welcome only for the first answer
    second.answer.assert_awaited_once()
    assert second.answer.await_args.kwargs.get("show_alert") is True  # expired alert


async def test_repeated_answer_after_decline_does_not_kick_again(
    session: AsyncSession, mock_bot: AsyncMock
) -> None:
    bot, req = await _challenged(session, mock_bot)
    before = _count("open_failed")
    wrong = (req.challenge_answer + 1) % 4
    for _ in range(open_captcha.MAX_WRONG):
        await open_captcha.cb_open_captcha(_cb(req, wrong), bot, session)
    assert req.status == "declined"
    bot.ban_chat_member.reset_mock()

    late = _cb(req, wrong)
    await open_captcha.cb_open_captcha(late, bot, session)

    bot.ban_chat_member.assert_not_awaited()
    assert _count("open_failed") == before + 1
    assert late.answer.await_args.kwargs.get("show_alert") is True


async def test_parallel_correct_answers_are_recorded_consistently(
    session: AsyncSession, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    welcome = AsyncMock()
    monkeypatch.setattr("vectorguard.shared.presentation.welcome.deliver_welcome", welcome)
    bot, req = await _challenged(session, mock_bot)
    before = _count("open_passed")

    await asyncio.gather(
        open_captcha.cb_open_captcha(_cb(req, req.challenge_answer), bot, session),
        open_captcha.cb_open_captcha(_cb(req, req.challenge_answer), bot, session),
    )

    # whichever answer lands first wins; the request is approved exactly once
    assert req.status == "approved"
    assert _count("open_passed") - before == mock_bot.restrict_chat_member.await_count


async def test_kick_without_rights_still_declines_and_counts(
    session: AsyncSession, mock_bot: AsyncMock
) -> None:
    bot, req = await _challenged(session, mock_bot)
    bot.ban_chat_member.side_effect = TelegramBadRequest(
        method=MagicMock(), message="CHAT_ADMIN_REQUIRED"
    )
    before = _count("open_failed")
    wrong = (req.challenge_answer + 1) % 4

    for _ in range(open_captcha.MAX_WRONG):
        q = _cb(req, wrong)
        await open_captcha.cb_open_captcha(q, bot, session)

    # the failed kick does not raise: the request is declined and the counter moves
    assert req.status == "declined"
    assert req.decline_reason == "captcha_failed"
    assert _count("open_failed") == before + 1
    assert q.answer.await_args.kwargs.get("show_alert") is True


async def test_timeout_sweep_counts_kicks(session: AsyncSession, mock_bot: AsyncMock) -> None:
    from sqlalchemy import update

    from vectorguard.shared.infrastructure.core.metrics import kicks_total

    bot, req = await _challenged(session, mock_bot)
    await session.execute(
        update(JoinRequest)
        .where(JoinRequest.id == req.id)
        .values(created_at=datetime(2020, 1, 1, tzinfo=UTC))
    )
    await session.commit()
    before = kicks_total._value.get()

    await timeout_sweep(session)

    assert kicks_total._value.get() == before + 1
