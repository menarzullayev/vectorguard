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
import logging
import time
from datetime import UTC, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.antiflood import admin_cache
from vectorguard.bot.handlers.moderation import (
    _apply_warn,
    _ensure_group,
    _guard,
    _lang,
    _log,
    _mention,
    _parse_onoff,
)
from vectorguard.db import async_session_factory
from vectorguard.db.models import Group, JoinRequest, SpamSample
from vectorguard.i18n import t
from vectorguard.services import antiad as engine
from vectorguard.services.approval import approved_cache
from vectorguard.services.tiers import as_utc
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
        self, enabled: bool, action: str, threshold: int, grace: int,
        model: engine.AdModel | None,
    ) -> None:
        self.enabled = enabled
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
            return False        # foydalanuvchi o'chirgan
        if "REACTION_EMPTY" in d or "REACTION_INVALID" in d:
            return True         # xabar bor (faqat reaksiya rad etildi)
        log.warning("antiad probe kutilmagan javob: %s", e)
        return None
    except Exception as e:  # noqa: BLE001 — tarmoq va b.
        log.warning("antiad probe xato: %s", e)
        return None
    return True                 # ok:true → xabar bor


async def _apply_ad_action(
    msg: Message, bot: Bot, session: AsyncSession, lang: str, action: str, reason: str
) -> None:
    """Xabar ALLAQACHON o'chirilgan; bu — a'zoga nisbatan harakat."""
    if msg.from_user is None:
        return
    uid, name = msg.from_user.id, msg.from_user.full_name
    if action == "warn":
        await _apply_warn(msg, bot, session, lang, 0, uid, name, reason, quiet=True)
    elif action == "mute":
        if await restrict_member(bot.id, msg.chat.id, uid, can_send=False):
            await _log(session, msg.chat.id, 0, uid, "ad_mute", reason)
    elif action == "ban":
        if await ban_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "ad_ban", reason)
    elif action == "kick":
        if await kick_member(bot.id, msg.chat.id, uid):
            await _log(session, msg.chat.id, 0, uid, "ad_kick", reason)
    else:  # delete
        await _log(session, msg.chat.id, 0, uid, "ad_del", reason)


async def _grace_task(
    msg: Message, bot: Bot, warn_msg: Message, lang: str,
    action: str, grace: int, reason: str,
) -> None:
    """Muhlatdan keyin: o'zi o'chirgan bo'lsa kechiramiz, aks holda o'chirib jazolaymiz."""
    key = (msg.chat.id, msg.message_id)
    try:
        await asyncio.sleep(grace)
        exists = await _message_exists(bot, msg.chat.id, msg.message_id)

        if exists is False:
            # Foydalanuvchi o'zi o'chirdi — jazo YO'Q (aynan shu maqsad).
            with contextlib.suppress(Exception):
                await warn_msg.edit_text(t("antiad_forgiven", lang))
            await asyncio.sleep(_FORGIVEN_TTL)
            with contextlib.suppress(Exception):
                await warn_msg.delete()
            async with async_session_factory() as session:
                if msg.from_user is not None:
                    await _log(
                        session, msg.chat.id, 0, msg.from_user.id, "ad_selfdel", reason
                    )
            return

        if exists is None:
            # Aniqlab bo'lmadi → FAIL-SAFE: jazolamaymiz, ogohlantirishni olib tashlaymiz.
            with contextlib.suppress(Exception):
                await warn_msg.delete()
            return

        # Hali turibdi → o'chiramiz + harakat.
        # Per-foydalanuvchi qulf: spam portlashida (bir necha reklama ketma-ket)
        # _apply_warn ning "sana → limitni tekshir → eskalatsiya" ketma-ketligi
        # bir vaqtda bajarilib, takroriy ban/mute yuborardi.
        uid = msg.from_user.id if msg.from_user else 0
        async with _user_lock(msg.chat.id, uid):
            with contextlib.suppress(Exception):
                await bot.delete_message(msg.chat.id, msg.message_id)
            async with async_session_factory() as session:
                await _apply_ad_action(msg, bot, session, lang, action, reason)
        with contextlib.suppress(Exception):
            await warn_msg.edit_text(
                t(
                    "antiad_enforced", lang,
                    user=_mention(
                        msg.from_user.id if msg.from_user else 0,
                        msg.from_user.full_name if msg.from_user else "?",
                    ),
                )
            )
    except asyncio.CancelledError:  # shutdown
        raise
    except Exception:  # noqa: BLE001
        log.exception("antiad grace task xatosi")
    finally:
        _pending.discard(key)


