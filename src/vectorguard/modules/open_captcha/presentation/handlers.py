"""Guruh ichidagi captcha — ochiq kirish uchun (qaror G2-A).

Join request'siz (username / oddiy havola) kirgan yangi a'zo darhol mute qilinadi va guruhda
unga atalgan math savol chiqadi. Javobni faqat o'sha a'zo bosa oladi, tekshiruv serverda
(`join_requests.challenge_answer`). To'g'ri → mute olinadi, captcha o'chadi, welcome yuboriladi.
3 xato yoki timeout (timeout_sweep, source=open) → kick.
"""

from __future__ import annotations

import contextlib
import html
import logging
import secrets
from datetime import UTC, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    User,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import normalize_lang, t
from vectorguard.modules.verification.application.verification import (
    effective_timeout_min,
    new_nonce,
)
from vectorguard.modules.verification.infrastructure.verification import (
    resolve_request,
    store_join_request,
)
from vectorguard.shared.infrastructure import activity
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.core.metrics import join_flow_total
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest
from vectorguard.shared.infrastructure.member_actions import kick_member, restrict_member

log = logging.getLogger(__name__)
router = Router(name="open_captcha")

MAX_WRONG = 3
# So'nggi shu davrda guard/DM oqimidan o'tgan (yoki admin tasdiqlagan) a'zo qayta tekshirilmaydi.
_RECENT_FLOW = timedelta(days=1)
_wrong: dict[int, int] = {}  # req_id → xato soni (restartda nolga tushadi)


def _question() -> tuple[int, str, list[int]]:
    a, b = 2 + secrets.randbelow(8), 2 + secrets.randbelow(8)
    ans = a + b
    opts = [ans, ans + 1, ans - 1, ans + 2]
    for i in range(len(opts) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        opts[i], opts[j] = opts[j], opts[i]
    return ans, f"{a} + {b}", opts


def _keyboard(req_id: int, opts: list[int]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=str(o), callback_data=f"oc:{req_id}:{o}") for o in opts]
        ]
    )


def _mention(user_id: int, name: str) -> str:
    return f'<a href="tg://user?id={user_id}">{html.escape(name)}</a>'


async def _recent_flow(session: AsyncSession, chat_id: int, user_id: int) -> bool:
    since = datetime.now(UTC) - _RECENT_FLOW
    row = await session.execute(
        select(JoinRequest.id)
        .where(
            JoinRequest.group_id == chat_id,
            JoinRequest.user_id == user_id,
            JoinRequest.source != "open",
            JoinRequest.created_at >= since,
        )
        .limit(1)
    )
    return row.first() is not None


async def maybe_challenge(event: ChatMemberUpdated, bot: Bot, session: AsyncSession) -> bool:
    """Ochiq kirish bo'lsa captcha boshlaydi. True = boshlandi."""
    user = event.new_chat_member.user
    chat_id = event.chat.id
    group = await session.get(Group, chat_id)
    if group is None or not group.open_captcha:
        return False
    actor = event.from_user
    if (
        actor is not None
        and actor.id != user.id
        and await admin_cache.is_admin(bot, chat_id, actor.id)
    ):
        return False  # admin o'zi qo'shgan
    if user.id in await approved_cache.get(session, chat_id):
        return False
    if await _recent_flow(session, chat_id, user.id):
        return False  # guard/DM oqimidan kelgan yoki admin tasdiqlagan
    return await start_challenge(bot, session, group, user)


async def start_challenge(bot: Bot, session: AsyncSession, group: Group, user: User) -> bool:
    """Mute + guruhda math savol. Ochiq kirish va DM yetmagan so'rovlar (handoff) uchun umumiy."""
    chat_id = group.id
    if not await restrict_member(bot.id, chat_id, user.id, can_send=False):
        return False  # huquq yo'q — /health va eslatmalar buni ko'rsatadi

    ans, question, opts = _question()
    req = await store_join_request(
        session,
        group_id=chat_id,
        bot_id=bot.id,
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
        query_id=None,
        nonce=new_nonce(),
        challenge_answer=ans,
        source="open",
    )
    await session.commit()
    lang = normalize_lang(group.language or user.language_code)
    try:
        sent = await bot.send_message(
            chat_id,
            t(
                "oc_challenge",
                lang,
                user=_mention(user.id, user.full_name),
                q=question,
                min=effective_timeout_min(group),
            ),
            reply_markup=_keyboard(req.id, opts),
        )
        req.captcha_msg_id = sent.message_id
        await session.commit()
    except Exception:
        log.warning("open captcha send failed chat=%s", chat_id, exc_info=True)
        await restrict_member(bot.id, chat_id, user.id, can_send=True)
        await resolve_request(session, req, status="declined")
        req.decline_reason = "captcha_unsent"
        await session.commit()
        return False
    join_flow_total.labels(stage="open_challenge").inc()
    return True


async def _delete_captcha(bot: Bot, req: JoinRequest) -> None:
    if req.captcha_msg_id:
        with contextlib.suppress(Exception):
            await bot.delete_message(req.group_id, req.captcha_msg_id)


@router.callback_query(F.data.startswith("oc:"))
async def cb_open_captcha(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    parts = (query.data or "").split(":")
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].lstrip("-").isdigit():
        await query.answer()
        return
    req = await session.get(JoinRequest, int(parts[1]))
    lang = normalize_lang(query.from_user.language_code)
    if req is None or req.source != "open" or req.status != "pending":
        await query.answer(t("oc_expired", lang), show_alert=True)
        return
    if query.from_user.id != req.user_id:
        await query.answer(t("oc_not_you", lang), show_alert=True)
        return

    if int(parts[2]) == req.challenge_answer:
        _wrong.pop(req.id, None)
        await resolve_request(session, req, status="approved")
        await session.commit()
        await restrict_member(bot.id, req.group_id, req.user_id, can_send=True)
        await _delete_captcha(bot, req)
        await query.answer(t("oc_passed", lang))
        join_flow_total.labels(stage="open_passed").inc()
        await activity.record(req.user_id, "verified", req.group_id)
        from vectorguard.shared.presentation.welcome import deliver_welcome

        u = query.from_user
        await deliver_welcome(
            bot.id,
            req.group_id,
            {
                "id": u.id,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "username": u.username,
                "language_code": u.language_code,
            },
            await session.get(Group, req.group_id),
        )
        await session.commit()
        return

    n = _wrong.get(req.id, 0) + 1
    _wrong[req.id] = n
    if n >= MAX_WRONG:
        _wrong.pop(req.id, None)
        await resolve_request(session, req, status="declined")
        req.decline_reason = "captcha_failed"
        await session.commit()
        await kick_member(bot.id, req.group_id, req.user_id)
        await _delete_captcha(bot, req)
        await query.answer(t("oc_failed", lang), show_alert=True)
        join_flow_total.labels(stage="open_failed").inc()
        return
    # Yangi savol — taxmin qilib bosishning foydasi yo'q.
    ans, question, opts = _question()
    req.challenge_answer = ans
    await session.commit()
    with contextlib.suppress(Exception):
        await bot.edit_message_text(
            t(
                "oc_challenge",
                lang,
                user=_mention(req.user_id, req.full_name),
                q=question,
                min=effective_timeout_min(await session.get(Group, req.group_id)),
            ),
            chat_id=req.group_id,
            message_id=req.captcha_msg_id,
            reply_markup=_keyboard(req.id, opts),
        )
    await query.answer(t("oc_wrong", lang, left=MAX_WRONG - n), show_alert=True)
