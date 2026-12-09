"""Characterization of the emoji admin handler, member_tags.tag_member and bot/menu.py.

Pins who may run the ROOT emoji commands, the reply texts they send, the DB rows they write and
the registry they update; the member tag call; and the command menu each language gets.
Written before PR2c moves these modules.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.types import BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import SUPPORTED
from vectorguard.modules.emoji_admin.presentation import handlers as ea
from vectorguard.shared.domain import emoji as em
from vectorguard.shared.infrastructure import member_tags
from vectorguard.shared.infrastructure.db.models import EmojiPackItem, EmojiSlot
from vectorguard.shared.presentation import menu

ROOT = 777
PLAIN = 42


def _msg(text: str, uid: int = ROOT) -> SimpleNamespace:
    return SimpleNamespace(
        chat=SimpleNamespace(id=-100500, type="private", title=""),
        from_user=SimpleNamespace(id=uid, language_code="en"),
        text=text,
        answer=AsyncMock(),
    )


@pytest.fixture(autouse=True)
def _root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "root_admins_raw", str(ROOT))


@pytest.fixture
def registry_snapshot() -> Any:
    saved = dict(em._REGISTRY)
    yield
    em._REGISTRY.clear()
    em._REGISTRY.update(saved)


async def test_non_root_gets_no_answer_from_any_emoji_command(session: AsyncSession) -> None:
    for handler, text in (
        (ea.cmd_emoji, "/emoji"),
        (ea.cmd_emojiset, "/emojiset shield 1 🛡"),
        (ea.cmd_emojifind, "/emojifind ⭐"),
        (ea.cmd_emojipacks, "/emojipacks"),
    ):
        m = _msg(text, uid=PLAIN)
        await handler(m, session)
        m.answer.assert_not_awaited()


async def test_emoji_lists_slots_or_reports_empty(session: AsyncSession) -> None:
    m = _msg("/emoji")
    await ea.cmd_emoji(m, session)
    m.answer.assert_awaited_once_with("Slotlar bo'sh (seed hali ishlamagan?).")

    session.add(EmojiSlot(slot="shield", emoji_id="5001", fallback="🛡"))
    await session.commit()
    m2 = _msg("/emoji")
    await ea.cmd_emoji(m2, session)
    text = m2.answer.await_args.args[0]
    assert text.splitlines()[0] == "🛡 <b>Emoji slotlari</b> (ROOT):"
    assert '<tg-emoji emoji-id="5001">🛡</tg-emoji> <code>shield</code> — <code>5001</code>' in text
    assert text.endswith("<code>/emojiset &lt;slot&gt; &lt;emoji_id&gt; [fallback]</code>")


async def test_emojiset_usage_for_bad_arguments(session: AsyncSession) -> None:
    for text in ("/emojiset", "/emojiset shield", "/emojiset shield abc"):
        m = _msg(text)
        await ea.cmd_emojiset(m, session)
        m.answer.assert_awaited_once_with(
            "Foydalanish: /emojiset &lt;slot&gt; &lt;emoji_id&gt; [fallback]"
        )
    assert (await session.execute(select(EmojiSlot))).scalars().all() == []


async def test_emojiset_creates_slot_with_explicit_fallback(
    session: AsyncSession, registry_snapshot: None
) -> None:
    m = _msg("/emojiset star 5555 ⭐")
    await ea.cmd_emojiset(m, session)
    row = await session.get(EmojiSlot, "star")
    assert (row.emoji_id, row.fallback) == ("5555", "⭐")
    assert em._REGISTRY["star"] == ("5555", "⭐")
    m.answer.assert_awaited_once()
    assert m.answer.await_args.args[0].endswith("<code>star</code> → <code>5555</code> o'rnatildi.")


async def test_emojiset_without_fallback_uses_catalog_base(
    session: AsyncSession, registry_snapshot: None
) -> None:
    session.add(EmojiPackItem(pack="p1", emoji_id="6001", base="🔒"))
    await session.commit()
    m = _msg("/emojiset lock 6001")
    await ea.cmd_emojiset(m, session)
    assert (await session.get(EmojiSlot, "lock")).fallback == "🔒"


async def test_emojiset_without_fallback_uses_default_then_keeps_existing(
    session: AsyncSession, registry_snapshot: None
) -> None:
    m = _msg("/emojiset unknownslot 7001")
    await ea.cmd_emojiset(m, session)
    assert (await session.get(EmojiSlot, "unknownslot")).fallback == "❔"

    session.add(EmojiSlot(slot="star", emoji_id="1", fallback="⭐"))
    await session.commit()
    m2 = _msg("/emojiset star 8001")
    await ea.cmd_emojiset(m2, session)
    row = await session.get(EmojiSlot, "star")
    assert (row.emoji_id, row.fallback) == ("8001", "⭐")


async def test_emojiset_truncates_slot_emoji_id_and_fallback(
    session: AsyncSession, registry_snapshot: None
) -> None:
    m = _msg("/emojiset " + "s" * 40 + " " + "9" * 30 + " " + "f" * 30)
    await ea.cmd_emojiset(m, session)
    row = await session.get(EmojiSlot, "s" * 32)
    assert row.emoji_id == "9" * 24
    assert row.fallback == "f" * 16


async def test_emojifind_reports_missing_and_lists_matches(session: AsyncSession) -> None:
    missing = _msg("/emojifind 🦄")
    await ea.cmd_emojifind(missing, session)
    missing.answer.assert_awaited_once_with("'🦄' bo'yicha katalogda topilmadi.")

    usage = _msg("/emojifind")
    await ea.cmd_emojifind(usage, session)
    usage.answer.assert_awaited_once_with(
        "Foydalanish: /emojifind &lt;emoji&gt;  (masalan /emojifind ⭐)"
    )

    session.add(EmojiPackItem(pack="tgpack", emoji_id="4001", base="⭐"))
    await session.commit()
    found = _msg("/emojifind ⭐")
    await ea.cmd_emojifind(found, session)
    text = found.answer.await_args.args[0]
    assert text.splitlines()[0] == "🔎 <b>⭐</b> — 1 ta (max 20):"
    assert '<tg-emoji emoji-id="4001">⭐</tg-emoji> <code>4001</code> <i>[tgpack]</i>' in text
    assert text.endswith("<code>/emojiset &lt;slot&gt; &lt;emoji_id&gt;</code>")


async def test_emojipacks_counts_per_pack(session: AsyncSession) -> None:
    session.add_all(
        [
            EmojiPackItem(pack="alpha", emoji_id="1", base="a"),
            EmojiPackItem(pack="alpha", emoji_id="2", base="b"),
            EmojiPackItem(pack="beta", emoji_id="3", base="c"),
        ]
    )
    await session.commit()
    m = _msg("/emojipacks")
    await ea.cmd_emojipacks(m, session)
    lines = m.answer.await_args.args[0].splitlines()
    assert lines[0] == "📦 <b>Emoji katalogi</b> — jami 3:"
    assert "• <code>alpha</code> — 2" in lines
    assert "• <code>beta</code> — 1" in lines


async def test_emojireload_reloads_registry_from_db(
    session: AsyncSession, registry_snapshot: None
) -> None:
    session.add(EmojiSlot(slot="reloaded", emoji_id="321", fallback="R"))
    await session.commit()
    m = _msg("/emojireload")
    await ea.cmd_emojireload(m, AsyncMock(), session)
    assert em._REGISTRY["reloaded"] == ("321", "R")
    m.answer.assert_awaited_once_with("♻️ Emoji registry qayta yuklandi.")


async def test_emojisync_reports_added_count(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ea, "sync_catalog", AsyncMock(return_value=3))
    m = _msg("/emojisync")
    await ea.cmd_emojisync(m, AsyncMock(), session)
    m.answer.assert_awaited_once_with("🔄 Katalog yangilandi — +3 yangi emoji import qilindi.")


# ── member_tags.tag_member ──────────────────────────────────────────────────────
async def test_tag_member_sets_tag_through_registered_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    bot = AsyncMock()
    monkeypatch.setattr(member_tags, "get_bot", lambda bot_id: bot)
    ok = await member_tags.tag_member(1, -100, 55, "Pro")
    assert ok is True
    bot.set_chat_member_tag.assert_awaited_once_with(chat_id=-100, user_id=55, tag="Pro")


async def test_tag_member_false_without_bot_or_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(member_tags, "get_bot", lambda bot_id: None)
    assert await member_tags.tag_member(1, -100, 55, "Pro") is False

    bot = AsyncMock()
    monkeypatch.setattr(member_tags, "get_bot", lambda bot_id: bot)
    assert await member_tags.tag_member(1, -100, 55, "") is False
    bot.set_chat_member_tag.assert_not_awaited()


async def test_tag_member_swallows_telegram_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    bot = AsyncMock()
    bot.set_chat_member_tag = AsyncMock(side_effect=RuntimeError("CHAT_ADMIN_REQUIRED"))
    monkeypatch.setattr(member_tags, "get_bot", lambda bot_id: bot)
    assert await member_tags.tag_member(1, -100, 55, "Pro") is False


# ── bot/menu.setup_commands ─────────────────────────────────────────────────────
async def test_setup_commands_registers_both_scopes_per_language() -> None:
    bot = AsyncMock()
    bot.id = 1
    await menu.setup_commands(bot)
    calls = bot.set_my_commands.await_args_list
    assert len(calls) == 2 * len(SUPPORTED)
    for lang_index, lang in enumerate(SUPPORTED):
        private_call = calls[2 * lang_index]
        group_call = calls[2 * lang_index + 1]
        assert private_call.kwargs["language_code"] == lang
        assert isinstance(private_call.kwargs["scope"], BotCommandScopeAllPrivateChats)
        assert group_call.kwargs["language_code"] == lang
        assert isinstance(group_call.kwargs["scope"], BotCommandScopeAllGroupChats)


async def test_setup_commands_menu_names_and_ephemeral_flags() -> None:
    bot = AsyncMock()
    bot.id = 1
    await menu.setup_commands(bot)
    private_names = [c.command for c in bot.set_my_commands.await_args_list[0].args[0]]
    assert private_names == [
        "start",
        "help",
        "panel",
        "newfed",
        "privacy",
        "policy",
        "getdata",
        "clone",
        "referral",
        "forgetme",
    ]
    group = bot.set_my_commands.await_args_list[1].args[0]
    names = [c.command for c in group]
    assert names[0] == "antiad" and names[-1] == "setrules"
    assert len(names) == 39  # 49 BotCommand entries in menu.py: 10 private + 39 group
    ephemeral = sorted(c.command for c in group if c.is_ephemeral)
    assert ephemeral == ["branding", "health", "modlog", "warns"]
