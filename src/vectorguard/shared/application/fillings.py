"""W5 — Fillings: welcome/notes/rules/filter matnidagi {placeholder}'larni to'ldirish.

HTML-xavfsiz: admin shabloni ham, foydalanuvchi qiymatlari ham escape qilinadi;
{mention} esa ishonchli HTML (escape qilingan ism bilan qurilgan) sifatida qo'yiladi.

Qo'llab-quvvatlanadigan: {first} {last} {fullname} {name} {mention} {username}
{id} {userid} {chatname} {chat} {count} {membercount} {title}.
"""

from __future__ import annotations

import html
import re

_TOKEN = re.compile(r"\{(\w+)\}")

# Salomlashuv fillingi bo'lgan shablonlarga avtomatik "@user," prefiks qo'shmaymiz.
GREETING_TOKENS = ("mention", "first", "fullname", "name", "username")


def build_context(
    *,
    first: str = "",
    last: str | None = None,
    username: str | None = None,
    user_id: int = 0,
    chat_title: str = "",
    count: int | None = None,
) -> dict[str, str]:
    esc_first = html.escape(first or "")
    esc_last = html.escape(last or "")
    full = f"{first or ''} {last or ''}".strip()
    esc_full = html.escape(full) or esc_first
    label = esc_full or html.escape(username or "user")
    mention = f'<a href="tg://user?id={user_id}">{label}</a>'
    uname = f"@{html.escape(username)}" if username else mention
    esc_chat = html.escape(chat_title or "")
    cnt = str(count) if count is not None else ""
    return {
        "first": esc_first,
        "last": esc_last,
        "fullname": esc_full,
        "name": esc_first or esc_full,
        "mention": mention,
        "username": uname,
        "id": str(user_id),
        "userid": str(user_id),
        "chatname": esc_chat,
        "chat": esc_chat,
        "title": esc_chat,
        "count": cnt,
        "membercount": cnt,
    }


def apply_fillings(template: str, ctx: dict[str, str]) -> str:
    """Shablondagi literal qismlarni escape qiladi, {key}'larni ctx qiymatiga almashtiradi.

    Noma'lum {token} — literal (escape) holida qoladi (buzilmaydi).
    """
    out: list[str] = []
    last = 0
    for m in _TOKEN.finditer(template):
        out.append(html.escape(template[last : m.start()]))
        key = m.group(1).lower()
        out.append(ctx[key] if key in ctx else html.escape(m.group(0)))
        last = m.end()
    out.append(html.escape(template[last:]))
    return "".join(out)


def has_greeting(template: str) -> bool:
    """Shablonda salomlashuv fillingi bormi (bo'lsa avtomatik prefiks qo'shilmaydi)."""
    return any("{" + tok + "}" in template.lower() for tok in GREETING_TOKENS)
