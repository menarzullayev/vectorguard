"""POST /verify — WebApp slayderdan keyin chaqiriladi.

Xavfsizlik qatlamlari:
  1. bot_id → tanish token (HMAC aynan shu bot bilan)
  2. Telegram initData HMAC imzosi
  3. slide_ms anti-cheat (juda tez = bot)
  4. user_id bo'yicha rate-limit
  5. bir martalik nonce (qayta ishlatib bo'lmaydi)
"""

import asyncio
import contextlib
import json
import logging
import urllib.parse
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from vectorguard.config import settings
from vectorguard.core.metrics import join_requests_total, slide_ms, verify_total
from vectorguard.core.registry import get_bot
from vectorguard.db import Group, async_session_factory
from vectorguard.services import activity
from vectorguard.services.federation import enforce_check
from vectorguard.services.growth import branding_enabled, branding_html
from vectorguard.services.verification import (
    approve_join,
    decline_join,
    get_pending_by_nonce,
    rate_limit_ok,
    resolve_request,
    restrict_member,
    send_welcome,
    validate_init_data,
)

log = logging.getLogger(__name__)
router = APIRouter()

# cleanwelcome: guruh → oxirgi welcome message_id (yangi kelganda eskisi o'chiriladi).
_last_welcome: dict[int, int] = {}
# Per-guruh lock — bir vaqtda kelgan join'lar (raid) welcome'ni orphan qilmasligi uchun.
_welcome_locks: dict[int, asyncio.Lock] = {}


def _welcome_lock(chat_id: int) -> asyncio.Lock:
    lock = _welcome_locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _welcome_locks[chat_id] = lock
    return lock


_unmute_tasks: set[asyncio.Task[None]] = set()


async def _delayed_unmute(bot_id: int, chat_id: int, user_id: int) -> None:
    """2s keyin yana unmute — kechikkan chat_member restrict update'ni bekor qiladi."""
    await asyncio.sleep(2)
    await restrict_member(bot_id, chat_id, user_id, can_send=True)


class VerifyRequest(BaseModel):
    init_data: str
    chat_id: int
    bot_id: int
    nonce: str
    slide_ms: int
    # Math rejimi: foydalanuvchi tanlagan javob. Server DB'dagi challenge_answer bilan
    # solishtiradi (klient to'g'riligini o'zi hal qila olmaydi).
    answer: int | None = None


class OpenedRequest(BaseModel):
    init_data: str
    bot_id: int
    nonce: str


def _token_for(bot_id: int) -> str:
    """bot_id → token. Statik botlar config'dan; klon (managed) botlar registry'dan."""
    bot_token = settings.token_by_bot_id.get(bot_id)
    if bot_token is None:
        clone = get_bot(bot_id)  # runtime-provisioning klon botlari
        bot_token = clone.token if clone is not None else None
    if bot_token is None:
        raise HTTPException(status_code=400, detail="Unknown bot_id")
    return bot_token


def _init_user_id(init_data: str) -> int | None:
    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    try:
        uid = json.loads(params.get("user", "{}")).get("id")
    except ValueError, AttributeError:
        return None
    return uid if isinstance(uid, int) else None


