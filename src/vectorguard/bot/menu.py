"""Bot buyruq menyusi (setMyCommands) — `/` bosganda chiqadigan ro'yxat.

Har bir til uchun alohida (Telegram language_code bo'yicha mos tavsif).
Scope: /start barcha private chatlarda; /stats, /setwelcome guruhlarda.
"""

import logging

from aiogram import Bot
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
)

from vectorguard.i18n import SUPPORTED, t

log = logging.getLogger(__name__)


async def setup_commands(bot: Bot) -> None:
    """Bot buyruqlarini har til + har scope uchun ro'yxatdan o'tkazadi."""
    for lang in SUPPORTED:
        # Shaxsiy chat: /start, /panel
        private = [
            BotCommand(command="start", description=t("cmd_start", lang)),
            BotCommand(command="help", description=t("cmd_help", lang)),
            BotCommand(command="panel", description=t("cmd_panel", lang)),
            BotCommand(command="newfed", description=t("cmd_newfed", lang)),
            BotCommand(command="privacy", description=t("cmd_privacy", lang)),
            BotCommand(command="policy", description=t("cmd_policy", lang)),
            BotCommand(command="getdata", description=t("cmd_getdata", lang)),
            BotCommand(command="clone", description=t("cmd_clone", lang)),
            BotCommand(command="referral", description=t("cmd_referral", lang)),
            BotCommand(command="forgetme", description=t("cmd_forgetme", lang)),
        ]
        # Guruh: umumiy + moderatsiya buyruqlari
        group = [
            BotCommand(command="antiad", description=t("cmd_antiad", lang)),
            BotCommand(command="allowchannel", description=t("cmd_allowchannel", lang)),
            BotCommand(command="disallowchannel", description=t("cmd_disallowchannel", lang)),
            BotCommand(command="allowchannels", description=t("cmd_allowchannels", lang)),
            BotCommand(command="spam", description=t("cmd_spam", lang)),
            BotCommand(command="notspam", description=t("cmd_notspam", lang)),
            BotCommand(command="stats", description=t("cmd_stats", lang)),
            BotCommand(command="rules", description=t("cmd_rules", lang)),
            BotCommand(command="report", description=t("cmd_report", lang)),
            BotCommand(command="ban", description=t("cmd_ban", lang)),
            BotCommand(command="mute", description=t("cmd_mute", lang)),
            BotCommand(command="kick", description=t("cmd_kick", lang)),
            BotCommand(command="warn", description=t("cmd_warn", lang)),
            BotCommand(command="warns", description=t("cmd_warns", lang), is_ephemeral=True),
            BotCommand(command="promote", description=t("cmd_promote", lang)),
            BotCommand(command="adminlist", description=t("cmd_adminlist", lang)),
            BotCommand(command="admincache", description=t("cmd_admincache", lang)),
            BotCommand(command="adminerror", description=t("cmd_adminerror", lang)),
            BotCommand(command="anonadmin", description=t("cmd_anonadmin", lang)),
            BotCommand(command="pin", description=t("cmd_pin", lang)),
            BotCommand(command="lock", description=t("cmd_lock", lang)),
            BotCommand(command="locks", description=t("cmd_locks", lang)),
            BotCommand(command="blocklist", description=t("cmd_blocklist", lang)),
            BotCommand(command="captchamode", description=t("cmd_captchamode", lang)),
            BotCommand(command="antiraid", description=t("cmd_antiraid", lang)),
            BotCommand(command="filter", description=t("cmd_filter", lang)),
            BotCommand(command="fban", description=t("cmd_fban", lang)),
            BotCommand(command="approve", description=t("cmd_approve", lang)),
            BotCommand(command="privacy", description=t("cmd_privacy", lang)),
            BotCommand(command="upgrade", description=t("cmd_upgrade", lang)),
            BotCommand(command="subscription", description=t("cmd_subscription", lang)),
            BotCommand(command="del", description=t("cmd_del", lang)),
            BotCommand(command="purge", description=t("cmd_purge", lang)),
            BotCommand(command="purgereactions", description=t("cmd_purgereactions", lang)),
            BotCommand(command="modlog", description=t("cmd_modlog", lang), is_ephemeral=True),
            BotCommand(command="health", description=t("cmd_health", lang), is_ephemeral=True),
            BotCommand(command="branding", description=t("cmd_branding", lang), is_ephemeral=True),
            BotCommand(command="setwelcome", description=t("cmd_setwelcome", lang)),
            BotCommand(command="setrules", description=t("cmd_setrules", lang)),
        ]
        await bot.set_my_commands(
            private, scope=BotCommandScopeAllPrivateChats(), language_code=lang
        )
        await bot.set_my_commands(
            group, scope=BotCommandScopeAllGroupChats(), language_code=lang
        )

    log.info("bot.commands_set bot_id=%s langs=%s", bot.id, ",".join(SUPPORTED))
