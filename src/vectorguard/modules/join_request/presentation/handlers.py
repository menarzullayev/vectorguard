"""Guruhga kirish so'rovi (chat_join_request) — captcha oqimi.

Ikki yo'l:
- query: bot guruhda join so'rovlarni qayta ishlashga tayinlangan (Bot API 10.1) →
  `query_id` keladi → sendChatJoinRequestWebApp (10s ichida javob shart).
- dm: `query_id` yo'q (bot tayinlanmagan) → `user_chat_id` orqali 5 daqiqa ichida
  shaxsiy xabar + WebApp tugmasi. Ikkala yo'l ham bir xil /verify'dan o'tadi.
Captcha ko'rsatib bo'lmasa so'rov RAD ETILMAYDI — adminlarga qoldiriladi (queue).
"""

import logging
import secrets
import time
import urllib.parse
from datetime import UTC, datetime, timedelta

from aiogram import Bot, Router
from aiogram.enums import ButtonStyle
from aiogram.types import ChatJoinRequest, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import normalize_lang, t
from vectorguard.modules.antiraid.application.antiraid import antiraid
from vectorguard.modules.federation.presentation.enforce import enforce_check
from vectorguard.modules.verification.application.verification import (
    effective_timeout_min,
    new_nonce,
)
from vectorguard.modules.verification.infrastructure.verification import (
    decline_join,
    store_join_request,
    upsert_group,
)
from vectorguard.shared.domain.growth import add_to_group_url
from vectorguard.shared.domain.time import as_utc
from vectorguard.shared.infrastructure.core.metrics import join_flow_total, join_requests_total
from vectorguard.shared.infrastructure.db.models import Group

_CAPTCHA_MODES = ("slider", "button", "math")
# DM yo'lida query_id yo'q → Telegram webhook retry'ini so'rovning o'z sanasi bilan ajratamiz:
# retry'da `date` o'zgarmaydi, rad etilgandan keyingi YANGI so'rovda o'zgaradi.
_DM_SEEN_TTL = 3600.0
_dm_seen: dict[tuple[int, int, int], float] = {}


def _dm_duplicate(event: ChatJoinRequest) -> bool:
    now = time.monotonic()
    for k in [k for k, ts in _dm_seen.items() if now - ts > _DM_SEEN_TTL]:
        _dm_seen.pop(k, None)
    key = (event.chat.id, event.from_user.id, int(event.date.timestamp()))
    if key in _dm_seen:
        return True
    _dm_seen[key] = now
    return False


log = logging.getLogger(__name__)
router = Router(name="join_request")


def _challenge(mode: str) -> tuple[int | None, str | None]:
    """Math rejimida savol va javob SERVERDA yaratiladi; klientga faqat savol boradi."""
    if mode != "math":
        return None, None
    a, b = 2 + secrets.randbelow(8), 2 + secrets.randbelow(8)
    return a + b, f"{a}+{b}"


def _webapp_url(
    event: ChatJoinRequest,
    bot_id: int,
    nonce: str,
    mode: str,
    timeout_min: int,
    question: str | None,
    add_url: str | None = None,
) -> str:
    params: dict[str, object] = {
        "cid": event.chat.id,
        "bid": bot_id,
        "n": nonce,
        "verify_url": settings.verify_url,
        "mode": mode,
        "gn": event.chat.title or "",
        "to": timeout_min,
    }
    if question is not None:
        params["q"] = question
    if add_url:
        params["add"] = add_url  # G4: muvaffaqiyat ekranidagi "guruhimga qo'shish"
    return settings.webapp_url + "?" + urllib.parse.urlencode(params)


async def _store_declined(
    session: AsyncSession, event: ChatJoinRequest, bot_id: int, reason: str
) -> None:
    user = event.from_user
    try:
        await store_join_request(
            session,
            group_id=event.chat.id,
            bot_id=bot_id,
            user_id=user.id,
            username=user.username,
            full_name=f"{user.first_name} {user.last_name or ''}".strip(),
            query_id=event.query_id,
            nonce=new_nonce(),
            source="query" if event.query_id else "dm",
            status="declined",
            decline_reason=reason,
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()


async def _alert_owner_guard_missing(bot: Bot, session: AsyncSession, group: Group) -> None:
    """Bot join so'rovlarga tayinlanmagan → egaga (guard_alert_hours'da bir marta) xabar."""
    if not group.owner_user_id:
        return
    now = datetime.now(UTC)
    last = as_utc(group.guard_alert_at)
    if last is not None and now - last < timedelta(hours=settings.guard_alert_hours):
        return
    group.guard_alert_at = now
    await session.commit()
    me = await bot.me()
    try:
        await bot.send_message(
            group.owner_user_id,
            t("guard_missing_owner", group.language, title=group.title, bot=me.username),
        )
        join_flow_total.labels(stage="guard_alert").inc()
    except Exception as e:
        log.info("guard alert DM failed owner=%s group=%s: %s", group.owner_user_id, group.id, e)


async def _send_dm_captcha(
    bot: Bot, event: ChatJoinRequest, url: str, timeout_min: int, lang: str
) -> bool:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_join_verify", lang),
                    web_app=WebAppInfo(url=url),
                    style=ButtonStyle.SUCCESS,
                )
            ]
        ]
    )
    try:
        await bot.send_message(
            event.user_chat_id,
            t("join_dm_captcha", lang, title=event.chat.title or "", min=timeout_min),
            reply_markup=kb,
        )
        return True
    except Exception as e:
        log.info("DM captcha failed user=%s group=%s: %s", event.from_user.id, event.chat.id, e)
        return False