async def deliver_welcome(
    bot_id: int, chat_id: int, user: dict[str, Any], group: Group | None
) -> None:
    """Tasdiqlangan a'zoga welcome (fillings, media, clean_welcome, brending) + member tag."""
    if group and (group.welcome_message or group.welcome_media_id):
        from vectorguard.services.fillings import apply_fillings, build_context, has_greeting
        from vectorguard.shared.emoji import ce

        raw = group.welcome_message or ""
        count = None
        if raw and ("{count}" in raw.lower() or "{membercount}" in raw.lower()):
            b = get_bot(bot_id)
            if b is not None:
                try:
                    count = await b.get_chat_member_count(chat_id)
                except Exception:
                    count = None
        ctx = build_context(
            first=user.get("first_name", ""),
            last=user.get("last_name"),
            username=user.get("username"),
            user_id=user["id"],
            chat_title=group.title or "",
            count=count,
        )
        caption = apply_fillings(raw, ctx) if raw else ""
        if not has_greeting(raw):  # salomlashuv fillingi yo'q → avtomatik prefiks
            prefix = f"{ce('party')} {ctx['mention']}"
            caption = f"{prefix}, {caption}" if caption else prefix
        if branding_enabled(group):  # G4-2 viral yozuv (Premium o'chira oladi)
            wb = get_bot(bot_id)
            with contextlib.suppress(Exception):
                me = await wb.me() if wb is not None else None
                if me is not None and me.username:
                    caption += branding_html(
                        group.language or user.get("language_code"),
                        me.username,
                        "welcome",
                    )

        media_id = group.welcome_media_id
        media_type = group.welcome_media_type

        async def _send() -> object | None:
            return await send_welcome(
                bot_id,
                chat_id,
                caption,
                media_id=media_id,
                media_type=media_type,
            )

        if group.clean_welcome:
            # Per-guruh lock ostida: yangini yubor+saqla, so'ng eskisini o'chir (race-safe).
            async with _welcome_lock(chat_id):
                prev = _last_welcome.get(chat_id)
                sent = await _send()
                mid = getattr(sent, "message_id", None)
                if mid is not None:
                    _last_welcome[chat_id] = mid
                if prev is not None:
                    bprev = get_bot(bot_id)
                    if bprev is not None:
                        with contextlib.suppress(Exception):
                            await bprev.delete_message(chat_id, prev)
        else:
            await _send()

    # 8b. B2 - tasdiqlangan a'zoga Member Tag (huquq/limit buzilsa jimgina o'tadi)
    if group and group.verified_tag:
        from vectorguard.services.member_tags import tag_member

        await tag_member(bot_id, chat_id, user["id"], group.verified_tag)


@router.post("/verify/opened")
async def verify_opened(body: OpenedRequest) -> dict[str, bool]:
    """WebApp ochildi (instrumentation): "ochmadi" va "ochib tashlab ketdi"ni ajratadi."""
    from vectorguard.core.cache import rate_limiter
    from vectorguard.core.metrics import join_flow_total
    from vectorguard.services.verification import mark_opened

    if not validate_init_data(body.init_data, bot_token=_token_for(body.bot_id)):
        raise HTTPException(status_code=401, detail="Invalid initData")
    user_id = _init_user_id(body.init_data)
    if user_id is None:
        raise HTTPException(status_code=400, detail="No user in initData")
    if not await rate_limiter.hit(f"opened:{user_id}"):
        raise HTTPException(status_code=429, detail="Rate limited")
    async with async_session_factory() as session:
        req = await get_pending_by_nonce(session, body.nonce)
        req_group = req.group_id if req is not None and req.user_id == user_id else 0
        fresh = await mark_opened(session, body.nonce, user_id)
        await session.commit()
    if fresh:
        join_flow_total.labels(stage="opened").inc()
    await activity.record(user_id, "webapp", req_group)
    return {"ok": True}


