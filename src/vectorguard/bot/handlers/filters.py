"""Kontent filtrlari — note/#trigger + so'z blacklist + link filtri.

Scanner har guruh (buyruq bo'lmagan) matnini tekshiradi:
  1. blacklist so'zi bo'lsa → o'chirish
  2. filter_links yoqilgan + link/forward (admin bo'lmasa) → o'chirish
  3. #trigger note bo'lsa → avtomatik javob
Per-guruh konfiguratsiya TTL kesh bilan (o'zgarganda invalidatsiya).
"""

from __future__ import annotations

import contextlib
import html
import logging
import time
from typing import Any

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.antiflood import admin_cache
from vectorguard.bot.handlers.moderation import (
    REPORT_TAG_RE,
    _apply_warn,
    _ensure_group,
    _guard,
    _lang,
    _log,
    _notify_admins,
)
from vectorguard.db.models import BlacklistWord, Group, KeywordFilter, Note
from vectorguard.i18n import t
from vectorguard.services.allowlist import is_allowed_origin
from vectorguard.services.approval import approved_cache
from vectorguard.services.blocklist import (
    MODES,
    TEXT_MODES,
    BlockItem,
    compile_item,
    text_matches,
)
from vectorguard.services.blocklist import (
    match as block_match,
)
from vectorguard.services.blocklist import (
    parse_add as block_parse,
)
from vectorguard.services.fillings import apply_fillings, build_context
from vectorguard.services.tiers import at_limit
from vectorguard.services.verification import ban_member, kick_member, restrict_member

log = logging.getLogger(__name__)
router = Router(name="filters")

_GROUP = {"group", "supergroup"}
_LINK_ENTITIES = {"url", "text_link"}


# ── Per-guruh filtr konfiguratsiyasi (kesh) ──────────────────────────────────


class _Config:
    def __init__(
        self,
        block_items: list[BlockItem],
        filter_links: bool,
        notes: dict[str, str],
        blocklist_action: str,
        keyword_filters: list[tuple[BlockItem, str]],
    ) -> None:
        self.block_items = block_items
        self.filter_links = filter_links
        self.notes = notes
        self.blocklist_action = blocklist_action
        self.keyword_filters = keyword_filters  # (compiled item, reply) — W5


class FilterCache:
    """Guruh filtr sozlamalari — TTL kesh (har xabarda DB so'rovini oldini oladi)."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[_Config, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> _Config:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        group = await session.get(Group, chat_id)
        rows = (
            (await session.execute(select(BlacklistWord).where(BlacklistWord.group_id == chat_id)))
            .scalars()
            .all()
        )
        block_items = [compile_item(r.word, r.match_mode, r.action, r.reason) for r in rows]
        notes = dict(
            (
                await session.execute(
                    select(Note.trigger, Note.content).where(Note.group_id == chat_id)
                )
            ).all()
        )
        frows = (
            (await session.execute(select(KeywordFilter).where(KeywordFilter.group_id == chat_id)))
            .scalars()
            .all()
        )
        keyword_filters = [
            (compile_item(fr.keyword, fr.match_mode, None, None), fr.reply) for fr in frows
        ]
        cfg = _Config(
            block_items,
            group.filter_links if group else False,
            notes,
            group.blocklist_action if group and group.blocklist_action else "delete",
            keyword_filters,
        )
        self._cache[chat_id] = (cfg, now + self._ttl)
        return cfg

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


filter_cache = FilterCache()


def _has_link(msg: Message) -> bool:
    if msg.forward_origin or msg.forward_from or msg.forward_from_chat:
        return True
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    return any(e.type in _LINK_ENTITIES for e in ents)


# ── Scanner (har guruh matni, buyruq emas) ────────────────────────────────────


async def _apply_block_action(
    msg: Message, bot: Bot, session: AsyncSession, action: str, item: BlockItem
) -> None:
    """delete allaqachon qilingan; harakatga qarab a'zoga jazo (faqat muvaffaqiyatda log)."""
    if msg.from_user is None:
        return
    uid, name = msg.from_user.id, msg.from_user.full_name
    reason = item.reason or f"block:{item.pattern}"
    if action == "warn":
        lang = await _lang(msg, session)
        await _apply_warn(msg, bot, session, lang, 0, uid, name, reason, quiet=True)
    elif action == "mute":
        if await restrict_member(bot.id, msg.chat.id, uid, can_send=False):
            await _log(session, msg.chat.id, 0, uid, "block_mute", reason)
    elif action == "ban":
        if await ban_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "block_ban", reason)
    elif action == "kick":
        if await kick_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "block_kick", reason)
    else:  # delete
        await _log(session, msg.chat.id, 0, uid, "block_del", reason)