# ── Skaner ───────────────────────────────────────────────────────────────────

@router.message(F.chat.type.in_(_GROUP), ~F.text.startswith("/"))
async def antiad_scan(msg: Message, bot: Bot, session: AsyncSession) -> None:
    text = msg.text or msg.caption or ""

    # Caption-buyruqlarni keyingi routerlarga o'tkazamiz (filters.scan bilan bir xil naqsh).
    ents = list(msg.entities or []) + list(msg.caption_entities or [])
    if text.startswith("/") or any(e.type == "bot_command" and e.offset == 0 for e in ents):
        raise SkipHandler

    cfg = await antiad_cache.get(session, msg.chat.id)
    if not cfg.enabled or msg.from_user is None or len(text) < engine.MIN_TEXT_LEN:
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
        await _apply_ad_action(msg, bot, session, lang, cfg.action, reason)
        with contextlib.suppress(Exception):
            await bot.send_message(
                msg.chat.id, t("antiad_enforced", lang, user=_mention(uid, name))
            )
        return

    key = (msg.chat.id, msg.message_id)
    if key in _pending:
        raise SkipHandler  # allaqachon kutilmoqda (bu xabar qayta kelmasligi kerak)
    _pending.add(key)

    try:
        warn_msg = await msg.reply(
            t("antiad_warning", lang, user=_mention(uid, name), sec=cfg.grace)
        )
    except Exception as e:  # noqa: BLE001
        # Ogohlantirish yubora olmadik (bot yozish huquqisiz / flood-wait / topic yopiq).
        # Reklamani JIMGINA o'tkazib yubormaymiz: xabarni o'chirib, harakatni qo'llaymiz
        # (grace'ning ma'nosi yo'q — foydalanuvchi ogohlantirishni ko'rmadi, shuning
        # uchun eng yumshoq yo'l: o'chirish, lekin harakat cfg bo'yicha).
        log.warning("antiad: ogohlantirish yuborilmadi (%s) → darhol enforce", e)
        _pending.discard(key)
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        await _apply_ad_action(msg, bot, session, lang, cfg.action, reason)
        return

    task = asyncio.create_task(
        _grace_task(msg, bot, warn_msg, lang, cfg.action, cfg.grace, reason)
    )
    # Referens SAQLANADI — aks holda GC ishlayotgan vazifani yo'q qilishi mumkin
    # (asyncio'ning ma'lum tuzog'i) va shutdown'da bekor qila olmaymiz.
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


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


async def _add_sample(
    msg: Message, bot: Bot, session: AsyncSession, *, is_spam: bool
) -> None:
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

    session.add(
        SpamSample(
            group_id=msg.chat.id, text=text[:1000], is_spam=is_spam, added_by=actor
        )
    )
    await session.commit()
    antiad_cache.invalidate(msg.chat.id)

    if is_spam:
        # Adminning /spam'i — bir vaqtning o'zida moderatsiya: o'chir + harakat.
        cfg = await antiad_cache.get(session, msg.chat.id)
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, target.message_id)
        if target.from_user is not None:
            await _apply_ad_action(target, bot, session, lang, cfg.action, "ad:admin")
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
            "antiad_test", lang,
            score=v.score, threshold=cfg.threshold,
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
    await msg.answer(
        t(
            "antiad_stats", lang,
            state=t("antiad_on_short" if cfg.enabled else "antiad_off_short", lang),
            level=cfg.threshold, mode=cfg.action, sec=cfg.grace,
            spam=spam_n, ham=ham_n,
            model=t("antiad_model_on" if cfg.model else "antiad_model_off", lang,
                    need_spam=engine.MIN_SPAM_SAMPLES, need_ham=engine.MIN_HAM_SAMPLES),
        )
    )
