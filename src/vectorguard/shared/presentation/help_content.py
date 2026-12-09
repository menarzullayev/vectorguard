"""/help — Rose uslubidagi mayda kategoriyalar + drill-down (native rich).

Asosiy /help: qisqa intro + ~30 kategoriya tugmasi. Tugma bosilsa → o'sha
kategoriyaning batafsil rich help'i (har buyruq: <code>sintaksis</code> — tavsif).
Buyruq tavsiflari — data/help_commands.json (flat, workflow generatsiya qilgan, bir manba).
Doc-kategoriyalar (formatting/languages) — _DOC'dan.
"""

from __future__ import annotations

import html
import json
import pathlib
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from vectorguard.i18n import normalize_lang
from vectorguard.shared.domain.emoji import ce
from vectorguard.shared.domain.emoji import icon as _icon

# src/vectorguard/data (JSON files), resolved from this file's location.
DATA_DIR = pathlib.Path(__file__).resolve().parents[2] / "data"
_CMDS_FILE = DATA_DIR / "help_commands.json"

# (key, icon_slot, {til: nom}, "buyruq nomlari" | "") — buyruqsiz doc-kategoriya = _DOC.
HELP_CATEGORIES: list[tuple[str, str, dict[str, str], str]] = [
    (
        "antiad",
        "shield",
        {"uz": "Anti-reklama", "ru": "Антиреклама", "en": "Anti-ad"},
        "/antiad /antiadlevel /antiadmode /antiadgrace /spam /notspam /antiadtest /antiadstats "
        "/allowchannel /disallowchannel /allowchannels",
    ),
    (
        "admin",
        "group",
        {"uz": "Adminlar", "ru": "Админы", "en": "Admin"},
        "/promote /demote /adminlist /admincache /adminerror /anonadmin",
    ),
    ("bans", "hammer", {"uz": "Banlar", "ru": "Баны", "en": "Bans"}, "/ban /unban /tban /kick"),
    ("mutes", "mute", {"uz": "Ovozsizlik", "ru": "Мьюты", "en": "Mutes"}, "/mute /unmute /tmute"),
    (
        "warnings",
        "warning",
        {"uz": "Ogohlantirish", "ru": "Предупреждения", "en": "Warnings"},
        "/warn /unwarn /warns",
    ),
    ("purges", "trash", {"uz": "Tozalash", "ru": "Очистка", "en": "Purges"}, "/del /purge"),
    ("pin", "pin", {"uz": "Mahkamlash", "ru": "Закрепление", "en": "Pin"}, "/pin"),
    ("reports", "help", {"uz": "Shikoyatlar", "ru": "Жалобы", "en": "Reports"}, "/report"),
    ("modlog", "clipboard", {"uz": "Mod jurnali", "ru": "Журнал", "en": "Mod log"}, "/modlog"),
    (
        "logchannels",
        "megaphone",
        {"uz": "Log kanal", "ru": "Лог-канал", "en": "Log Channels"},
        "/setlog /unsetlog /logchannel",
    ),
    (
        "reactions",
        "thumbsup",
        {"uz": "Reaksiyalar", "ru": "Реакции", "en": "Reactions"},
        "/delreaction /purgereactions",
    ),
    (
        "locks",
        "lock",
        {"uz": "Qulflar", "ru": "Локи", "en": "Locks"},
        "/lock /unlock /locks /locktypes /lockaction",
    ),
    (
        "blocklist",
        "cancel",
        {"uz": "Blocklist", "ru": "Blocklist", "en": "Blocklist"},
        "/blocklist /addblocklist /unblocklist /blocklistmode",
    ),
    (
        "filters",
        "search",
        {"uz": "Filtrlar", "ru": "Фильтры", "en": "Filters"},
        "/filter /stop /filters",
    ),
    ("notes", "note", {"uz": "Eslatmalar", "ru": "Заметки", "en": "Notes"}, "/save /get /notes"),
    ("formatting", "palette", {"uz": "Formatlash", "ru": "Форматирование", "en": "Formatting"}, ""),
    ("captcha", "robot", {"uz": "CAPTCHA", "ru": "CAPTCHA", "en": "CAPTCHA"}, "/captchamode"),
    (
        "antiraid",
        "shield",
        {"uz": "Antireyd", "ru": "Антирейд", "en": "AntiRaid"},
        "/antiraid /autoantiraid",
    ),
    ("antiflood", "flood", {"uz": "Antiflud", "ru": "Антифлуд", "en": "Antiflood"}, "/setflood"),
    ("approval", "check", {"uz": "Ishonch", "ru": "Одобрение", "en": "Approval"}, "/approve"),
    (
        "federation",
        "globe",
        {"uz": "Federatsiya", "ru": "Федерации", "en": "Federations"},
        "/newfed /fban /unfban /joinfed /fedinfo /myfeds",
    ),
    (
        "greetings",
        "wave",
        {"uz": "Salomlashuv", "ru": "Приветствия", "en": "Greetings"},
        "/setwelcome /setgoodbye /cleanwelcome",
    ),
    ("rules", "book", {"uz": "Qoidalar", "ru": "Правила", "en": "Rules"}, "/setrules"),
    (
        "importexport",
        "package",
        {"uz": "Import/Eksport", "ru": "Импорт/Экспорт", "en": "Import/Export"},
        "/export /import",
    ),
    (
        "disabling",
        "disable",
        {"uz": "O'chirish", "ru": "Отключение", "en": "Disabling"},
        "/disable",
    ),
    (
        "cleancommands",
        "broom",
        {"uz": "Clean Commands", "ru": "Clean Commands", "en": "Clean Commands"},
        "/cleancommands",
    ),
    ("panel", "gear", {"uz": "Panel", "ru": "Панель", "en": "Panel"}, "/panel"),
    (
        "connections",
        "link",
        {"uz": "Ulanish", "ru": "Подключения", "en": "Connections"},
        "/connect /connection /disconnect",
    ),
    ("tier", "gem", {"uz": "Tarif", "ru": "Тариф", "en": "Tier"}, "/upgrade /subscription /clone"),
    (
        "privacy",
        "key",
        {"uz": "Maxfiylik", "ru": "Приватность", "en": "Privacy"},
        "/privacy /policy /getdata /forgetme",
    ),
    ("languages", "flag_uz", {"uz": "Tillar", "ru": "Языки", "en": "Languages"}, ""),
]

