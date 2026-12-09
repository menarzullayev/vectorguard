"""Inline klaviaturalar — start menyusi (deep-link + guide)."""

from collections.abc import Sequence

from aiogram.enums import ButtonStyle
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestUsers,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from vectorguard.bot.emoji import icon as _icon
from vectorguard.config import settings
from vectorguard.db.models import Announcement
from vectorguard.i18n import t

# "Guruhga qo'shish" deep-link'da so'raladigan admin huquqlari (startgroup admin=).
# invite_users — join request'larni boshqarish (approve/decline) uchun ZARUR.
# manage_tags — a'zo teglarini tahrirlash (Bot API 9.5). anonymous YO'Q (anonimlik o'chiq).
ADMIN_RIGHTS = "+".join(
    [
        "change_info",
        "delete_messages",
        "invite_users",
        "restrict_members",
        "pin_messages",
        "promote_members",
        "manage_video_chats",
        "manage_chat",
        "manage_topics",
        "post_stories",
        "edit_stories",
        "delete_stories",
        "manage_tags",
    ]
)


def antiad_keyboard(ad_msg_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """Anti-reklama ogohlantirishidagi admin tugmalari (muhlat davomida).

    callback: `aw:s:<ad_msg_id>` (bu reklama) / `aw:h:<ad_msg_id>` (reklama emas).
    Kalit — REKLAMA xabarining id'si (ogohlantirishniki emas): shunda klaviaturani
    yuborishdan OLDIN qurish mumkin. chat_id callback'da kerak emas — u
    query.message.chat.id dan olinadi (qisqaroq payload; boshqa guruhga
    soxtalashtirib ta'sir qilib bo'lmaydi). Admin tekshiruvi handler ichida
    (bu prefiks _PANEL_PREFIXES da EMAS → PanelAuthMiddleware gate qilmaydi).
    """
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_ad_spam", language_code),
                    callback_data=f"aw:s:{ad_msg_id}",
                    icon_custom_emoji_id=_icon("trash"),
                    style=ButtonStyle.DANGER,
                ),
                InlineKeyboardButton(
                    text=t("btn_ad_ham", language_code),
                    callback_data=f"aw:h:{ad_msg_id}",
                    icon_custom_emoji_id=_icon("check"),
                    style=ButtonStyle.SUCCESS,
                ),
            ]
        ]
    )


