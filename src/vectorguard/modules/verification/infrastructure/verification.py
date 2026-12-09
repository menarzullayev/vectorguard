"""Tasdiqlash o'qish/yozish va Telegram chaqiruvlari (guruh, join so'rov, ModLog, kesh)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.shared.infrastructure.core.cache import rate_limiter
from vectorguard.shared.infrastructure.core.registry import get_bot
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest, ModLog

log = logging.getLogger(__name__)


async def rate_limit_ok(user_id: int) -> bool:
    """True — ruxsat. In-memory yoki Redis (REDIS_URL bo'lsa) orqali."""

    return await rate_limiter.hit(str(user_id))


async def send_webapp_to_join_requester(bot_id: int, query_id: str, webapp_url: str) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        log.error("send_webapp: unknown bot_id=%s", bot_id)
        return False
    try:
        return await bot.send_chat_join_request_web_app(
            chat_join_request_query_id=query_id,
            web_app_url=webapp_url,
        )
    except TelegramAPIError as e:
        # transient (retry tugagan) / circuit-open / forbidden — bir qatorli (traceback yo'q)
        log.warning("sendChatJoinRequestWebApp failed bot=%s: %s", bot_id, e.__class__.__name__)
        return False
    except Exception:
        log.exception("sendChatJoinRequestWebApp failed bot=%s", bot_id)
        return False


async def approve_join(bot_id: int, chat_id: int, user_id: int) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        log.error("approve: unknown bot_id=%s", bot_id)
        return False
    try:
        return await bot.approve_chat_join_request(chat_id=chat_id, user_id=user_id)
    except TelegramBadRequest as e:
        # Foydalanuvchi allaqachon ichkarida / so'rov boshqa admin tomonidan hal qilingan
        # → maqsadga erishilgan, xato emas.
        if "USER_ALREADY_PARTICIPANT" in str(e) or "HIDE_REQUESTER_MISSING" in str(e):
            log.info("approve: already resolved (%s) user=%s", e.message, user_id)
            return True
        log.warning("approveChatJoinRequest failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("approve failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("approveChatJoinRequest failed bot=%s user=%s", bot_id, user_id)
        return False


async def decline_join(bot_id: int, chat_id: int, user_id: int) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        return await bot.decline_chat_join_request(chat_id=chat_id, user_id=user_id)
    except TelegramBadRequest as e:
        # So'rov allaqachon yo'q (boshqa admin/timeout) → xato emas.
        if "HIDE_REQUESTER_MISSING" in str(e) or "USER_ALREADY_PARTICIPANT" in str(e):
            log.info("decline: already resolved (%s) user=%s", e.message, user_id)
            return True
        log.warning("declineChatJoinRequest failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("decline failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("declineChatJoinRequest failed bot=%s user=%s", bot_id, user_id)
        return False


async def unpin_all(bot_id: int, chat_id: int) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.unpin_all_chat_messages(chat_id=chat_id)
        return True
    except Exception:
        log.warning("unpin_all failed bot=%s chat=%s", bot_id, chat_id)
        return False


async def send_message(bot_id: int, chat_id: int, text: str) -> None:
    bot = get_bot(bot_id)
    if bot is None:
        return
    try:
        await bot.send_message(chat_id=chat_id, text=text)
    except TelegramAPIError as e:
        log.warning("send_message failed bot=%s chat=%s: %s", bot_id, chat_id, e.__class__.__name__)
    except Exception:
        log.exception("send_message failed bot=%s chat=%s", bot_id, chat_id)


async def upsert_group(session: AsyncSession, chat_id: int, title: str) -> Group:
    group = await session.get(Group, chat_id)
    if group is not None:
        group.title = title
        await session.flush()
        return group

    # Yangi guruh. Bot guruhga qo'shilganda kutayotgan join request'lar birdan keladi →
    # bir nechta handler task bir vaqtda get()==None ko'rib parallel INSERT qiladi →
    # groups.id PK to'qnashuvi. SAVEPOINT ichida urinamiz; to'qnashsa boshqa task
    # allaqachon qo'shgan → o'shani o'qib olamiz. Dialekt-agnostik (SQLite/Postgres/MySQL).
    try:
        async with session.begin_nested():
            group = Group(id=chat_id, title=title)
            session.add(group)
            await session.flush()
        return group
    except IntegrityError:
        group = await session.get(Group, chat_id)
        if group is None:
            raise  # PK'dan boshqa (kutilmagan) sabab — yuqoriga uzatamiz
        group.title = title
        await session.flush()
        return group


async def store_join_request(
    session: AsyncSession,
    group_id: int,
    bot_id: int,
    user_id: int,
    username: str | None,
    full_name: str,
    query_id: str | None,
    nonce: str,
    challenge_answer: int | None = None,
    source: str = "query",
    status: str = "pending",
    decline_reason: str | None = None,
) -> JoinRequest:
    req = JoinRequest(
        group_id=group_id,
        bot_id=bot_id,
        user_id=user_id,
        username=username,
        full_name=full_name,
        query_id=query_id,
        source=source,
        nonce=nonce,
        challenge_answer=challenge_answer,
        status=status,
        decline_reason=decline_reason,
    )
    if status != "pending":
        req.resolved_at = datetime.now(UTC)
    session.add(req)
    await session.flush()
    return req


async def mark_opened(session: AsyncSession, nonce: str, user_id: int) -> bool:
    """WebApp ochildi — birinchi marta ochilgan vaqtni yozadi. True = yangi yozildi."""
    req = await get_pending_by_nonce(session, nonce)
    if req is None or req.user_id != user_id or req.opened_at is not None:
        return False
    req.opened_at = datetime.now(UTC)
    await session.flush()
    return True


async def purge_old_modlogs(session: AsyncSession, days: int) -> int:
    """`days` kundan eski mod_logs yozuvlarini o'chiradi. days<=0 → hech narsa."""
    if days <= 0:
        return 0
    from sqlalchemy import delete

    cutoff = datetime.now(UTC) - timedelta(days=days)
    res = await session.execute(delete(ModLog).where(ModLog.created_at < cutoff))
    await session.commit()
    return int(getattr(res, "rowcount", 0) or 0)


async def get_pending_by_nonce(session: AsyncSession, nonce: str) -> JoinRequest | None:
    result = await session.execute(
        select(JoinRequest).where(
            JoinRequest.nonce == nonce,
            JoinRequest.status == "pending",
        )
    )
    return result.scalar_one_or_none()


async def get_pending_by_user(
    session: AsyncSession, group_id: int, user_id: int
) -> JoinRequest | None:
    """Eng so'nggi pending join request (user+group bo'yicha) — restrict uchun."""
    result = await session.execute(
        select(JoinRequest)
        .where(
            JoinRequest.group_id == group_id,
            JoinRequest.user_id == user_id,
            JoinRequest.status == "pending",
        )
        .order_by(JoinRequest.id.desc())
    )
    return result.scalars().first()


async def resolve_request(
    session: AsyncSession,
    req: JoinRequest,
    status: str,
    slide_ms: int | None = None,
) -> None:
    req.status = status
    req.resolved_at = datetime.now(UTC)
    if slide_ms is not None:
        req.slide_ms = slide_ms
    await session.flush()
