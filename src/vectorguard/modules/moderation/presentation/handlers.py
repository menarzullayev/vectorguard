"""Moderatsiya buyruqlari — ban/mute/kick/warn + tozalash + mod log.

Barcha buyruqlar guruhda, faqat admin. Nishon: reply yoki @username/user_id.
Sabab: buyruq (va nishon) dan keyingi matn. Har harakat mod_logs'ga yoziladi.
"""

from __future__ import annotations

import contextlib
import html
import logging
from datetime import UTC, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.verification.infrastructure.verification import unpin_all
from vectorguard.shared.domain.clean import (
    COMMAND_BITS,
    SERVICE_BITS,
    mask_from_names,
    service_bit,
    should_clean,
)
from vectorguard.shared.domain.time import as_utc
from vectorguard.shared.infrastructure.db.models import Group, ModLog, ReportAdmin, Warn
from vectorguard.shared.infrastructure.member_actions import (
    ban_member,
    demote_member,
    kick_member,
    pin_message,
    promote_member,
    restrict_member,
    unban_member,
    unpin_message,
)
from vectorguard.shared.infrastructure.moderation_helpers import (
    _GROUP,
    _active_warns,
    _ensure_group,
    _is_admin,
    _lang,
    _log,
    _mention,
    _notify_admins,
    _resolve,
    _warn_cfg,
)
from vectorguard.shared.presentation.ephemeral import reply_private
from vectorguard.shared.presentation.moderation_helpers import (
    _apply_warn,
    _fmt_dur,
    _guard,
    _parse_onoff,
    parse_duration,
)
from vectorguard.shared.presentation.rich import esc, reply_rich, table, tg_time

log = logging.getLogger(__name__)
router = Router(name="moderation")


# ── Helper'lar ────────────────────────────────────────────────────────────────


async def _target_ok(msg: Message, bot: Bot, lang: str) -> tuple[int, str, str | None] | None:
    """Jazoli harakatlar uchun: nishonni topadi va u ADMIN emasligini tekshiradi."""
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return None
    if await _is_admin(bot, msg.chat.id, tgt[0]):
        await msg.answer(t("mod_cant_admin", lang))
        return None
    return tgt


# ── Reaksiya moderatsiyasi (Bot API 10.0 — reaksiya-spam/reyd) ────────────────


@router.message(Command("delreaction"))
async def cmd_delreaction(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Reply qilingan xabardan foydalanuvchi reaksiyasini olib tashlaydi."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    target_msg_id = msg.reply_to_message.message_id
    # nishon foydalanuvchi: argument (@user/id) yoki reply muallifi
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) > 1:
        arg = parts[1].strip()
        if arg.lstrip("-").isdigit():
            uid, name = int(arg), arg
        else:
            try:
                chat = await bot.get_chat(arg)
                uid, name = chat.id, chat.full_name or arg
            except Exception:
                await msg.answer(t("mod_no_target", lang))
                return
    elif msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        uid, name = u.id, u.full_name
    else:
        await msg.answer(t("mod_no_target", lang))
        return
    try:
        await bot.delete_message_reaction(
            chat_id=msg.chat.id, message_id=target_msg_id, user_id=uid
        )
    except TelegramAPIError:
        await msg.answer(t("mod_failed", lang))
        return
    await _log(session, msg.chat.id, actor, uid, "delreaction", None)
    await msg.answer(t("reactions_deleted", lang, user=_mention(uid, name)))


