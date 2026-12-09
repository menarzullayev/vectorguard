"""Tasdiqlash (captcha) challenge: join so'rovi uchun savol va boshlash (presentation)."""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.types import (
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
from vectorguard.shared.infrastructure.antiflood import admin_cache
from vectorguard.shared.infrastructure.approval import approved_cache
from vectorguard.shared.infrastructure.core.metrics import join_flow_total
from vectorguard.shared.infrastructure.db.models import Group, JoinRequest
from vectorguard.shared.infrastructure.member_actions import restrict_member
from vectorguard.shared.infrastructure.moderation_helpers import _mention

log = logging.getLogger(__name__)


_RECENT_FLOW = timedelta(days=1)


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
