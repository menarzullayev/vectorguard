"""W2 — Locks: per-guruh kontent qulflari + enforcement skaneri.

Non-admin qulflangan turdagi xabar yuborsa → Group.lock_action (delete=default).
Skaner har guruh xabarida ishlaydi; qulf topilmasa SkipHandler ko'taradi (filters.scan
ishlashi uchun — aiogram'da handler None qaytarsa keyingi router ishlamaydi).

Buyruqlar: /lock /unlock /locks /locktypes /lockaction.
"""

from __future__ import annotations

import contextlib
import logging
import re
import time

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.shared.application.tiers import effective_tier, limit_for
from vectorguard.shared.infrastructure.allowlist import is_allowed_origin
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.db.models import Group, Lock
from vectorguard.shared.infrastructure.member_actions import (
    ban_member,
    kick_member,
    restrict_member,
)
from vectorguard.shared.infrastructure.moderation_helpers import _ensure_group, _lang, _log
from vectorguard.shared.presentation.allowlist_origin import origin_channel_id
from vectorguard.shared.presentation.moderation_helpers import _apply_warn, _guard

log = logging.getLogger(__name__)
router = Router(name="locks")

_GROUP = {"group", "supergroup"}
_ACTIONS = ("delete", "warn", "mute", "ban", "kick")

# Qo'llab-quvvatlanadigan qulf turlari (validatsiya + /locktypes).
LOCK_TYPES: frozenset[str] = frozenset(
    {
        # media / content
        "photo",
        "video",
        "gif",
        "audio",
        "document",
        "sticker",
        "voice",
        "videonote",
        "poll",
        "dice",
        "game",
        "location",
        "venue",
        "contact",
        "media",
        # manba / uzatish
        "forward",
        "inline",
        # matn-entity
        "url",
        "email",
        "phone",
        "mention",
        "hashtag",
        "cashtag",
        "command",
        "customemoji",
        "invitelink",
        # skript / matn
        "rtl",
        "cyrillic",
        "arabic",
        "text",
        "all",
    }
)

_MEDIA_SUBTYPES = {"photo", "video", "gif", "audio", "document", "sticker", "voice", "videonote"}

_INVITE_RE = re.compile(r"(?i)(?:t|telegram)\.me/(?:joinchat/|\+)")
_RTL_RE = re.compile(r"[‪-‮⁦-⁩‏]")
_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")
_ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")


def _message_locks(msg: Message) -> set[str]:
    """Xabar EGA bo'lgan qulf-xususiyatlari to'plami (active locks bilan kesishadi)."""
    h: set[str] = set()
    if msg.photo:
        h.add("photo")
    if msg.video:
        h.add("video")
    if msg.animation:
        h.add("gif")
    if msg.audio:
        h.add("audio")
    if msg.document:
        h.add("document")
    if msg.sticker:
        h.add("sticker")
    if msg.voice:
        h.add("voice")
    if msg.video_note:
        h.add("videonote")
    if msg.poll:
        h.add("poll")
    if msg.dice:
        h.add("dice")
    if msg.game:
        h.add("game")
    if msg.location:
        h.add("location")
    if msg.venue:
        h.add("venue")
    if msg.contact:
        h.add("contact")
    if msg.via_bot:
        h.add("inline")
    if msg.forward_origin or msg.forward_from or msg.forward_from_chat:
        h.add("forward")
    if h & _MEDIA_SUBTYPES:
        h.add("media")

    text = msg.text or msg.caption or ""
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    etypes = {e.type for e in ents}
    if "url" in etypes or "text_link" in etypes:
        h.add("url")
    if "email" in etypes:
        h.add("email")
    if "phone_number" in etypes:
        h.add("phone")
    if "mention" in etypes or "text_mention" in etypes:
        h.add("mention")
    if "hashtag" in etypes:
        h.add("hashtag")
    if "cashtag" in etypes:
        h.add("cashtag")
    if "bot_command" in etypes:
        h.add("command")
    if "custom_emoji" in etypes:
        h.add("customemoji")
    # invitelink: ko'rinadigan matn (plain 'url') YOKI text_link entity.url ichida
    # (hyperlink holatida invite URL msg.text'da bo'lmaydi — e.url'da bo'ladi).
    url_targets = [text] + [e.url for e in ents if e.type == "text_link" and e.url]
    if "url" in h and any(u and _INVITE_RE.search(u) for u in url_targets):
        h.add("invitelink")
    if text:
        h.add("text")
        if _RTL_RE.search(text):
            h.add("rtl")
        if _CYRILLIC_RE.search(text):
            h.add("cyrillic")
        if _ARABIC_RE.search(text):
            h.add("arabic")
    h.add("all")  # 'all' qulf → har qanday non-admin xabar
    return h


