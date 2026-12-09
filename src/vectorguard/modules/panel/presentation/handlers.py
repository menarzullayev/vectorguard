"""Admin boshqaruv paneli (shaxsiy chat) — guruh tanlash + inline sozlamalar.

Oqim: /panel → admin guruhlari ro'yxati → guruh tanlash → panel
      (Statistika · Welcome · Timeout · Til). Hammasi inline, xabar edit bilan.
"""

import contextlib
import html
import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from aiogram import BaseMiddleware, Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.i18n import SUPPORTED, t
from vectorguard.modules.announcements.application.announcements import accepts_new
from vectorguard.modules.announcements.infrastructure.announcements import (
    count_announcements,
    list_announcements,
    remove_announcement,
    toggle_announcement,
)
from vectorguard.modules.announcements.presentation.add import add_announcement
from vectorguard.modules.antiad.infrastructure.antiad_cache import antiad_cache
from vectorguard.modules.audit.infrastructure.audit import audit_admin
from vectorguard.shared.application.member_tags import sanitize_tag
from vectorguard.shared.application.presets import PRESETS
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.db.models import (
    RULES_TEXT_MAX,
    WELCOME_MESSAGE_MAX,
    Announcement,
    Group,
    Lock,
)
from vectorguard.shared.infrastructure.member_actions import ban_member, unban_member
from vectorguard.shared.infrastructure.member_tags import tag_member
from vectorguard.shared.infrastructure.user_lang import resolve_lang
from vectorguard.shared.presentation.keyboards import (
    announcements_keyboard,
    groups_keyboard,
    lang_keyboard,
    locks_keyboard,
    ma_actions_keyboard,
    member_pick_keyboard,
    panel_keyboard,
    rules_keyboard,
    stats_keyboard,
    timeout_keyboard,
    vtag_keyboard,
    welcome_keyboard,
    wizard_done_keyboard,
    wizard_lang_keyboard,
    wizard_preset_keyboard,
)
from vectorguard.shared.presentation.presets import apply_preset

log = logging.getLogger(__name__)
router = Router(name="panel")


class WelcomeFSM(StatesGroup):
    waiting = State()


class RulesFSM(StatesGroup):
    waiting = State()


class VTagFSM(StatesGroup):
    waiting = State()


class MemberFSM(StatesGroup):
    picking = State()


class AnnFSM(StatesGroup):
    text = State()
    interval = State()


# ── Helper'lar ────────────────────────────────────────────────────────────────


async def _admin_groups(session: AsyncSession, bot: Bot, user_id: int) -> list[tuple[int, str]]:
    """Foydalanuvchi admin/creator bo'lgan, bot hozir mavjud guruhlar."""
    result = await session.execute(select(Group).where(Group.bot_present.is_(True)))
    out: list[tuple[int, str]] = []
    for g in result.scalars().all():
        try:
            member = await bot.get_chat_member(g.id, user_id)
        except Exception:
            log.debug("get_chat_member failed group=%s", g.id, exc_info=True)
            continue
        if member.status in ("administrator", "creator"):
            out.append((g.id, g.title))
    return out


def _cb_data(query: CallbackQuery) -> str:
    """callback_data; the router filters guarantee it is set."""
    return query.data or ""


