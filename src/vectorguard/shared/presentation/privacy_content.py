"""Maxfiylik siyosati kontenti — data/privacy_policy.json'dan (single source of truth).

Bir joyda: in-bot /policy hujjati, /privacy menyu bo'limlari va WebApp API shu
moduldan o'qiydi. Sarlavhalar custom emoji (ce) bilan — shield-brend (Rose'dan farqli).
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

from vectorguard.i18n import normalize_lang
from vectorguard.shared.domain.emoji import ce

# src/vectorguard/data (JSON files), resolved from this file's location.
DATA_DIR = pathlib.Path(__file__).resolve().parents[2] / "data"
_DATA_FILE = DATA_DIR / "privacy_policy.json"
_TG_FILE = DATA_DIR / "policy_telegraph.json"

# Body bo'limlari tartibi (intro — yetakchi xat, alohida chiqadi; footer — oxirida).
SECTION_ORDER: tuple[str, ...] = (
    "contact",
    "collect",
    "why",
    "doWith",
    "doNot",
    "retention",
    "rights",
)

# Har bo'lim sarlavhasidagi custom-emoji sloti (emoji.py DEFAULT_SLOTS'dan).
SECTION_ICON: dict[str, str] = {
    "contact": "news",
    "collect": "book",
    "why": "bolt",
    "doWith": "stats",
    "doNot": "cross",
    "retention": "hourglass",
    "rights": "check",
    "footer": "pin",
}

# Telegram xabar chegarasi 4096 (raw HTML — parse qilinganidan uzun, ya'ni xavfsiz zaxira).
_CHUNK_LIMIT = 3800


def _load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return data


def _load_tg() -> dict[str, Any]:
    try:
        tg: dict[str, Any] = json.loads(_TG_FILE.read_text(encoding="utf-8"))
        return tg
    except Exception:
        return {}


_CONTENT: dict[str, Any] = _load()
_TELEGRAPH: dict[str, Any] = _load_tg()


def reload_content() -> None:
    """Data fayllarni qayta yuklaydi (test/redeploy/policybuild uchun)."""
    global _CONTENT, _TELEGRAPH
    _CONTENT = _load()
    _TELEGRAPH = _load_tg()


def telegraph_url(language_code: str | None) -> str | None:
    """Til uchun oldindan yaratilgan Telegraph Instant View sahifasi URL'i (yoki None)."""
    lang = _lang(language_code)
    page = _TELEGRAPH.get("pages", {}).get(lang) or _TELEGRAPH.get("pages", {}).get("en")
    url = page.get("url") if isinstance(page, dict) else None
    return url if isinstance(url, str) else None


def _lang(language_code: str | None) -> str:
    lang = normalize_lang(language_code)
    return lang if lang in _CONTENT["langs"] else "en"


def section(language_code: str | None, key: str) -> str:
    lang = _lang(language_code)
    return str(_CONTENT["langs"][lang].get(key, ""))


def heading(language_code: str | None, key: str) -> str:
    lang = _lang(language_code)
    hs: dict[str, str] = _CONTENT.get("headings", {}).get(key, {})
    return hs.get(lang) or hs.get("en") or key


def ui(language_code: str | None, key: str) -> str:
    lang = _lang(language_code)
    u: dict[str, str] = _CONTENT["ui"][lang]
    return u.get(key) or _CONTENT["ui"]["en"].get(key) or key


def raw_langs() -> dict[str, Any]:
    """WebApp API uchun barcha tillar + ui + sarlavhalar (xom JSON)."""
    return _CONTENT


def _section_block(language_code: str | None, key: str) -> str:
    """Bitta bo'lim: custom-emoji sarlavha + tana."""
    icon = SECTION_ICON.get(key, "shield")
    return f"{ce(icon)} <b>{heading(language_code, key)}</b>\n{section(language_code, key)}"


def section_message(language_code: str | None, key: str) -> str:
    """Menyu tugmasi bosilganda bitta bo'lim (sarlavha + tana) — oddiy xabar fallback."""
    return _section_block(language_code, key)


def section_html(language_code: str | None, key: str) -> str:
    """Bitta bo'lim → rich HTML (sendRichMessage): <h4> ikon+sarlavha + tana (<p>/<ul>)."""
    icon = ce(SECTION_ICON.get(key, "shield"))
    return f"<h4>{icon} {heading(language_code, key)}</h4>{_body_html(section(language_code, key))}"


def _body_html(text: str) -> str:
    """Bo'lim tanasi (matn, `\\n`, `• `, `<b>`) → HTML bloklar (<p>, <ul><li>)."""
    out: list[str] = []
    bullets: list[str] = []

    def flush() -> None:
        if bullets:
            out.append("<ul>" + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>")
            bullets.clear()

    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("• "):
            bullets.append(line[2:].strip())
        else:
            flush()
            out.append(f"<p>{line}</p>")
    flush()
    return "".join(out)


def full_html(language_code: str | None) -> str:
    """To'liq siyosat → BITTA rich HTML (Bot API 10.1 sendRichMessage uchun).

    <h3> sarlavha + <p> intro + har bo'lim <h4> + tana (<p>/<ul>). Telegram HTML'ni
    rich strukturaga (sarlavha/ro'yxat/blockquote) aylantiradi; 4096'dan katta.
    """
    title = _CONTENT["ui"][_lang(language_code)].get("menu_title", "VectorGuard")
    parts: list[str] = [
        f"<h3>{ce('shield')} {title}</h3>",
        f"<p>{section(language_code, 'intro')}</p>",
    ]
    # Har bo'lim — YIG'ILADIGAN (collapsible) <details>: sarlavhada custom-emoji ikon
    # + matn, bosilsa ochiladi. (tg-emoji rich summary'da saqlanadi — probe bilan tasdiq.)
    for key in (*SECTION_ORDER, "footer"):
        icon = ce(SECTION_ICON.get(key, "shield"))
        parts.append(
            f"<details><summary>{icon} {heading(language_code, key)}</summary>"
            f"{_body_html(section(language_code, key))}</details>"
        )
    return "\n".join(parts)


def full_document(language_code: str | None) -> list[str]:
    """To'liq siyosat hujjati — Telegram chegarasiga sig'adigan bo'laklar ro'yxati.

    Bo'linish faqat bo'lim chegarasida (hech qachon bo'lim o'rtasida em). Har bo'lak
    <=_CHUNK_LIMIT raw HTML belgi.
    """
    lang = _lang(language_code)
    title = _CONTENT["ui"][lang].get("menu_title", "VectorGuard Privacy")
    blocks: list[str] = [
        f"{ce('shield')} <b>{title}</b>\n\n{section(language_code, 'intro')}",
    ]
    for key in SECTION_ORDER:
        blocks.append(_section_block(language_code, key))
    # footer alohida (sarlavha bilan)
    blocks.append(
        f"{ce(SECTION_ICON['footer'])} <b>{heading(language_code, 'footer')}</b>\n"
        f"{section(language_code, 'footer')}"
    )

    chunks: list[str] = []
    cur = ""
    for b in blocks:
        candidate = b if not cur else f"{cur}\n\n{b}"
        if len(candidate) > _CHUNK_LIMIT and cur:
            chunks.append(cur)
            cur = b
        else:
            cur = candidate
    if cur:
        chunks.append(cur)
    return chunks