# ── Per-guruh qulf keshi ──────────────────────────────────────────────────────


class LockCache:
    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[frozenset[str], str, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> tuple[frozenset[str], str]:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[2] > now:
            return entry[0], entry[1]
        locks = frozenset(
            lt
            for (lt,) in (
                await session.execute(select(Lock.lock_type).where(Lock.group_id == chat_id))
            ).all()
        )
        grp = await session.get(Group, chat_id)
        action = grp.lock_action if grp and grp.lock_action else "delete"
        self._cache[chat_id] = (locks, action, now + self._ttl)
        return locks, action

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


lock_cache = LockCache()


# ── Buyruqlar: /lock /unlock /locks /locktypes /lockaction ────────────────────
# (Command handlerlar broad lock_scan'dan OLDIN ro'yxatlanadi — /lock kabi buyruqlar
# to'g'ridan-to'g'ri o'z handleriga tushsin, admin-check propagatsiyasiga bog'liq bo'lmasin.)


def _parse_types(raw: list[str]) -> tuple[list[str], list[str]]:
    """(valid, unknown) — kichik harf, 'media/all' ham valid."""
    valid: list[str] = []
    unknown: list[str] = []
    for w in raw:
        lt = w.strip().lower().lstrip("#")
        if not lt:
            continue
        (valid if lt in LOCK_TYPES else unknown).append(lt)
    return valid, unknown


@router.message(Command("lock"))
async def cmd_lock(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    valid, unknown = _parse_types(parts[1:])
    if not valid:
        hint = t("lock_unknown", lang, type=", ".join(unknown)) if unknown else ""
        await msg.answer(t("lock_usage", lang) + (f"\n{hint}" if hint else ""))
        return
    group = await _ensure_group(session, msg)
    limit = limit_for(effective_tier(group), "locks")
    existing = {
        lt
        for (lt,) in (
            await session.execute(select(Lock.lock_type).where(Lock.group_id == msg.chat.id))
        ).all()
    }
    if len(existing) >= limit:
        await msg.answer(t("tier_limit", lang, item="locks"))
        return
    added = []
    hit_limit = False
    for lt in dict.fromkeys(valid):  # bir buyruqdagi takrorlarni dedupe
        if lt in existing:
            continue
        if len(existing) >= limit:  # HAR qo'shishda tarif limitini tekshiramiz (batch bypass yo'q)
            hit_limit = True
            break
        session.add(Lock(group_id=msg.chat.id, lock_type=lt))
        existing.add(lt)
        added.append(lt)
    await session.commit()
    if hit_limit and added:
        await msg.answer(t("tier_limit", lang, item="locks"))
    lock_cache.invalidate(msg.chat.id)
    await msg.answer(t("lock_set", lang, types=", ".join(added or valid)))


@router.message(Command("unlock"))
async def cmd_unlock(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    valid, _unknown = _parse_types(parts[1:])
    if not valid:
        await msg.answer(t("lock_usage", lang))
        return
    if "all" in valid:
        await session.execute(delete(Lock).where(Lock.group_id == msg.chat.id))
    else:
        await session.execute(
            delete(Lock).where(Lock.group_id == msg.chat.id, Lock.lock_type.in_(valid))
        )
    await session.commit()
    lock_cache.invalidate(msg.chat.id)
    await msg.answer(t("lock_unset", lang, types=", ".join(valid)))


@router.message(Command("locks"))
async def cmd_locks(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    locks, action = await lock_cache.get(session, msg.chat.id)
    if not locks:
        await msg.answer(t("locks_none", lang))
        return
    await msg.answer(t("locks_list", lang, locks=", ".join(sorted(locks)), action=action))


@router.message(Command("locktypes"))
async def cmd_locktypes(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    await msg.answer(t("locktypes_list", lang, types=", ".join(sorted(LOCK_TYPES))))


@router.message(Command("lockaction"))
async def cmd_lockaction(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in _ACTIONS:
        await msg.answer(t("lockaction_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.lock_action = parts[1].lower()
    await session.commit()
    lock_cache.invalidate(msg.chat.id)
    await msg.answer(t("lockaction_set", lang, action=parts[1].lower()))


# ── Enforcement skaneri (buyruqlardan KEYIN ro'yxatlangan) ────────────────────


def _is_command(msg: Message) -> bool:
    """Haqiqiy bot-buyruq (offset 0 da bot_command entity)."""
    return any(e.type == "bot_command" and e.offset == 0 for e in (msg.entities or []))


async def _enforce(
    msg: Message, bot: Bot, session: AsyncSession, ltype: str, action: str, lang: str
) -> None:
    with contextlib.suppress(Exception):
        await bot.delete_message(msg.chat.id, msg.message_id)
    if msg.from_user is None:
        return
    uid, name = msg.from_user.id, msg.from_user.full_name
    # DIQQAT: mute/ban/kick FAQAT muvaffaqiyatda log qilinadi (soxta "muted" audit yozmasin).
    if action == "warn":
        await _apply_warn(msg, bot, session, lang, 0, uid, name, f"lock:{ltype}", quiet=True)
    elif action == "mute":
        if await restrict_member(bot.id, msg.chat.id, uid, can_send=False):
            await _log(session, msg.chat.id, 0, uid, "lock_mute", ltype)
    elif action == "ban":
        if await ban_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "lock_ban", ltype)
    elif action == "kick":
        if await kick_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "lock_kick", ltype)
    else:  # delete
        await _log(session, msg.chat.id, 0, uid, "lock_del", ltype)


@router.message(F.chat.type.in_(_GROUP))
@router.edited_message(
    F.chat.type.in_(_GROUP)
)  # tahrir qilingan xabarlar ham qulf tekshiruvidan o'tadi
async def lock_scan(msg: Message, bot: Bot, session: AsyncSession) -> None:
    # SkipHandler — qulf topilmasa keyingi router (filters.scan / commands) ishlashi uchun.
    if msg.from_user is None or msg.from_user.is_bot:
        raise SkipHandler
    # Oq ro'yxatdagi kanaldan forward → qulf enforcement'idan ozod.
    if await is_allowed_origin(session, msg.chat.id, origin_channel_id(msg)):
        raise SkipHandler
    locks, action = await lock_cache.get(session, msg.chat.id)
    if not locks:
        raise SkipHandler
    if await admin_cache.is_admin(bot, msg.chat.id, msg.from_user.id):
        raise SkipHandler
    if msg.from_user.id in await approved_cache.get(session, msg.chat.id):
        raise SkipHandler  # W7 — ishonchli user lockdan ozod
    # Bot buyruqlari (masalan /stats, /rules — keyingi routerlarga tegishli):
    # FAQAT 'command'/'all' qulf ta'sir qiladi va harakat DELETE (a'zoni /stats
    # uchun ban qilmaymiz; boshqa qulflar buyruqni yeb ketmasligi kerak).
    if _is_command(msg):
        if "command" in locks or "all" in locks:
            with contextlib.suppress(Exception):
                await bot.delete_message(msg.chat.id, msg.message_id)
            await _log(session, msg.chat.id, 0, msg.from_user.id, "lock_del", "command")
            return
        raise SkipHandler
    matched = locks & _message_locks(msg)
    if not matched:
        raise SkipHandler
    await _enforce(msg, bot, session, sorted(matched)[0], action, await _lang(msg, session))
