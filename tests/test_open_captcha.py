"""G2-A: ochiq kirish uchun guruh ichidagi captcha."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, ChatMemberLeft, ChatMemberMember, ChatMemberUpdated
from aiogram.types import User as TgUser
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.open_captcha.presentation import captcha
from vectorguard.modules.open_captcha.presentation import handlers as open_captcha
from vectorguard.modules.verification.presentation.sweep import timeout_sweep
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest

GID = -3001
NEW = TgUser(id=501, is_bot=False, first_name="New", language_code="uz")
ADMIN = TgUser(id=900, is_bot=False, first_name="Admin")


@pytest.fixture(autouse=True)
def _not_admin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        admin_cache, "is_admin", AsyncMock(side_effect=lambda b, c, u: u == ADMIN.id)
    )
    open_captcha._wrong.clear()


def _joined(user: TgUser = NEW, actor: TgUser | None = None) -> ChatMemberUpdated:
    return ChatMemberUpdated.model_construct(
        chat=Chat(id=GID, type="supergroup", title="G"),
        from_user=actor or user,
        date=datetime.now(UTC),
        old_chat_member=ChatMemberLeft.model_construct(status="left", user=user),
        new_chat_member=ChatMemberMember.model_construct(status="member", user=user),
    )


def _bot(mock_bot: AsyncMock) -> AsyncMock:
    mock_bot.id = TEST_BOT_ID
    mock_bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=77))
    return mock_bot


async def _group(session: AsyncSession, **kw: object) -> None:
    session.add(Group(id=GID, title="G", **kw))
    await session.commit()


async def _req(session: AsyncSession) -> JoinRequest:
    return (
        (await session.execute(select(JoinRequest).where(JoinRequest.source == "open")))
        .scalars()
        .one()
    )


async def test_open_join_mutes_and_challenges(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session)
    bot = _bot(mock_bot)

    assert await captcha.maybe_challenge(_joined(), bot, session) is True

    mock_bot.restrict_chat_member.assert_awaited()  # mute
    req = await _req(session)
    assert req.status == "pending" and req.captcha_msg_id == 77 and req.challenge_answer
    kb = bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0]
    assert len(kb) == 4 and str(req.challenge_answer) in [b.text for b in kb]


@pytest.mark.parametrize("case", ["admin_added", "disabled", "recent_flow"])
async def test_skips(case: str, session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, open_captcha=(case != "disabled"))
    if case == "recent_flow":
        session.add(
            JoinRequest(
                group_id=GID,
                bot_id=1,
                user_id=NEW.id,
                full_name="N",
                query_id="q",
                nonce="n",
                status="approved",
                source="query",
            )
        )
        await session.commit()
    event = _joined(actor=ADMIN if case == "admin_added" else None)

    assert await captcha.maybe_challenge(event, _bot(mock_bot), session) is False
    mock_bot.restrict_chat_member.assert_not_awaited()


def _cb(req: JoinRequest, value: int, user: TgUser = NEW) -> CallbackQuery:
    q = CallbackQuery.model_construct(
        id="1", from_user=user, chat_instance="x", data=f"oc:{req.id}:{value}"
    )
    object.__setattr__(q, "answer", AsyncMock())
    return q


async def test_only_target_user_can_answer(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session)
    bot = _bot(mock_bot)
    await captcha.maybe_challenge(_joined(), bot, session)
    req = await _req(session)

    q = _cb(req, req.challenge_answer, user=ADMIN)
    await open_captcha.cb_open_captcha(q, bot, session)

    from vectorguard.i18n import t

    assert q.answer.await_args.args[0] == t("oc_not_you", ADMIN.language_code)
    assert req.status == "pending"


async def test_correct_answer_unmutes_and_welcomes(
    session: AsyncSession, mock_bot: AsyncMock, monkeypatch: pytest.MonkeyPatch
):
    welcome = AsyncMock()
    monkeypatch.setattr("vectorguard.shared.presentation.welcome.deliver_welcome", welcome)
    await _group(session)
    bot = _bot(mock_bot)
    await captcha.maybe_challenge(_joined(), bot, session)
    req = await _req(session)
    mock_bot.restrict_chat_member.reset_mock()

    await open_captcha.cb_open_captcha(_cb(req, req.challenge_answer), bot, session)

    assert req.status == "approved"
    perms = mock_bot.restrict_chat_member.await_args.kwargs["permissions"]
    assert perms.can_send_messages is True  # mute olindi
    bot.delete_message.assert_awaited_with(GID, 77)  # captcha o'chdi
    welcome.assert_awaited_once()


async def test_three_wrong_answers_kick(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session)
    bot = _bot(mock_bot)
    await captcha.maybe_challenge(_joined(), bot, session)
    req = await _req(session)

    first_answer = req.challenge_answer
    await open_captcha.cb_open_captcha(_cb(req, -999), bot, session)
    assert req.status == "pending" and bot.edit_message_text.await_count == 1  # yangi savol
    assert req.challenge_answer is not None and first_answer is not None
    await open_captcha.cb_open_captcha(_cb(req, -999), bot, session)
    await open_captcha.cb_open_captcha(_cb(req, -999), bot, session)

    assert (req.status, req.decline_reason) == ("declined", "captcha_failed")
    mock_bot.ban_chat_member.assert_awaited()  # kick = ban + unban


async def test_timeout_kicks_and_deletes_captcha(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session)
    bot = _bot(mock_bot)
    await captcha.maybe_challenge(_joined(), bot, session)
    req = await _req(session)
    await session.execute(
        update(JoinRequest)
        .where(JoinRequest.id == req.id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=10))
    )
    await session.commit()

    assert await timeout_sweep(session) == 1
    mock_bot.ban_chat_member.assert_awaited()
    mock_bot.delete_message.assert_awaited_with(GID, 77)