def antiad_undo_keyboard(ad_msg_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """Enforcement'dan keyin — "xato edi" tugmasi (warn'ni bekor qiladi + o'rgatadi)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_ad_undo", language_code),
                    callback_data=f"aw:u:{ad_msg_id}",
                    icon_custom_emoji_id=_icon("cancel"),
                    style=ButtonStyle.SUCCESS,
                )
            ]
        ]
    )


def groups_keyboard(
    groups: list[tuple[int, str]], language_code: str | None
) -> InlineKeyboardMarkup:
    """Admin boshqaradigan guruhlar ro'yxati. (group_id, title)."""
    rows = [
        [InlineKeyboardButton(text=title or str(gid), callback_data=f"g:{gid}")]
        for gid, title in groups
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def panel_keyboard(
    group_id: int,
    language_code: str | None,
    clean_service: bool = False,
    filter_links: bool = False,
    admin_error: bool = True,
    anon_admin: bool = False,
    antiad: bool = False,
) -> InlineKeyboardMarkup:
    """Guruh boshqaruv paneli."""
    clean_key = "btn_clean_on" if clean_service else "btn_clean_off"
    links_key = "btn_links_on" if filter_links else "btn_links_off"
    ae_key = "btn_adminerror_on" if admin_error else "btn_adminerror_off"
    aa_key = "btn_anonadmin_on" if anon_admin else "btn_anonadmin_off"
    ad_key = "btn_antiad_on" if antiad else "btn_antiad_off"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_preset_soft", language_code),
                    callback_data=f"pre:{group_id}:soft",
                ),
                InlineKeyboardButton(
                    text=t("btn_preset_medium", language_code),
                    callback_data=f"pre:{group_id}:medium",
                ),
                InlineKeyboardButton(
                    text=t("btn_preset_strict", language_code),
                    callback_data=f"pre:{group_id}:strict",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_stats", language_code),
                    callback_data=f"p:stats:{group_id}",
                    icon_custom_emoji_id=_icon("stats"),
                ),
                InlineKeyboardButton(
                    text=t("btn_welcome", language_code),
                    callback_data=f"p:welcome:{group_id}",
                    icon_custom_emoji_id=_icon("wave"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_timeout", language_code),
                    callback_data=f"p:timeout:{group_id}",
                    icon_custom_emoji_id=_icon("timer"),
                ),
                InlineKeyboardButton(
                    text=t("btn_lang", language_code),
                    callback_data=f"p:lang:{group_id}",
                    icon_custom_emoji_id=_icon("globe"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_rules", language_code),
                    callback_data=f"p:rules:{group_id}",
                    icon_custom_emoji_id=_icon("book"),
                ),
                InlineKeyboardButton(
                    text=t(clean_key, language_code),
                    callback_data=f"cs:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(ad_key, language_code),
                    callback_data=f"ad:{group_id}",
                    icon_custom_emoji_id=_icon("shield"),
                ),
                InlineKeyboardButton(
                    text=t("btn_vtag", language_code),
                    callback_data=f"p:vtag:{group_id}",
                    icon_custom_emoji_id=_icon("tag"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(links_key, language_code),
                    callback_data=f"fl:{group_id}",
                ),
                InlineKeyboardButton(
                    text=t("btn_locks", language_code),
                    callback_data=f"p:locks:{group_id}",
                    icon_custom_emoji_id=_icon("lock"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(ae_key, language_code),
                    callback_data=f"ae:{group_id}",
                ),
                InlineKeyboardButton(
                    text=t(aa_key, language_code),
                    callback_data=f"aa:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_member", language_code),
                    callback_data=f"p:member:{group_id}",
                ),
                InlineKeyboardButton(
                    text=t("btn_announce", language_code),
                    callback_data=f"p:ann:{group_id}",
                ),
            ],
            [InlineKeyboardButton(text=t("btn_groups", language_code), callback_data="g:home")],
        ]
    )


# Panelda toggle qilinadigan eng keng tarqalgan qulflar (barcha turlar: /locktypes)
PANEL_LOCKS = ("url", "forward", "media", "sticker", "inline", "all")


def locks_keyboard(
    group_id: int, language_code: str | None, active: set[str]
) -> InlineKeyboardMarkup:
    """Qulf toggle sub-menyusi — umumiy qulflar 🔒/🔓 tugmalar bilan."""
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for lt in PANEL_LOCKS:
        mark = "🔒" if lt in active else "🔓"
        pair.append(InlineKeyboardButton(text=f"{mark} {lt}", callback_data=f"lk:{group_id}:{lt}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append(_back_row(group_id, language_code))
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _back_row(group_id: int, language_code: str | None) -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=t("btn_back", language_code), callback_data=f"g:{group_id}")]


def stats_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_live_widget", language_code),
                    callback_data=f"p:widget:{group_id}",
                    icon_custom_emoji_id=_icon("stats"),
                )
            ],
            _back_row(group_id, language_code),
        ]
    )


def welcome_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_welcome_preview", language_code),
                    callback_data=f"wp:{group_id}",
                    icon_custom_emoji_id=_icon("eye"),
                ),
                InlineKeyboardButton(
                    text=t("btn_welcome_clear", language_code),
                    callback_data=f"wc:{group_id}",
                ),
            ],
            _back_row(group_id, language_code),
        ]
    )


def rules_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_rules_clear", language_code),
                    callback_data=f"rc:{group_id}",
                )
            ],
            _back_row(group_id, language_code),
        ]
    )


def timeout_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    mins = (3, 5, 10, 15)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"{m} min", callback_data=f"ts:{group_id}:{m}")
                for m in mins
            ],
            _back_row(group_id, language_code),
        ]
    )


def lang_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    labels = [("uz", "🇺🇿 O'zbek"), ("ru", "🇷🇺 Русский"), ("en", "🇬🇧 English")]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=label, callback_data=f"ls:{group_id}:{code}")
                for code, label in labels
            ],
            _back_row(group_id, language_code),
        ]
    )


# (kod, ko'rinadigan yorliq, custom-emoji slot) — flag animatsion custom emoji sifatida
_LANG_FLAGS = [("uz", "UZ", "flag_uz"), ("ru", "RU", "flag_ru"), ("en", "EN", "flag_en")]


