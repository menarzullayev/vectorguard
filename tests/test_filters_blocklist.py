"""Content filters (modules/filters/presentation): blacklist and blocklist commands, the
blocklist action path in the scanner, keyword filter commands (/filter /stop /filters), goodbye
and clean-welcome settings.

Each command is checked for its stored result (the row or column it writes or deletes) and its
reply, plus the admin-only refusal where the command is guarded. Caches are reset per test.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat, Message, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.filters.infrastructure.filter_cache import filter_cache
from vectorguard.modules.filters.presentation import handlers as flt
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.db.models import BlacklistWord, Group, KeywordFilter, ModLog

GID = -1004950
ADMIN = 4951
MEMBER = 4952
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


def _msg(text: str, uid: int = ADMIN) -> Message:
    return FakeMessage.model_construct(
        message_id=7,
        chat=Chat.model_construct(id=GID, type="supergroup", title="G"),
        from_user=User.model_construct(
            id=uid, is_bot=False, first_name="A", last_name=None, username=None, language_code="en"
        ),
        text=text,
        caption=None,
        entities=None,
        caption_entities=None,
        forward_origin=None,
        forward_from=None,
        forward_from_chat=None,
    )


async def _group(session: AsyncSession) -> None:
    session.add(Group(id=GID, title="G", bot_present=True))
    await session.commit()


async def _words(session: AsyncSession) -> list[BlacklistWord]:
    return list(
        (
            await session.execute(
                select(BlacklistWord)
                .where(BlacklistWord.group_id == GID)
                .order_by(BlacklistWord.word)
            )
        )
        .scalars()
        .all()
    )


async def _keywords(session: AsyncSession) -> list[KeywordFilter]:
    return list(
        (
            await session.execute(
                select(KeywordFilter)
                .where(KeywordFilter.group_id == GID)
                .order_by(KeywordFilter.keyword)
            )
        )
        .scalars()
        .all()
    )


# ── /addblack /unblack /blacklist ───────────────────────────────────────────────


async def test_addblack_stores_word_once(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_addblack(_msg("/addblack Spam"), bot, session)
    await flt.cmd_addblack(_msg("/addblack spam"), bot, session)
    assert [w.word for w in await _words(session)] == ["spam"]
    assert RECORDED[-1] == ("answer", t("black_added", "en", word="spam"))


async def test_addblack_without_word_shows_usage(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_addblack(_msg("/addblack"), bot, session)
    assert [("answer", t("black_usage", "en"))] == RECORDED
    assert await _words(session) == []


async def test_unblack_removes_the_word(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam"))
    await session.commit()
    await flt.cmd_unblack(_msg("/unblack spam"), bot, session)
    assert await _words(session) == []
    assert RECORDED[-1] == ("answer", t("black_removed", "en", word="spam"))


async def test_blacklist_lists_words_or_says_empty(session: AsyncSession) -> None:
    await _group(session)
    await flt.cmd_blacklist(_msg("/blacklist", uid=MEMBER), session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="substring", action="ban"))
    await session.commit()
    await flt.cmd_blacklist(_msg("/blacklist", uid=MEMBER), session)
    assert RECORDED[0] == ("answer", t("black_empty", "en"))
    body = RECORDED[1][1]
    assert "<code>spam</code>" in body
    assert "[substring]" in body
    assert "{ban}" in body


# ── /addblocklist /unblocklist /blocklistmode ───────────────────────────────────


async def test_addblocklist_stores_mode_action_and_reason(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_addblocklist(_msg("/addblocklist buy now {ban} scam"), bot, session)
    (row,) = await _words(session)
    assert (row.word, row.match_mode, row.action, row.reason) == ("buy now", "word", "ban", "scam")


async def test_addblocklist_updates_an_existing_pattern(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="word"))
    await session.commit()
    await flt.cmd_addblocklist(_msg("/addblocklist spam {kick}"), bot, session)
    (row,) = await _words(session)
    assert row.action == "kick"
    assert len(await _words(session)) == 1


async def test_addblocklist_without_pattern_shows_usage(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_addblocklist(_msg("/addblocklist"), bot, session)
    assert RECORDED[0][0] == "answer"
    assert await _words(session) == []


async def test_addblocklist_by_non_admin_is_refused(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_addblocklist(_msg("/addblocklist spam", uid=MEMBER), bot, session)
    assert await _words(session) == []


async def test_unblocklist_removes_rows_for_the_pattern(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="spam", match_mode="word"))
    session.add(BlacklistWord(group_id=GID, word="other", match_mode="word"))
    await session.commit()
    await flt.cmd_unblocklist(_msg("/unblocklist spam"), bot, session)
    assert [w.word for w in await _words(session)] == ["other"]
    assert RECORDED[-1] == ("answer", t("black_removed", "en", word="spam"))


async def test_blocklistmode_sets_group_action_and_rejects_unknown(
    session: AsyncSession, bot: Any
) -> None:
    await _group(session)
    await flt.cmd_blocklistmode(_msg("/blocklistmode warn"), bot, session)
    group = await session.get(Group, GID)
    assert group.blocklist_action == "warn"
    await flt.cmd_blocklistmode(_msg("/blocklistmode explode"), bot, session)
    assert group.blocklist_action == "warn"
    assert RECORDED[-1] == ("answer", t("blocklistmode_usage", "en"))


async def test_blocklist_action_ban_bans_and_logs(
    session: AsyncSession, bot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _group(session)
    session.add(BlacklistWord(group_id=GID, word="scam", match_mode="word", action="ban"))
    await session.commit()
    ban = AsyncMock(return_value=True)
    monkeypatch.setattr(flt, "ban_member", ban)
    msg = _msg("this is a scam", uid=MEMBER)
    await flt.scan(msg, bot, session)
    ban.assert_awaited_once_with(bot.id, GID, MEMBER)
    count = await session.scalar(
        select(func.count()).select_from(ModLog).where(ModLog.action == "block_ban")
    )
    assert count == 1


# ── /filter /stop /filters ──────────────────────────────────────────────────────


async def test_filter_adds_word_keyword_with_reply(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_filter(_msg("/filter hello Hi there"), bot, session)
    (kw,) = await _keywords(session)
    assert (kw.keyword, kw.match_mode, kw.reply) == ("hello", "word", "Hi there")


async def test_filter_with_wildcard_becomes_glob(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_filter(_msg("/filter hel*o Hi"), bot, session)
    (kw,) = await _keywords(session)
    assert (kw.keyword, kw.match_mode) == ("hel*o", "glob")


async def test_filter_updates_existing_keyword_reply(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_filter(_msg("/filter hello first"), bot, session)
    await flt.cmd_filter(_msg("/filter hello second"), bot, session)
    (kw,) = await _keywords(session)
    assert kw.reply == "second"


async def test_filter_without_reply_shows_usage(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_filter(_msg("/filter hello"), bot, session)
    assert [("answer", t("filter_usage", "en"))] == RECORDED
    assert await _keywords(session) == []


async def test_stop_removes_keyword(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    session.add(KeywordFilter(group_id=GID, keyword="hello", reply="Hi"))
    await session.commit()
    await flt.cmd_stop(_msg("/stop hello"), bot, session)
    assert await _keywords(session) == []
    assert RECORDED[-1] == ("answer", t("filter_removed", "en", keyword="hello"))


async def test_filters_lists_keywords_or_says_empty(session: AsyncSession) -> None:
    await _group(session)
    await flt.cmd_filters(_msg("/filters", uid=MEMBER), session)
    session.add(KeywordFilter(group_id=GID, keyword="hello", reply="Hi", match_mode="substring"))
    await session.commit()
    await flt.cmd_filters(_msg("/filters", uid=MEMBER), session)
    assert RECORDED[0] == ("answer", t("filters_empty", "en"))
    assert "<code>hello</code>" in RECORDED[1][1]
    assert "[substring]" in RECORDED[1][1]


# ── goodbye / clean welcome ─────────────────────────────────────────────────────


async def test_setgoodbye_stores_text_and_off_clears_it(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_setgoodbye(_msg("/setgoodbye Bye {first}"), bot, session)
    group = await session.get(Group, GID)
    assert group.goodbye_text == "Bye {first}"
    await flt.cmd_setgoodbye(_msg("/setgoodbye off"), bot, session)
    assert group.goodbye_text is None
    assert RECORDED[-1] == ("answer", t("goodbye_cleared", "en"))


async def test_cleanwelcome_toggles_and_rejects_bad_value(session: AsyncSession, bot: Any) -> None:
    await _group(session)
    await flt.cmd_cleanwelcome(_msg("/cleanwelcome on"), bot, session)
    group = await session.get(Group, GID)
    assert group.clean_welcome is True
    assert RECORDED[-1] == ("answer", t("cleanwelcome_set", "en", state="ON"))
    await flt.cmd_cleanwelcome(_msg("/cleanwelcome maybe"), bot, session)
    assert group.clean_welcome is True
    assert RECORDED[-1] == ("answer", t("cleanwelcome_usage", "en"))
