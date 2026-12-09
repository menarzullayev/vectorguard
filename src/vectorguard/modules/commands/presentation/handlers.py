import html
import logging
import pathlib
import urllib.parse

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputRichMessage,
    Message,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vectorguard.config import settings
from vectorguard.i18n import t
from vectorguard.modules.setup_health.application import setup_health
from vectorguard.modules.setup_health.presentation.checks import check_group
from vectorguard.shared.application import growth as growth_app
from vectorguard.shared.application.tiers import effective_tier
from vectorguard.shared.domain import growth as growth_rules
from vectorguard.shared.infrastructure import activity
from vectorguard.shared.infrastructure import growth as growth_db
from vectorguard.shared.infrastructure.analytics import extended_stats
from vectorguard.shared.infrastructure.db.models import RULES_TEXT_MAX, WELCOME_MESSAGE_MAX, Group
from vectorguard.shared.infrastructure.user_lang import resolve_lang, set_user_lang
from vectorguard.shared.presentation.ephemeral import reply_private
from vectorguard.shared.presentation.keyboards import start_keyboard
from vectorguard.shared.presentation.rich import esc, reply_rich, table

log = logging.getLogger(__name__)
router = Router(name="commands")

GUIDE_PHOTO = pathlib.Path(__file__).parents[3] / "assets" / "guard.png"


async def _lang(msg: Message, session: AsyncSession) -> str:
    return await resolve_lang(session, msg.from_user)


async def _is_admin(msg: Message) -> bool:
    if msg.from_user is None:
        return False
    member = await msg.chat.get_member(msg.from_user.id)
    return member.status in ("administrator", "creator")


