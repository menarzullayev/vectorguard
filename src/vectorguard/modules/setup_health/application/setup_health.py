"""Guruh sozlamasi tekshiruvi (qaror G2-B): bot jim ishlamay qoladigan holatlarni topadi.

Begona guruhlardagi churn'ning asosiy sabablari: bot oddiy a'zo sifatida qo'shilgan (huquqsiz)
yoki kerakli admin huquqi yo'q. /health, bot qo'shilgandagi DM va eslatma job shu yerdan oladi.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.shared.infrastructure.db.models import JoinRequest

# Kritik huquqlar: ularsiz asosiy himoya ishlamaydi.
_RIGHTS = (
    ("can_restrict_members", "chk_restrict"),  # captcha davomida mute, flood
    ("can_delete_messages", "chk_delete"),  # antiad, filtrlar, locks
    ("can_invite_users", "chk_invite"),  # join so'rovlarni approve/decline
)


@dataclass(frozen=True)
class Check:
    key: str
    ok: bool
    critical: bool = True


async def check_group(bot: Bot, chat_id: int, session: AsyncSession | None = None) -> list[Check]:
    member = await bot.get_chat_member(chat_id, bot.id)
    is_admin = member.status in ("administrator", "creator")
    checks = [Check("chk_admin", is_admin)]
    for attr, key in _RIGHTS:
        checks.append(Check(key, is_admin and bool(getattr(member, attr, False))))
    if session is not None:
        # Guard tayinlanmagan: so'rovlar query_id'siz (DM fallback) kelyapti — tavsiya, kritik emas.
        since = datetime.now(UTC) - timedelta(days=7)
        dm = await session.scalar(
            select(func.count())
            .select_from(JoinRequest)
            .where(
                JoinRequest.group_id == chat_id,
                JoinRequest.source == "dm",
                JoinRequest.created_at >= since,
            )
        )
        checks.append(Check("chk_guard", not dm, critical=False))
    return checks


def has_critical(checks: list[Check]) -> bool:
    return any(c.critical and not c.ok for c in checks)


def render(checks: list[Check], lang: str | None, title: str, add_url: str | None = None) -> str:
    lines = [t("health_title", lang, title=html.escape(title)), ""]
    for c in checks:
        mark = "✅" if c.ok else ("❌" if c.critical else "⚠️")
        lines.append(f"{mark} {t(c.key, lang)}")
    lines.append("")
    if has_critical(checks):
        lines.append(t("health_fix", lang))
        if add_url:
            lines.append(t("health_readd", lang, url=html.escape(add_url)))
    elif any(not c.ok for c in checks):
        lines.append(t("health_tip", lang))
    else:
        lines.append(t("health_ok", lang))
    return "\n".join(lines)
