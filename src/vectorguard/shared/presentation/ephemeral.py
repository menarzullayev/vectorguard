"""Ephemeral xabarlar (Bot API 10.2-10.4) — guruhda faqat bitta foydalanuvchiga ko'rinadi.

Yetkazilish KAFOLATLANMAGAN (foydalanuvchi offline bo'lsa) — shuning uchun faqat
ma'lumot/ogohlantirish uchun; muhim natijalar baribir mod_logs'da qoladi.
Ephemeral yuborib bo'lmasa (eski API, huquq) — oddiy xabarga qaytamiz.
"""

import contextlib
import logging
from typing import Any

from aiogram import Bot
from aiogram.types import (
    EphemeralMessageParameters,
    InlineKeyboardMarkup,
    Message,
    ReplyParameters,
)

log = logging.getLogger(__name__)

_GROUP = {"group", "supergroup"}


class Notice:
    """Guruhdagi bildirishnoma: ephemeral (receiver ko'radi) yoki oddiy xabar."""

    def __init__(self, bot: Bot, message: Message, receiver_id: int | None) -> None:
        self._bot = bot
        self.message = message
        self._receiver_id = receiver_id

    @property
    def is_ephemeral(self) -> bool:
        return self._receiver_id is not None and self.message.ephemeral_message_id is not None

    async def edit_text(self, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
        if self.is_ephemeral:
            await self._bot.edit_ephemeral_message_text(
                chat_id=self.message.chat.id,
                # reason: aiogram field is narrower than the API
                receiver_user_id=self._receiver_id,  # type: ignore[arg-type]
                # reason: aiogram field is narrower than the API
                ephemeral_message_id=self.message.ephemeral_message_id,  # type: ignore[arg-type]
                text=text,
                reply_markup=reply_markup,
            )
        else:
            await self.message.edit_text(text, reply_markup=reply_markup)

    async def delete(self) -> None:
        if self.is_ephemeral:
            await self._bot.delete_ephemeral_message(
                chat_id=self.message.chat.id,
                # reason: aiogram field is narrower than the API
                receiver_user_id=self._receiver_id,  # type: ignore[arg-type]
                # reason: aiogram field is narrower than the API
                ephemeral_message_id=self.message.ephemeral_message_id,  # type: ignore[arg-type]
            )
        else:
            await self.message.delete()


async def _send_ephemeral(
    bot: Bot, chat_id: int, receiver_id: int, text: str, reply_to: int | None, **kwargs: Any
) -> Message:
    """Ephemeral yuborish: avval reply bilan, rad etilsa reply'siz. Ikkalasi xato → raise."""
    params = EphemeralMessageParameters(receiver_user_id=receiver_id)
    if reply_to is not None:
        try:
            return await bot.send_message(
                chat_id,
                text,
                reply_parameters=ReplyParameters(message_id=reply_to),
                ephemeral_message_parameters=params,
                **kwargs,
            )
        except Exception as e:
            log.debug("ephemeral reply rejected chat=%s: %s", chat_id, e)
    return await bot.send_message(chat_id, text, ephemeral_message_parameters=params, **kwargs)


async def send_notice(
    bot: Bot,
    chat_id: int,
    receiver_id: int,
    text: str,
    *,
    reply_to: int | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    public_markup: InlineKeyboardMarkup | None = None,
) -> Notice:
    """Avval ephemeral; bo'lmasa oddiy xabar (`public_markup` bilan). Xato → raise."""
    try:
        msg = await _send_ephemeral(
            bot, chat_id, receiver_id, text, reply_to, reply_markup=reply_markup
        )
        return Notice(bot, msg, receiver_id)
    except Exception as e:
        log.info("ephemeral send failed chat=%s → public: %s", chat_id, e)
    reply = ReplyParameters(message_id=reply_to) if reply_to is not None else None
    msg = await bot.send_message(chat_id, text, reply_parameters=reply, reply_markup=public_markup)
    return Notice(bot, msg, None)


async def reply_private(msg: Message, text: str, **kwargs: Any) -> Message | None:
    """Buyruq javobi: guruhda faqat buyruq egasiga (ephemeral), DM'da oddiy javob.

    Ephemeral buyruqqa (is_ephemeral) aiogram reply() o'zi ephemeral javob beradi.
    Oddiy buyruqqa ephemeral yuboramiz; bo'lmasa oddiy reply'ga qaytamiz.
    """
    if msg.chat.type not in _GROUP or msg.from_user is None or msg.ephemeral_message_id:
        return await msg.reply(text, **kwargs)
    bot = msg.bot
    if bot is not None:
        with contextlib.suppress(Exception):
            return await _send_ephemeral(
                bot, msg.chat.id, msg.from_user.id, text, msg.message_id, **kwargs
            )
    return await msg.reply(text, **kwargs)
