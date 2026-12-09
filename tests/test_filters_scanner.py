"""Content filters (modules/filters/presentation): the group scanner and the note commands.

Scanner: a blocklist word deletes the message and logs it; link/forward messages are deleted only
when filter_links is on; a `#note` and a keyword filter each get an answer; admins are exempt; a
bot command is passed on (SkipHandler). Commands: /save, /get, /notes, /clear, including the
admin-only refusal.

Caches (filter, admin) are per chat and are reset before each test. Admin status comes from
get_chat_administrators, which is what the admin cache calls.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Chat, Message, MessageEntity, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.filters.infrastructure.filter_cache import filter_cache
from vectorguard.modules.filters.presentation import handlers as flt
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.db.models import (
    BlacklistWord,
    Group,
    KeywordFilter,
    ModLog,
    Note,
)

GID = -1004900
ADMIN = 4901
MEMBER = 4902
RECORDED: list[tuple[str, Any]] = []


class FakeMessage(Message):
    async def answer(self, text: str, reply_markup: Any = None, **_: Any) -> None:
        RECORDED.append(("answer", text))


@pytest.fixture(autouse=True)
def _reset_caches() -> None:
    RECORDED.clear()
    filter_cache.invalidate(GID)
    admin_cache.invalidate(GID)
    approved_cache.invalidate(GID)


@pytest.fixture
def bot() -> Any:
    b = AsyncMock()
    b.id = 111222333
    b.get_chat_administrators = AsyncMock(
        return_value=[SimpleNamespace(user=SimpleNamespace(id=ADMIN))]
    )

    async def member(chat_id: int, user_id: int) -> Any:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    b.get_chat_member = AsyncMock(side_effect=member)
    return b


def _user(uid: int) -> User:
    return User.model_construct(
        id=uid, is_bot=False, first_name="Mem", last_name=None, username="mem", language_code="en"
    )


def _msg(
    text: str,
    uid: int = MEMBER,
    entities: list[MessageEntity] | None = None,
    forward_from: User | None = None,
) -> Message:
    return FakeMessage.model_construct(
        message_id=42,
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=_user(uid),
        text=text,
        caption=None,
        entities=entities,
        caption_entities=None,
        forward_origin=None,
        forward_from=forward_from,
        forward_from_chat=None,
    )


async def _group(session: AsyncSession, **flags: Any) -> None:
    session.add(Group(id=GID, title="G", bot_present=True, **flags))
    await session.commit()


async def _modlog_count(session: AsyncSession, action: str) -> int:
    return await session.scalar(
        select(func.count())
        .select_from(ModLog)
        .where(ModLog.group_id == GID, ModLog.action == action)
    )


# ── scanner ─────────────────────────────────────────────────────────────────────


async def test_plain_message_with_no_rules_is_left_alone(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.scan(_msg("hello there"), bot, session)
    bot.delete_message.assert_not_awaited()
    assert RECORDED == []


async def test_blocklist_word_deletes_message_and_logs_it(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="word"))
    await session.commit()
    await flt.scan(_msg("buy spam now"), bot, session)
    bot.delete_message.assert_awaited_once_with(GID, 42)
    assert await _modlog_count(session, "block_del") == 1


async def test_blocklist_does_not_delete_for_an_admin(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="word"))
    await session.commit()
    await flt.scan(_msg("buy spam now", uid=ADMIN), bot, session)
    bot.delete_message.assert_not_awaited()
    assert await _modlog_count(session, "block_del") == 0


async def test_link_is_deleted_only_when_link_filter_is_on(session: AsyncSession, bot: Any) -> None:
    await _group(session, filter_links=False)
    url = [MessageEntity.model_construct(type="url", offset=0, length=5)]
    await flt.scan(_msg("see it", entities=url), bot, session)
    bot.delete_message.assert_not_awaited()

    filter_cache.invalidate(GID)
    group = await session.get(Group, GID)
    group.filter_links = True
    await session.commit()
    await flt.scan(_msg("see it", entities=url), bot, session)
    bot.delete_message.assert_awaited_once_with(GID, 42)


async def test_forwarded_message_is_deleted_when_link_filter_is_on(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session, filter_links=True)
    origin = User.model_construct(id=9, is_bot=False, first_name="X")
    await flt.scan(_msg("forwarded text", forward_from=origin), bot, session)
    bot.delete_message.assert_awaited_once_with(GID, 42)


async def test_hashtag_note_is_answered_with_escaped_content(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    session.add(Note(group_id=GID, trigger="rules", content="<b>be nice</b>"))
    await session.commit()
    await flt.scan(_msg("#rules"), bot, session)
    assert RECORDED == [("answer", "&lt;b&gt;be nice&lt;/b&gt;")]


async def test_keyword_filter_replies_when_keyword_appears(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(KeywordFilter(group_id=GID, keyword="hello", reply="Welcome!"))
    await session.commit()
    await flt.scan(_msg("well hello friend"), bot, session)
    assert RECORDED == [("answer", "Welcome!")]


async def test_bot_command_is_passed_on_to_command_handlers(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    cmd = [MessageEntity.model_construct(type="bot_command", offset=0, length=5)]
    with pytest.raises(SkipHandler):
        await flt.scan(_msg("/save", entities=cmd), bot, session)


async def test_admin_lookup_failure_treats_member_as_admin_and_skips_filters(
    session: AsyncSession, bot: Any
) -> None:
    # Pins the fail-open admin cache: when Telegram's admin lookup raises, the member is treated
    # as an admin, so the blocklist does not delete. Documented in the admin cache.
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="word"))
    await session.commit()
    bot.get_chat_administrators.side_effect = RuntimeError("telegram down")
    await flt.scan(_msg("buy spam now"), bot, session)
    bot.delete_message.assert_not_awaited()


# ── note commands ──────────────────────────────────────────────────────────────


async def test_save_creates_a_note_that_scanner_then_answers(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    await flt.cmd_save(_msg("/save rules Be nice", uid=ADMIN), bot, session)
    rows = (await session.execute(select(Note).where(Note.group_id == GID))).scalars().all()
    assert [(r.trigger, r.content) for r in rows] == [("rules", "Be nice")]
    assert RECORDED[-1] == ("answer", t("note_saved", "en", trigger="rules"))
    # the scanner picks up the new note right away (cache invalidated on save)
    RECORDED.clear()
    await flt.scan(_msg("#rules"), bot, session)
    assert RECORDED == [("answer", "Be nice")]


async def test_save_without_content_shows_usage_and_stores_nothing(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    await flt.cmd_save(_msg("/save rules", uid=ADMIN), bot, session)
    assert [("answer", t("note_save_usage", "en"))] == RECORDED
    assert await session.scalar(select(func.count()).select_from(Note)) == 0


async def test_save_by_non_admin_is_refused(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_save(_msg("/save rules Be nice", uid=MEMBER), bot, session)
    assert len(RECORDED) == 1
    assert "admin" in RECORDED[0][1].lower()
    assert await session.scalar(select(func.count()).select_from(Note)) == 0


async def test_get_returns_the_note_or_says_none(session: AsyncSession) -> None:
    await _group(session)
    session.add(Note(group_id=GID, trigger="rules", content="Be nice"))
    await session.commit()
    await flt.cmd_get(_msg("/get rules"), session)
    await flt.cmd_get(_msg("/get missing"), session)
    assert [
        ("answer", "Be nice"),
        ("answer", t("note_none", "en")),
    ] == RECORDED


async def test_notes_lists_triggers_or_says_empty(session: AsyncSession) -> None:
    await _group(session)
    await flt.cmd_notes(_msg("/notes"), session)
    session.add(Note(group_id=GID, trigger="rules", content="x"))
    await session.commit()
    await flt.cmd_notes(_msg("/notes"), session)
    assert RECORDED[0] == ("answer", t("notes_empty", "en"))
    assert "#rules" in RECORDED[1][1]


async def test_clear_deletes_the_note_for_admin_only(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(Note(group_id=GID, trigger="rules", content="x"))
    await session.commit()
    await flt.cmd_clear(_msg("/clear rules", uid=MEMBER), bot, session)
    assert await session.scalar(select(func.count()).select_from(Note)) == 1
    await flt.cmd_clear(_msg("/clear rules", uid=ADMIN), bot, session)
    assert await session.scalar(select(func.count()).select_from(Note)) == 0
    assert RECORDED[-1] == ("answer", t("note_cleared", "en", trigger="rules"))