@router.message(Command("start"))
async def cmd_start(
    msg: Message, bot: Bot, session: AsyncSession, command: CommandObject | None = None
) -> None:
    if msg.chat.type in ("group", "supergroup") and command is not None and command.args:
        # Bot `?startgroup=<ref>` orqali qo'shildi — manba/referrer yoziladi, guruhga shovqin yo'q
        # (sozlash xabari egaga my_chat_member'da boradi).
        group = await session.get(Group, msg.chat.id)
        if group is not None:
            await growth_db.record_source(
                session, group, command.args, msg.from_user.id if msg.from_user else None
            )
        return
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
            await query.message.answer_photo(FSInputFile(GUIDE_PHOTO), caption=t("guide", lang))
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
    from vectorguard.shared.presentation import help_content as hc

    try:
        await bot.send_rich_message(
            chat_id=target.chat.id,
            rich_message=InputRichMessage(html=hc.help_html(lang)),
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
    from vectorguard.shared.presentation import help_content as hc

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
    from vectorguard.shared.application.tiers import STAR_PRICES

    lang = await resolve_lang(session, query.from_user)
    if isinstance(query.message, Message):
        await query.message.answer(
            t("start_premium_info", lang, core=STAR_PRICES["core"], premium=STAR_PRICES["premium"])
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
    act = await activity.summary(session, group_id=msg.chat.id)
    rows = [
        (t("st_mau", lang), f"<b>{esc(act['mau'])}</b>"),
        (t("st_reach", lang), esc(act["reach_30d"])),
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
        (
            t("st_mod", lang),
            f"ban {esc(s['bans'])} · mute {esc(s['mutes'])} · kick {esc(s['kicks'])} · "
            f"warn {esc(s['warns'])}",
        ),
    ]
    rich = f"<h3>{title}</h3>" + table([t("st_metric", lang), t("st_value", lang)], rows)
    await reply_rich(msg, rich, f"{title}\n\n{body}", private=False)


@router.message(Command("mau"))
async def cmd_mau(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Butun bot faolligi (DAU/WAU/MAU) — faqat ROOT adminlar, faqat shaxsiy chatda."""
    if (
        msg.chat.type != "private"
        or msg.from_user is None
        or msg.from_user.id not in settings.root_admins
    ):
        return
    lang = await _lang(msg, session)
    a = await activity.summary(session)
    head = [t("st_metric", lang), t("st_value", lang)]
    main = table(
        head,
        [
            (t("mau_dau", lang), esc(a["dau"])),
            (t("mau_wau", lang), esc(a["wau"])),
            (t("mau_mau", lang), f"<b>{esc(a['mau'])}</b>"),
            (t("mau_reach", lang), esc(a["reach_30d"])),
            (t("mau_total", lang), esc(a["total_ever"])),
        ],
    )
    kinds: dict[str, int] = a["by_kind_30d"]
    by_kind = table(head, [(esc(k), esc(n)) for k, n in sorted(kinds.items(), key=lambda x: -x[1])])
    titles = dict((await session.execute(select(Group.id, Group.title))).tuples().all())
    top = table(
        head, [(esc(titles.get(gid, gid)), esc(n)) for gid, n in await activity.top_groups(session)]
    )
    # Asosiy metrika (G1): manba bo'yicha ushlab qolingan begona guruhlar.
    cohorts = await growth_db.cohort_report(session, exclude_owners=settings.root_admins)
    cohort_tbl = table(
        t("mau_cohort_head", lang).split("|"),
        [
            (esc(c.ref), esc(c.added), esc(c.present), esc(c.eligible), f"<b>{esc(c.retained)}</b>")
            for c in cohorts
        ],
    )
    rich = (
        f"<h3>{t('mau_title', lang)}</h3>{main}"
        f"<h4>{t('mau_cohorts', lang)}</h4>{cohort_tbl}"
        f"<h4>{t('mau_by_kind', lang)}</h4>{by_kind}"
        f"<h4>{t('mau_top_groups', lang)}</h4>{top}"
        f"<p><i>{t('mau_note', lang)}</i></p>"
    )
    fallback = (
        f"{t('mau_title', lang)}\nDAU {a['dau']} · WAU {a['wau']} · MAU {a['mau']} · "
        f"reach {a['reach_30d']} · total {a['total_ever']}"
    )
    await reply_rich(msg, rich, fallback, private=False)


@router.message(Command("referral"))
async def cmd_referral(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """Egalar referali (G4b): shaxsiy "guruhga qo'shish" havolasi + statistika."""
    if msg.chat.type != "private" or msg.from_user is None:
        return
    lang = await _lang(msg, session)
    me = await bot.me()
    link = growth_rules.add_to_group_url(
        me.username or "", growth_rules.referral_ref(msg.from_user.id)
    )
    total, rewarded = await growth_db.referral_count(session, msg.from_user.id)
    share = (
        "https://t.me/share/url?url="
        + urllib.parse.quote(link, safe="")
        + "&text="
        + urllib.parse.quote(t("referral_share_text", lang), safe="")
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("btn_referral_share", lang), url=share)]]
    )
    await msg.answer(
        t(
            "referral_info",
            lang,
            link=html.escape(link),
            min=growth_rules.REFERRAL_MIN_MEMBERS,
            days=growth_rules.RETAIN_DAYS,
            reward=growth_rules.REFERRAL_REWARD_DAYS,
            total=total,
            rewarded=rewarded,
        ),
        reply_markup=kb,
    )


@router.message(Command("branding"))
async def cmd_branding(
    msg: Message, session: AsyncSession, command: CommandObject | None = None
) -> None:
    """G4-2: "@bot himoyasida" yozuvi. O'chirish — faqat Premium."""
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return
    if not await _is_admin(msg):
        await reply_private(msg, t("only_admin", lang))
        return
    group = await session.get(Group, msg.chat.id)
    if group is None:
        await reply_private(msg, t("group_not_found", lang))
        return
    arg = (command.args or "").strip().lower() if command else ""
    if arg in ("off", "0", "no"):
        if effective_tier(group) != "premium":
            await reply_private(msg, t("branding_premium_only", lang))
            return
        group.show_branding = False
    elif arg in ("on", "1", "yes"):
        group.show_branding = True
    await session.commit()
    from vectorguard.modules.antiad.infrastructure.antiad_cache import antiad_cache

    antiad_cache.invalidate(msg.chat.id)
    state = "ON" if growth_app.branding_enabled(group) else "OFF"
    await reply_private(msg, t("branding_state", lang, state=state))


@router.message(Command("health"))
async def cmd_health(msg: Message, bot: Bot, session: AsyncSession) -> None:
    """G2-B: botning shu guruhdagi sozlamasi (admin, huquqlar, guard) — faqat adminga."""
    lang = await _lang(msg, session)
    if msg.chat.type == "private":
        await msg.answer(t("only_group", lang))
        return
    if not await _is_admin(msg):
        await reply_private(msg, t("only_admin", lang))
        return
    checks = await check_group(bot, msg.chat.id, session)
    me = await bot.me()
    text = setup_health.render(
        checks, lang, msg.chat.title or "", growth_rules.add_to_group_url(me.username or "", "fix")
    )
    await reply_private(msg, text)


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

    group.welcome_message = parts[1][:WELCOME_MESSAGE_MAX]
    group.welcome_media_id = None
    group.welcome_media_type = None
    await session.commit()
    await msg.answer(t("welcome_saved", lang, text=html.escape(group.welcome_message or "")))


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
    group.rules_text = parts[1][:RULES_TEXT_MAX]
    await session.commit()
    await msg.answer(t("rules_saved", lang))
