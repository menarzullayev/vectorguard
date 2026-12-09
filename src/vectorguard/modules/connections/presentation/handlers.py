"""Connections — DM'dan guruhni boshqarish (/connect).

DM'da /connect <guruh> → admin tekshiruvidan so'ng o'sha guruh PANELI ochiladi
(barcha panel tugmalari/callbacklari o'zi ishlaydi) va ulanish saqlanadi. /connection
oxirgi ulangan guruh panelini qayta ochadi, /disconnect uzadi.
"""

from __future__ import annotations

import html
import logging

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.panel.presentation.handlers import _is_group_admin, _panel_kb
from vectorguard.modules.user_lang.infrastructure.user_lang import resolve_lang
from vectorguard.shared.infrastructure.db.models import Connection, Group

log = logging.getLogger(__name__)
router = Router(name="connections")


async def _open_panel(msg: Message, session: AsyncSession, lang: str, gid: int) -> None:
    group = await session.get(Group, gid)
    title = html.escape(group.title if group else str(gid))
    await msg.answer(t("panel_title", lang, title=title), reply_markup=_panel_kb(gid, lang, group))


@router.message(Command("connect"))
async def cmd_connect(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, msg.from_user)
    if msg.from_user is None:
        return
    if msg.chat.type != "private":
        await msg.answer(t("connect_dm_only", lang))
        return
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("connect_usage", lang))
        return
    arg = parts[1].strip()
    if arg.lstrip("-").isdigit():
        gid = int(arg)
    else:
        try:
            gid = (await bot.get_chat(arg)).id
        except TelegramAPIError:
            await msg.answer(t("connect_notfound", lang))
            return
    if not await _is_group_admin(bot, gid, msg.from_user.id):
        await msg.answer(t("connect_not_admin", lang))
        return
    group = await session.get(Group, gid)
    conn = await session.get(Connection, msg.from_user.id)
    if conn is None:
        session.add(
            Connection(
                user_id=msg.from_user.id,
                chat_id=gid,
                title=group.title if group else None,
            )
        )
    else:
        conn.chat_id = gid
        conn.title = group.title if group else None
    await session.commit()
    await _open_panel(msg, session, lang, gid)


@router.message(Command("connection"))
async def cmd_connection(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, msg.from_user)
    if msg.from_user is None:
        return
    if msg.chat.type != "private":
        await msg.answer(t("connect_dm_only", lang))
        return
    conn = await session.get(Connection, msg.from_user.id)
    if conn is None:
        await msg.answer(t("connection_none", lang))
        return
    # Ulanish saqlangan bo'lsa ham panel ochishdan oldin admin ekanini qayta tekshiramiz
    # (ulangandan keyin guruhdan chiqarilgan/demote qilingan bo'lishi mumkin).
    if not await _is_group_admin(bot, conn.chat_id, msg.from_user.id):
        await msg.answer(t("connect_not_admin", lang))
        return
    await _open_panel(msg, session, lang, conn.chat_id)


@router.message(Command("disconnect"))
async def cmd_disconnect(msg: Message, session: AsyncSession) -> None:
    lang = await resolve_lang(session, msg.from_user)
    if msg.chat.type != "private":
        await msg.answer(t("connect_dm_only", lang))
        return
    if msg.from_user is not None:
        conn = await session.get(Connection, msg.from_user.id)
        if conn is not None:
            await session.delete(conn)
            await session.commit()
    await msg.answer(t("disconnect_done", lang))
