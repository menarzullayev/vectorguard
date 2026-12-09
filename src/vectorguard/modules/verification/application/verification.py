"""Core verification logic: HMAC, nonce, rate-limit, approve/decline, timeout sweep.

Telegram API chaqiruvlari aiogram native metodlari orqali (registry'dagi Bot obyektlari).
"""

import contextlib
import hashlib
import hmac
import logging
import secrets
import urllib.parse
from datetime import UTC, datetime, timedelta

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.core.registry import get_bot
from vectorguard.db.models import Group, JoinRequest

log = logging.getLogger(__name__)


# ── HMAC (Telegram initData validation) ──────────────────────────────────────


def validate_init_data(init_data: str, bot_token: str | None = None) -> bool:
    """Verify Telegram WebApp initData signature.

    bot_token berilsa aynan shu bilan, aks holda barcha sozlangan tokenlar bo'yicha.
    """
    params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    received_hash = params.pop("hash", "")
    if not received_hash:
        return False

    check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))

    tokens = [bot_token] if bot_token else settings.bot_tokens
    matched = False
    for token in tokens:
        secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, received_hash):
            matched = True
            break
    if not matched:
        return False

    # auth_date yangiligi (replay himoyasi). HMAC o'tgandan keyin tekshiramiz, shunda
    # imzosi buzuq initData "eski" emas, "yaroqsiz" deb rad etiladi. 0 = o'chiq.
    max_age = settings.init_data_max_age_sec
    if max_age > 0:
        try:
            auth_date = int(params.get("auth_date", "0"))
        except TypeError, ValueError:
            return False
        if auth_date <= 0 or datetime.now(UTC).timestamp() - auth_date > max_age:
            return False
    return True


def new_nonce() -> str:
    """Bir martalik, taxmin qilib bo'lmaydigan token (43 belgi)."""
    return secrets.token_urlsafe(32)


# ── Rate limiting — Redis-ready abstraksiya (core/cache) ──────────────────────


async def rate_limit_ok(user_id: int) -> bool:
    """True — ruxsat. In-memory yoki Redis (REDIS_URL bo'lsa) orqali."""
    from vectorguard.core.cache import rate_limiter

    return await rate_limiter.hit(str(user_id))


# ── Telegram API (aiogram native) ─────────────────────────────────────────────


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


