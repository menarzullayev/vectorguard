import html
import logging
import pathlib

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, InputRichMessage, Message
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.bot.keyboards import start_keyboard
from vectorguard.bot.rich import esc, reply_rich, table
from vectorguard.db.models import Group
from vectorguard.i18n import t
from vectorguard.services.analytics import extended_stats
from vectorguard.services.user_lang import resolve_lang, set_user_lang

log = logging.getLogger(__name__)
router = Router(name="commands")

GUIDE_PHOTO = pathlib.Path(__file__).parent.parent.parent / "assets" / "guard.png"


async def _lang(msg: Message, session: AsyncSession) -> str:
    return await resolve_lang(session, msg.from_user)


async def _is_admin(msg: Message) -> bool:
    if msg.from_user is None:
        return False
    member = await msg.chat.get_member(msg.from_user.id)
    return member.status in ("administrator", "creator")


@router.message(Command("start"))
async def cmd_start(msg: Message, bot: Bot, session: AsyncSession) -> None:
    me = await bot.me()
    lang = await _lang(msg, session)
    await msg.answer(
        t("start", lang),
        reply_markup=start_keyboard(me.username or "", lang),
    )


@router.callback_query(lambda c: c.data == "guide")
async def cb_guide(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        if GUIDE_PHOTO.is_file():
            await query.message.answer_photo(
                FSInputFile(GUIDE_PHOTO), caption=t("guide", lang)
            )
        else:
            await query.message.answer(t("guide", lang))
    await query.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("ul:"))
async def cb_user_lang(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    code = query.data.split(":", 1)[1]  # type: ignore[union-attr]
    if query.from_user:
        await set_user_lang(session, query.from_user.id, code)
    me = await bot.me()
    if isinstance(query.message, Message):
        await query.message.edit_text(
            t("start", code),
            reply_markup=start_keyboard(me.username or "", code),
        )
    await query.answer()


async def _send_help(target: Message, bot: Bot, lang: str) -> None:
    """/help — native rich (custom-emoji kategoriyalar) + kategoriya tugmalari (drill-down)."""
    from vectorguard.bot import help_content as hc
    try:
        await bot.send_rich_message(
            chat_id=target.chat.id, rich_message=InputRichMessage(html=hc.help_html(lang)),
            reply_markup=hc.help_menu_kb(lang),
        )
    except TelegramAPIError:
        await target.answer(hc.help_plain(lang), reply_markup=hc.help_menu_kb(lang))


@router.message(Command("help"))
async def cmd_help(msg: Message, bot: Bot, session: AsyncSession) -> None:
    await _send_help(msg, bot, await _lang(msg, session))


@router.callback_query(lambda c: c.data == "start:help")
async def cb_start_help(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await _send_help(query.message, bot, lang)
    await query.answer()


@router.callback_query(lambda c: c.data == "help:menu")
async def cb_help_menu(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await _send_help(query.message, bot, lang)
    await query.answer()


@router.callback_query(lambda c: c.data is not None and c.data.startswith("help:cat:"))
async def cb_help_category(query: CallbackQuery, bot: Bot, session: AsyncSession) -> None:
    """Kategoriya tugmasi → o'sha kategoriyaning batafsil rich help'i (+ Orqaga)."""
    lang = await resolve_lang(session, query.from_user)
    if not isinstance(query.message, Message) or query.data is None:
        await query.answer()
        return
    from vectorguard.bot import help_content as hc
    key = query.data.split(":", 2)[2]
    try:
        await bot.send_rich_message(
            chat_id=query.message.chat.id,
            rich_message=InputRichMessage(html=hc.category_detail_html(lang, key)),
            reply_markup=hc.category_back_kb(lang),
        )
    except TelegramAPIError:
        await query.message.answer(
            hc.category_detail_plain(lang, key), reply_markup=hc.category_back_kb(lang)
        )
    await query.answer()


@router.callback_query(lambda c: c.data == "start:premium")
async def cb_start_premium(query: CallbackQuery, session: AsyncSession) -> None:
    from vectorguard.services.tiers import STAR_PRICES

    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.answer(
            t("start_premium_info", lang,
              core=STAR_PRICES["core"], premium=STAR_PRICES["premium"])
        )
    await query.answer()


@router.callback_query(lambda c: c.data == "start:clone")
async def cb_start_clone(query: CallbackQuery, session: AsyncSession) -> None:
    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.answer(t("start_clone_info", lang))
    await query.answer()


@router.message(Command("stats"))
async def cmd_stats(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return

    stats = await extended_stats(session, group_id=msg.chat.id)
    title = t("stats_title", lang, title=html.escape(msg.chat.title or ""))
    body = t("stats_ext_body", lang, **stats)
    s = stats
    rows = [
        (t("st_requests", lang), esc(s["total"])),
        (t("st_opened", lang), esc(s["opened"])),
        (t("st_approved", lang), f"<b>{esc(s['approved'])}</b> ({esc(s['conversion'])}%)"),
        (t("st_timeout", lang), esc(s["timeout"])),
        (t("st_declined", lang), esc(s["declined"])),
        (t("st_queued", lang), esc(s["queued"])),
        (t("st_via_dm", lang), esc(s["via_dm"])),
        (t("st_avg_slide", lang), esc(s["avg_slide"])),
        (t("st_joins_7d", lang), esc(s["joins_7d"])),
        (t("st_ads", lang), esc(s["ads"])),
        (t("st_floods", lang), esc(s["floods"])),
        (t("st_mod", lang),
         f"ban {esc(s['bans'])} · mute {esc(s['mutes'])} · kick {esc(s['kicks'])} · "
         f"warn {esc(s['warns'])}"),
    ]
    rich = f"<h3>{title}</h3>" + table([t("st_metric", lang), t("st_value", lang)], rows)
    await reply_rich(msg, rich, f"{title}\n\n{body}", private=False)


@router.message(Command("setwelcome"))
async def cmd_setwelcome(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return

    if not await _is_admin(msg):
        await msg.answer(t("only_admin", lang))
        return

    parts = msg.text.split(maxsplit=1) if msg.text else []
    if len(parts) < 2:
        await msg.answer(t("setwelcome_usage", lang))
        return

    group = await session.get(Group, msg.chat.id)
    if group is None:
        await msg.answer(t("group_not_found", lang))
        return

    group.welcome_message = parts[1]
    group.welcome_media_id = None
    group.welcome_media_type = None
    await session.commit()
    await msg.answer(t("welcome_saved", lang, text=html.escape(parts[1])))


@router.message(Command("rules"))
async def cmd_rules(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return
    group = await session.get(Group, msg.chat.id)
    if group and group.rules_text:
        await msg.answer(t("rules_show", lang, rules=html.escape(group.rules_text)))
    else:
        await msg.answer(t("rules_not_set", lang))


@router.message(Command("setrules"))
async def cmd_setrules(msg: Message, session: AsyncSession) -> None:
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return
    if not await _is_admin(msg):
        await msg.answer(t("only_admin", lang))
        return
    parts = msg.text.split(maxsplit=1) if msg.text else []
    if len(parts) < 2:
        await msg.answer(t("setrules_usage", lang))
        return
    group = await session.get(Group, msg.chat.id)
    if group is None:
        await msg.answer(t("group_not_found", lang))
        return
    group.rules_text = parts[1]
    await session.commit()
    await msg.answer(t("rules_saved", lang))
