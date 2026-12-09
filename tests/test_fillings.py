"""W5 — Fillings engine + keyword filter (scan integratsiya)."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.modules.filters.presentation.handlers import filter_cache, scan
from vectorguard.shared.application.fillings import apply_fillings, build_context, has_greeting
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.db.models import Group, KeywordFilter

# ── Fillings engine ───────────────────────────────────────────────────────────


def test_substitution_and_mention():
    ctx = build_context(first="Ann", last="Lee", username="ann", user_id=7, chat_title="Grp")
    out = apply_fillings("Hi {mention} to {chatname} id={id}", ctx)
    assert "tg://user?id=7" in out and "Ann Lee" in out
    assert "Grp" in out and "id=7" in out


def test_html_escape_injection():
    ctx = build_context(first="<script>", user_id=1)
    assert apply_fillings("{first}", ctx) == "&lt;script&gt;"
    # literal template HTML ham escape qilinadi
    assert apply_fillings("<b>{name}</b>", ctx) == "&lt;b&gt;&lt;script&gt;&lt;/b&gt;"


def test_unknown_token_preserved():
    ctx = build_context(first="A", user_id=1)
    assert apply_fillings("{bogus} {first}", ctx) == "{bogus} A"


def test_username_fallback_to_mention():
    ctx = build_context(first="A", username=None, user_id=9)
    # username yo'q → {username} mention'ga tushadi
    assert "tg://user?id=9" in apply_fillings("{username}", ctx)


def test_has_greeting():
    assert has_greeting("hi {mention}") is True
    assert has_greeting("{first} welcome") is True
    assert has_greeting("welcome everyone") is False


# ── Keyword filter (scan) ─────────────────────────────────────────────────────


def _mk(text: str, gid: int) -> Message:
    return Message.model_construct(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=gid, type="supergroup", title="G"),
        from_user=TgUser(id=5, is_bot=False, first_name="U", username="u"),
        text=text,
    )


async def test_keyword_filter_replies(session: AsyncSession, mock_bot: AsyncMock):
    gid = -7000
    session.add(Group(id=gid, title="G"))
    session.add(
        KeywordFilter(group_id=gid, keyword="hello", reply="Hi {first}!", match_mode="word")
    )
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    ans = AsyncMock()
    msg = _mk("well hello there", gid)
    object.__setattr__(msg, "answer", ans)
    await scan(msg, mock_bot, session)
    ans.assert_awaited_once()
    assert "Hi U!" in ans.await_args.args[0]


async def test_filter_rejects_nontext_mode(session: AsyncSession, mock_bot: AsyncMock):
    """W5 regressiya: /filter name:/file:/username: dead-filter yaratmasin (word'ga tushadi)."""
    from types import SimpleNamespace

    from sqlalchemy import select

    from vectorguard.modules.filters.presentation.handlers import cmd_filter

    gid = -7005
    mock_bot.get_chat_member = AsyncMock(return_value=SimpleNamespace(status="administrator"))
    msg = SimpleNamespace(
        chat=SimpleNamespace(id=gid, type="supergroup", title="G"),
        from_user=SimpleNamespace(id=1, language_code="en", full_name="A"),
        text="/filter name:john Hi",
        answer=AsyncMock(),
        message_id=1,
    )
    await cmd_filter(msg, mock_bot, session)
    row = (
        (await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == gid)))
        .scalars()
        .first()
    )
    assert row is not None and row.match_mode == "word"  # 'name' rad etildi → word (dead emas)


async def test_keyword_filter_no_match(session: AsyncSession, mock_bot: AsyncMock):
    gid = -7001
    session.add(Group(id=gid, title="G"))
    session.add(KeywordFilter(group_id=gid, keyword="promo", reply="x", match_mode="word"))
    await session.commit()
    filter_cache.invalidate(gid)
    admin_cache._cache.pop(gid, None)
    ans = AsyncMock()
    msg = _mk("nothing here", gid)
    object.__setattr__(msg, "answer", ans)
    await scan(msg, mock_bot, session)
    ans.assert_not_awaited()
