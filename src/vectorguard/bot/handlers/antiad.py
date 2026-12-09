"""Anti-reklama — skaner + "o'zing o'chir" muhlati (grace period) + o'rgatish.

Oqim (grace > 0):
  1. Skaner ballni hisoblaydi (services/antiad.py). Chegaradan past → SkipHandler.
  2. Bot reklamaga REPLY qilib ogohlantiradi: "N soniya ichida o'chiring".
  3. N soniyadan keyin fon vazifasi xabar HALI TURGANINI tekshiradi:
       - foydalanuvchi o'zi o'chirgan → kechiriladi (jazo YO'Q), ogohlantirish olinadi
       - hali turibdi              → xabar o'chiriladi + harakat (default: warn)

MUHIM — "foydalanuvchi o'chirdimi?" ni QANDAY bilamiz:
  Telegram Bot API guruhda "xabar o'chirildi" update'ini YUBORMAYDI, va
  `deleteMessage` allaqachon o'chirilgan xabarga BIRINCHI chaqiruvda yolg'on
  `ok:true` qaytaradi (faqat ikkinchisida xato) — ya'ni u bilan tekshirib
  BO'LMAYDI. Yechim: `setMessageReaction` bilan bo'sh reaksiya probe'si —
  Telegram xabar mavjudligini reaksiya validatsiyasidan OLDIN tekshiradi:
      o'chirilgan → MESSAGE_ID_INVALID
      mavjud      → REACTION_EMPTY (yoki ok:true) — nojo'ya ta'sir YO'Q.
  Empirik tasdiqlangan (jonli test guruhida, 2026-07-13).

Noaniq bo'lsa (tarmoq xatosi, kutilmagan javob) — FAIL-SAFE: jazolamaymiz.
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import delete, func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.antiflood import admin_cache
from vectorguard.bot.ephemeral import Notice, reply_private, send_notice
from vectorguard.bot.handlers.moderation import (
    _apply_warn,
    _ensure_group,
    _guard,
    _lang,
    _log,
    _mention,
    _parse_onoff,
)
from vectorguard.bot.keyboards import antiad_keyboard, antiad_undo_keyboard
from vectorguard.db import async_session_factory
from vectorguard.db.models import AllowedChannel, Group, JoinRequest, SpamSample, Warn
from vectorguard.i18n import t
from vectorguard.services import antiad as engine
from vectorguard.services.allowlist import (
    allowed_channel_cache,
    is_allowed_origin,
    origin_channel_id,
)
from vectorguard.services.approval import approved_cache
from vectorguard.services.growth import branding_enabled, branding_html
from vectorguard.services.tiers import as_utc
from vectorguard.services.user_lang import resolve_lang
from vectorguard.services.verification import ban_member, kick_member, restrict_member

log = logging.getLogger(__name__)
router = Router(name="antiad")

_GROUP = {"group", "supergroup"}
_LINK_ENTITIES = {"url", "text_link"}
# Yangi a'zo deb hisoblanadigan muddat (join_request'dan beri) — reklama deyarli
# doim yaqinda qo'shilganlardan keladi.
_NEW_MEMBER_HOURS = 48
# Ogohlantirish xabari kechirilgandan keyin qancha turadi (keyin o'chadi).
_FORGIVEN_TTL = 5


# ── Konfiguratsiya + model keshi ─────────────────────────────────────────────


class _Config:
    def __init__(
        self,
        enabled: bool,
        action: str,
        threshold: int,
        grace: int,
        model: engine.AdModel | None,
        branding: bool = True,
    ) -> None:
        self.enabled = enabled
        self.branding = branding
        self.action = action
        self.threshold = threshold
        self.grace = grace
        self.model = model


class AntiAdCache:
    """Per-guruh sozlama + o'rgatilgan model (TTL kesh — har xabarda DB/train qilmaslik)."""

    def __init__(self, ttl: float = 60.0) -> None:
        self._ttl = ttl
        self._cache: dict[int, tuple[_Config, float]] = {}

    async def get(self, session: AsyncSession, chat_id: int) -> _Config:
        now = time.monotonic()
        entry = self._cache.get(chat_id)
        if entry is not None and entry[1] > now:
            return entry[0]
        group = await session.get(Group, chat_id)
        enabled = bool(group and group.antiad_enabled)
        model = None
        if enabled:
            # Guruh namunalari + global (group_id IS NULL) namunalar.
            rows = (
                await session.execute(
                    select(SpamSample.text, SpamSample.is_spam).where(
                        (SpamSample.group_id == chat_id) | (SpamSample.group_id.is_(None))
                    )
                )
            ).all()
            model = engine.train([(txt, bool(sp)) for txt, sp in rows])
        cfg = _Config(
            enabled,
            (group.antiad_action if group and group.antiad_action else "warn"),
            (
                group.antiad_threshold
                if group and group.antiad_threshold is not None
                else engine.DEFAULT_THRESHOLD
            ),
            (
                group.antiad_grace_sec
                if group and group.antiad_grace_sec is not None
                else engine.DEFAULT_GRACE_SEC
            ),
            model,
            branding_enabled(group),
        )
        self._cache[chat_id] = (cfg, now + self._ttl)
        return cfg

    def invalidate(self, chat_id: int) -> None:
        self._cache.pop(chat_id, None)


