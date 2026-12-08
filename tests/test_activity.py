"""O'z MAU hisoblagichimiz: tasnif, kunlik dedup, DAU/WAU/MAU oynalari, qamrov, middleware."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, ChatJoinRequest, Message, MessageEntity, Update
from aiogram.types import User as TgUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.activity import ActivityMiddleware, classify
from vectorguard.db.models import UserActivity
from vectorguard.services import activity

U = TgUser(id=7, is_bot=False, first_name="U")
GROUP = Chat(id=-100, type="supergroup")


def _msg(chat: Chat, text: str = "salom", user: TgUser = U) -> Message:
    ents = (
        [MessageEntity(type="bot_command", offset=0, length=len(text))] if text[0] == "/" else None
    )
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC), chat=chat, from_user=user, text=text, entities=ents
    )


@pytest.fixture(autouse=True)
def _fresh_cache():  # type: ignore[no-untyped-def]
    activity._cache.clear()
    activity._cache_day = None
    return


@pytest.fixture
def factory(session: AsyncSession, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def _ctx():  # type: ignore[no-untyped-def]
        yield session

    monkeypatch.setattr("vectorguard.db.async_session_factory", _ctx)
    return _ctx


def test_classify_update_kinds():
    dm = Chat(id=7, type="private")
    cb = CallbackQuery.model_construct(id="1", from_user=U, chat_instance="x", message=_msg(GROUP))
    jr = ChatJoinRequest.model_construct(
        chat=GROUP, from_user=U, user_chat_id=7, date=datetime.now(UTC)
    )
    cases = {
        "private": Update.model_construct(update_id=1, message=_msg(dm)),
        "command": Update.model_construct(update_id=2, message=_msg(GROUP, "/stats")),
        "seen": Update.model_construct(update_id=3, message=_msg(GROUP, "oddiy xabar")),
        "button": Update.model_construct(update_id=4, callback_query=cb),
        "join": Update.model_construct(update_id=5, chat_join_request=jr),
    }
    for kind, upd in cases.items():
        hit = classify(upd)
        assert hit is not None and hit[1] == kind, kind
    assert classify(cases["private"])[2] == 0  # type: ignore[index]
    assert classify(cases["command"])[2] == -100  # type: ignore[index]


async def test_record_once_per_day(session: AsyncSession, factory):  # type: ignore[no-untyped-def]
    await activity.record(7, "command", -100)
    await activity.record(7, "command", -100)  # kesh → DB'ga ikkinchi marta bormaydi
    activity._cache.clear()  # restart simulyatsiyasi — DB unique cheklovi ushlaydi
    await activity.record(7, "command", -100)

    rows = (await session.execute(select(UserActivity))).scalars().all()
    assert len(rows) == 1


async def _seed(session: AsyncSession, rows: list[tuple[int, int, str, int]]) -> None:
    today = activity.today()
    for days_ago, uid, kind, gid in rows:
        session.add(
            UserActivity(day=today - timedelta(days=days_ago), user_id=uid, kind=kind, group_id=gid)
        )
    await session.commit()


async def test_summary_windows_and_reach(session: AsyncSession):
    await _seed(
        session,
        [
            (0, 1, "join", -1),  # bugun
            (0, 1, "verified", -1),  # o'sha odam — bir marta sanaladi
            (3, 2, "command", -1),  # 7 kun ichida
            (20, 3, "private", 0),  # 30 kun ichida
            (40, 4, "button", -1),  # 30 kundan eski — MAU'ga kirmaydi
            (1, 5, "seen", -1),  # faqat qamrov
        ],
    )

    s = await activity.summary(session)

    assert (s["dau"], s["wau"], s["mau"]) == (1, 2, 3)
    assert s["reach_30d"] == 4  # MAU (3) + faqat ko'ringan (1)
    assert s["total_ever"] == 4  # seen'dan tashqari barcha vaqt
    assert s["by_kind_30d"]["seen"] == 1


async def test_summary_per_group_and_top(session: AsyncSession):
    await _seed(
        session,
        [(0, 1, "join", -1), (0, 2, "join", -1), (0, 3, "command", -2), (0, 4, "private", 0)],
    )

    assert (await activity.summary(session, group_id=-1))["mau"] == 2
    assert await activity.top_groups(session) == [(-1, 2), (-2, 1)]  # shaxsiy chat (0) yo'q


async def test_purge_old_activity(session: AsyncSession):
    await _seed(session, [(500, 1, "join", -1), (10, 2, "join", -1)])

    assert await activity.purge(session, 0) == 0
    assert await activity.purge(session, 400) == 1


async def test_middleware_skips_bots_and_never_blocks(monkeypatch: pytest.MonkeyPatch):
    rec = AsyncMock(side_effect=RuntimeError("db down"))
    monkeypatch.setattr("vectorguard.services.activity.record", rec)
    handler = AsyncMock(return_value="ok")
    mw = ActivityMiddleware()

    bot_user = TgUser(id=9, is_bot=True, first_name="B")
    assert (
        await mw(
            handler, Update.model_construct(update_id=1, message=_msg(GROUP, "x", bot_user)), {}
        )
        == "ok"
    )
    rec.assert_not_awaited()  # botlar sanalmaydi

    assert await mw(handler, Update.model_construct(update_id=2, message=_msg(GROUP)), {}) == "ok"
    rec.assert_awaited_once()  # xato bo'lsa ham update o'tdi