# Buyruqsiz doc-kategoriyalar (formatting/languages) — batafsil matn.
_DOC: dict[str, dict[str, str]] = {
    "formatting": {
        "uz": (
            "Welcome, note, filter va qoidalarda quyidagi o'rinbosarlardan foydalaning "
            "— ular avtomatik almashtiriladi:\n"
            "<code>{first}</code> <code>{last}</code> <code>{fullname}</code> "
            "<code>{name}</code> <code>{mention}</code> <code>{username}</code> "
            "<code>{id}</code> <code>{chatname}</code> <code>{count}</code>\n"
            "Matnda HTML (qalin, kursiv, havola) ham qo'llab-quvvatlanadi."
        ),
        "ru": (
            "В приветствиях, заметках, фильтрах и правилах используйте подстановки "
            "— они заменяются автоматически:\n"
            "<code>{first}</code> <code>{last}</code> <code>{fullname}</code> "
            "<code>{name}</code> <code>{mention}</code> <code>{username}</code> "
            "<code>{id}</code> <code>{chatname}</code> <code>{count}</code>\n"
            "Также поддерживается HTML (жирный, курсив, ссылки)."
        ),
        "en": (
            "In welcomes, notes, filters and rules use these fillings — replaced "
            "automatically:\n"
            "<code>{first}</code> <code>{last}</code> <code>{fullname}</code> "
            "<code>{name}</code> <code>{mention}</code> <code>{username}</code> "
            "<code>{id}</code> <code>{chatname}</code> <code>{count}</code>\n"
            "HTML (bold, italic, links) is also supported."
        ),
    },
    "languages": {
        "uz": (
            "VectorGuard 3 tilda ishlaydi: 🇺🇿 O'zbek · 🇷🇺 Русский · 🇬🇧 English.\n"
            "Tilni /start menyusidagi bayroq tugmalari orqali almashtiring — tanlov "
            "shaxsan siz uchun saqlanadi."
        ),
        "ru": (
            "VectorGuard работает на 3 языках: 🇺🇿 O'zbek · 🇷🇺 Русский · 🇬🇧 English.\n"
            "Меняйте язык кнопками-флагами в меню /start — выбор сохраняется лично для вас."
        ),
        "en": (
            "VectorGuard speaks 3 languages: 🇺🇿 O'zbek · 🇷🇺 Русский · 🇬🇧 English.\n"
            "Switch via the flag buttons in the /start menu — your choice is saved per user."
        ),
    },
}

_TITLE = {
    "uz": "VectorGuard — buyruqlar",
    "ru": "VectorGuard — команды",
    "en": "VectorGuard — commands",
}
_INTRO = {
    "uz": "Guruhingiz uchun to'liq boshqaruv boti. Kategoriyani tanlab, buyruqlar va "
    "ularning batafsil tavsifini ko'ring.",
    "ru": "Полноценный бот для управления группой. Выберите категорию, чтобы увидеть "
    "команды и их подробное описание.",
    "en": "A full group-management bot. Pick a category to see its commands and detailed "
    "descriptions.",
}
_FOOTER = {
    "uz": "To'liq vizual qo'llanma: \"Qanday ishlaydi\".",
    "ru": "Полное визуальное руководство — «Как это работает».",
    "en": 'Full visual guide: "How it works".',
}
_BACK = {"uz": "← Orqaga", "ru": "← Назад", "en": "← Back"}