@router.message(Command("purgereactions"))
async def cmd_purgereactions(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Foydalanuvchining guruhdagi BARCHA reaksiyalarini tozalaydi (anti reaksiya-spam)."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    try:
        await bot.delete_all_message_reactions(chat_id=msg.chat.id, user_id=uid)
    except TelegramAPIError:
        await msg.answer(t("mod_failed", lang))
        return
    await _log(session, msg.chat.id, actor, uid, "purgereactions", None)
    await msg.answer(t("reactions_purged", lang, user=_mention(uid, name)))


# ── Log kanal (mod harakatlar kanalga aks ettiriladi) ─────────────────────────


@router.message(Command("setlog"))
async def cmd_setlog(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Log kanalni o'rnatadi — kanaldan forward'ga reply YOKI /setlog @kanal/id."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    chan: int | None = None
    r = msg.reply_to_message
    if r is not None and r.forward_from_chat is not None:
        chan = r.forward_from_chat.id
    else:
        parts = (msg.text or "").split(maxsplit=1)
        if len(parts) > 1:
            arg = parts[1].strip()
            if arg.lstrip("-").isdigit():
                chan = int(arg)
            else:
                try:
                    chan = (await bot.get_chat(arg)).id
                except TelegramAPIError:
                    chan = None
    if chan is None:
        await msg.answer(t("setlog_usage", lang))
        return
    # tekshiruv: bot kanalga yoza oladimi
    try:
        await bot.send_message(chan, t("setlog_connected", lang))
    except TelegramAPIError:
        await msg.answer(t("setlog_failed", lang))
        return
    group = await _ensure_group(session, msg)
    group.log_chat_id = chan
    group.log_bot_id = bot.id
    await session.commit()
    await msg.answer(t("setlog_done", lang))


@router.message(Command("unsetlog"))
async def cmd_unsetlog(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await session.get(Group, msg.chat.id)
    if group is not None:
        group.log_chat_id = None
        group.log_bot_id = None
        await session.commit()
    await msg.answer(t("unsetlog_done", lang))


@router.message(Command("logchannel"))
async def cmd_logchannel(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await session.get(Group, msg.chat.id)
    if group is not None and group.log_chat_id is not None:
        await msg.answer(t("logchannel_on", lang, chat=group.log_chat_id))
    else:
        await msg.answer(t("logchannel_off", lang))


def _clean_args(text: str | None) -> list[str]:
    parts = (text or "").split(maxsplit=1)
    return parts[1].split() if len(parts) > 1 else []


@router.message(Command("cleancommands"))
async def cmd_cleancommands(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Buyruq tozalash: argumentsiz — toggle; off; yoki turlar (admin/user/other)."""
    from vectorguard.shared.presentation.cleancmd import clean_cmd_cache

    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    args = _clean_args(msg.text)
    if not args:
        group.clean_commands = not group.clean_commands
        group.clean_command_mask = 0
    elif args[0].lower() == "off":
        group.clean_commands = False
    else:
        group.clean_commands = True
        group.clean_command_mask = mask_from_names(args, COMMAND_BITS)
    await session.commit()
    clean_cmd_cache.invalidate(msg.chat.id)
    if not group.clean_commands:
        await msg.answer(t("cleancommands_off", lang))
    elif group.clean_command_mask:
        types = ", ".join(k for k, b in COMMAND_BITS.items() if group.clean_command_mask & b)
        await msg.answer(t("cleancommands_types", lang, types=types))
    else:
        await msg.answer(t("cleancommands_on", lang))


@router.message(Command("cleanservice"))
async def cmd_cleanservice(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Xizmat tozalash: toggle / off / turlar (join/leave/photo/title/pin/other)."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    args = _clean_args(msg.text)
    if not args:
        group.clean_service = not group.clean_service
        group.clean_service_mask = 0
    elif args[0].lower() == "off":
        group.clean_service = False
    else:
        group.clean_service = True
        group.clean_service_mask = mask_from_names(args, SERVICE_BITS)
    await session.commit()
    if not group.clean_service:
        await msg.answer(t("cleanservice_off", lang))
    elif group.clean_service_mask:
        types = ", ".join(k for k, b in SERVICE_BITS.items() if group.clean_service_mask & b)
        await msg.answer(t("cleanservice_types", lang, types=types))
    else:
        await msg.answer(t("cleanservice_on", lang))


# ── Ban / Mute / Kick ─────────────────────────────────────────────────────────


@router.message(Command("ban"))
async def cmd_ban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    if await ban_member(bot.id, msg.chat.id, uid):
        await _log(session, msg.chat.id, actor, uid, "ban", reason)
        await msg.answer(t("mod_banned", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("unban"))
async def cmd_unban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, reason = tgt
    if await unban_member(bot.id, msg.chat.id, uid):
        await _log(session, msg.chat.id, actor, uid, "unban", reason)
        await msg.answer(t("mod_unbanned", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("mute"))
async def cmd_mute(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    if await restrict_member(bot.id, msg.chat.id, uid, can_send=False):
        await _log(session, msg.chat.id, actor, uid, "mute", reason)
        await msg.answer(t("mod_muted", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("unmute"))
async def cmd_unmute(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, reason = tgt
    if await restrict_member(bot.id, msg.chat.id, uid, can_send=True):
        await _log(session, msg.chat.id, actor, uid, "unmute", reason)
        await msg.answer(t("mod_unmuted", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("kick"))
async def cmd_kick(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    if await kick_member(bot.id, msg.chat.id, uid):
        await _log(session, msg.chat.id, actor, uid, "kick", reason)
        await msg.answer(t("mod_kicked", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


# ── Vaqtinchalik: /tban /tmute (muddat bilan) ────────────────────────────────


async def _resolve_timed(msg: Message, bot: Bot) -> tuple[int, str, timedelta, str | None] | None:
    """(uid, name, duration, reason) — reply: '/tban 2h ...'; arg: '/tban @u 2h ...'."""
    text = msg.text or ""
    if msg.reply_to_message and msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        parts = text.split(maxsplit=2)
        if len(parts) < 2 or (dur := parse_duration(parts[1])) is None:
            return None
        return u.id, u.full_name, dur, (parts[2] if len(parts) > 2 else None)
    parts = text.split(maxsplit=3)
    if len(parts) < 3 or (dur := parse_duration(parts[2])) is None:
        return None
    arg, reason = parts[1], (parts[3] if len(parts) > 3 else None)
    if arg.lstrip("-").isdigit():
        return int(arg), arg, dur, reason
    try:
        chat = await bot.get_chat(arg)
        return chat.id, chat.full_name or arg, dur, reason
    except Exception:
        return None


@router.message(Command("tban"))
async def cmd_tban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    r = await _resolve_timed(msg, bot)
    if r is None:
        await msg.answer(t("mod_tusage", lang))
        return
    uid, name, dur, reason = r
    if await _is_admin(bot, msg.chat.id, uid):
        await msg.answer(t("mod_cant_admin", lang))
        return
    if await ban_member(bot.id, msg.chat.id, uid, until_date=datetime.now(UTC) + dur):
        await _log(session, msg.chat.id, actor, uid, "tban", reason)
        await msg.answer(t("mod_tbanned", lang, user=_mention(uid, name), dur=_fmt_dur(dur)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("tmute"))
async def cmd_tmute(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    r = await _resolve_timed(msg, bot)
    if r is None:
        await msg.answer(t("mod_tusage", lang))
        return
    uid, name, dur, reason = r
    if await _is_admin(bot, msg.chat.id, uid):
        await msg.answer(t("mod_cant_admin", lang))
        return
    until = datetime.now(UTC) + dur
    if await restrict_member(bot.id, msg.chat.id, uid, can_send=False, until_date=until):
        await _log(session, msg.chat.id, actor, uid, "tmute", reason)
        await msg.answer(t("mod_tmuted", lang, user=_mention(uid, name), dur=_fmt_dur(dur)))
    else:
        await msg.answer(t("mod_failed", lang))


# ── Warn (ogohlantirish) + auto-eskalatsiya ──────────────────────────────────


@router.message(Command("warn"))
async def cmd_warn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    await _apply_warn(msg, bot, session, lang, actor, uid, name, reason)


@router.message(Command("unwarn"))
async def cmd_unwarn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    w = (
        (
            await session.execute(
                select(Warn)
                .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
                .order_by(Warn.id.desc())
            )
        )
        .scalars()
        .first()
    )
    if w is None:
        await msg.answer(t("mod_no_warns", lang, user=_mention(uid, name)))
        return
    w.active = False
    await session.commit()
    await _log(session, msg.chat.id, actor, uid, "unwarn", None)
    count = await _active_warns(session, msg.chat.id, uid)
    await msg.answer(t("mod_unwarned", lang, user=_mention(uid, name), n=count))


# ── Tozalash: /del /purge ─────────────────────────────────────────────────────


@router.message(Command("del"))
async def cmd_del(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    for mid in (msg.reply_to_message.message_id, msg.message_id):
        try:
            await bot.delete_message(msg.chat.id, mid)
        except Exception:
            log.debug("del failed chat=%s mid=%s", msg.chat.id, mid)
    await _log(session, msg.chat.id, actor, None, "del", None)


@router.message(Command("purge"))
async def cmd_purge(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    # XAVFSIZLIK: oraliqni cheklaymiz — eski xabarga reply qilib butun tarixni
    # tasodifan o'chirib yubormaslik uchun (message_id lar ketma-ket).
    span = msg.message_id - msg.reply_to_message.message_id
    if span > settings.purge_max:
        await msg.answer(t("mod_purge_too_big", lang, n=settings.purge_max))
        return
    ids = list(range(msg.reply_to_message.message_id, msg.message_id + 1))
    deleted = 0
    for i in range(0, len(ids), 100):  # deleteMessages — 100 tagacha
        chunk = ids[i : i + 100]
        try:
            await bot.delete_messages(msg.chat.id, chunk)
            deleted += len(chunk)
        except Exception:
            log.debug("purge chunk failed chat=%s", msg.chat.id)
    await _log(session, msg.chat.id, actor, None, "purge", f"{deleted} msgs")
    await msg.answer(t("mod_purged", lang, n=deleted))


# ── Mod log ko'rish ───────────────────────────────────────────────────────────


@router.message(Command("modlog"))
async def cmd_modlog(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    rows = (
        (
            await session.execute(
                select(ModLog)
                .where(ModLog.group_id == msg.chat.id)
                .order_by(ModLog.id.desc())
                .limit(15)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        await reply_private(msg, t("mod_log_empty", lang))
        return
    lines = [t("mod_log_title", lang)]
    cells = []
    for r in rows:
        tgt = str(r.target_id) if r.target_id else "—"
        why = f" ({html.escape(r.reason)})" if r.reason else ""
        lines.append(f"• <b>{r.action}</b> → <code>{tgt}</code>{why}")
        cells.append(
            (
                tg_time(as_utc(r.created_at)),
                f"<b>{esc(r.action)}</b>",
                f"<code>{esc(tgt)}</code>",
                esc((r.reason or "—")[:120]),
            )
        )
    rich = f"<h3>{t('mod_log_title', lang)}</h3>" + table(
        [t("ml_time", lang), t("ml_action", lang), t("ml_target", lang), t("ml_reason", lang)],
        cells,
    )
    # Ephemeral: jurnal faqat so'ragan adminga ko'rinadi (chat toza qoladi).
    await reply_rich(msg, rich, "\n".join(lines))


# ── Service xabarlarni avtomatik tozalash (kirdi/chiqdi) ─────────────────────

_SERVICE = F.content_type.in_(
    {
        "new_chat_members",
        "left_chat_member",
        "new_chat_title",
        "new_chat_photo",
        "delete_chat_photo",
        "pinned_message",
        "group_chat_created",
        "supergroup_chat_created",
        "message_auto_delete_timer_changed",
    }
)


@router.message(_SERVICE)
async def clean_service_messages(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if msg.chat.type not in _GROUP:
        return
    group = await session.get(Group, msg.chat.id)
    if (
        group
        and group.clean_service
        and should_clean(group.clean_service_mask, service_bit(msg.content_type))
    ):
        try:
            await bot.delete_message(msg.chat.id, msg.message_id)
        except Exception:
            log.debug("clean_service failed chat=%s", msg.chat.id)


# ══════════════════════════════════════════════════════════════════════════════
# W1 — Mod Completion (d/s prefix, promote, pins, purge+, warn config, report)
# ══════════════════════════════════════════════════════════════════════════════

_ACT_KEY = {"ban": "mod_banned", "mute": "mod_muted", "kick": "mod_kicked"}


async def _restrict_variant(
    msg: Message, bot: Bot, session: AsyncSession, kind: str, *, delete: bool, silent: bool
) -> None:
    """d/s prefix: delete replied + silent variantlari (ban/mute/kick)."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    if kind == "ban":
        ok = await ban_member(bot.id, msg.chat.id, uid)
    elif kind == "mute":
        ok = await restrict_member(bot.id, msg.chat.id, uid, can_send=False)
    else:
        ok = await kick_member(bot.id, msg.chat.id, uid)
    if delete and msg.reply_to_message:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.reply_to_message.message_id)
    if silent:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
    if ok:
        await _log(session, msg.chat.id, actor, uid, kind, reason)
        if not silent:
            await msg.answer(t(_ACT_KEY[kind], lang, user=_mention(uid, name)))
    elif not silent:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("dban"))
async def cmd_dban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "ban", delete=True, silent=False)


@router.message(Command("sban"))
async def cmd_sban(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "ban", delete=True, silent=True)


@router.message(Command("dmute"))
async def cmd_dmute(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "mute", delete=True, silent=False)


@router.message(Command("smute"))
async def cmd_smute(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "mute", delete=True, silent=True)


@router.message(Command("dkick"))
async def cmd_dkick(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "kick", delete=True, silent=False)


@router.message(Command("skick"))
async def cmd_skick(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _restrict_variant(msg, bot, session, "kick", delete=True, silent=True)


async def _warn_variant(
    msg: Message, bot: Bot, session: AsyncSession, *, delete: bool, silent: bool
) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _target_ok(msg, bot, lang)
    if tgt is None:
        return
    uid, name, reason = tgt
    if delete and msg.reply_to_message:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.reply_to_message.message_id)
    if silent:
        with contextlib.suppress(Exception):
            await bot.delete_message(msg.chat.id, msg.message_id)
    await _apply_warn(msg, bot, session, lang, actor, uid, name, reason, quiet=silent)


@router.message(Command("dwarn"))
async def cmd_dwarn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _warn_variant(msg, bot, session, delete=True, silent=False)


@router.message(Command("swarn"))
async def cmd_swarn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _warn_variant(msg, bot, session, delete=True, silent=True)


# ── Promote / Demote / Adminlist ──────────────────────────────────────────────


@router.message(Command("promote"))
async def cmd_promote(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, title = tgt
    if await _is_admin(bot, msg.chat.id, uid):
        await msg.answer(t("mod_already_admin", lang, user=_mention(uid, name)))
        return
    if not await promote_member(bot.id, msg.chat.id, uid):
        await msg.answer(t("mod_failed", lang))
        return
    # Ixtiyoriy maxsus lavozim nomi (Telegram limiti 16 belgi; bot promote qilgani uchun mumkin).
    title_requested = bool(title and title.strip())
    titled = False
    if title_requested:
        title = (title or "").strip()[:16]
        with contextlib.suppress(Exception):
            await bot.set_chat_administrator_custom_title(msg.chat.id, uid, title)
            titled = True
    await _log(session, msg.chat.id, actor, uid, "promote", title if titled else None)
    if titled:
        await msg.answer(
            t("mod_promoted_titled", lang, user=_mention(uid, name), title=html.escape(title or ""))
        )
    elif title_requested:
        # Ko'tarildi, lekin lavozim nomini o'rnatib bo'lmadi (bot huquqi yetmasligi mumkin) —
        # jimgina yutib yubormay, aktyorga aniq aytamiz.
        await msg.answer(t("mod_promoted_notitle", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_promoted", lang, user=_mention(uid, name)))


@router.message(Command("demote"))
async def cmd_demote(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    if uid == actor:
        await msg.answer(t("mod_cant_demote_self", lang))
        return
    try:
        status = (await bot.get_chat_member(msg.chat.id, uid)).status
    except Exception:
        status = None
    if status == "creator":
        await msg.answer(t("mod_cant_demote_owner", lang))
        return
    if status != "administrator":
        await msg.answer(t("mod_not_admin", lang, user=_mention(uid, name)))
        return
    if await demote_member(bot.id, msg.chat.id, uid):
        await _log(session, msg.chat.id, actor, uid, "demote", None)
        await msg.answer(t("mod_demoted", lang, user=_mention(uid, name)))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("adminlist"))
async def cmd_adminlist(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    try:
        admins = await bot.get_chat_administrators(msg.chat.id)
    except Exception:
        await msg.answer(t("mod_failed", lang))
        return
    lines = [t("mod_adminlist_title", lang)]
    for a in admins:
        if a.user.is_bot:
            continue
        crown = "👑" if a.status == "creator" else "•"
        lines.append(f"{crown} {_mention(a.user.id, a.user.full_name)}")
    await msg.answer("\n".join(lines))


@router.message(Command("admincache"))
async def cmd_admincache(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Admin keshini majburan yangilaydi (qo'lda promote/demote'dan keyin darhol tan olinsin)."""
    from vectorguard.shared.infrastructure.antiflood import admin_cache

    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    admin_cache.invalidate(msg.chat.id)
    await msg.answer(t("admincache_done", lang))


@router.message(Command("adminerror"))
async def cmd_adminerror(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Non-admin buyruq ishlatganda xato javob berilishini yoqadi/o'chiradi (default on)."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    val = _parse_onoff(msg.text)
    group.admin_error = (not group.admin_error) if val is None else val
    await session.commit()
    await msg.answer(t("adminerror_on" if group.admin_error else "adminerror_off", lang))


@router.message(Command("anonadmin"))
async def cmd_anonadmin(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Anonim adminlarga (guruh nomidan yozuvchilar) buyruq ishlatishga ruxsat (default off)."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    group = await _ensure_group(session, msg)
    val = _parse_onoff(msg.text)
    group.anon_admin = (not group.anon_admin) if val is None else val
    await session.commit()
    await msg.answer(t("anonadmin_on" if group.anon_admin else "anonadmin_off", lang))


# ── Pins ──────────────────────────────────────────────────────────────────────


@router.message(Command("pin"))
async def cmd_pin(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    loud = "loud" in (msg.text or "").lower()
    if await pin_message(bot.id, msg.chat.id, msg.reply_to_message.message_id, notify=loud):
        await msg.answer(t("mod_pinned", lang))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("permapin"))
async def cmd_permapin(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer(t("mod_permapin_usage", lang))
        return
    # Admin matni HTML sifatida yuboriladi; noto'g'ri teg bo'lsa escape qilib qayta.
    m = None
    with contextlib.suppress(Exception):
        m = await msg.answer(parts[1])
    if m is None:
        with contextlib.suppress(Exception):
            m = await msg.answer(html.escape(parts[1]))
    if m is not None:
        await pin_message(bot.id, msg.chat.id, m.message_id, notify=False)


@router.message(Command("unpin"))
async def cmd_unpin(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    mid = msg.reply_to_message.message_id if msg.reply_to_message else None
    if await unpin_message(bot.id, msg.chat.id, mid):
        await msg.answer(t("mod_unpinned", lang))
    else:
        await msg.answer(t("mod_failed", lang))


@router.message(Command("unpinall"))
async def cmd_unpinall(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    if await unpin_all(bot.id, msg.chat.id):
        await msg.answer(t("mod_unpinall", lang))
    else:
        await msg.answer(t("mod_failed", lang))


# ── Purge kengaytmasi ─────────────────────────────────────────────────────────

_purge_marks: dict[tuple[int, int], int] = {}


async def _delete_range(bot: Bot, chat_id: int, lo: int, hi: int) -> int:
    ids = list(range(lo, hi + 1))
    for i in range(0, len(ids), 100):
        with contextlib.suppress(Exception):
            await bot.delete_messages(chat_id, ids[i : i + 100])
    return len(ids)


@router.message(Command("spurge"))
async def cmd_spurge(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    if msg.message_id - msg.reply_to_message.message_id > settings.purge_max:
        await msg.answer(t("mod_purge_too_big", lang, n=settings.purge_max))
        return
    n = await _delete_range(bot, msg.chat.id, msg.reply_to_message.message_id, msg.message_id)
    await _log(session, msg.chat.id, actor, None, "purge", f"silent {n}")


@router.message(Command("purgefrom"))
async def cmd_purgefrom(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    # Unbounded o'sishdan himoya: /purgefrom keyin /purgeto qilinmasa entry qoladi.
    if len(_purge_marks) >= 1000:
        _purge_marks.pop(next(iter(_purge_marks)))  # eng eskisini chiqarib tashlash
    _purge_marks[(msg.chat.id, actor)] = msg.reply_to_message.message_id
    await msg.answer(t("mod_purge_marked", lang))


@router.message(Command("purgeto"))
async def cmd_purgeto(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    if msg.reply_to_message is None:
        await msg.answer(t("mod_reply_needed", lang))
        return
    start = _purge_marks.pop((msg.chat.id, actor), None)
    if start is None:
        await msg.answer(t("mod_purge_from_needed", lang))
        return
    lo, hi = sorted((start, msg.reply_to_message.message_id))
    if hi - lo > settings.purge_max:
        await msg.answer(t("mod_purge_too_big", lang, n=settings.purge_max))
        return
    n = await _delete_range(bot, msg.chat.id, lo, hi)
    await _log(session, msg.chat.id, actor, None, "purge", f"range {n}")
    await msg.answer(t("mod_purged", lang, n=n))


# ── Warn boshqaruvi + sozlamalar ──────────────────────────────────────────────


@router.message(Command("warns"))
async def cmd_warns(msg: Message, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type not in _GROUP:
        await msg.answer(t("only_group", lang))
        return
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    limit, _act, _tm = await _warn_cfg(session, msg.chat.id)
    rows = (
        (
            await session.execute(
                select(Warn)
                .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
                .order_by(Warn.id)
            )
        )
        .scalars()
        .all()
    )
    reasons = "\n".join(f"• {html.escape(w.reason or '—')}" for w in rows) or "—"
    await reply_private(
        msg,
        t(
            "mod_warns_list",
            lang,
            user=_mention(uid, name),
            n=len(rows),
            limit=limit,
            reasons=reasons,
        ),
    )


@router.message(Command("rmwarn"))
async def cmd_rmwarn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    w = (
        (
            await session.execute(
                select(Warn)
                .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
                .order_by(Warn.id.desc())
            )
        )
        .scalars()
        .first()
    )
    if w is None:
        await msg.answer(t("mod_no_warns", lang, user=_mention(uid, name)))
        return
    w.active = False
    await session.commit()
    await _log(session, msg.chat.id, actor, uid, "unwarn", None)
    n = await _active_warns(session, msg.chat.id, uid)
    await msg.answer(t("mod_warn_removed", lang, user=_mention(uid, name), n=n))


@router.message(Command("resetwarn"))
async def cmd_resetwarn(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, actor = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    await session.execute(
        update(Warn)
        .where(Warn.group_id == msg.chat.id, Warn.user_id == uid, Warn.active.is_(True))
        .values(active=False)
    )
    await session.commit()
    await _log(session, msg.chat.id, actor, uid, "unwarn", "reset")
    await msg.answer(t("mod_warns_reset", lang, user=_mention(uid, name)))


@router.message(Command("setwarnlimit"))
async def cmd_setwarnlimit(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer(t("mod_warncfg_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    val = max(1, min(20, int(parts[1])))
    grp.warn_limit = val
    await session.commit()
    await msg.answer(t("mod_warncfg", lang, setting="limit", value=str(val)))


@router.message(Command("setwarnmode"))
async def cmd_setwarnmode(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1] not in ("mute", "ban", "kick"):
        await msg.answer(t("mod_warncfg_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.warn_action = parts[1]
    await session.commit()
    await msg.answer(t("mod_warncfg", lang, setting="mode", value=parts[1]))


@router.message(Command("setwarntime"))
async def cmd_setwarntime(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) >= 2 and parts[1] == "off":
        grp = await _ensure_group(session, msg)
        grp.warn_time_min = 0
        await session.commit()
        await msg.answer(t("mod_warncfg", lang, setting="time", value="off"))
        return
    dur = parse_duration(parts[1]) if len(parts) >= 2 else None
    if dur is None:
        await msg.answer(t("mod_warncfg_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.warn_time_min = int(dur.total_seconds() // 60)
    await session.commit()
    await msg.answer(t("mod_warncfg", lang, setting="time", value=_fmt_dur(dur)))


# ── Report tag (@admin / /report → adminlarga signal) ────────────────────────


# @admin/@admins tag'ini aniqlash — @admin_username kabi username'larni EMAS.


@router.message(Command("report"))
async def cmd_report(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if msg.chat.type not in _GROUP or msg.from_user is None:
        return
    if await _is_admin(bot, msg.chat.id, msg.from_user.id):
        return  # adminlar report qilmaydi
    lang = await _lang(msg, session)
    await _notify_admins(msg, bot, lang, msg.from_user.full_name, session)


# DIQQAT: @admin tag'i uchun alohida broad text-handler YO'Q — u filters.scan()
# dan oldin ishlab, blacklist/link skanerini yutib yuborardi (content-filter bypass).
# Tag aniqlash filters.scan() ichida, blacklist/link tekshiruvidan KEYIN bajariladi.


# ── Report admin boshqaruvi (/addreport /delreport /reportlist) ──────────────


@router.message(Command("addreport"))
async def cmd_addreport(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """@admin chaqirilganda notify oladigan admin qo'shish."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    exists = (
        (
            await session.execute(
                select(ReportAdmin).where(
                    ReportAdmin.group_id == msg.chat.id, ReportAdmin.user_id == uid
                )
            )
        )
        .scalars()
        .first()
    )
    if exists is None:
        session.add(ReportAdmin(group_id=msg.chat.id, user_id=uid))
        await session.commit()
    await msg.answer(t("addreport_done", lang, user=_mention(uid, name)))


@router.message(Command("delreport"))
async def cmd_delreport(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Report notify ro'yxatidan admin o'chirish."""
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    tgt = await _resolve(msg, bot)
    if tgt is None:
        await msg.answer(t("mod_no_target", lang))
        return
    uid, name, _ = tgt
    await session.execute(
        delete(ReportAdmin).where(ReportAdmin.group_id == msg.chat.id, ReportAdmin.user_id == uid)
    )
    await session.commit()
    await msg.answer(t("delreport_done", lang, user=_mention(uid, name)))


@router.message(Command("reportlist"))
async def cmd_reportlist(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """@admin notify ro'yxatini ko'rish."""
    if msg.chat.type not in _GROUP:
        return
    if not await _is_admin(bot, msg.chat.id, msg.from_user.id if msg.from_user else 0):
        return
    lang = await _lang(msg, session)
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
        await msg.answer(t("reportlist_empty", lang))
        return
    lines = "\n".join(f'<a href="tg://user?id={uid}">{uid}</a>' for uid in rows)
    await msg.answer(t("reportlist_header", lang) + "\n" + lines)