antiad_cache = AntiAdCache()

# Muhlat kutayotgan xabarlar — bir xabar uchun ikki vazifa ochilmasin.
_pending: set[tuple[int, int]] = set()
# Ishlayotgan grace vazifalari — referens SAQLANADI (aks holda GC ularni yo'q qilishi
# mumkin) va shutdown'da bekor qilinadi (app.py lifespan → cancel_tasks()).
_tasks: set[asyncio.Task[None]] = set()

# Aniqlangan reklamalar — inline tugmalar uchun kontekst (matn + muallif). Tugma
# bosilganda asl xabar allaqachon o'chirilgan bo'lishi mumkin, shuning uchun matnni
# namuna sifatida saqlash uchun oldindan eslab qolamiz.
# Xotirada (restartda yo'qoladi → tugma "eskirgan" deydi). Cheklangan hajm.
_MAX_CTX = 500


class _AdCtx:
    __slots__ = ("name", "reason", "task", "text", "user_id", "warn_msg")

    def __init__(self, text: str, user_id: int, name: str, reason: str = "") -> None:
        self.text = text
        self.user_id = user_id
        self.name = name
        # Aniqlash sababi (ball + signallar) — admin "xato" desa ham saqlanadi (FP tahlili).
        self.reason = reason
        self.task: asyncio.Task[None] | None = None
        self.warn_msg: Notice | None = None


# kalit: (chat_id, REKLAMA xabarining id'si) — callback_data shuni olib yuradi
_ad_ctx: dict[tuple[int, int], _AdCtx] = {}


def _remember(chat_id: int, ad_msg_id: int, ctx: _AdCtx) -> None:
    if len(_ad_ctx) >= _MAX_CTX:  # eng eskisini chiqaramiz (dict tartibi = kiritish)
        _ad_ctx.pop(next(iter(_ad_ctx)), None)
    _ad_ctx[(chat_id, ad_msg_id)] = ctx


# Per-(guruh, foydalanuvchi) qulf — spam portlashida (10 ta reklama ketma-ket) bir
# nechta grace vazifasi bir vaqtda _apply_warn chaqirib, warn limitini bir necha
# marta "kesib o'tishi" va takroriy ban/mute yuborishi mumkin edi.
_user_locks: dict[tuple[int, int], asyncio.Lock] = {}


def _user_lock(chat_id: int, user_id: int) -> asyncio.Lock:
    return _user_locks.setdefault((chat_id, user_id), asyncio.Lock())


async def cancel_tasks() -> None:
    """Shutdown: kutayotgan grace vazifalarini bekor qilamiz (app.py lifespan)."""
    for task in list(_tasks):
        task.cancel()
    if _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)
    _tasks.clear()
    _pending.clear()
    _user_locks.clear()
    _ad_ctx.clear()


# ── Yordamchilar ─────────────────────────────────────────────────────────────


def _meta(msg: Message, *, is_new: bool) -> engine.Meta:
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    return engine.Meta(
        links=sum(1 for e in ents if e.type in _LINK_ENTITIES),
        mentions=sum(1 for e in ents if e.type == "mention"),
        forwarded=bool(msg.forward_origin or msg.forward_from or msg.forward_from_chat),
        has_keyboard=msg.reply_markup is not None,
        is_new_member=is_new,
    )


