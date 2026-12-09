"""Join oqimi: guard-bot (query_id), DM fallback (user_chat_id), queue, rad yozuvlari."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat, ChatJoinRequest
from aiogram.types import User as TgUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.antiraid.application.antiraid import antiraid
from vectorguard.modules.join_request.presentation.handlers import handle_join_request
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest

OWNER = 4242


def _event(
    chat_id: int, user_id: int = 77, query_id: str | None = "qid-1", date: datetime | None = None
) -> ChatJoinRequest:
    ev = ChatJoinRequest.model_construct(
        chat=Chat(id=chat_id, type="supergroup", title="G"),
        from_user=TgUser(id=user_id, is_bot=False, first_name="U", language_code="uz"),
        user_chat_id=user_id,
        date=date or datetime.now(UTC),
        query_id=query_id,
    )
    object.__setattr__(ev, "send_webapp", AsyncMock(return_value=True))
    return ev


def _bot() -> AsyncMock:
    bot = AsyncMock()
    bot.id = TEST_BOT_ID
    me = AsyncMock()
    me.username = "joinentrybot"
    bot.me = AsyncMock(return_value=me)
    return bot


async def _group(session: AsyncSession, chat_id: int, **kw: object) -> Group:
    g = Group(id=chat_id, title="G", **{"owner_user_id": OWNER, **kw})
    session.add(g)
    await session.commit()
    return g


async def _rows(session: AsyncSession, chat_id: int) -> list[JoinRequest]:
    return list(
        (await session.execute(select(JoinRequest).where(JoinRequest.group_id == chat_id)))
        .scalars()
        .all()
    )


@pytest.fixture(autouse=True)
def _no_raid():
    from vectorguard.modules.join_request.presentation import handlers as join_request

    join_request._dm_seen.clear()
    yield
    antiraid._active_until.clear()
    antiraid._joins.clear()


async def test_query_flow_shows_webapp(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, -1001)
    ev, bot = _event(-1001), _bot()

    await handle_join_request(ev, bot, session)

    ev.send_webapp.assert_awaited_once()
    url = ev.send_webapp.await_args.kwargs["web_app_url"]
    assert "mode=math" in url and "q=" in url
    (req,) = await _rows(session, -1001)
    assert req.source == "query" and req.status == "pending" and req.challenge_answer


async def test_query_flow_uses_group_timeout(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, -1002, verify_timeout_min=12)
    ev = _event(-1002)

    await handle_join_request(ev, _bot(), session)

    assert "to=12" in ev.send_webapp.await_args.kwargs["web_app_url"]


async def test_webapp_failure_queues_instead_of_default_approve(
    session: AsyncSession, mock_bot: AsyncMock
):
    await _group(session, -1003)
    ev, bot = _event(-1003), _bot()
    ev.send_webapp.side_effect = RuntimeError("telegram down")

    await handle_join_request(ev, bot, session)

    bot.answer_chat_join_request_query.assert_awaited_once_with(
        chat_join_request_query_id="qid-1", result="queue"
    )
    (req,) = await _rows(session, -1003)
    assert req.status == "queued"


async def test_no_query_id_sends_dm_captcha_and_alerts_owner(
    session: AsyncSession, mock_bot: AsyncMock
):
    await _group(session, -1004)
    ev, bot = _event(-1004, user_id=88, query_id=None), _bot()

    await handle_join_request(ev, bot, session)

    targets = [c.args[0] for c in bot.send_message.await_args_list]
    assert OWNER in targets and 88 in targets  # owner ogohlantirildi + user'ga DM
    dm = next(c for c in bot.send_message.await_args_list if c.args[0] == 88)
    button = dm.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.web_app is not None and "n=" in button.web_app.url
    mock_bot.decline_chat_join_request.assert_not_awaited()  # endi RAD ETILMAYDI
    (req,) = await _rows(session, -1004)
    assert req.source == "dm" and req.query_id is None and req.status == "pending"


async def test_owner_alert_is_throttled(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, -1005)
    bot = _bot()
    await handle_join_request(_event(-1005, user_id=1, query_id=None), bot, session)
    await handle_join_request(_event(-1005, user_id=2, query_id=None), bot, session)

    owner_msgs = [c for c in bot.send_message.await_args_list if c.args[0] == OWNER]
    assert len(owner_msgs) == 1


async def test_dm_failure_hands_off_to_group_captcha(session: AsyncSession, mock_bot: AsyncMock):
    """Prod 2026-11-27: 'bot can't initiate conversation' — so'rov tasdiqlanib, a'zo mute holda
    guruh ichidagi captcha'ga o'tadi (admin kerak emas)."""
    from types import SimpleNamespace

    await _group(session, -1006, owner_user_id=None)
    bot = _bot()
    bot.id = TEST_BOT_ID

    async def _send(chat_id, text, **kw):
        if chat_id > 0:  # DM
            raise RuntimeError("Forbidden: bot can't initiate conversation with a user")
        return SimpleNamespace(message_id=55)

    bot.send_message = AsyncMock(side_effect=_send)

    await handle_join_request(_event(-1006, query_id=None), bot, session)

    mock_bot.approve_chat_join_request.assert_awaited_once()
    mock_bot.restrict_chat_member.assert_awaited()  # mute
    mock_bot.decline_chat_join_request.assert_not_awaited()
    rows = {r.source: r for r in await _rows(session, -1006)}
    assert rows["dm"].status == "handoff"
    assert rows["open"].status == "pending" and rows["open"].captcha_msg_id == 55


async def test_dm_failure_without_approve_right_queues(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, -1016, owner_user_id=None)
    bot = _bot()
    bot.id = TEST_BOT_ID
    bot.send_message.side_effect = RuntimeError("Forbidden: bot can't initiate conversation")
    mock_bot.approve_chat_join_request = AsyncMock(return_value=False)

    await handle_join_request(_event(-1016, query_id=None), bot, session)

    (req,) = await _rows(session, -1016)
    assert req.status == "queued"


async def test_dm_telegram_retry_is_ignored(session: AsyncSession, mock_bot: AsyncMock):
    """Webhook retry — o'sha so'rov (bir xil `date`) ikkinchi DM yubormaydi."""
    await _group(session, -1007)
    bot = _bot()
    when = datetime(2026, 11, 27, 8, 0, tzinfo=UTC)
    await handle_join_request(_event(-1007, user_id=5, query_id=None, date=when), bot, session)
    await handle_join_request(_event(-1007, user_id=5, query_id=None, date=when), bot, session)

    assert len(await _rows(session, -1007)) == 1
    assert [c.args[0] for c in bot.send_message.await_args_list].count(5) == 1


async def test_dm_new_request_soon_after_decline_gets_captcha(
    session: AsyncSession, mock_bot: AsyncMock
):
    """Admin rad etgach darhol (60s ichida) yangi so'rov — yangi `date` → yangi captcha."""
    await _group(session, -1008)
    bot = _bot()
    t0 = datetime(2026, 11, 27, 8, 0, tzinfo=UTC)
    await handle_join_request(_event(-1008, user_id=6, query_id=None, date=t0), bot, session)
    await handle_join_request(
        _event(-1008, user_id=6, query_id=None, date=t0 + timedelta(seconds=20)), bot, session
    )

    assert len(await _rows(session, -1008)) == 2
    assert [c.args[0] for c in bot.send_message.await_args_list].count(6) == 2