def _lang(language_code: str | None) -> str:
    lang = normalize_lang(language_code)
    return lang if lang in ("uz", "ru", "en") else "en"


def _esc(s: str) -> str:
    # faqat & < > (Telegram qo'llaydigan) — apostrof/qo'shtirnoq escape QILINMAYDI.
    return html.escape(str(s), quote=False)


def _load_commands() -> dict[str, Any]:
    try:
        commands: dict[str, Any] = json.loads(_CMDS_FILE.read_text(encoding="utf-8")).get(
            "commands", {}
        )
        return commands
    except Exception:
        return {}


_COMMANDS: dict[str, Any] = _load_commands()


def reload_details() -> None:
    global _COMMANDS
    _COMMANDS = _load_commands()


# ── Asosiy /help (qisqa intro + kategoriya tugmalari) ─────────────────────────


def help_html(language_code: str | None) -> str:
    """Native rich HTML — qisqa intro (kategoriyalar tugmalarda)."""
    lang = _lang(language_code)
    return (
        f"<h3>{ce('book')} {_TITLE[lang]}</h3>"
        f"<p>{_esc(_INTRO[lang])}</p>"
        f"<p>{_esc(_FOOTER[lang])}</p>"
    )


def help_menu_kb(language_code: str | None) -> InlineKeyboardMarkup:
    """Kategoriya tugmalari (3/qator) → batafsil help (help:cat:<key>)."""
    lang = _lang(language_code)
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for key, ic, label, _cmds in HELP_CATEGORIES:
        row.append(
            InlineKeyboardButton(
                text=label[lang],
                callback_data=f"help:cat:{key}",
                icon_custom_emoji_id=_icon(ic),
            )
        )
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def help_plain(language_code: str | None) -> str:
    """Oddiy xabar fallback — qisqa intro (tugmalar bilan)."""
    lang = _lang(language_code)
    return f"{ce('book')} <b>{_TITLE[lang]}</b>\n\n{_INTRO[lang]}\n\n{_FOOTER[lang]}"


# ── Batafsil (drill-down) ─────────────────────────────────────────────────────


def _cat_meta(key: str) -> tuple[str, dict[str, str], str] | None:
    for k, ic, label, cmds in HELP_CATEGORIES:
        if k == key:
            return ic, label, cmds
    return None


def category_detail_html(language_code: str | None, key: str) -> str:
    """Kategoriya batafsil rich HTML: sarlavha + buyruqlar (kod+tavsif) yoki doc-matn."""
    lang = _lang(language_code)
    meta = _cat_meta(key)
    if meta is None:
        return f"<p>{_esc(key)}</p>"
    ic, label, cmds = meta
    head = f"<h3>{ce(ic)} {label[lang]}</h3>"
    if key in _DOC:  # doc-kategoriya (formatting/languages) — matn allaqachon HTML
        return f"{head}<p>{_DOC[key][lang]}</p>"
    lis = ""
    for name in cmds.split():
        entry = _COMMANDS.get(name)
        if entry:
            lis += f"<li><code>{_esc(entry['cmd'])}</code> — {_esc(entry.get(lang, ''))}</li>"
        else:
            lis += f"<li><code>{_esc(name)}</code></li>"
    return f"{head}<ul>{lis}</ul>" if lis else f"{head}<p>{_esc(cmds)}</p>"


def category_detail_plain(language_code: str | None, key: str) -> str:
    """Batafsil fallback — Telegram-HTML (<b>/<code>/•)."""
    lang = _lang(language_code)
    meta = _cat_meta(key)
    if meta is None:
        return _esc(key)
    ic, label, cmds = meta
    lines = [f"{ce(ic)} <b>{label[lang]}</b>"]
    if key in _DOC:
        lines.append(_DOC[key][lang])
        return "\n".join(lines)
    for name in cmds.split():
        entry = _COMMANDS.get(name)
        if entry:
            lines.append(f"<code>{_esc(entry['cmd'])}</code> — {_esc(entry.get(lang, ''))}")
        else:
            lines.append(f"<code>{_esc(name)}</code>")
    return "\n".join(lines)


def category_back_kb(language_code: str | None) -> InlineKeyboardMarkup:
    lang = _lang(language_code)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=_BACK[lang], callback_data="help:menu"),
            ]
        ]
    )
