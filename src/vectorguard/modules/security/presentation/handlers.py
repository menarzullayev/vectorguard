"""W4 — Captcha mode + Antiraid + per-guruh Antiflood config buyruqlari.

/captchamode /antiraid /autoantiraid /setflood /setfloodmode /setfloodtimer /clearflood.
"""

from __future__ import annotations

import logging

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import t
from vectorguard.modules.antiraid.application.antiraid import antiraid
from vectorguard.shared.infrastructure.antiflood import flood_config
from vectorguard.shared.infrastructure.moderation_helpers import _ensure_group
from vectorguard.shared.presentation.moderation_helpers import _fmt_dur, _guard, parse_duration

log = logging.getLogger(__name__)
router = Router(name="security")

_CAPTCHA_MODES = ("slider", "button", "math")
_FLOOD_ACTIONS = ("mute", "ban", "kick")


# ── Captcha turi ──────────────────────────────────────────────────────────────


@router.message(Command("captchamode"))
async def cmd_captchamode(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in _CAPTCHA_MODES:
        await msg.answer(t("captchamode_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.captcha_mode = parts[1].lower()
    await session.commit()
    await msg.answer(t("captchamode_set", lang, mode=parts[1].lower()))


# ── Antiraid ──────────────────────────────────────────────────────────────────


@router.message(Command("antiraid"))
async def cmd_antiraid(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    arg = parts[1].lower() if len(parts) > 1 else ""
    if arg == "off":
        antiraid.deactivate(msg.chat.id)
        await msg.answer(t("antiraid_off", lang))
        return
    dur = parse_duration(arg) if arg else None
    if arg and dur is None:  # noto'g'ri argument — jim default yoqmaymiz
        await msg.answer(t("antiraid_usage", lang))
        return
    minutes = int(dur.total_seconds() // 60) if dur else None
    antiraid.activate(msg.chat.id, minutes)
    left = antiraid.seconds_left(msg.chat.id)
    await msg.answer(t("antiraid_on", lang, min=max(1, left // 60)))


@router.message(Command("autoantiraid"))
async def cmd_autoantiraid(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in ("on", "off"):
        await msg.answer(t("autoantiraid_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.antiraid_auto = parts[1].lower() == "on"
    await session.commit()
    await msg.answer(t("autoantiraid_set", lang, state="ON" if grp.antiraid_auto else "OFF"))


# ── Per-guruh antiflood ───────────────────────────────────────────────────────


@router.message(Command("setflood"))
async def cmd_setflood(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.answer(t("setflood_usage", lang))
        return
    val = max(3, min(100, int(parts[1])))
    grp = await _ensure_group(session, msg)
    grp.flood_max = val
    await session.commit()
    flood_config.invalidate(msg.chat.id)
    await msg.answer(t("setflood_set", lang, n=val))


@router.message(Command("setfloodmode"))
async def cmd_setfloodmode(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    if len(parts) < 2 or parts[1].lower() not in _FLOOD_ACTIONS:
        await msg.answer(t("setfloodmode_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.flood_action = parts[1].lower()
    await session.commit()
    flood_config.invalidate(msg.chat.id)
    await msg.answer(t("setfloodmode_set", lang, action=parts[1].lower()))


@router.message(Command("setfloodtimer"))
async def cmd_setfloodtimer(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    parts = (msg.text or "").split()
    dur = parse_duration(parts[1]) if len(parts) > 1 else None
    if dur is None:
        await msg.answer(t("setfloodtimer_usage", lang))
        return
    grp = await _ensure_group(session, msg)
    grp.flood_mute = max(1, int(dur.total_seconds() // 60))
    await session.commit()
    flood_config.invalidate(msg.chat.id)
    await msg.answer(t("setfloodtimer_set", lang, dur=_fmt_dur(dur)))


@router.message(Command("clearflood"))
async def cmd_clearflood(msg: Message, bot: Bot, session: AsyncSession) -> None:
    g = await _guard(msg, bot, session)
    if g is None:
        return
    lang, _ = g
    grp = await _ensure_group(session, msg)
    grp.flood_max = grp.flood_window = grp.flood_mute = grp.flood_action = None
    await session.commit()
    flood_config.invalidate(msg.chat.id)
    await msg.answer(t("clearflood_done", lang))
