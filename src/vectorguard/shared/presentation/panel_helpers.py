"""Panel yordamchilari (admin tekshiruvi, panel klaviaturasi): boshqa feature'lar ishlatadi."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup

from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.presentation.keyboards import panel_keyboard


async def _is_group_admin(bot: Bot, group_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(group_id, user_id)
    except Exception:
        return False
    return member.status in ("administrator", "creator")


def _panel_kb(group_id: int, lang: str, group: Group | None) -> InlineKeyboardMarkup:
    return panel_keyboard(
        group_id,
        lang,
        group.clean_service if group else False,
        group.filter_links if group else False,
        group.admin_error if group else True,
        group.anon_admin if group else False,
        group.antiad_enabled if group else False,
    )
