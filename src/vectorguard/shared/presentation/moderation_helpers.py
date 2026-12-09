"""Moderatsiya yordamchilari (javob va xabar): guard, warn, mention."""

from __future__ import annotations

import logging
import re
from datetime import timedelta

from aiogram import Bot
from aiogram.types import Message
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.shared.infrastructure.db.models import Group, Warn
from vectorguard.shared.infrastructure.moderation_helpers import (
    _GROUP,
    _active_warns,
    _escalate,
    _is_admin,
    _lang,
    _log,
    _mention,
    _warn_cfg,
)

_DUR_RE = re.compile(r"^(\d+)([mhd])$")
_UNIT = {"m": "minutes", "h": "hours", "d": "days"}
_ONOFF_ON = {"on", "yes", "true", "1", "ha", "да"}
_ONOFF_OFF = {"off", "no", "false", "0", "yoq", "yo'q", "нет"}


log = logging.getLogger(__name__)


async def _guard(msg: Message, bot: Bot, session: AsyncSession) -> tuple[str, int] | None:
    """Guruh + admin tekshiruvi. OK → (lang, actor_id); aks holda None (+ ixtiyoriy xabar).

    Anonim admin (guruh nomidan yozuvchi — faqat adminlar shunday qila oladi) group.anon_admin
    yoqilgan bo'lsagina ruxsat etiladi. Xato javob group.admin_error bilan boshqariladi.
    """
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return None
    group = await session.get(Group, msg.chat.id)
    admin_error = group.admin_error if group is not None else True
    # Anonim admin: sender_chat AYNAN shu guruh (boshqa kanal nomidan yozish emas).
    sender_chat = getattr(msg, "sender_chat", None)
    if sender_chat is not None and sender_chat.id == msg.chat.id:
        if group is not None and group.anon_admin:
            return lang, msg.chat.id  # actor_id = guruh (anonim) — audit uchun
        if admin_error:
            await msg.answer(t("anon_blocked", lang))
        return None
    if msg.from_user is None or not await _is_admin(bot, msg.chat.id, msg.from_user.id):
        if admin_error:
            await msg.answer(t("only_admin", lang))
        return None
    return lang, msg.from_user.id


async def _apply_warn(
    msg: Message,
    bot: Bot,
    session: AsyncSession,
    lang: str,
    actor: int,
    uid: int,
    name: str,
    reason: str | None,
    *,
    quiet: bool = False,
) -> None:
    """Warn qo'shish + eskalatsiya (warn/dwarn/swarn shu yerdan)."""
    limit, act, tmin = await _warn_cfg(session, msg.chat.id)
    session.add(Warn(group_id=msg.chat.id, user_id=uid, admin_id=actor, reason=reason))
    await session.commit()
    await _log(session, msg.chat.id, actor, uid, "warn", reason)
    count = await _active_warns(session, msg.chat.id, uid)
    if count >= limit:
        await _escalate(bot, session, msg.chat.id, uid, name, lang, limit, act, tmin)
        await session.execute(
            update(Warn)
            .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
            .values(active=False)
        )
        await session.commit()
    elif not quiet:
        await msg.answer(t("mod_warned", lang, user=_mention(uid, name), n=count, limit=limit))


REPORT_TAG_RE = re.compile(r"(?i)(?:^|\s)@admins?(?![\w@])")


def _fmt_dur(d: timedelta) -> str:
    s = int(d.total_seconds())
    if s % 86400 == 0:
        return f"{s // 86400}d"
    if s % 3600 == 0:
        return f"{s // 3600}h"
    return f"{s // 60}m"


def _parse_onoff(text: str | None) -> bool | None:
    """`/cmd on|off|yes|no|...` argumentini bool'ga. Argument yo'q/noaniq → None (toggle)."""
    parts = (text or "").split(maxsplit=1)
    if len(parts) < 2:
        return None
    v = parts[1].strip().lower()
    if v in _ONOFF_ON:
        return True
    if v in _ONOFF_OFF:
        return False
    return None


def parse_duration(s: str) -> timedelta | None:
    """'30m' '2h' '1d' → timedelta. Aks holda None."""
    m = _DUR_RE.match(s.strip().lower())
    if not m:
        return None
    return timedelta(**{_UNIT[m.group(2)]: int(m.group(1))})
