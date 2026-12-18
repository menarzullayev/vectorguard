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

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import (
    Message,
    MessageOriginChannel,
    MessageOriginHiddenUser,
    MessageOriginUser,
)
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.shared.domain.locks import LOCK_ACTIONS, LOCK_TYPES
from vectorguard.shared.domain.tiers import effective_tier, limit_for
from vectorguard.shared.infrastructure.allowlist import is_allowed_origin
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.db.models import Lock
from vectorguard.shared.infrastructure.lock_cache import lock_cache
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

# Qo'llab-quvvatlanadigan qulf turlari (validatsiya + /locktypes).

_MEDIA_SUBTYPES = {"photo", "video", "gif", "audio", "document", "sticker", "voice", "videonote"}

_INVITE_RE = re.compile(r"(?i)(?:t|telegram)\.me/(?:joinchat/|\+)")
_RTL_RE = re.compile(r"[‪-‮⁦-⁩‏]")
_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")
_ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")
# zalgo — ketma-ket 3+ birlashuvchi diakritik belgi (odatdagi matnda deyarli uchramaydi).
_ZALGO_RE = re.compile(r"[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff]{3,}")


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
    # P2b — kengaytirilgan turlar (Bot API 7.x–10.x)
    if msg.has_media_spoiler:
        h.add("spoiler")
    if msg.external_reply:
        h.add("externalreply")
    if msg.paid_media:
        h.add("paidmedia")
    if msg.giveaway or msg.giveaway_winners:
        h.add("giveaway")
    if msg.checklist:
        h.add("checklist")
    if msg.media_group_id:
        h.add("album")
    origin = msg.forward_origin
    if isinstance(origin, MessageOriginChannel):
        h.add("forwardchannel")
    elif isinstance(origin, MessageOriginUser | MessageOriginHiddenUser):
        h.add("forwarduser")
    if isinstance(origin, MessageOriginUser) and origin.sender_user.is_bot:
        h.add("forwardbot")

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
        if _CJK_RE.search(text):
            h.add("cjk")
        if _ZALGO_RE.search(text):
            h.add("zalgo")
    h.add("all")  # 'all' qulf → har qanday non-admin xabar
    return h


# ── Per-guruh qulf keshi ──────────────────────────────────────────────────────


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
    if len(parts) < 2 or parts[1].lower() not in LOCK_ACTIONS:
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
    msg: Message,
    bot: Bot,
    session: AsyncSession,
    ltype: str,
    action: str,
    lang: str,
    reason: str | None = None,
) -> None:
    with contextlib.suppress(Exception):
        await bot.delete_message(msg.chat.id, msg.message_id)
    if msg.from_user is None:
        return
    uid, name = msg.from_user.id, msg.from_user.full_name
    rtext = reason or ltype  # per-lock sabab bo'lsa modlog/warn'da ko'rsatiladi
    # DIQQAT: mute/ban/kick FAQAT muvaffaqiyatda log qilinadi (soxta "muted" audit yozmasin).
    if action == "warn":
        await _apply_warn(
            msg, bot, session, lang, 0, uid, name, reason or f"lock:{ltype}", quiet=True
        )
    elif action == "mute":
        if await restrict_member(bot.id, msg.chat.id, uid, can_send=False):
            await _log(session, msg.chat.id, 0, uid, "lock_mute", rtext)
    elif action == "ban":
        if await ban_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "lock_ban", rtext)
    elif action == "kick":
        if await kick_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "lock_kick", rtext)
    else:  # delete
        await _log(session, msg.chat.id, 0, uid, "lock_del", rtext)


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
    ltype = sorted(matched)[0]
    override, reason = await lock_cache.detail(session, msg.chat.id, ltype)
    await _enforce(msg, bot, session, ltype, override or action, await _lang(msg, session), reason)