# Barcha guruh xabarlari (media ham — file:/name:/username: matcherlar uchun) + TAHRIR qilinganlar.
# MUHIM: `~F.text.startswith("/")` dekoratorini OLIB TASHLADIK — aks holda "/" bilan boshlangan
# (lekin haqiqiy buyruq BO'LMAGAN, masalan "/ reklama t.me/spam") xabarlar skanerni butunlay
# chetlab o'tardi. Endi faqat HAQIQIY buyruq (bot_command entity, offset 0) o'tkazib yuboriladi.
@router.message(F.chat.type.in_(_GROUP))
@router.edited_message(F.chat.type.in_(_GROUP))
async def scan(msg: Message, bot: Bot, session: AsyncSession) -> None:
    # Haqiqiy buyruqlar (bot_command entity) keyingi routerga o'tadi (SkipHandler). Matn
    # "/" bilan boshlanib, lekin entity bo'lmasa — bu buyruq EMAS, skanerdan o'tadi.
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    if any(e.type == "bot_command" and e.offset == 0 for e in ents):
        raise SkipHandler
    text = msg.text or msg.caption or ""
    # Oq ro'yxatdagi kanaldan (post/forward) → link/forward filtridan ozod.
    if await is_allowed_origin(session, msg):
        raise SkipHandler
    cfg = await filter_cache.get(session, msg.chat.id)

    approved = await approved_cache.get(session, msg.chat.id)  # W7 — ishonchli userlar ozod

    # 1. Blocklist (word/glob/prefix/exact/lookalike/substring/file/name/username).
    # from_user None (anonim admin / kanal posti) → ozod. Admin + approved ham ozod.
    hit = block_match(msg, cfg.block_items)
    if (
        hit is not None
        and msg.from_user is not None
        and msg.from_user.id not in approved
        and not await admin_cache.is_admin(bot, msg.chat.id, msg.from_user.id)
    ):
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        await _apply_block_action(msg, bot, session, hit.action or cfg.blocklist_action, hit)
        return

    # 2. Link/forward filtri (admin + approved bo'lmaganlar uchun)
    if (
        cfg.filter_links
        and _has_link(msg)
        and msg.from_user is not None
        and msg.from_user.id not in approved
        and not await admin_cache.is_admin(bot, msg.chat.id, msg.from_user.id)
    ):
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        return

    # 2b. @admin/@admins tag (W1 report) — blacklist/link'dan KEYIN, shu bitta
    # handler ichida (alohida router-handler bo'lsa skanerni yutib yuborardi).
    # Faqat admin BO'LMAGAN a'zolar adminlarni chaqira oladi.
    if (
        msg.from_user is not None
        and REPORT_TAG_RE.search(text)
        and not await admin_cache.is_admin(bot, msg.chat.id, msg.from_user.id)
    ):
        lang = await _lang(msg, session)
        await _notify_admins(msg, bot, lang, msg.from_user.full_name, session)

    # 3. #trigger → note javobi. Bo'sh split (masalan "# ") IndexError bermasin.
    if text.startswith("#") and len(text) > 1:
        parts = text[1:].split(maxsplit=1)
        if parts:
            content = cfg.notes.get(parts[0].lower())
            if content:
                await msg.answer(html.escape(content))
                return

    # 4. Keyword filter (W5) — matnda kalit so'z uchrasa fillings bilan javob.
    if cfg.keyword_filters:
        low = text.lower()
        for item, reply in cfg.keyword_filters:
            if text_matches(item, low):
                ctx = build_context(
                    first=(msg.from_user.first_name if msg.from_user else ""),
                    last=(msg.from_user.last_name if msg.from_user else None),
                    username=(msg.from_user.username if msg.from_user else None),
                    user_id=(msg.from_user.id if msg.from_user else 0),
                    chat_title=(msg.chat.title or ""),
                )
                await msg.answer(apply_fillings(reply, ctx))
                return


# ── Note buyruqlari: /save /get /notes /clear ────────────────────────────────


@router.message(Command("save"))
async def cmd_save(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await msg.answer(t("note_save_usage", lang))
        return
    trigger = parts[1].lstrip("#").lower()[:64]
    content = parts[2][:2000]
    note = (
        (
            await session.execute(
                select(Note).where(Note.group_id == msg.chat.id, Note.trigger == trigger)
            )
        )
        .scalars()
        .first()
    )
    if note:
        note.content = content
    else:
        group = await session.get(Group, msg.chat.id)
        if await at_limit(session, group, msg.chat.id, "notes"):
            await msg.answer(t("tier_limit", lang, item="notes"))
            return
        session.add(Note(group_id=msg.chat.id, trigger=trigger, content=content))
    await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("note_saved", lang, trigger=html.escape(trigger)))


