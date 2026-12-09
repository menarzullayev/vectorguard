"""Moderatsiya yordamchilari (DB va Telegram): admin tekshiruvi, guruh, log, warn, escalate, til."""

from __future__ import annotations

import contextlib
import html
import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.shared.domain.emoji import ce
from vectorguard.shared.infrastructure.core import registry
from vectorguard.shared.infrastructure.core.metrics import mod_actions_total
from vectorguard.shared.infrastructure.db.models import Group, ModLog, ReportAdmin, Warn
from vectorguard.shared.infrastructure.member_actions import (
    ban_member,
    kick_member,
    restrict_member,
)
from vectorguard.shared.infrastructure.user_lang import resolve_lang

log = logging.getLogger(__name__)


_GROUP = ("group", "supergroup")


async def _lang(msg: Message, session: AsyncSession) -> str:
    return await resolve_lang(session, msg.from_user)


async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    return m.status in ("administrator", "creator")


async def _resolve(msg: Message, bot: Bot) -> tuple[int, str, str | None] | None:
    """(user_id, name, reason) — reply yoki argument (@username / user_id)."""
    text = msg.text or ""
    if msg.reply_to_message and msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        parts = text.split(maxsplit=1)
        return u.id, u.full_name, (parts[1] if len(parts) > 1 else None)
    parts = text.split(maxsplit=2)
    if len(parts) < 2:
        return None
    arg, reason = parts[1], (parts[2] if len(parts) > 2 else None)
    if arg.lstrip("-").isdigit():
        return int(arg), arg, reason
    try:
        chat = await bot.get_chat(arg)
        return chat.id, chat.full_name or arg, reason
    except Exception:
        return None


async def _mirror_log(
    session: AsyncSession,
    group_id: int,
    actor_id: int,
    target_id: int | None,
    action: str,
    reason: str | None,
) -> None:
    """Mod harakatni log kanalga aks ettiradi (o'rnatilgan bo'lsa; best-effort)."""
    group = await session.get(Group, group_id)
    if group is None or group.log_chat_id is None or group.log_bot_id is None:
        return
    bot = registry.get_bot(group.log_bot_id)
    if bot is None:
        return
    parts = [f"{ce('clipboard')} <b>{html.escape(action)}</b>"]
    if target_id:
        parts.append(f"👤 <code>{target_id}</code>")
    parts.append(f"👮 <code>{actor_id}</code>")
    if reason:
        parts.append(f"📝 {html.escape(reason)}")
    with contextlib.suppress(Exception):
        await bot.send_message(group.log_chat_id, " · ".join(parts))


async def _log(
    session: AsyncSession,
    group_id: int,
    actor_id: int,
    target_id: int | None,
    action: str,
    reason: str | None,
) -> None:
    session.add(
        ModLog(
            group_id=group_id,
            actor_id=actor_id,
            target_id=target_id,
            action=action,
            reason=reason,
        )
    )
    await session.commit()
    mod_actions_total.labels(action=action).inc()
    await _mirror_log(session, group_id, actor_id, target_id, action, reason)


async def _active_warns(session: AsyncSession, group_id: int, user_id: int) -> int:
    n = await session.scalar(
        select(func.count())
        .select_from(Warn)
        .where(Warn.group_id == group_id, Warn.user_id == user_id, Warn.active.is_(True))
    )
    return n or 0


async def _ensure_group(session: AsyncSession, msg: Message) -> Group:
    """Guruh qatorini get-or-create — sozlama buyruqlari jim no-op bo'lmasin.

    SAVEPOINT bilan race-safe (ikki admin yangi guruhda bir vaqtda config buyrug'i →
    groups.id PK to'qnashuvi bo'lmasin; upsert_group bilan bir xil pattern).
    """
    grp = await session.get(Group, msg.chat.id)
    if grp is not None:
        return grp
    try:
        async with session.begin_nested():
            grp = Group(id=msg.chat.id, title=(msg.chat.title or "group")[:255])
            session.add(grp)
            await session.flush()
        return grp
    except IntegrityError:
        grp = await session.get(Group, msg.chat.id)
        if grp is None:
            raise
        return grp


async def _warn_cfg(session: AsyncSession, chat_id: int) -> tuple[int, str, int]:
    """Per-guruh warn sozlamalari (None → global settings)."""
    g = await session.get(Group, chat_id)
    limit = g.warn_limit if g and g.warn_limit else settings.warn_limit
    action = g.warn_action if g and g.warn_action else settings.warn_action
    tmin = g.warn_time_min if g and g.warn_time_min is not None else settings.warn_action_min
    return limit, action, tmin


async def _escalate(
    bot: Bot,
    session: AsyncSession,
    chat_id: int,
    uid: int,
    name: str,
    lang: str,
    limit: int,
    act: str,
    tmin: int,
) -> None:
    dur = timedelta(minutes=tmin) if tmin else None
    until = (datetime.now(UTC) + dur) if dur else None
    if act == "ban":
        await ban_member(bot.id, chat_id, uid, until_date=until)
    elif act == "kick":
        await kick_member(bot.id, chat_id, uid)
    else:
        await restrict_member(bot.id, chat_id, uid, can_send=False, until_date=until)
    await _log(session, chat_id, 0, uid, "autowarn", f"{limit} warns -> {act}")
    text = t("mod_warn_limit", lang, user=_mention(uid, name), action=act, limit=limit)
    with contextlib.suppress(Exception):
        await bot.send_message(chat_id, text)


def _mention(user_id: int, name: str) -> str:
    return f'<a href="tg://user?id={user_id}">{html.escape(name)}</a>'


async def _notify_admins(
    msg: Message, bot: Bot, lang: str, reporter: str, session: AsyncSession
) -> None:
    # Belgilangan report adminlar ro'yxatini olish
    rows = (
        (
            await session.execute(
                select(ReportAdmin.user_id).where(ReportAdmin.group_id == msg.chat.id)
            )
        )
        .scalars()
        .all()
    )

    if not rows:
        return
    ids = list(rows)

    hidden = "".join(f'<a href="tg://user?id={i}">⁤</a>' for i in ids[:10])
    text = t("report_alert", lang, reporter=html.escape(reporter)) + hidden
    target = msg.reply_to_message or msg
    with contextlib.suppress(Exception):
        await target.reply(text)
    mod_actions_total.labels(action="report").inc()