async def _queue(session: AsyncSession, req_id: int) -> None:
    from vectorguard.shared.infrastructure.db.models import JoinRequest

    req = await session.get(JoinRequest, req_id)
    if req is not None and req.status == "pending":
        req.status = "queued"
        req.resolved_at = datetime.now(UTC)
        await session.commit()
    join_flow_total.labels(stage="queued").inc()


async def _handoff_to_group_captcha(
    bot: Bot, session: AsyncSession, group: Group, event: ChatJoinRequest, req_id: int
) -> None:
    """DM yetmadi (bot foydalanuvchiga birinchi bo'lib yoza olmaydi): so'rovni tasdiqlab,
    a'zoni mute holda guruh ichidagi captcha'ga o'tkazamiz. Admin kerak emas, himoya saqlanadi.
    Tasdiqlab bo'lmasa (huquq yo'q) — adminlarga qoldiriladi (queued)."""
    from vectorguard.modules.open_captcha.presentation.handlers import start_challenge
    from vectorguard.modules.verification.infrastructure.verification import approve_join
    from vectorguard.shared.infrastructure.db.models import JoinRequest

    req = await session.get(JoinRequest, req_id)
    if req is None:
        return
    # Avval DM so'rovini yopamiz: chat_member update kelganda u "pending" bo'lmasin.
    req.status = "handoff"
    req.resolved_at = datetime.now(UTC)
    await session.commit()
    if not await approve_join(bot.id, event.chat.id, event.from_user.id):
        req.status = "pending"
        req.resolved_at = None
        await session.commit()
        await _queue(session, req_id)
        return
    join_flow_total.labels(stage="handoff").inc()
    await start_challenge(bot, session, group, event.from_user)


@router.chat_join_request()
async def handle_join_request(event: ChatJoinRequest, bot: Bot, session: AsyncSession) -> None:
    query_id = event.query_id
    bot_id = bot.id
    user = event.from_user

    # Antiraid faol bo'lsa — yangi so'rovlarni avtomatik rad etamiz (raid to'lqinini to'xtatish).
    if antiraid.is_active(event.chat.id):
        await decline_join(bot_id, event.chat.id, user.id)
        await _store_declined(session, event, bot_id, "antiraid")
        join_requests_total.labels(result="declined").inc()
        log.info("antiraid active → decline user=%s group=%s", user.id, event.chat.id)
        return

    # Federatsiya bani (fban) — chat fed'i yoki obunalarida banlangan bo'lsa rad etamiz. W6.
    banned = await enforce_check(session, event.chat.id, user.id)
    if banned is not None:
        await decline_join(bot_id, event.chat.id, user.id)
        await _store_declined(session, event, bot_id, "fedban")
        join_requests_total.labels(result="declined").inc()
        log.info("fedban decline user=%s fed=%s", user.id, banned[0])
        return

    group = await upsert_group(session, chat_id=event.chat.id, title=event.chat.title or "")

    if not query_id and _dm_duplicate(event):
        log.info(
            "duplicate DM join_request (Telegram retry) user=%s group=%s", user.id, event.chat.id
        )
        return

    # Captcha turi — DEFAULT `math` (server-авторитет): `slider`/`button` challenge'ni
    # server tomonda tekshirmaydi (klient yolg'on gapira oladi).
    mode = group.captcha_mode if group.captcha_mode in _CAPTCHA_MODES else "math"
    challenge_answer, question = _challenge(mode)
    timeout_min = effective_timeout_min(group)
    nonce = new_nonce()

    try:
        req = await store_join_request(
            session,
            group_id=event.chat.id,
            bot_id=bot_id,
            user_id=user.id,
            username=user.username,
            full_name=f"{user.first_name} {user.last_name or ''}".strip(),
            query_id=query_id,
            nonce=nonce,
            challenge_answer=challenge_answer,
            source="query" if query_id else "dm",
        )
        await session.commit()
    except IntegrityError:
        # Telegram bir xil update'ni qayta yubordi (retry) — query_id/nonce unique
        # cheklovga urildi. Birinchi urinishda challenge allaqachon yuborilgan → toza chiqamiz.
        await session.rollback()
        log.info("duplicate join_request (Telegram retry) query_id=%s user=%s", query_id, user.id)
        return

    # Raid aniqlash: auto yoqilgan bo'lsa va oynada juda ko'p join bo'lsa → antiraid'ni yoqamiz
    if antiraid.record_join(event.chat.id) and group.antiraid_auto:
        antiraid.activate(event.chat.id)
        log.warning("AUTO antiraid activated group=%s", event.chat.id)

    me = await bot.me()
    add_url = add_to_group_url(me.username, "verify") if me.username else None
    url = _webapp_url(event, bot_id, nonce, mode, timeout_min, question, add_url)
    join_requests_total.labels(result="pending").inc()

    if query_id:
        try:
            await event.send_webapp(web_app_url=url)
            return
        except Exception:
            log.exception("send_webapp failed user=%s bot=%s → queue", user.id, bot_id)
        # WebApp ko'rsatilmadi: javobsiz qolsa Telegram 10s'da default approve qiladi
        # (captcha'siz kirish). Rad etish o'rniga — qarorni adminlarga qoldiramiz.
        try:
            await bot.answer_chat_join_request_query(
                chat_join_request_query_id=query_id, result="queue"
            )
        except Exception:
            log.exception("answer queue failed user=%s bot=%s", user.id, bot_id)
        await _queue(session, req.id)
        return

    # DM fallback: bot bu guruhda join so'rovlarga tayinlanmagan.
    await _alert_owner_guard_missing(bot, session, group)
    lang = normalize_lang(user.language_code)
    if await _send_dm_captcha(bot, event, url, timeout_min, lang):
        join_flow_total.labels(stage="dm_sent").inc()
        return
    join_flow_total.labels(stage="dm_failed").inc()
    await _handoff_to_group_captcha(bot, session, group, event, req.id)