@router.post("/verify")
async def verify(body: VerifyRequest) -> dict[str, bool]:
    # 1. bot_id → token.
    bot_token = _token_for(body.bot_id)

    # 2. HMAC imzo (aynan shu bot tokeni bilan)
    if not validate_init_data(body.init_data, bot_token=bot_token):
        raise HTTPException(status_code=401, detail="Invalid initData")

    # 3. Anti-cheat: juda tez slayder = bot
    if body.slide_ms < settings.min_slide_ms:
        log.warning("Bot suspected: slide_ms=%s < %s", body.slide_ms, settings.min_slide_ms)
        verify_total.labels(result="too_fast").inc()
        raise HTTPException(status_code=429, detail="Too fast")

    # initData'dan user
    params = dict(urllib.parse.parse_qsl(body.init_data, keep_blank_values=True))
    user_data = json.loads(params.get("user", "{}"))
    user_id: int | None = user_data.get("id")
    if not user_id:
        raise HTTPException(status_code=400, detail="No user in initData")

    # 4. Rate-limit (in-memory yoki Redis)
    if not await rate_limit_ok(user_id):
        verify_total.labels(result="rate_limited").inc()
        raise HTTPException(status_code=429, detail="Rate limited")

    async with async_session_factory() as session:
        # 5. Bir martalik nonce — pending so'rovni topadi
        req = await get_pending_by_nonce(session, nonce=body.nonce)
        if req is None:
            verify_total.labels(result="not_found").inc()
            raise HTTPException(status_code=404, detail="Request not found or already used")

        # nonce DB'dagi so'rov bilan mos kelishini qo'shimcha tekshirish
        if req.user_id != user_id or req.bot_id != body.bot_id or req.group_id != body.chat_id:
            log.warning("Nonce mismatch: nonce=%s user=%s bot=%s", body.nonce, user_id, body.bot_id)
            raise HTTPException(status_code=403, detail="Nonce mismatch")

        # Server-авторитет challenge (math): javob serverда yaratilgan va DB'da saqlangan.
        # Yuborilgan javob mos kelmasa — rad. Bu "klient slide_ms yuborib o'tib ketish"
        # teshigini yopadi (challenge saqlangan bo'lsa, uni yechish MAJBURIY).
        if req.challenge_answer is not None and body.answer != req.challenge_answer:
            log.info("Wrong challenge answer: user=%s group=%s", user_id, body.chat_id)
            verify_total.labels(result="wrong_answer").inc()
            raise HTTPException(status_code=403, detail="Wrong answer")

        # 5b. Fedban re-check (TOCTOU) — pending (slider) oynasida fban qilingan bo'lishi
        # mumkin. Async on_chat_member net'iga tayanmasdan shu yerda rad etamiz. W6.
        if await enforce_check(session, body.chat_id, user_id) is not None:
            await resolve_request(session, req, status="declined", slide_ms=body.slide_ms)
            await session.commit()
            await decline_join(body.bot_id, body.chat_id, user_id)
            verify_total.labels(result="fedban").inc()
            raise HTTPException(status_code=403, detail="Federation banned")

        # 6. Avval DB'da 'approved' qilib COMMIT — chat_member handler restrict
        # qilishidan oldin (race condition oldini oladi: u DB approved ko'rib skip qiladi).
        await resolve_request(session, req, status="approved", slide_ms=body.slide_ms)
        await session.commit()

        # 7. Guruhga qabul — aynan so'rovni qabul qilgan bot orqali.
        # (Telegram query 10s'da default approve qilgan bo'lishi mumkin → USER_ALREADY = OK.)
        ok = await approve_join(bot_id=body.bot_id, chat_id=body.chat_id, user_id=user_id)
        if not ok:
            raise HTTPException(status_code=502, detail="Telegram API error")

        # 7b. Kirgan zahoti restrict qilingan edi (mute) → endi to'liq huquq ochamiz.
        # Race'ga qarshi kafolat: 2s keyin yana bir marta unmute (kechikkan chat_member
        # restrict update'ni ham bekor qiladi).
        await restrict_member(body.bot_id, body.chat_id, user_id, can_send=True)
        task = asyncio.create_task(_delayed_unmute(body.bot_id, body.chat_id, user_id))
        _unmute_tasks.add(task)  # keep a strong reference until the task finishes
        task.add_done_callback(_unmute_tasks.discard)

        # 8. Welcome (matn yoki media — agar sozlangan bo'lsa) — W5 fillings bilan
        group: Group | None = await session.get(Group, body.chat_id)
        await deliver_welcome(body.bot_id, body.chat_id, {**user_data, "id": user_id}, group)

        await session.commit()

    await activity.record(user_id, "verified", body.chat_id)
    # Metrikalar: muvaffaqiyatli verify + slayder vaqti + approved join
    verify_total.labels(result="success").inc()
    slide_ms.observe(body.slide_ms)
    join_requests_total.labels(result="approved").inc()

    log.info(
        "Approved: user=%s group=%s bot=%s slide_ms=%s",
        user_id,
        body.chat_id,
        body.bot_id,
        body.slide_ms,
    )
    return {"ok": True}