async def _is_group_admin(bot: Bot, group_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(group_id, user_id)
    except Exception:
        return False
    return member.status in ("administrator", "creator")


# Guruh-doir panel callback prefikslari — presser HAR SAFAR admin ekani tekshiriladi
# (aks holda demote qilingan/eski panel tugmasini ushlab turgan foydalanuvchi guruh
# sozlamalarini o'zgartira olardi — authz teshigi).
_PANEL_PREFIXES = (
    "wiz:",
    "pre:",
    "p:",
    "ts:",
    "ls:",
    "lk:",
    "wc:",
    "wp:",
    "rc:",
    "vtc:",
    "ana:",
    "ant:",
    "anr:",
    "cs:",
    "fl:",
    "ae:",
    "aa:",
    "ad:",
    "g:",
)


def _panel_group_id(data: str) -> int | None:
    """Panel callback_data'sidan guruh id'ini ajratadi (turli formatlar)."""
    if data == "g:home":
        return None
    if data.startswith("p:"):  # p:sub:GID
        tail = data.rsplit(":", 1)[1]
    elif data.startswith(_PANEL_PREFIXES):  # ts:GID:x, ls:GID:x, lk:GID:x, wc:GID, cs:GID, g:GID
        parts = data.split(":")
        tail = parts[1] if len(parts) > 1 else ""
    else:
        return None
    # `²` kabi belgilar .isdigit()=True bersa ham int() yiqilishi mumkin → None.
    if not tail.lstrip("-").isdigit():
        return None
    try:
        return int(tail)
    except ValueError:
        return None


class PanelAuthMiddleware(BaseMiddleware):
    """Panel callback'larida presser guruh admini ekanini majburlaydi (authz)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        # `g:home` guruhsiz (o'z guruhlar ro'yxati) — authz shart emas.
        if (
            isinstance(event, CallbackQuery)
            and event.data
            and event.data.startswith(_PANEL_PREFIXES)
            and event.data != "g:home"
        ):
            gid = _panel_group_id(event.data)
            bot = data.get("bot")
            # FAIL-CLOSED: gated callback'ning guruh id'ini parse qila olmasak
            # (soxta/buzilgan callback_data) — rad etamiz. Handler'lar int() bilan
            # kengroq parse qiladi, shuning uchun bu teshikni middleware'da yopamiz.
            if gid is None:
                await event.answer("⛔", show_alert=False)
                return None
            if (
                bot is not None
                and event.from_user is not None
                and (not await _is_group_admin(bot, gid, event.from_user.id))
            ):
                await event.answer("⛔", show_alert=False)
                return None  # STOP — handler'ga o'tkazmaymiz
        return await handler(event, data)


async def _lang(obj: Message | CallbackQuery, session: AsyncSession) -> str:
    return await resolve_lang(session, obj.from_user)


# ── /panel ────────────────────────────────────────────────────────────────────


@router.message(Command("panel"))
async def cmd_panel(msg: Message, bot: Bot, session: AsyncSession) -> None:
    if msg.chat.type != "private" or msg.from_user is None:
        return
    user_id = msg.from_user.id
    groups = await _admin_groups(session, bot, user_id)
    lang = await _lang(msg, session)
    if not groups:
        await msg.answer(t("no_groups", lang))
        return
    await msg.answer(t("choose_group", lang), reply_markup=groups_keyboard(groups, lang))


# ── Guruhlar ro'yxati / panel ───────────────────────────────────────────────


@router.callback_query(F.data == "g:home")
async def cb_home(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await _lang(query, session)
    groups = await _admin_groups(session, bot, query.from_user.id)
    if isinstance(query.message, Message):
        if groups:
            await query.message.edit_text(
                t("choose_group", lang), reply_markup=groups_keyboard(groups, lang)
            )
        else:
            await query.message.edit_text(t("no_groups", lang))
    await query.answer()


@router.callback_query(F.data.startswith("g:"))
async def cb_group(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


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


@router.callback_query(F.data.startswith("wiz:"))
async def cb_wizard(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """A5 sozlash sehrgari: til -> himoya darajasi -> tayyor (sof callback)."""
    parts = _cb_data(query).split(":")  # wiz:GID:action[:value]
    group_id = int(parts[1])
    action = parts[2] if len(parts) > 2 else ""
    value = parts[3] if len(parts) > 3 else ""
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group is None:
        await query.answer()
        return
    msg = query.message
    if action == "start":
        if isinstance(msg, Message):
            await msg.edit_text(
                t("wiz_step_lang", lang), reply_markup=wizard_lang_keyboard(group_id)
            )
    elif action == "lang":
        if value in SUPPORTED:
            group.language = value
            await session.commit()
            lang = value
        if isinstance(msg, Message):
            await msg.edit_text(
                t("wiz_step_preset", lang),
                reply_markup=wizard_preset_keyboard(group_id, lang),
            )
    elif action == "preset":
        if value in PRESETS:
            apply_preset(group, value)
            await session.commit()
            antiad_cache.invalidate(group_id)
        if isinstance(msg, Message):
            await msg.edit_text(
                t("wiz_done", lang, level=t(f"preset_name_{value}", lang)),
                reply_markup=wizard_done_keyboard(group_id, lang),
            )
    await query.answer()


@router.callback_query(F.data.startswith("pre:"))
async def cb_preset(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """Himoya preseti (yumshoq/orta/qattiq) - bir bosishda barcha qoidani sozlaydi.

    PanelAuthMiddleware + bu yerdagi qayta tekshiruv admin ekanini majburlaydi."""
    parts = _cb_data(query).split(":")  # pre:GID:level
    group_id = int(parts[1])
    level = parts[2] if len(parts) > 2 else ""
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group is None or level not in PRESETS:
        await query.answer()
        return
    apply_preset(group, level)
    await session.commit()
    antiad_cache.invalidate(group_id)
    await audit_admin(session, group_id, query.from_user.id, "cfg_preset", reason=level)
    from vectorguard.shared.infrastructure.core.metrics import onboarding_total

    onboarding_total.labels(stage="preset_applied").inc()
    title = html.escape(group.title)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer(
        t("preset_applied", lang, name=t(f"preset_name_{level}", lang)),
        show_alert=False,
    )


@router.callback_query(F.data.startswith("ad:"))
async def cb_antiad(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """Anti-reklama toggle. PanelAuthMiddleware admin ekanini tekshiradi; bu yerda
    ham qayta tekshiramiz (middleware chetlab o'tilsa ham himoya qolsin)."""
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group:
        group.antiad_enabled = not group.antiad_enabled
        await session.commit()
        antiad_cache.invalidate(group_id)
        await audit_admin(
            session,
            group_id,
            query.from_user.id,
            "cfg_antiad",
            reason="on" if group.antiad_enabled else "off",
        )
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


@router.callback_query(F.data.startswith("cs:"))
async def cb_clean(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group:
        group.clean_service = not group.clean_service
        await session.commit()
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


@router.callback_query(F.data.startswith("fl:"))
async def cb_links(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    from vectorguard.modules.filters.infrastructure.filter_cache import filter_cache

    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group:
        group.filter_links = not group.filter_links
        await session.commit()
        filter_cache.invalidate(group_id)  # kesh yangilansin
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


@router.callback_query(F.data.startswith("ae:"))
async def cb_adminerror(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group:
        group.admin_error = not group.admin_error
        await session.commit()
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


@router.callback_query(F.data.startswith("aa:"))
async def cb_anonadmin(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group:
        group.anon_admin = not group.anon_admin
        await session.commit()
    title = html.escape(group.title if group else str(group_id))
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("panel_title", lang, title=title),
            reply_markup=_panel_kb(group_id, lang, group),
        )
    await query.answer()


# ── Locks (qulflar sub-menyu) ─────────────────────────────────────────────────


async def _active_locks(session: AsyncSession, group_id: int) -> set[str]:
    return {
        lt
        for (lt,) in (
            await session.execute(select(Lock.lock_type).where(Lock.group_id == group_id))
        ).all()
    }


@router.callback_query(F.data.startswith("p:locks:"))
async def cb_locks(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    active = await _active_locks(session, group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("locks_panel_title", lang), reply_markup=locks_keyboard(group_id, lang, active)
        )
    await query.answer()


@router.callback_query(F.data.startswith("lk:"))
async def cb_lock_toggle(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    from vectorguard.modules.locks.presentation.handlers import lock_cache

    _, gid, lt = _cb_data(query).split(":")
    group_id = int(gid)
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    rows = (
        (await session.execute(select(Lock).where(Lock.group_id == group_id, Lock.lock_type == lt)))
        .scalars()
        .all()
    )
    if rows:
        for r in rows:  # ehtimoliy dublikatlarni ham to'liq o'chirish (toggle tiqilib qolmasin)
            await session.delete(r)
    else:
        session.add(Lock(group_id=group_id, lock_type=lt))
    await session.commit()
    lock_cache.invalidate(group_id)
    active = await _active_locks(session, group_id)
    if isinstance(query.message, Message):
        await query.message.edit_reply_markup(reply_markup=locks_keyboard(group_id, lang, active))
    await query.answer()


# ── Statistika ────────────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("p:widget:"))
async def cb_widget(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """C1 — admin DM'iga interaktiv dashboard widget yuboradi (Bot API 10.4)."""
    from vectorguard.shared.presentation.widgets import send_dashboard

    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    if group is None:
        await query.answer()
        return
    try:
        await send_dashboard(bot, query.from_user.id, group, session)
        await query.answer(t("widget_sent", lang), show_alert=False)
    except Exception:
        await query.answer(t("widget_fail", lang), show_alert=True)


@router.callback_query(F.data.startswith("p:member:"))
async def cb_member_start(
    query: CallbackQuery, state: FSMContext, bot: Bot, session: AsyncSession
) -> None:
    """Native tanlovchi orqali a'zo tanlashni boshlaydi."""
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    await state.set_state(MemberFSM.picking)
    await state.update_data(ma_group=group_id)
    await bot.send_message(
        query.from_user.id,
        t("member_pick_prompt", lang),
        reply_markup=member_pick_keyboard(lang),
    )
    await query.answer()


@router.message(StateFilter(MemberFSM.picking), F.users_shared)
async def on_users_shared(msg: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    from aiogram.types import ReplyKeyboardRemove

    data = await state.get_data()
    gid = data.get("ma_group")
    await state.clear()
    lang = await _lang(msg, session)
    if (
        gid is None
        or msg.from_user is None
        or not await _is_group_admin(bot, gid, msg.from_user.id)
    ):
        await msg.answer("⛔", reply_markup=ReplyKeyboardRemove())
        return
    us = msg.users_shared
    user = us.users[0] if us and us.users else None
    uid = user.user_id if user else (us.user_ids[0] if us and us.user_ids else None)
    if uid is None:
        await msg.answer(t("member_none", lang), reply_markup=ReplyKeyboardRemove())
        return
    name = html.escape(user.first_name) if user and user.first_name else str(uid)
    await msg.answer(
        t("ma_choose", lang, name=name, uid=uid),
        reply_markup=ma_actions_keyboard(gid, uid, lang),
    )


@router.callback_query(F.data.startswith("ma:"))
async def cb_member_action(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    parts = _cb_data(query).split(":")  # ma:action:gid:uid
    if len(parts) < 4:
        await query.answer()
        return
    action, gid, uid = parts[1], int(parts[2]), int(parts[3])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, gid, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, gid)
    ok = False
    if action == "tag":
        tag = group.verified_tag if (group and group.verified_tag) else "Verified"
        ok = await tag_member(bot.id, gid, uid, tag)
        done = "ma_done_tag"
    elif action == "ban":
        ok = await ban_member(bot.id, gid, uid)
        done = "ma_done_ban"
    elif action == "unban":
        ok = await unban_member(bot.id, gid, uid)
        done = "ma_done_unban"
    else:
        await query.answer()
        return
    if ok:
        await audit_admin(session, gid, query.from_user.id, f"member_{action}", target_id=uid)
    if isinstance(query.message, Message):
        await query.message.edit_text(t(done if ok else "ma_fail", lang, uid=uid))
    await query.answer()


def _ann_body(anns: Sequence[Announcement], lang: str) -> str:
    body = t("ann_list_title", lang, n=len(anns))
    if not anns:
        body += "\n\n" + t("ann_empty", lang)
    return body


@router.callback_query(F.data.startswith("p:ann:"))
async def cb_ann_list(query: CallbackQuery, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    anns = await list_announcements(session, group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            _ann_body(anns, lang),
            reply_markup=announcements_keyboard(group_id, anns, lang),
        )
    await query.answer()


@router.callback_query(F.data.startswith("ana:"))
async def cb_ann_add(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not accepts_new(await count_announcements(session, group_id)):
        await query.answer(t("ann_limit", lang), show_alert=True)
        return
    await state.set_state(AnnFSM.text)
    await state.update_data(ann_group=group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(t("ann_add_text", lang))
    await query.answer()


@router.message(StateFilter(AnnFSM.text), F.text, ~F.text.startswith("/"))
async def ann_text_received(
    msg: Message, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    data = await state.get_data()
    gid = data.get("ann_group")
    lang = await _lang(msg, session)
    if (
        gid is None
        or msg.from_user is None
        or not await _is_group_admin(bot, gid, msg.from_user.id)
    ):
        await state.clear()
        return
    await state.update_data(ann_text=msg.text)
    await state.set_state(AnnFSM.interval)
    await msg.answer(t("ann_add_interval", lang))


@router.message(StateFilter(AnnFSM.interval), F.text, ~F.text.startswith("/"))
async def ann_interval_received(
    msg: Message, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    data = await state.get_data()
    gid = data.get("ann_group")
    text = data.get("ann_text")
    lang = await _lang(msg, session)
    if (
        gid is None
        or text is None
        or msg.from_user is None
        or not await _is_group_admin(bot, gid, msg.from_user.id)
    ):
        await state.clear()
        return
    raw = (msg.text or "").strip()
    if not raw.isdigit() or not (1 <= int(raw) <= 720):
        await msg.answer(t("ann_bad_interval", lang))
        return
    await state.clear()
    a = await add_announcement(session, gid, text, int(raw), msg.from_user.id)
    if a is None:
        await msg.answer(t("ann_limit", lang))
        return
    await audit_admin(session, gid, msg.from_user.id, "ann_add", reason=f"iv={a.interval_hours}")
    await msg.answer(t("ann_added", lang, iv=a.interval_hours))


@router.callback_query(F.data.startswith("ant:"))
async def cb_ann_toggle(query: CallbackQuery, session: AsyncSession) -> None:
    parts = _cb_data(query).split(":")  # ant:gid:id
    gid, aid = int(parts[1]), int(parts[2])
    lang = await _lang(query, session)
    await toggle_announcement(session, aid, gid)
    await audit_admin(session, gid, query.from_user.id, "ann_toggle", reason=f"id={aid}")
    anns = await list_announcements(session, gid)
    if isinstance(query.message, Message):
        with contextlib.suppress(Exception):
            await query.message.edit_reply_markup(
                reply_markup=announcements_keyboard(gid, anns, lang)
            )
    await query.answer()


@router.callback_query(F.data.startswith("anr:"))
async def cb_ann_remove(query: CallbackQuery, session: AsyncSession) -> None:
    parts = _cb_data(query).split(":")  # anr:gid:id
    gid, aid = int(parts[1]), int(parts[2])
    lang = await _lang(query, session)
    await remove_announcement(session, aid, gid)
    await audit_admin(session, gid, query.from_user.id, "ann_remove", reason=f"id={aid}")
    anns = await list_announcements(session, gid)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            _ann_body(anns, lang),
            reply_markup=announcements_keyboard(gid, anns, lang),
        )
    await query.answer()


@router.callback_query(F.data.startswith("p:stats:"))
async def cb_stats(query: CallbackQuery, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    stats = await extended_stats(session, group_id=group_id)
    body = t("stats_ext_body", lang, **stats)
    if isinstance(query.message, Message):
        await query.message.edit_text(body, reply_markup=stats_keyboard(group_id, lang))
    await query.answer()


# ── Welcome (FSM) ─────────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("p:vtag:"))
async def cb_vtag(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    current = (
        html.escape(group.verified_tag) if group and group.verified_tag else t("vtag_none", lang)
    )
    await state.set_state(VTagFSM.waiting)
    await state.update_data(group_id=group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("vtag_prompt", lang, current=current),
            reply_markup=vtag_keyboard(group_id, lang),
        )
    await query.answer()


@router.message(StateFilter(VTagFSM.waiting), F.text, ~F.text.startswith("/"))
async def vtag_received(msg: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    data = await state.get_data()
    group_id = data.get("group_id")
    await state.clear()
    lang = await _lang(msg, session)
    group = await session.get(Group, group_id) if group_id else None
    if group is None:
        return
    group_id = group.id
    if msg.from_user is None or not await _is_group_admin(bot, group_id, msg.from_user.id):
        return
    tag = sanitize_tag(msg.text or "")
    if not tag:
        await msg.answer(t("vtag_invalid", lang))
        return
    group.verified_tag = tag
    await session.commit()
    await audit_admin(session, group_id, msg.from_user.id, "cfg_vtag", reason=tag)
    await msg.answer(t("vtag_saved", lang, name=html.escape(tag)))


@router.callback_query(F.data.startswith("vtc:"))
async def cb_vtag_clear(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    await state.clear()
    group = await session.get(Group, group_id)
    if group:
        group.verified_tag = None
        await session.commit()
        await audit_admin(session, group_id, query.from_user.id, "cfg_vtag_clear")
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("vtag_cleared", lang), reply_markup=stats_keyboard(group_id, lang)
        )
    await query.answer()


@router.callback_query(F.data.startswith("p:welcome:"))
async def cb_welcome(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    current = (
        html.escape(group.welcome_message)
        if group and group.welcome_message
        else t("welcome_none", lang)
    )
    await state.set_state(WelcomeFSM.waiting)
    await state.update_data(group_id=group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("welcome_prompt", lang, current=current),
            reply_markup=welcome_keyboard(group_id, lang),
        )
    await query.answer()


@router.message(StateFilter(WelcomeFSM.waiting), F.text, ~F.text.startswith("/"))
async def welcome_received(
    msg: Message, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    data = await state.get_data()
    group_id = data.get("group_id")
    await state.clear()
    lang = await _lang(msg, session)
    group = await session.get(Group, group_id) if group_id else None
    if group is None:
        return
    group_id = group.id
    if msg.from_user is None or not await _is_group_admin(bot, group_id, msg.from_user.id):
        return  # FSM'ga kirgandan keyin demote qilingan bo'lishi mumkin — yozishni bloklaymiz
    # Matnli welcome — mavjud media almashtiriladi (toza matn rejimiga o'tadi).
    group.welcome_message = msg.text[:WELCOME_MESSAGE_MAX] if msg.text is not None else None
    group.welcome_media_id = None
    group.welcome_media_type = None
    await session.commit()
    await msg.answer(t("welcome_saved", lang, text=html.escape(msg.text or "")))


@router.message(StateFilter(WelcomeFSM.waiting), F.photo | F.video | F.animation)
async def welcome_media_received(
    msg: Message, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    data = await state.get_data()
    group_id = data.get("group_id")
    await state.clear()
    lang = await _lang(msg, session)
    group = await session.get(Group, group_id) if group_id else None
    if group is None:
        return
    group_id = group.id
    if msg.from_user is None or not await _is_group_admin(bot, group_id, msg.from_user.id):
        return  # demote-mid-FSM himoyasi
    if msg.photo:
        group.welcome_media_id, group.welcome_media_type = msg.photo[-1].file_id, "photo"
    elif msg.video:
        group.welcome_media_id, group.welcome_media_type = msg.video.file_id, "video"
    elif msg.animation:
        group.welcome_media_id, group.welcome_media_type = msg.animation.file_id, "animation"
    group.welcome_message = (
        msg.caption[:WELCOME_MESSAGE_MAX] if msg.caption is not None else None
    )  # media caption
    await session.commit()
    await msg.answer(t("welcome_media_saved", lang))


@router.callback_query(F.data.startswith("wp:"))
async def cb_welcome_preview(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """Welcome preview — adminga yangi a'zo ko'radigan welcome'ni DM'da yuboradi."""
    from vectorguard.shared.application.fillings import apply_fillings, build_context, has_greeting
    from vectorguard.shared.domain.emoji import ce

    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    if not await _is_group_admin(bot, group_id, query.from_user.id):
        await query.answer("⛔", show_alert=False)
        return
    group = await session.get(Group, group_id)
    if group is None or (not group.welcome_message and not group.welcome_media_id):
        await query.answer(t("welcome_preview_none", lang), show_alert=False)
        return
    u = query.from_user
    ctx = build_context(
        first=u.first_name or "",
        last=u.last_name,
        username=u.username,
        user_id=u.id,
        chat_title=group.title or "",
    )
    raw = group.welcome_message or ""
    caption = apply_fillings(raw, ctx) if raw else ""
    if not has_greeting(raw):
        prefix = f"{ce('party')} {ctx['mention']}"
        caption = f"{prefix}, {caption}" if caption else prefix
    try:
        await bot.send_message(u.id, t("welcome_preview_header", lang))
        mid, mt = group.welcome_media_id, group.welcome_media_type
        if mid and mt == "photo":
            await bot.send_photo(u.id, mid, caption=caption or None)
        elif mid and mt == "video":
            await bot.send_video(u.id, mid, caption=caption or None)
        elif mid and mt == "animation":
            await bot.send_animation(u.id, mid, caption=caption or None)
        elif caption:
            await bot.send_message(u.id, caption)
        await query.answer()
    except Exception:
        await query.answer(t("welcome_preview_fail", lang), show_alert=True)


@router.callback_query(F.data.startswith("wc:"))
async def cb_welcome_clear(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    await state.clear()
    group = await session.get(Group, group_id)
    if group:
        group.welcome_message = None
        group.welcome_media_id = None
        group.welcome_media_type = None
        await session.commit()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("welcome_cleared", lang), reply_markup=stats_keyboard(group_id, lang)
        )
    await query.answer()


# ── Rules (FSM) ───────────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("p:rules:"))
async def cb_rules(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    current = html.escape(group.rules_text) if group and group.rules_text else t("rules_none", lang)
    await state.set_state(RulesFSM.waiting)
    await state.update_data(group_id=group_id)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("rules_prompt", lang, current=current),
            reply_markup=rules_keyboard(group_id, lang),
        )
    await query.answer()


@router.message(StateFilter(RulesFSM.waiting), F.text, ~F.text.startswith("/"))
async def rules_received(msg: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    data = await state.get_data()
    group_id = data.get("group_id")
    await state.clear()
    lang = await _lang(msg, session)
    group = await session.get(Group, group_id) if group_id else None
    if group is None:
        return
    group_id = group.id
    if msg.from_user is None or not await _is_group_admin(bot, group_id, msg.from_user.id):
        return  # demote-mid-FSM himoyasi
    group.rules_text = msg.text[:RULES_TEXT_MAX] if msg.text is not None else None
    await session.commit()
    await msg.answer(t("rules_saved", lang))


@router.callback_query(F.data.startswith("rc:"))
async def cb_rules_clear(query: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).split(":", 1)[1])
    lang = await _lang(query, session)
    await state.clear()
    group = await session.get(Group, group_id)
    if group:
        group.rules_text = None
        await session.commit()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("rules_cleared", lang), reply_markup=stats_keyboard(group_id, lang)
        )
    await query.answer()


# ── Timeout ───────────────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("p:timeout:"))
async def cb_timeout(query: CallbackQuery, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    cur = group.verify_timeout_min if group else 5
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("timeout_title", lang, min=cur), reply_markup=timeout_keyboard(group_id, lang)
        )
    await query.answer()


@router.callback_query(F.data.startswith("ts:"))
async def cb_timeout_set(query: CallbackQuery, session: AsyncSession) -> None:
    _, gid, minutes = _cb_data(query).split(":")
    group_id, mins = int(gid), int(minutes)
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    if group:
        group.verify_timeout_min = mins
        await session.commit()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("timeout_set", lang, min=mins), reply_markup=stats_keyboard(group_id, lang)
        )
    await query.answer()


# ── Til ───────────────────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith("p:lang:"))
async def cb_lang(query: CallbackQuery, session: AsyncSession) -> None:
    group_id = int(_cb_data(query).rsplit(":", 1)[1])
    lang = await _lang(query, session)
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("lang_title", lang), reply_markup=lang_keyboard(group_id, lang)
        )
    await query.answer()


@router.callback_query(F.data.startswith("ls:"))
async def cb_lang_set(query: CallbackQuery, session: AsyncSession) -> None:
    _, gid, code = _cb_data(query).split(":")
    group_id = int(gid)
    lang = await _lang(query, session)
    group = await session.get(Group, group_id)
    if group:
        group.language = code
        await session.commit()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("lang_set", lang), reply_markup=stats_keyboard(group_id, lang)
        )
    await query.answer()
