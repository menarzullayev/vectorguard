"""Antiad review buttons (aw:s / aw:h / aw:u) act only for a confirmed group admin.

The guard uses the member's current status from get_chat_member. A lookup that cannot be
confirmed is treated as not admin. Flood handling keeps its own admin cache and is unchanged.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.i18n import t
from vectorguard.modules.antiad.presentation import handlers as antiad
from vectorguard.shared.infrastructure import antiflood
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, ModLog, SpamSample, Warn

GID = -1005000
AD = 5001
ADMIN = 5002
MEMBER = 5003
RECORDED: list[tuple[str, Any]] = []


class FakeMessage(Message):
    async def edit_text(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("edit_text", text))

    async def delete(self, **_: Any) -> None:
        RECORDED.append(("delete", None))


class FakeCallback(CallbackQuery):
    async def answer(self, text: str | None = None, show_alert: bool = False, **_: Any) -> None:
        RECORDED.append(("cb_answer", (text, show_alert)))


@pytest.fixture(autouse=True)
def _reset() -> None:
    RECORDED.clear()
    admin_cache.invalidate(GID)
    antiad._ad_ctx.clear()
    antiad._pending.clear()


def _bot(*, admins: list[int], member_lookup: Any) -> Any:
    b = AsyncMock()
    b.id = 111222333
    b.get_chat_administrators = AsyncMock(
        return_value=[SimpleNamespace(user=SimpleNamespace(id=uid)) for uid in admins]
    )
    b.get_chat_member = AsyncMock(side_effect=member_lookup)
    return b


def _status_of(*admin_ids: int) -> Any:
    async def lookup(chat_id: int, user_id: int) -> Any:
        status = "administrator" if user_id in admin_ids else "member"
        return SimpleNamespace(status=status)

    return lookup


def _broken(chat_id: int, user_id: int) -> Any:
    raise RuntimeError("telegram unavailable")


def _query(data: str, uid: int) -> CallbackQuery:
    message = FakeMessage.model_construct(
        message_id=77,
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=User.model_construct(id=uid, is_bot=False, first_name="U", language_code="en"),
        text="ad",
    )
    return FakeCallback.model_construct(
        id="cbq",
        from_user=User.model_construct(id=uid, is_bot=False, first_name="U", language_code="en"),
        chat_instance="ci",
        data=data,
        message=message,
    )


async def _seed(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G", bot_present=True))
    antiad._ad_ctx[(GID, 77)] = antiad._AdCtx("buy cheap now", AD, "Spammer")
    await session.commit()


async def _counts(session: AsyncSession) -> tuple[int, int, int]:
    samples = await session.scalar(select(func.count()).select_from(SpamSample))
    warns = await session.scalar(select(func.count()).select_from(Warn))
    logs = await session.scalar(select(func.count()).select_from(ModLog))
    return samples, warns, logs


@pytest.mark.parametrize(
    ("handler", "button"),
    [
        pytest.param(antiad.cb_ad_spam, "aw:s:77", id="spam"),
        pytest.param(antiad.cb_ad_ham, "aw:h:77", id="ham"),
        pytest.param(antiad.cb_ad_undo, "aw:u:77", id="undo"),
    ],
)
async def test_unconfirmed_admin_cannot_press_review_buttons(
    session: AsyncSession, handler: Any, button: str
) -> None:
    await _seed(session)
    bot = _bot(admins=[], member_lookup=_broken)
    bot.get_chat_administrators.side_effect = RuntimeError("telegram unavailable")  # no cache
    await handler(_query(button, MEMBER), bot, session)
    assert [("cb_answer", (t("antiad_cb_admin_only", "en"), True))] == RECORDED
    bot.delete_message.assert_not_awaited()
    assert await _counts(session) == (0, 0, 0)
    assert (GID, 77) in antiad._ad_ctx


async def test_confirmed_admin_can_press_ham(session: AsyncSession) -> None:
    await _seed(session)
    bot = _bot(admins=[ADMIN], member_lookup=_status_of(ADMIN))
    await antiad.cb_ad_ham(_query("aw:h:77", ADMIN), bot, session)
    assert await _counts(session) == (1, 0, 1)  # not-spam sample + ad_dismissed log
    assert (GID, 77) not in antiad._ad_ctx
    assert RECORDED[-1] == ("cb_answer", (t("antiad_cb_ham_done", "en"), True))


async def test_stale_admin_cache_does_not_grant_button_access(session: AsyncSession) -> None:
    await _seed(session)
    # the admin cache still lists MEMBER from an earlier lookup
    admin_cache._cache[GID] = ({MEMBER}, float("inf"))
    bot = _bot(admins=[], member_lookup=_status_of())  # current status: plain member
    await antiad.cb_ad_ham(_query("aw:h:77", MEMBER), bot, session)
    assert [("cb_answer", (t("antiad_cb_admin_only", "en"), True))] == RECORDED
    assert await _counts(session) == (0, 0, 0)
    assert (GID, 77) in antiad._ad_ctx


async def test_flood_exemption_for_members_is_unchanged_when_lookup_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FloodHit:
        async def hit(self, key: str, max_hits: Any = None, window_sec: Any = None) -> bool:
            return False  # over the limit

    monkeypatch.setattr(antiflood, "flood_limiter", _FloodHit())
    bot = _bot(admins=[], member_lookup=_broken)
    bot.id = TEST_BOT_ID
    bot.get_chat_administrators.side_effect = RuntimeError("telegram unavailable")
    event = SimpleNamespace(
        chat=SimpleNamespace(id=GID, type="supergroup"),
        from_user=SimpleNamespace(id=MEMBER, is_bot=False, first_name="U", language_code="en"),
    )
    await antiflood.AntiFloodMiddleware()._check(event, bot, None)
    bot.restrict_chat_member.assert_not_awaited()
