"""Pins — linked-kanal postlarini boshqarish (Rose 'pins' moduli).

/antichannelpin — linked kanal posti avto-pin qilinsa, botni uni unpin qiladi.
/cleanlinked — linked kanaldan avto-forward qilingan postlarni o'chiradi.
"""

from __future__ import annotations

import contextlib
import logging

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.infrastructure.moderation_helpers import _ensure_group
from vectorguard.shared.presentation.moderation_helpers import _guard, _parse_onoff

log = logging.getLogger(__name__)
router = Router(name="pins")


@router.message(Command("antichannelpin"))
async def cmd_antichannelpin(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    want = _parse_onoff(msg.text)
    group.antichannelpin = (not group.antichannelpin) if want is None else want
    await session.commit()
    await msg.answer(t("antichannelpin_on" if group.antichannelpin else "antichannelpin_off", lang))


@router.message(Command("cleanlinked"))
async def cmd_cleanlinked(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if not g:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    want = _parse_onoff(msg.text)
    group.cleanlinked = (not group.cleanlinked) if want is None else want
    await session.commit()
    await msg.answer(t("cleanlinked_on" if group.cleanlinked else "cleanlinked_off", lang))


@router.message(F.is_automatic_forward)
async def on_linked_post(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Linked kanalning avto-forward posti: cleanlinked → o'chir, antichannelpin → unpin.

    Ikkalasi ham o'chiq bo'lsa SkipHandler — post keyingi routerlarga (filtrlar h.k.) o'tadi.
    """
    group = await session.get(Group, msg.chat.id)
    if group is not None and group.cleanlinked:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
        return
    if group is not None and group.antichannelpin:
        with contextlib.suppress(Exception):
            await bot.unpin_chat_message(msg.chat.id, message_id=msg.message_id)
        return
    raise SkipHandler