async def restrict_member(
    bot_id: int,
    chat_id: int,
    user_id: int,
    *,
    can_send: bool,
    until_date: datetime | None = None,
) -> bool:
    """Foydalanuvchini cheklash/ochish (yozish huquqi). can_send=False → mute.

    until_date berilsa — vaqtinchalik cheklov (o'sha vaqtdan keyin avtomatik ochiladi;
    anti-flood mute uchun). Berilmasa — doimiy (verify oqimidagi mute/unmute).
    """
    from aiogram.types import ChatPermissions

    bot = get_bot(bot_id)
    if bot is None:
        return False
    # can_send=True → barcha maydon True = Telegram "lift restrictions" (cheklovni olib
    # tashlash): foydalanuvchi RESTRICTED ro'yxatidan chiqadi, oddiy MEMBER bo'ladi va
    # GURUH DEFAULTI amal qiladi (owner huquqlari — ortiqcha BERILMAYDI; restrictChatMember
    # faqat cheklay oladi, defaultdan ortiq bera olmaydi. Empirik tasdiq: tasdiqlangan
    # user status=member). ⚠️ Buni getChat.permissions bilan "aniq default"ga ALMASHTIRMANG:
    # u foydalanuvchini `restricted` qilib qo'yadi va owner keyin defaultni o'zgartirsa,
    # eski huquqda qotib qoladi (regressiya). can_send=False → barcha False = to'liq mute.
    perms = ChatPermissions(
        can_send_messages=can_send,
        can_send_audios=can_send,
        can_send_documents=can_send,
        can_send_photos=can_send,
        can_send_videos=can_send,
        can_send_video_notes=can_send,
        can_send_voice_notes=can_send,
        can_send_polls=can_send,
        can_send_other_messages=can_send,
        can_add_web_page_previews=can_send,
    )
    try:
        return await bot.restrict_chat_member(
            chat_id=chat_id, user_id=user_id, permissions=perms, until_date=until_date
        )
    except TelegramBadRequest as e:
        log.warning("restrict failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("restrict failed bot=%s user=%s: %s", bot_id, user_id, e.__class__.__name__)
        return False
    except Exception:
        log.exception("restrict failed bot=%s user=%s", bot_id, user_id)
        return False


async def kick_member(bot_id: int, chat_id: int, user_id: int) -> bool:
    """Foydalanuvchini guruhdan chiqarish (ban + unban = kick, qayta kira oladi).

    ban o'tib unban fail bo'lsa (transient/circuit) foydalanuvchi "banned" qolib
    ketmasligi kerak — unban ALOHIDA best-effort urinib ko'riladi; baribir fail bo'lsa
    ERROR log (qo'lda unban zarur). Har chaqiruv middleware orqali retry + circuit oladi.
    """
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
    except TelegramBadRequest as e:
        log.warning("kick(ban) failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("kick(ban) failed bot=%s user=%s: %s", bot_id, user_id, e.__class__.__name__)
        return False
    except Exception:
        log.exception("kick(ban) failed bot=%s user=%s", bot_id, user_id)
        return False
    # ban muvaffaqiyatli — endi unban ALBATTA urinamiz (aks holda banned qolib ketadi).
    try:
        await bot.unban_chat_member(chat_id=chat_id, user_id=user_id)
        return True
    except Exception as e:
        log.error(
            "kick(unban) failed bot=%s user=%s: %s — BANNED qoldi (qo'lda unban kerak)",
            bot_id,
            user_id,
            e.__class__.__name__,
        )
        return False


async def ban_member(
    bot_id: int, chat_id: int, user_id: int, until_date: datetime | None = None
) -> bool:
    """Guruhdan ban (doimiy yoki until_date bilan vaqtinchalik = /tban)."""
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.ban_chat_member(chat_id=chat_id, user_id=user_id, until_date=until_date)
        return True
    except TelegramBadRequest as e:
        log.warning("ban failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("ban failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("ban failed bot=%s user=%s", bot_id, user_id)
        return False


async def unban_member(bot_id: int, chat_id: int, user_id: int) -> bool:
    """Ban'ni bekor qilish (only_if_banned — a'zoni bejiz cheklamaslik uchun)."""
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.unban_chat_member(chat_id=chat_id, user_id=user_id, only_if_banned=True)
        return True
    except TelegramBadRequest as e:
        log.warning("unban failed bot=%s user=%s: %s", bot_id, user_id, e.message)
        return False
    except TelegramAPIError as e:
        log.warning("unban failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("unban failed bot=%s user=%s", bot_id, user_id)
        return False


async def promote_member(bot_id: int, chat_id: int, user_id: int) -> bool:
    """Adminlikka ko'tarish (standart huquqlar; can_promote_members BERILMAYDI — escalation)."""
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            can_manage_chat=True,
            can_delete_messages=True,
            can_restrict_members=True,
            can_pin_messages=True,
            can_invite_users=True,
            can_change_info=True,
            can_manage_video_chats=True,
        )
        return True
    except TelegramAPIError as e:
        log.warning("promote failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("promote failed bot=%s user=%s", bot_id, user_id)
        return False


async def demote_member(bot_id: int, chat_id: int, user_id: int) -> bool:
    """Adminlikdan tushirish (barcha huquqlar False)."""
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            can_manage_chat=False,
            can_delete_messages=False,
            can_restrict_members=False,
            can_pin_messages=False,
            can_invite_users=False,
            can_change_info=False,
            can_manage_video_chats=False,
            can_promote_members=False,
        )
        return True
    except TelegramAPIError as e:
        log.warning("demote failed bot=%s user=%s: %s", bot_id, user_id, type(e).__name__)
        return False
    except Exception:
        log.exception("demote failed bot=%s user=%s", bot_id, user_id)
        return False


async def pin_message(bot_id: int, chat_id: int, message_id: int, *, notify: bool = False) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.pin_chat_message(
            chat_id=chat_id, message_id=message_id, disable_notification=not notify
        )
        return True
    except Exception:
        log.warning("pin failed bot=%s chat=%s", bot_id, chat_id)
        return False


async def unpin_message(bot_id: int, chat_id: int, message_id: int | None = None) -> bool:
    bot = get_bot(bot_id)
    if bot is None:
        return False
    try:
        await bot.unpin_chat_message(chat_id=chat_id, message_id=message_id)
        return True
    except Exception:
        log.warning("unpin failed bot=%s chat=%s", bot_id, chat_id)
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


async def send_welcome(
    bot_id: int,
    chat_id: int,
    text: str | None,
    media_id: str | None = None,
    media_type: str | None = None,
) -> object | None:
    """Welcome yuboradi — media bo'lsa caption bilan, aks holda matn. Xabarni qaytaradi."""
    bot = get_bot(bot_id)
    if bot is None:
        return None
    caption = text[:1024] if text else None  # media caption Telegram limiti
    try:
        if media_id and media_type == "photo":
            return await bot.send_photo(chat_id=chat_id, photo=media_id, caption=caption)
        if media_id and media_type == "video":
            return await bot.send_video(chat_id=chat_id, video=media_id, caption=caption)
        if media_id and media_type == "animation":
            return await bot.send_animation(chat_id=chat_id, animation=media_id, caption=caption)
        if text:
            return await bot.send_message(chat_id=chat_id, text=text)
    except TelegramAPIError as e:
        log.warning("send_welcome failed bot=%s chat=%s: %s", bot_id, chat_id, type(e).__name__)
    except Exception:
        log.exception("send_welcome failed bot=%s chat=%s", bot_id, chat_id)
    return None


# ── DB helpers ────────────────────────────────────────────────────────────────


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


def effective_timeout_min(group: Group | None) -> int:
    """Guruh sozlamasi (panel/dashboard) ustun, bo'lmasa global VERIFY_TIMEOUT_MIN."""
    if group is not None and group.verify_timeout_min and group.verify_timeout_min > 0:
        return int(group.verify_timeout_min)
    return settings.verify_timeout_min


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

    from vectorguard.db.models import ModLog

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


# ── Statistics ────────────────────────────────────────────────────────────────


async def get_group_stats(session: AsyncSession, group_id: int) -> dict[str, int]:
    result = await session.execute(
        select(JoinRequest.status, func.count().label("cnt"))
        .where(JoinRequest.group_id == group_id)
        .group_by(JoinRequest.status)
    )
    stats = {row.status: row.cnt for row in result.all()}
    # handoff — DM so'rovi guruh captcha'siga o'tgan; natija o'sha "open" qatorida sanaladi.
    stats.pop("handoff", None)
    return {
        "total": sum(stats.values()),
        "approved": stats.get("approved", 0),
        "declined": stats.get("declined", 0),
        "timeout": stats.get("timeout", 0),
        "pending": stats.get("pending", 0),
        "queued": stats.get("queued", 0),
    }


# ── Timeout sweep (scheduler har minutda) ─────────────────────────────────────


async def timeout_sweep(session: AsyncSession) -> int:
    """Guruh timeout'idan (effective_timeout_min) oshgan pending so'rovlarni rad etadi."""
    from vectorguard.modules.tiers.application.tiers import as_utc

    now = datetime.now(UTC)
    rows = (
        await session.execute(
            select(JoinRequest, Group)
            .outerjoin(Group, Group.id == JoinRequest.group_id)
            .where(
                JoinRequest.status == "pending",
                JoinRequest.created_at < now - timedelta(minutes=1),
            )
        )
    ).all()
    expired = [
        req
        for req, group in rows
        if (created := as_utc(req.created_at)) is not None
        and now - created >= timedelta(minutes=effective_timeout_min(group))
    ]

    kicked = 0
    for req in expired:
        # Edge case: foydalanuvchi shu guruhda BOSHQA join request'da allaqachon
        # approved (slider o'tgan) bo'lsa — kick qilmaymiz (u haqli a'zo).
        approved = await session.execute(
            select(JoinRequest.id).where(
                JoinRequest.group_id == req.group_id,
                JoinRequest.user_id == req.user_id,
                JoinRequest.status == "approved",
            )
        )
        if approved.first() is not None:
            req.status = "timeout"
            req.resolved_at = datetime.now(UTC)
            continue

        await decline_join(req.bot_id, req.group_id, req.user_id)
        # Query oqimida Telegram 10s javobsiz so'rovni default approve qilgan bo'lishi
        # mumkin → kick. DM oqimida foydalanuvchi guruhga kirmagan, kick kerak emas.
        if req.source != "dm":
            await kick_member(req.bot_id, req.group_id, req.user_id)
        if req.source == "open" and req.captcha_msg_id:
            b = get_bot(req.bot_id)
            if b is not None:
                with contextlib.suppress(Exception):
                    await b.delete_message(req.group_id, req.captcha_msg_id)
        req.status = "timeout"
        req.resolved_at = datetime.now(UTC)
        kicked += 1
        from vectorguard.core.metrics import join_requests_total, kicks_total

        kicks_total.inc()
        join_requests_total.labels(result="timeout").inc()
        log.info("Timeout kick: user=%s group=%s bot=%s", req.user_id, req.group_id, req.bot_id)

    if expired:
        await session.commit()

    return kicked
