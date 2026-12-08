"""W3 Blocklist — matching engine (glob/typed/lookalike) + scan integratsiya."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from aiogram.types import Chat, Document, Message
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.bot.antiflood import admin_cache
from vectorguard.bot.handlers.filters import filter_cache, scan
from vectorguard.db.models import BlacklistWord, Group
from vectorguard.services.blocklist import compile_item, match, normalize_lookalike, parse_add


def _mk(text: str | None = None, **kw) -> Message:  # type: ignore[no-untyped-def]
    base = {
        "message_id": 1,
        "date": datetime.now(UTC),
        "chat": Chat(id=-1, type="supergroup"),
        "from_user": TgUser(id=5, is_bot=False, first_name="U", username="spammer123"),
        "text": text,
    }
    base.update(kw)
    return Message.model_construct(**base)


def _item(spec: str):  # type: ignore[no-untyped-def]
    p, m, a, r = parse_add(spec)  # type: ignore[misc]
    return compile_item(p, m, a, r)


# ── parse_add ─────────────────────────────────────────────────────────────────


def test_parse_plain_word():
    assert parse_add("spam") == ("spam", "word", None, None)


def test_parse_glob_auto():
    assert parse_add("spam*")[:2] == ("spam*", "glob")


def test_parse_typed_and_action_and_reason():
    assert parse_add("prefix:buy {ban} spammer") == ("buy", "prefix", "ban", "spammer")


def test_parse_multiword_exact():
    assert parse_add("exact:buy now {mute} x") == ("buy now", "exact", "mute", "x")


def test_parse_no_action_all_pattern():
    # {action} yo'q → hammasi pattern (reason emas)
    assert parse_add("spam bad word") == ("spam bad word", "word", None, None)


def test_parse_empty():
    assert parse_add("") is None


# ── match rejimlari ───────────────────────────────────────────────────────────


def test_word_boundary():
    assert match(_mk("this is spam"), [_item("spam")]) is not None
    assert match(_mk("my class here"), [_item("ass")]) is None  # 'ass' 'class'da emas


def test_glob():
    assert match(_mk("spammer here"), [_item("spam*")]) is not None
    assert match(_mk("no match"), [_item("spam*")]) is None


def test_prefix_exact():
    assert match(_mk("buy cheap"), [_item("prefix:buy")]) is not None
    assert match(_mk("i want buy"), [_item("prefix:buy")]) is None
    assert match(_mk("buy now"), [_item("exact:buy now")]) is not None
    assert match(_mk("buy now please"), [_item("exact:buy now")]) is None


def test_lookalike_cyrillic():
    # 'ѕраm' (kirill s,r,a + m) → 'spam'
    assert match(_mk("get ѕраm free"), [_item("lookalike:spam")]) is not None
    assert normalize_lookalike("ѕраm") == "spam"


def test_file_glob_on_document():
    doc = Document.model_construct(file_name="virus.exe", file_id="a", file_unique_id="b")
    assert match(_mk(None, document=doc), [_item("file:*.exe")]) is not None
    ok = Document.model_construct(file_name="photo.jpg", file_id="a", file_unique_id="b")
    assert match(_mk(None, document=ok), [_item("file:*.exe")]) is None


def test_username_match():
    assert match(_mk("hello"), [_item("username:spammer*")]) is not None


def test_caption_matched():
    assert match(_mk(None, caption="free spam offer"), [_item("spam")]) is not None


# ── scan integratsiya ─────────────────────────────────────────────────────────


async def test_scan_blocklist_deletes_and_bans(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9400
    session.add(Group(id=gid, title="T", blocklist_action="ban"))
    session.add(BlacklistWord(group_id=gid, word="spam", match_mode="word"))
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    msg = _mk("buy spam now", chat=Chat(id=gid, type="supergroup"))
    await scan(msg, mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()
    mock_bot.ban_chat_member.assert_awaited_once()  # blocklist_action=ban


async def test_scan_per_item_action_overrides_default(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9401
    session.add(Group(id=gid, title="T", blocklist_action="delete"))
    session.add(BlacklistWord(group_id=gid, word="scam", match_mode="word", action="mute"))
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    msg = _mk("a scam link", chat=Chat(id=gid, type="supergroup"))
    await scan(msg, mock_bot, session)
    mock_bot.delete_message.assert_awaited_once()
    mock_bot.restrict_chat_member.assert_awaited_once()  # per-item mute
    mock_bot.ban_chat_member.assert_not_called()


async def test_scan_clean_message_untouched(session: AsyncSession, mock_bot: AsyncMock):
    gid = -9402
    session.add(Group(id=gid, title="T"))
    session.add(BlacklistWord(group_id=gid, word="spam", match_mode="word"))
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.id = TEST_BOT_ID
    mock_bot.get_chat_administrators = AsyncMock(return_value=[])
    msg = _mk("hello friends", chat=Chat(id=gid, type="supergroup"))
    await scan(msg, mock_bot, session)
    mock_bot.delete_message.assert_not_called()


# ── Verify regressiyalari (W3) ────────────────────────────────────────────────


def test_glob_redos_bounded():
    """HIGH regressiya: pathologik glob 4000-char xabarda tez (ReDoS yo'q)."""
    import time

    p, m, a, r = parse_add("*a*a*a*a*a*a*a*a*a*a*az")  # auto-glob  # type: ignore[misc]
    it = compile_item(p, m, a, r)
    t0 = time.perf_counter()
    res = match(_mk("a" * 4000), [it])
    dt = time.perf_counter() - t0
    assert dt < 0.5, f"glob juda sekin: {dt * 1000:.0f}ms (ReDoS?)"
    assert res is None  # 'z' yo'q → mos emas


def test_word_edge_punctuation_matches():
    """LOW regressiya: chekkasi non-word bo'lgan pattern ('spam!') mos kelishi kerak."""
    assert match(_mk("buy spam! now"), [_item("spam!")]) is not None


async def test_anonymous_admin_exempt(session: AsyncSession, mock_bot: AsyncMock):
    """MED regressiya: from_user None (anonim admin/kanal) → blocklist ozod."""
    gid = -9403
    session.add(Group(id=gid, title="T", blocklist_action="ban"))
    session.add(BlacklistWord(group_id=gid, word="spam", match_mode="word"))
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    mock_bot.id = TEST_BOT_ID
    msg = _mk("buy spam now", chat=Chat(id=gid, type="supergroup"), from_user=None)
    await scan(msg, mock_bot, session)
    mock_bot.delete_message.assert_not_called()  # anonim → o'chirilmaydi


async def test_caption_command_not_swallowed(session: AsyncSession, mock_bot: AsyncMock):
    """HIGH regressiya: media caption '/report' → SkipHandler (commands'ga o'tadi)."""
    import pytest
    from aiogram.dispatcher.event.bases import SkipHandler
    from aiogram.types import MessageEntity

    msg = _mk(
        None,
        chat=Chat(id=-9404, type="supergroup"),
        caption="/report",
        photo=[1],
        caption_entities=[MessageEntity(type="bot_command", offset=0, length=7)],
    )
    with pytest.raises(SkipHandler):
        await scan(msg, mock_bot, session)