async def test_antiraid_decline_is_recorded(session: AsyncSession, mock_bot: AsyncMock):
    await _group(session, -1009)
    antiraid.activate(-1009)

    await handle_join_request(_event(-1009), _bot(), session)

    mock_bot.decline_chat_join_request.assert_awaited_once()
    (req,) = await _rows(session, -1009)
    assert req.status == "declined" and req.decline_reason == "antiraid"


def _entered(chat_id: int, user_id: int):
    from aiogram.types import ChatMemberLeft, ChatMemberMember, ChatMemberUpdated

    u = TgUser(id=user_id, is_bot=False, first_name="U")
    return ChatMemberUpdated.model_construct(
        chat=Chat(id=chat_id, type="supergroup", title="G"),
        from_user=u,
        date=datetime.now(UTC),
        old_chat_member=ChatMemberLeft.model_construct(status="left", user=u),
        new_chat_member=ChatMemberMember.model_construct(status="member", user=u),
    )


async def test_entry_with_pending_query_request_is_restricted(
    session: AsyncSession, mock_bot: AsyncMock
):
    from vectorguard.modules.membership.presentation.handlers import on_chat_member

    await _group(session, -1010)
    await handle_join_request(_event(-1010, user_id=31), _bot(), session)
    mock_bot.id = TEST_BOT_ID

    await on_chat_member(_entered(-1010, 31), mock_bot, session)

    mock_bot.restrict_chat_member.assert_awaited_once()  # captcha o'tmaguncha mute


async def test_entry_with_pending_dm_request_respects_admin_approval(
    session: AsyncSession, mock_bot: AsyncMock
):
    from vectorguard.modules.membership.presentation.handlers import on_chat_member

    await _group(session, -1011)
    await handle_join_request(_event(-1011, user_id=32, query_id=None), _bot(), session)
    mock_bot.id = TEST_BOT_ID

    await on_chat_member(_entered(-1011, 32), mock_bot, session)

    mock_bot.restrict_chat_member.assert_not_awaited()
    (req,) = await _rows(session, -1011)
    assert req.status == "admin_approved"