async def _is_new_member(session: AsyncSession, chat_id: int, user_id: int) -> bool:
    """So'nggi _NEW_MEMBER_HOURS ichida shu guruhga kirish so'rovi bo'lganmi.

    SQLite `DateTime(timezone=True)` tzinfo'ni YO'QOTADI → DB'dan kelgan sana
    naive bo'ladi; aware `datetime.now(UTC)` bilan solishtirish TypeError beradi.
    Shuning uchun as_utc() bilan normallashtiramiz.
    """
    row = (
        await session.execute(
            select(JoinRequest.created_at)
            .where(JoinRequest.group_id == chat_id, JoinRequest.user_id == user_id)
            .order_by(JoinRequest.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    created = as_utc(row)
    if created is None:
        return False
    return datetime.now(UTC) - created < timedelta(hours=_NEW_MEMBER_HOURS)


async def _message_exists(bot: Bot, chat_id: int, msg_id: int) -> bool | None:
    """Xabar hali turibdimi? True/False, aniqlab bo'lmasa None (fail-safe).

    Probe: setMessageReaction(reaction=[]) — ko'rinadigan ta'siri yo'q.
    Fayl boshidagi izohga qara (deleteMessage bu ish uchun YAROQSIZ).
    """
    try:
        await bot.set_message_reaction(chat_id, msg_id, reaction=[])
    except TelegramBadRequest as e:
        d = str(e).upper()
        if "MESSAGE_ID_INVALID" in d or "MESSAGE TO REACT NOT FOUND" in d:
            return False  # foydalanuvchi o'chirgan
        if "REACTION_EMPTY" in d or "REACTION_INVALID" in d:
            return True  # xabar bor (faqat reaksiya rad etildi)
        log.warning("antiad probe kutilmagan javob: %s", e)
        return None
    except Exception as e:
        log.warning("antiad probe xato: %s", e)
        return None
    return True  # ok:true → xabar bor


async def _enforced_text(bot: Bot, lang: str, uid: int, name: str, branding: bool) -> str:
    text = t("antiad_enforced", lang, user=_mention(uid, name))
    if branding:
        with contextlib.suppress(Exception):
            username = getattr(await bot.me(), "username", None)
            if isinstance(username, str) and username:
                text += branding_html(lang, username, "antiad")
    return text


async def _apply_ad_action(
    chat_msg: Message,
    bot: Bot,
    session: AsyncSession,
    lang: str,
    action: str,
    reason: str,
    uid: int,
    name: str,
) -> None:
    """Xabar ALLAQACHON o'chirilgan; bu — a'zoga nisbatan harakat.

    `chat_msg` — SHU GURUHDAGI istalgan xabar; `_apply_warn(quiet=True)` undan faqat
    `chat.id` ni oladi (guruhga javob yozmaydi). Tugma-callback'da asl reklama xabari
    yo'q (o'chirilgan), shuning uchun u yerda bot ogohlantirishi uzatiladi — o'sha
    guruhda, o'sha chat.id. Aynan shuning uchun uid/name ALOHIDA beriladi.
    """
    chat_id = chat_msg.chat.id
    if action == "warn":
        await _apply_warn(chat_msg, bot, session, lang, 0, uid, name, reason, quiet=True)
    elif action == "mute":
        if await restrict_member(bot.id, chat_id, uid, can_send=False):
            await _log(session, chat_id, 0, uid, "ad_mute", reason)
    elif action == "ban":
        if await ban_member(bot.id, chat_id, uid):
            await _log(session, chat_id, 0, uid, "ad_ban", reason)
    elif action == "kick":
        if await kick_member(bot.id, chat_id, uid):
            await _log(session, chat_id, 0, uid, "ad_kick", reason)
    else:  # delete
        await _log(session, chat_id, 0, uid, "ad_del", reason)


async def _grace_task(
    msg: Message,
    bot: Bot,
    warn_msg: Notice | Message,
    lang: str,
    action: str,
    grace: int,
    reason: str,
    branding: bool = False,
) -> None:
    """Muhlatdan keyin: o'zi o'chirgan bo'lsa kechiramiz, aks holda o'chirib jazolaymiz."""
    key = (msg.chat.id, msg.message_id)
    try:
        await asyncio.sleep(grace)
        exists = await _message_exists(bot, msg.chat.id, msg.message_id)

        if exists is False:
            # Foydalanuvchi o'zi o'chirdi — jazo YO'Q (aynan shu maqsad).
            with contextlib.suppress(Exception):
                await warn_msg.edit_text(t("antiad_forgiven", lang), reply_markup=None)
            await asyncio.sleep(_FORGIVEN_TTL)
            with contextlib.suppress(Exception):
                await warn_msg.delete()
            _ad_ctx.pop((msg.chat.id, msg.message_id), None)
            async with async_session_factory() as session:
                if msg.from_user is not None:
                    await _log(session, msg.chat.id, 0, msg.from_user.id, "ad_selfdel", reason)
            return

        if exists is None:
            # Aniqlab bo'lmadi → FAIL-SAFE: jazolamaymiz, ogohlantirishni olib tashlaymiz.
            with contextlib.suppress(Exception):
                await warn_msg.delete()
            _ad_ctx.pop((msg.chat.id, msg.message_id), None)
            return

        # Hali turibdi → o'chiramiz + harakat.
        # Per-foydalanuvchi qulf: spam portlashida (bir necha reklama ketma-ket)
        # _apply_warn ning "sana → limitni tekshir → eskalatsiya" ketma-ketligi
        # bir vaqtda bajarilib, takroriy ban/mute yuborardi.
        uid = msg.from_user.id if msg.from_user else 0
        name = msg.from_user.full_name if msg.from_user else "?"
        async with _user_lock(msg.chat.id, uid):
            with contextlib.suppress(Exception):
                await bot.delete_message(msg.chat.id, msg.message_id)
            async with async_session_factory() as session:
                await _apply_ad_action(msg, bot, session, lang, action, reason, uid, name)
        enforced = await _enforced_text(bot, lang, uid, name, branding)
        # "Xato edi" tugmasi — admin warn'ni bekor qilib, modelni "bu reklama emas"
        # deb o'rgata oladi. Ephemeral ogohlantirishni adminlar ko'rmaydi → jazo
        # haqida OCHIQ xabar yuboriladi; oddiy xabar bo'lsa o'zi tahrirlanadi.
        if isinstance(warn_msg, Notice) and warn_msg.is_ephemeral:
            with contextlib.suppress(Exception):
                await warn_msg.delete()
            with contextlib.suppress(Exception):
                await bot.send_message(
                    msg.chat.id,
                    enforced,
                    reply_markup=antiad_undo_keyboard(msg.message_id, lang),
                )
        else:
            with contextlib.suppress(Exception):
                await warn_msg.edit_text(
                    enforced, reply_markup=antiad_undo_keyboard(msg.message_id, lang)
                )
    except asyncio.CancelledError:  # shutdown yoki admin tugmasi bosildi
        raise
    except Exception:
        log.exception("antiad grace task xatosi")
    finally:
        _pending.discard(key)


# ── Skaner ───────────────────────────────────────────────────────────────────


# "/" dekorator filtri OLIB TASHLANDI (filters.scan bilan bir xil sabab) + TAHRIR qilingan
# xabarlar ham skanerlanadi (post qilib, keyin reklamaga tahrirlash teshigini yopadi).
@router.message(F.chat.type.in_(_GROUP))
@router.edited_message(F.chat.type.in_(_GROUP))
async def antiad_scan(msg: Message, bot: Bot, session: AsyncSession) -> None:
    text = msg.text or msg.caption or ""

    # Faqat HAQIQIY buyruq (bot_command entity, offset 0) keyingi routerlarga o'tadi.
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    if any(e.type == "bot_command" and e.offset == 0 for e in ents):
        raise SkipHandler

    # Oq ro'yxatdagi kanaldan (nomidan post yoki forward) → hech qachon reklama emas.
    if await is_allowed_origin(session, msg):
        raise SkipHandler

    cfg = await antiad_cache.get(session, msg.chat.id)
    if not cfg.enabled or msg.from_user is None or engine.too_short(text):
        raise SkipHandler

    # Admin + approved (W7) ozod.
    approved = await approved_cache.get(session, msg.chat.id)
    if msg.from_user.id in approved:
        raise SkipHandler
    if await admin_cache.is_admin(bot, msg.chat.id, msg.from_user.id):
        raise SkipHandler

    is_new = await _is_new_member(session, msg.chat.id, msg.from_user.id)
    verdict = engine.evaluate(text, _meta(msg, is_new=is_new), cfg.model)
    if verdict.score < cfg.threshold:
        raise SkipHandler  # reklama emas → locks/filters ishlashda davom etsin

    reason = f"ad:{verdict.summary}"[:200]
    lang = await _lang(msg, session)
    uid, name = msg.from_user.id, msg.from_user.full_name

    # Muhlat 0 → darhol o'chirish (grace oqimisiz).
    if cfg.grace <= 0:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        await _apply_ad_action(msg, bot, session, lang, cfg.action, reason, uid, name)
        with contextlib.suppress(Exception):
            await bot.send_message(
                msg.chat.id, await _enforced_text(bot, lang, uid, name, cfg.branding)
            )
        return

    key = (msg.chat.id, msg.message_id)
    if key in _pending:
        raise SkipHandler  # allaqachon kutilmoqda (bu xabar qayta kelmasligi kerak)
    _pending.add(key)

    try:
        # Ephemeral: ogohlantirishni faqat muallif ko'radi (chat toza, FP'da ochiq
        # sharmandalik yo'q). Ephemeral bo'lmasa — eski oqim: admin tugmalari bilan ochiq.
        warn_msg = await send_notice(
            bot,
            msg.chat.id,
            uid,
            t("antiad_warning", lang, user=_mention(uid, name), sec=cfg.grace),
            reply_to=msg.message_id,
            public_markup=antiad_keyboard(msg.message_id, lang),
        )
    except Exception as e:
        # Ogohlantirish yubora olmadik (bot yozish huquqisiz / flood-wait / topic yopiq).
        # Reklamani JIMGINA o'tkazib yubormaymiz: xabarni o'chirib, harakatni qo'llaymiz
        # (grace'ning ma'nosi yo'q — foydalanuvchi ogohlantirishni ko'rmadi, shuning
        # uchun eng yumshoq yo'l: o'chirish, lekin harakat cfg bo'yicha).
        log.warning("antiad: ogohlantirish yuborilmadi (%s) → darhol enforce", e)
        _pending.discard(key)
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        await _apply_ad_action(msg, bot, session, lang, cfg.action, reason, uid, name)
        return

    task = asyncio.create_task(
        _grace_task(msg, bot, warn_msg, lang, cfg.action, cfg.grace, reason, cfg.branding)
    )
    # Referens SAQLANADI — aks holda GC ishlayotgan vazifani yo'q qilishi mumkin
    # (asyncio'ning ma'lum tuzog'i) va shutdown'da bekor qila olmaymiz.
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)

    # Tugma bosilganda kerak bo'ladigan kontekst (asl xabar o'chgan bo'lishi mumkin).
    ctx = _AdCtx(text, uid, name, reason)
    ctx.task = task
    ctx.warn_msg = warn_msg
    _remember(msg.chat.id, msg.message_id, ctx)


# ── Inline tugmalar (faqat adminlar) ─────────────────────────────────────────
#
# `aw:<s|h|u>:<reklama xabari id>`. Bu prefiks _PANEL_PREFIXES da EMAS (u yerdagi
# format `xx:<guruh_id>`), shuning uchun PanelAuthMiddleware gate QILMAYDI —
# admin tekshiruvi shu yerda, HAR bosishda.


async def _cb_guard(query: CallbackQuery, bot: Bot, session: AsyncSession) -> str | None:
    """Guruh admini ekanini tekshiradi. OK → lang, aks holda None (+ alert)."""
    if not isinstance(query.message, Message) or query.from_user is None:
        return None
    lang = await resolve_lang(session, query.from_user)
    if not await admin_cache.is_admin(bot, query.message.chat.id, query.from_user.id):
        await query.answer(t("antiad_cb_admin_only", lang), show_alert=True)
        return None
    return lang


def _fp_reason(label: str, ctx: _AdCtx) -> str:
    return f"{label} | {ctx.reason}"[:500] if ctx.reason else label


def _cb_ad_id(data: str) -> int | None:
    parts = data.split(":")
    return int(parts[2]) if len(parts) == 3 and parts[2].lstrip("-").isdigit() else None


async def _add_ctx_sample(
    session: AsyncSession, chat_id: int, ctx: _AdCtx, actor: int, *, is_spam: bool
) -> None:
    session.add(SpamSample(group_id=chat_id, text=ctx.text[:1000], is_spam=is_spam, added_by=actor))
    await session.commit()
    antiad_cache.invalidate(chat_id)  # model qayta o'rgatilsin


@router.callback_query(F.data.startswith("aw:s:"))
async def cb_ad_spam(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """⛔ "Bu reklama" — muhlatni kutmay darhol o'chiradi + o'rgatadi + jazolaydi."""
    lang = await _cb_guard(query, bot, session)
    if lang is None:
        return
    if not isinstance(query.message, Message):
        return
    chat_id = query.message.chat.id
    ad_id = _cb_ad_id(query.data or "")
    ctx = _ad_ctx.pop((chat_id, ad_id), None) if ad_id is not None else None
    if ctx is None or ad_id is None:
        await query.answer(t("antiad_cb_expired", lang), show_alert=True)
        return

    if ctx.task is not None:
        ctx.task.cancel()  # grace vazifasi endi kerak emas
    _pending.discard((chat_id, ad_id))

    with contextlib.suppress(Exception):
        await bot.delete_message(chat_id, ad_id)

    await _add_ctx_sample(session, chat_id, ctx, query.from_user.id, is_spam=True)

    cfg = await antiad_cache.get(session, chat_id)
    async with _user_lock(chat_id, ctx.user_id):
        # chat_msg = bot ogohlantirishi (o'sha guruhda) — _apply_warn undan faqat chat.id oladi
        await _apply_ad_action(
            query.message, bot, session, lang, cfg.action, "ad:admin", ctx.user_id, ctx.name
        )
    with contextlib.suppress(Exception):
        await query.message.edit_text(
            await _enforced_text(bot, lang, ctx.user_id, ctx.name, cfg.branding),
            reply_markup=antiad_undo_keyboard(ad_id, lang),
        )
    await query.answer(t("antiad_cb_spam_done", lang))


@router.callback_query(F.data.startswith("aw:h:"))
async def cb_ad_ham(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """✅ "Reklama emas" — muhlatni bekor qiladi, xabar QOLADI, jazo YO'Q + o'rgatadi."""
    lang = await _cb_guard(query, bot, session)
    if lang is None:
        return
    if not isinstance(query.message, Message):
        return
    chat_id = query.message.chat.id
    ad_id = _cb_ad_id(query.data or "")
    ctx = _ad_ctx.pop((chat_id, ad_id), None) if ad_id is not None else None
    if ctx is None or ad_id is None:
        await query.answer(t("antiad_cb_expired", lang), show_alert=True)
        return

    if ctx.task is not None:
        ctx.task.cancel()  # muhlat tugashiga yo'l qo'ymaymiz → xabar o'chmaydi
    _pending.discard((chat_id, ad_id))

    await _add_ctx_sample(session, chat_id, ctx, query.from_user.id, is_spam=False)
    await _log(
        session,
        chat_id,
        query.from_user.id,
        ctx.user_id,
        "ad_dismissed",
        _fp_reason("admin: not ad", ctx),
    )

    with contextlib.suppress(Exception):
        await query.message.delete()
    await query.answer(t("antiad_cb_ham_done", lang), show_alert=True)


@router.callback_query(F.data.startswith("aw:u:"))
async def cb_ad_undo(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """↩️ "Xato edi" — enforcement'dan keyin: warn'ni bekor qiladi + o'rgatadi.

    Xabarni QAYTARIB BO'LMAYDI (Telegram'da o'chirilgan xabar tiklanmaydi) — buni
    adminga ochiq aytamiz.
    """
    lang = await _cb_guard(query, bot, session)
    if lang is None:
        return
    if not isinstance(query.message, Message):
        return
    chat_id = query.message.chat.id
    ad_id = _cb_ad_id(query.data or "")
    ctx = _ad_ctx.pop((chat_id, ad_id), None) if ad_id is not None else None
    if ctx is None or ad_id is None:
        await query.answer(t("antiad_cb_expired", lang), show_alert=True)
        return

    await _add_ctx_sample(session, chat_id, ctx, query.from_user.id, is_spam=False)

    # FAQAT ENG OXIRGI faol ad-warn'ni bekor qilamiz — ya'ni aynan shu xabar uchun
    # berilganini. Barchasini bekor qilsak, foydalanuvchining OLDINGI (asosli)
    # reklama ogohlantirishlari ham yuvilib ketardi: bitta xato pozitiv butun
    # jazo tarixini tozalab yuborishi mumkin emas.
    last_id = (
        await session.execute(
            select(Warn.id)
            .where(
                Warn.group_id == chat_id,
                Warn.user_id == ctx.user_id,
                Warn.active.is_(True),
                Warn.reason.like("ad:%"),
            )
            .order_by(Warn.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    res = (
        await session.execute(update(Warn).where(Warn.id == last_id).values(active=False))
        if last_id is not None
        else None
    )
    await session.commit()
    await _log(
        session,
        chat_id,
        query.from_user.id,
        ctx.user_id,
        "ad_undo",
        _fp_reason("admin: false positive", ctx),
    )

    with contextlib.suppress(Exception):
        await query.message.edit_text(
            t("antiad_undone", lang, user=_mention(ctx.user_id, ctx.name)), reply_markup=None
        )
    await query.answer(
        t(
            "antiad_cb_undo_done",
            lang,
            n=(cast(CursorResult[Any], res).rowcount if res is not None else 0),
        ),
        show_alert=True,
    )


# ── Buyruqlar ────────────────────────────────────────────────────────────────


@router.message(Command("antiad"))
async def cmd_antiad(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    want = _parse_onoff(msg.text)
    group.antiad_enabled = (not group.antiad_enabled) if want is None else want
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)
    await msg.answer(t("antiad_on" if group.antiad_enabled else "antiad_off", lang))


@router.message(Command("antiadmode"))
async def cmd_antiadmode(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    act = parts[1].strip().lower() if len(parts) > 1 else ""
    if act not in engine.ACTIONS:
        await msg.answer(t("antiad_bad_mode", lang, modes=", ".join(engine.ACTIONS)))
        return
    group = await _ensure_group(session, msg)
    group.antiad_action = act
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)
    await msg.answer(t("antiad_mode_set", lang, mode=act))


@router.message(Command("antiadlevel"))
async def cmd_antiadlevel(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    raw = parts[1].strip() if len(parts) > 1 else ""
    if not raw.isdigit() or not (0 <= int(raw) <= 100):
        await msg.answer(t("antiad_bad_level", lang))
        return
    group = await _ensure_group(session, msg)
    group.antiad_threshold = int(raw)
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)
    await msg.answer(t("antiad_level_set", lang, level=int(raw)))


@router.message(Command("antiadgrace"))
async def cmd_antiadgrace(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    raw = parts[1].strip() if len(parts) > 1 else ""
    if not raw.isdigit() or not (0 <= int(raw) <= 300):
        await msg.answer(t("antiad_bad_grace", lang))
        return
    group = await _ensure_group(session, msg)
    group.antiad_grace_sec = int(raw)
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)
    await msg.answer(t("antiad_grace_set", lang, sec=int(raw)))


async def _add_sample(msg: Message, bot: Bot, session: AsyncSession, *, is_spam: bool) -> None:
    """Reply qilingan xabarni o'quv namunasi sifatida saqlaydi."""
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, actor = g
    target = msg.reply_to_message
    if target is None:
        await msg.answer(t("antiad_need_reply", lang))
        return
    text = (target.text or target.caption or "").strip()
    if len(text) < engine.MIN_TEXT_LEN:
        await msg.answer(t("antiad_sample_short", lang, min=engine.MIN_TEXT_LEN))
        return

    # ADMIN-NISHON HIMOYASI: /spam admin (yoki egа) xabariga ishlatilsa — rad etamiz.
    # Aks holda admin boshqa adminning xabarini jimgina o'chirib, unga warn yozib,
    # takrorlab mute/ban qilishi mumkin edi (moderation.py dagi barcha jazo
    # buyruqlari _target_ok bilan adminlarni himoyalaydi — bu yerda ham shunday).
    # admin_cache API xatosida fail-OPEN (True) → shubhada himoyalaymiz.
    if (
        is_spam
        and target.from_user is not None
        and await admin_cache.is_admin(bot, msg.chat.id, target.from_user.id)
    ):
        await msg.answer(t("antiad_target_admin", lang))
        return

    session.add(SpamSample(group_id=msg.chat.id, text=text[:1000], is_spam=is_spam, added_by=actor))
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)

    if is_spam:
        # Adminning /spam'i — bir vaqtning o'zida moderatsiya: o'chir + harakat.
        cfg = await antiad_cache.get(session, msg.chat.id)
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, target.message_id)
        if target.from_user is not None:
            await _apply_ad_action(
                target,
                bot,
                session,
                lang,
                cfg.action,
                "ad:admin",
                target.from_user.id,
                target.from_user.full_name,
            )
    await msg.answer(t("antiad_sample_spam" if is_spam else "antiad_sample_ham", lang))


@router.message(Command("spam"))
async def cmd_spam(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _add_sample(msg, bot, session, is_spam=True)


@router.message(Command("notspam"))
async def cmd_notspam(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _add_sample(msg, bot, session, is_spam=False)


@router.message(Command("antiadtest"))
async def cmd_antiadtest(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Quruq sinov — reply qilingan xabar necha ball olishini ko'rsatadi (hech nima qilmaydi)."""
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    target = msg.reply_to_message
    if target is None:
        await msg.answer(t("antiad_need_reply", lang))
        return
    text = target.text or target.caption or ""
    cfg = await antiad_cache.get(session, msg.chat.id)
    is_new = (
        await _is_new_member(session, msg.chat.id, target.from_user.id)
        if target.from_user
        else False
    )
    v = engine.evaluate(text, _meta(target, is_new=is_new), cfg.model)
    await msg.answer(
        t(
            "antiad_test",
            lang,
            score=v.score,
            threshold=cfg.threshold,
            verdict=t("antiad_is_ad" if v.score >= cfg.threshold else "antiad_is_clean", lang),
            reasons=", ".join(v.reasons) or "—",
        )
    )


@router.message(Command("antiadstats"))
async def cmd_antiadstats(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    rows = (
        await session.execute(
            select(SpamSample.is_spam, func.count())
            .where((SpamSample.group_id == msg.chat.id) | (SpamSample.group_id.is_(None)))
            .group_by(SpamSample.is_spam)
        )
    ).all()
    counts = {bool(k): v for k, v in rows}
    spam_n, ham_n = counts.get(True, 0), counts.get(False, 0)
    cfg = await antiad_cache.get(session, msg.chat.id)
    await reply_private(
        msg,
        t(
            "antiad_stats",
            lang,
            state=t("antiad_on_short" if cfg.enabled else "antiad_off_short", lang),
            level=cfg.threshold,
            mode=cfg.action,
            sec=cfg.grace,
            spam=spam_n,
            ham=ham_n,
            model=t(
                "antiad_model_on" if cfg.model else "antiad_model_off",
                lang,
                need_spam=engine.MIN_SPAM_SAMPLES,
                need_ham=engine.MIN_HAM_SAMPLES,
            ),
        ),
    )


# ── Kanal oq ro'yxati (antiad/link/lock istisnosi) ──────────────────────────────


async def _resolve_channel(msg: Message, bot: Bot) -> tuple[int, str | None] | None:
    """Reply qilingan kanal-post/forward YOKI @username/id argumentidan (id, title)."""
    if msg.reply_to_message is not None:
        cid = origin_channel_id(msg.reply_to_message)
        if cid is not None:
            rc = getattr(msg.reply_to_message, "sender_chat", None) or getattr(
                msg.reply_to_message, "forward_from_chat", None
            )
            return cid, (getattr(rc, "title", None) if rc else None)
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) > 1:
        raw = parts[1].strip()
        target: int | str = int(raw) if raw.lstrip("-").isdigit() else raw.lstrip("@")
        with contextlib.suppress(Exception):
            ch = await bot.get_chat(target)
            return ch.id, getattr(ch, "title", None)
    return None


@router.message(Command("allowchannel"))
async def cmd_allowchannel(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    res = await _resolve_channel(msg, bot)
    if res is None:
        await msg.answer(t("allowchannel_usage", lang))
        return
    cid, title = res
    await _ensure_group(session, msg)
    exists = (
        await session.execute(
            select(AllowedChannel).where(
                AllowedChannel.group_id == msg.chat.id, AllowedChannel.chat_id == cid
            )
        )
    ).scalar_one_or_none()
    if exists is None:
        session.add(AllowedChannel(group_id=msg.chat.id, chat_id=cid, title=title))
        await session.commit()
    allowed_channel_cache.invalidate(msg.chat.id)
    await msg.answer(t("allowchannel_done", lang, title=html.escape(title or str(cid))))


@router.message(Command("disallowchannel"))
async def cmd_disallowchannel(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    res = await _resolve_channel(msg, bot)
    if res is None:
        await msg.answer(t("allowchannel_usage", lang))
        return
    cid, _title = res
    await session.execute(
        delete(AllowedChannel).where(
            AllowedChannel.group_id == msg.chat.id, AllowedChannel.chat_id == cid
        )
    )
    await session.commit()
    allowed_channel_cache.invalidate(msg.chat.id)
    await msg.answer(t("allowchannel_removed", lang))


@router.message(Command("allowchannels"))
async def cmd_allowchannels(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    rows = (
        await session.execute(
            select(AllowedChannel.chat_id, AllowedChannel.title).where(
                AllowedChannel.group_id == msg.chat.id
            )
        )
    ).all()
    if not rows:
        await msg.answer(t("allowchannels_empty", lang))
        return
    lines = [t("allowchannels_title", lang)]
    for cid, title in rows:
        lines.append(f"• {html.escape(title or '')} (<code>{cid}</code>)")
    await msg.answer("\n".join(lines))
