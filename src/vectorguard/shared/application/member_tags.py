"""B2 — Member Tag qoidasi (pure): teg matnini Telegram talabiga moslash.

Teg: 0-16 belgi, emoji yo'q. Yuborish: shared/infrastructure/member_tags.py.
"""

from __future__ import annotations

import unicodedata

TAG_MAX = 16


def sanitize_tag(raw: str) -> str:
    """Tegni Telegram talabiga moslaydi.

    Harf (L*), raqam (N*), tinish (P*) va bo'sh joy saqlanadi; emoji/belgi (S*),
    boshqaruv (C*) va diakritik bo'lmagan belgilar olib tashlanadi; 16 belgigacha
    qisqartiriladi. Bo'sh qaytsa — yaroqsiz (chaqiruvchi rad etadi).
    """
    out: list[str] = []
    for ch in (raw or "").strip():
        if ch == " " or unicodedata.category(ch)[0] in ("L", "N", "P"):
            out.append(ch)
    return "".join(out).strip()[:TAG_MAX]