def _lang_row(current: str | None) -> list[InlineKeyboardButton]:
    """Til tanlash qatori — joriy til ✓ bilan belgilanadi."""
    from vectorguard.i18n import normalize_lang

    cur = normalize_lang(current)
    return [
        InlineKeyboardButton(
            text=f"{label} ✓" if code == cur else label,
            callback_data=f"ul:{code}",
            icon_custom_emoji_id=_icon(slot),  # animatsion flag (custom emoji)
        )
        for code, label, slot in _LANG_FLAGS
    ]


def start_keyboard(bot_username: str, language_code: str | None) -> InlineKeyboardMarkup:
    from vectorguard.services.growth import add_to_group_url

    add_url = add_to_group_url(bot_username, "start")
    rows = [
        [
            InlineKeyboardButton(
                text=t("btn_add", language_code),
                url=add_url,
                style=ButtonStyle.PRIMARY,
                icon_custom_emoji_id=_icon("shield"),
            )
        ],
    ]
    # Mini App dashboard (faqat webhook_base_url bo'lsa — HTTPS URL kerak)
    if settings.webhook_base_url:
        dash_url = settings.webhook_base_url.rstrip("/") + "/webapp/dashboard.html"
        rows.append(
            [
                InlineKeyboardButton(
                    text=t("btn_dashboard", language_code),
                    web_app=WebAppInfo(url=dash_url),
                    style=ButtonStyle.PRIMARY,  # 🔵 asosiy amal
                    icon_custom_emoji_id=_icon("stats"),
                )
            ]
        )
    # Monetizatsiya (Ikkilik: Premium tarif + white-label clone) — Rose'dan farqli:
    # bizda shield-brend, custom emoji, styled tugmalar; alohida qatorda ko'zga tashlanadi.
    rows.append(
        [
            InlineKeyboardButton(
                text=t("btn_premium", language_code),
                callback_data="start:premium",
                style=ButtonStyle.SUCCESS,  # 🟢 monetizatsiya
                icon_custom_emoji_id=_icon("star"),  # animatsion (⭐ matn o'rniga)
            ),
            InlineKeyboardButton(
                text=t("btn_clone", language_code),
                callback_data="start:clone",
                style=ButtonStyle.SUCCESS,  # 🟢 monetizatsiya
                icon_custom_emoji_id=_icon("robot"),
            ),
        ]
    )
    # Guide (vizual qo'llanma) + Help (buyruqlar ro'yxati)
    rows.append(
        [
            InlineKeyboardButton(
                text=t("btn_guide", language_code),
                callback_data="guide",
                style=ButtonStyle.SUCCESS,
                icon_custom_emoji_id=_icon("book"),
            ),
            InlineKeyboardButton(
                text=t("btn_help", language_code),
                callback_data="start:help",
                style=ButtonStyle.PRIMARY,  # 🔵
                icon_custom_emoji_id=_icon("help"),
            ),
        ]
    )
    # News kanal (agar sozlangan bo'lsa) + Maxfiylik (ishonch signali)
    util = []
    if settings.news_channel_url:
        util.append(
            InlineKeyboardButton(
                text=t("btn_news", language_code),
                url=settings.news_channel_url,
                style=ButtonStyle.SUCCESS,  # 🟢
                icon_custom_emoji_id=_icon("news"),
            )
        )
    util.append(
        InlineKeyboardButton(
            text=t("btn_privacy", language_code),
            callback_data="start:privacy",
            style=ButtonStyle.DANGER,  # 🔴 nozik/ishonch signali
            icon_custom_emoji_id=_icon("lock"),
        )
    )
    rows.append(util)
    rows.append(_lang_row(language_code))
    return InlineKeyboardMarkup(inline_keyboard=rows)


