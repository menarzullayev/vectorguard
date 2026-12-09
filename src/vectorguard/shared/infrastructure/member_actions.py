"""Telegram member actions (restrict, kick, ban, promote, pin ...). Shared infrastructure (L3)."""

import logging
from datetime import datetime

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest

from vectorguard.shared.infrastructure.core.registry import get_bot

log = logging.getLogger(__name__)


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