@router.message(Command("get"))
async def cmd_get(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("note_get_usage", lang))
        return
    trigger = parts[1].lstrip("#").lower()[:64]
    note = (
        (
            await session.execute(
                select(Note).where(Note.group_id == msg.chat.id, Note.trigger == trigger)
            )
        )
        .scalars()
        .first()
    )
    await msg.answer(html.escape(note.content) if note else t("note_none", lang))


@router.message(Command("notes"))
async def cmd_notes(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    triggers = (
        (
            await session.execute(
                select(Note.trigger).where(Note.group_id == msg.chat.id).order_by(Note.trigger)
            )
        )
        .scalars()
        .all()
    )
    if not triggers:
        await msg.answer(t("notes_empty", lang))
        return
    body = " ".join(f"<code>#{html.escape(tr)}</code>" for tr in triggers)
    await msg.answer(t("notes_list", lang, notes=body))


@router.message(Command("clear"))
async def cmd_clear(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("note_get_usage", lang))
        return
    trigger = parts[1].lstrip("#").lower()[:64]
    note = (
        (
            await session.execute(
                select(Note).where(Note.group_id == msg.chat.id, Note.trigger == trigger)
            )
        )
        .scalars()
        .first()
    )
    if note:
        await session.delete(note)
        await session.commit()
        filter_cache.invalidate(msg.chat.id)
        await msg.answer(t("note_cleared", lang, trigger=html.escape(trigger)))
    else:
        await msg.answer(t("note_none", lang))


# ── Blacklist buyruqlari: /addblack /unblack /blacklist ──────────────────────


@router.message(Command("addblack"))
async def cmd_addblack(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("black_usage", lang))
        return
    word = parts[1].strip().lower()[:128]
    exists = (
        (
            await session.execute(
                select(BlacklistWord).where(
                    BlacklistWord.group_id == msg.chat.id, BlacklistWord.word == word
                )
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(BlacklistWord(group_id=msg.chat.id, word=word))
        await session.commit()
        filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("black_added", lang, word=html.escape(word)))


@router.message(Command("unblack"))
async def cmd_unblack(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("black_usage", lang))
        return
    word = parts[1].strip().lower()[:128]
    row = (
        (
            await session.execute(
                select(BlacklistWord).where(
                    BlacklistWord.group_id == msg.chat.id, BlacklistWord.word == word
                )
            )
        )
        .scalars()
        .first()
    )
    if row:
        await session.delete(row)
        await session.commit()
        filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("black_removed", lang, word=html.escape(word)))


@router.message(Command("blacklist", "blocklist"))
async def cmd_blacklist(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    rows = (
        (
            await session.execute(
                select(BlacklistWord)
                .where(BlacklistWord.group_id == msg.chat.id)
                .order_by(BlacklistWord.word)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        await msg.answer(t("black_empty", lang))
        return
    lines = []
    for r in rows:
        tag = "" if r.match_mode == "word" else f" <i>[{html.escape(r.match_mode)}]</i>"
        act = f" {{{html.escape(r.action)}}}" if r.action else ""
        lines.append(f"• <code>{html.escape(r.word)}</code>{tag}{act}")
    await msg.answer(t("blocklist_list", lang, items="\n".join(lines)))


# ── W3: kengaytirilgan blocklist buyruqlari ──────────────────────────────────


@router.message(Command("addblocklist"))
async def cmd_addblocklist(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    parsed = block_parse(parts[1]) if len(parts) > 1 else None
    if parsed is None:
        await msg.answer(t("blocklist_add_usage", lang, modes=", ".join(MODES)))
        return
    pattern, mode, action, reason = parsed
    row = (
        (
            await session.execute(
                select(BlacklistWord).where(
                    BlacklistWord.group_id == msg.chat.id, BlacklistWord.word == pattern
                )
            )
        )
        .scalars()
        .first()
    )
    if row:
        row.match_mode, row.action, row.reason = mode, action, reason
    else:
        group = await session.get(Group, msg.chat.id)
        if await at_limit(session, group, msg.chat.id, "blocklist"):
            await msg.answer(t("tier_limit", lang, item="blocklist"))
            return
        session.add(
            BlacklistWord(
                group_id=msg.chat.id,
                word=pattern,
                match_mode=mode,
                action=action,
                reason=reason,
            )
        )
    await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(
        t(
            "blocklist_added",
            lang,
            pattern=html.escape(pattern),
            mode=mode,
            action=(action or "default"),
        )
    )


@router.message(Command("unblocklist"))
async def cmd_unblocklist(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("black_usage", lang))
        return
    # typed spec ham qabul qilinadi (masalan "file:*.exe") — pattern qismini olamiz
    parsed = block_parse(parts[1])
    pattern = parsed[0] if parsed else parts[1].strip().lower()[:128]
    rows = (
        (
            await session.execute(
                select(BlacklistWord).where(
                    BlacklistWord.group_id == msg.chat.id, BlacklistWord.word == pattern
                )
            )
        )
        .scalars()
        .all()
    )
    for r in rows:
        await session.delete(r)
    await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("black_removed", lang, word=html.escape(pattern)))


@router.message(Command("blocklistmode"))
async def cmd_blocklistmode(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in ("delete", "warn", "mute", "ban", "kick"):
        await msg.answer(t("blocklistmode_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.blocklist_action = parts[1].lower()
    await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("blocklistmode_set", lang, action=parts[1].lower()))


# ── W5: keyword filter buyruqlari /filter /stop /filters ─────────────────────


@router.message(Command("filter"))
async def cmd_filter(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await msg.answer(t("filter_usage", lang))
        return
    spec, reply = parts[1], parts[2][:2000]
    mode, kw = "word", spec.lower()
    if ":" in spec:
        pre, _, val = spec.partition(":")
        # Filter faqat MATN rejimlaridan (file:/name:/username: xabar matniga tegishli emas).
        if pre.lower() in TEXT_MODES and val:
            mode, kw = pre.lower(), val.lower()
    if mode == "word" and ("*" in kw or "?" in kw):
        mode = "glob"
    kw = kw[:128]
    row = (
        (
            await session.execute(
                select(KeywordFilter).where(
                    KeywordFilter.group_id == msg.chat.id, KeywordFilter.keyword == kw
                )
            )
        )
        .scalars()
        .first()
    )
    if row:
        row.reply, row.match_mode = reply, mode
        await session.commit()
    else:
        group = await session.get(Group, msg.chat.id)
        if await at_limit(session, group, msg.chat.id, "filters"):
            await msg.answer(t("tier_limit", lang, item="filters"))
            return
        try:  # SAVEPOINT — bir vaqtda kelgan bir xil keyword unique cheklovga urilmasin
            async with session.begin_nested():
                session.add(
                    KeywordFilter(group_id=msg.chat.id, keyword=kw, reply=reply, match_mode=mode)
                )
                await session.flush()
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing = (
                (
                    await session.execute(
                        select(KeywordFilter).where(
                            KeywordFilter.group_id == msg.chat.id, KeywordFilter.keyword == kw
                        )
                    )
                )
                .scalars()
                .first()
            )
            if existing:
                existing.reply, existing.match_mode = reply, mode
                await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("filter_added", lang, keyword=html.escape(kw), mode=mode))


@router.message(Command("stop"))
async def cmd_stop(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("filter_usage", lang))
        return
    kw = parts[1].strip().lower()[:128]
    rows = (
        (
            await session.execute(
                select(KeywordFilter).where(
                    KeywordFilter.group_id == msg.chat.id, KeywordFilter.keyword == kw
                )
            )
        )
        .scalars()
        .all()
    )
    for r in rows:
        await session.delete(r)
    await session.commit()
    filter_cache.invalidate(msg.chat.id)
    await msg.answer(t("filter_removed", lang, keyword=html.escape(kw)))


@router.message(Command("filters"))
async def cmd_filters(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    rows = (
        (
            await session.execute(
                select(KeywordFilter)
                .where(KeywordFilter.group_id == msg.chat.id)
                .order_by(KeywordFilter.keyword)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        await msg.answer(t("filters_empty", lang))
        return
    lines = []
    for r in rows:
        tag = "" if r.match_mode == "word" else f" <i>[{r.match_mode}]</i>"
        lines.append(f"• <code>{html.escape(r.keyword)}</code>{tag}")
    await msg.answer(t("filters_list", lang, items="\n".join(lines)))


# ── W5: goodbye + cleanwelcome ───────────────────────────────────────────────


@router.message(Command("setgoodbye"))
async def cmd_setgoodbye(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    grp = await _ensure_group(session, msg)
    if len(parts) < 2 or parts[1].strip().lower() == "off":
        grp.goodbye_text = None
        await session.commit()
        await msg.answer(t("goodbye_cleared", lang))
        return
    grp.goodbye_text = parts[1][:1000]
    await session.commit()
    await msg.answer(t("goodbye_saved", lang))


@router.message(Command("cleanwelcome"))
async def cmd_cleanwelcome(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in ("on", "off"):
        await msg.answer(t("cleanwelcome_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.clean_welcome = parts[1].lower() == "on"
    await session.commit()
    await msg.answer(t("cleanwelcome_set", lang, state="ON" if grp.clean_welcome else "OFF"))


def _invalidate(chat_id: int) -> Any:  # panel toggle chaqiradi
    filter_cache.invalidate(chat_id)