def setup_dm_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """A1 avto-setup DM uchun klaviatura: preset tez tanlash + toliq panel."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_preset_soft", language_code),
                    callback_data=f"pre:{group_id}:soft",
                ),
                InlineKeyboardButton(
                    text=t("btn_preset_medium", language_code),
                    callback_data=f"pre:{group_id}:medium",
                ),
                InlineKeyboardButton(
                    text=t("btn_preset_strict", language_code),
                    callback_data=f"pre:{group_id}:strict",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_wizard", language_code),
                    callback_data=f"wiz:{group_id}:start",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_live_widget", language_code),
                    callback_data=f"p:widget:{group_id}",
                    icon_custom_emoji_id=_icon("stats"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_open_panel", language_code),
                    callback_data=f"g:{group_id}",
                ),
            ],
        ]
    )


def wizard_lang_keyboard(group_id: int) -> InlineKeyboardMarkup:
    """A5 sehrgar 1-qadam: til tanlash."""
    labels = [("uz", "🇺🇿 O'zbek"), ("ru", "🇷🇺 Русский"), ("en", "🇬🇧 English")]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=lb, callback_data=f"wiz:{group_id}:lang:{c}")
                for c, lb in labels
            ],
        ]
    )


def wizard_preset_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """A5 sehrgar 2-qadam: himoya darajasi (A6: brend custom-emoji ikonkalar)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("preset_name_soft", language_code),
                    callback_data=f"wiz:{group_id}:preset:soft",
                    icon_custom_emoji_id=_icon("unlock"),
                ),
                InlineKeyboardButton(
                    text=t("preset_name_medium", language_code),
                    callback_data=f"wiz:{group_id}:preset:medium",
                    icon_custom_emoji_id=_icon("shield"),
                ),
                InlineKeyboardButton(
                    text=t("preset_name_strict", language_code),
                    callback_data=f"wiz:{group_id}:preset:strict",
                    icon_custom_emoji_id=_icon("lock"),
                ),
            ],
        ]
    )


def wizard_done_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """A5 sehrgar yakuni: welcome qo'shish yoki to'liq panel."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_welcome", language_code),
                    callback_data=f"p:welcome:{group_id}",
                    icon_custom_emoji_id=_icon("wave"),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t("btn_open_panel", language_code),
                    callback_data=f"g:{group_id}",
                ),
            ],
        ]
    )


def vtag_keyboard(group_id: int, language_code: str | None) -> InlineKeyboardMarkup:
    """B2 tasdiq-teg editori: o'chirish + orqaga."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_welcome_clear", language_code),
                    callback_data=f"vtc:{group_id}",
                )
            ],
            _back_row(group_id, language_code),
        ]
    )


def member_pick_keyboard(language_code: str | None) -> ReplyKeyboardMarkup:
    """Native a'zo tanlovchi (request_users) — reply klaviatura."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text=t("member_pick_btn", language_code),
                    request_users=KeyboardButtonRequestUsers(
                        request_id=1,
                        user_is_bot=False,
                        max_quantity=1,
                        request_name=True,
                        request_username=True,
                    ),
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def ma_actions_keyboard(
    group_id: int, user_id: int, language_code: str | None
) -> InlineKeyboardMarkup:
    """Tanlangan a'zoga amal: teg / ban / unban."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("btn_ma_tag", language_code),
                    callback_data=f"ma:tag:{group_id}:{user_id}",
                    icon_custom_emoji_id=_icon("tag"),
                ),
                InlineKeyboardButton(
                    text=t("btn_ma_ban", language_code),
                    callback_data=f"ma:ban:{group_id}:{user_id}",
                ),
                InlineKeyboardButton(
                    text=t("btn_ma_unban", language_code),
                    callback_data=f"ma:unban:{group_id}:{user_id}",
                ),
            ]
        ]
    )


def announcements_keyboard(
    group_id: int, anns: Sequence[Announcement], language_code: str | None
) -> InlineKeyboardMarkup:
    """Jadvalli e'lonlar ro'yxati: har biri toggle + o'chirish, + yangi qo'shish."""
    rows = []
    for a in anns:
        st = "✅" if a.enabled else "⚪"
        snip = (a.text or "").replace("\n", " ")[:18]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{st} {a.interval_hours}h: {snip}",
                    callback_data=f"ant:{group_id}:{a.id}",
                ),
                InlineKeyboardButton(text="🗑", callback_data=f"anr:{group_id}:{a.id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=t("btn_ann_add", language_code), callback_data=f"ana:{group_id}"
            )
        ]
    )
    rows.append(_back_row(group_id, language_code))
    return InlineKeyboardMarkup(inline_keyboard=rows)
