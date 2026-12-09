"""Custom emoji registry (pure, in-memory): slotlar, ce(), icon(), emoji_map()."""

from __future__ import annotations

import html

from vectorguard.config import settings

DEFAULT_SLOTS: dict[str, tuple[str, str]] = {
    "tag": ("5296348778012361146", "🏷"),
    "eye": ("5253959125838090076", "👁"),
    # ── asosiy (curated, animatsion) ─────────────────────────────────────────
    "check": ("5260726538302660868", "✅"),
    "cross": ("5258226313285607065", "❌"),
    "hourglass": ("5258419835922030550", "⏳"),
    "door": ("5258084656674250503", "🚪"),
    "group": ("5258513401784573443", "👥"),
    "robot": ("5258093637450866522", "🤖"),
    "pin": ("5258461531464539536", "📌"),
    "bolt": ("5258152182150077732", "⚡"),
    "lock": ("5393302369024882368", "🔒"),
    "shield": ("5895483165182529286", "🛡"),
    "book": ("5255823399342587887", "📖"),
    "one": ("5794182096603847292", "1️⃣"),
    "two": ("5794303034292968945", "2️⃣"),
    "three": ("5794031944547178894", "3️⃣"),
    "wave": ("5247133031235329609", "👋"),
    "stats": ("5190806721286657692", "📊"),
    "timer": ("5947290074319162163", "⏱"),
    "party": ("4945206876255028064", "🎉"),
    "globe": ("5256211458227715194", "🌐"),
    # ── onboarding qo'shimchalari (packlardan avtomatik topilgan) ────────────
    "star": ("5458799228719472718", "🌟"),  # ⭐ o'rniga (packda ⭐ yo'q)
    "gem": ("5359719332542718652", "💎"),  # Premium
    "help": ("5220108512893344933", "🆘"),  # yordam (SOS)
    "news": ("5249231689695115145", "📰"),
    "unlock": ("6034962180875490251", "🔓"),
    "flag_uz": ("5449829434334912605", "🇺🇿"),
    "flag_ru": ("5449408995691341691", "🇷🇺"),
    "flag_en": ("5202196682497859879", "🇬🇧"),
    "chartup": ("5258391025281408576", "📈"),  # o'sish (analytics)
    "trash": ("5258130763148172425", "🗑"),  # o'chirish (forgetme tasdiq)
    "cancel": ("5872829476143894491", "🚫"),  # bekor qilish
    # ── /help kategoriya ikonlari ────────────────────────────────────────────
    "thumbsup": ("5992199545151295755", "👍"),  # reaksiya
    "search": ("5429571366384842791", "🔎"),  # filter
    "seclock": ("5472308992514464048", "🔐"),  # xavfsizlik
    "gear": ("5264961504905536443", "⚙️"),  # panel
    "key": ("6005570495603282482", "🔑"),  # maxfiylik
    # ── mayda kategoriya ikonlari (Rose kabi 30+ tugma) ──────────────────────
    "hammer": ("5875450995332353523", "🔨"),  # bans
    "mute": ("5258267368877989660", "🔇"),  # mutes
    "warning": ("5881702736843511327", "⚠️"),  # warnings
    "clipboard": ("5877597667231534929", "🗒"),  # modlog
    "note": ("5257965174979042426", "📝"),  # notes
    "palette": ("5814690801665446789", "🎨"),  # formatting
    "flood": ("6005799322870878528", "💧"),  # antiflood
    "package": ("5258134813302332906", "📦"),  # import/export
    "disable": ("5260264520080695245", "🔕"),  # disabling
    "info": ("5258503720928288433", "ℹ️"),  # misc
    "megaphone": ("5771695636411847302", "📢"),  # log channels (feature)
    "broom": ("5845947563601041174", "🧹"),  # clean commands (feature)
    "link": ("5877465816030515018", "🔗"),  # connections (feature)
}

_REGISTRY: dict[str, tuple[str, str]] = dict(DEFAULT_SLOTS)


def ce(name: str, *, use_custom: bool | None = None) -> str:
    """slot → custom emoji HTML (yoki oddiy fallback, agar use_custom_emoji=False)."""
    entry = _REGISTRY.get(name) or DEFAULT_SLOTS.get(name)
    if entry is None:
        return name
    cid, fallback = entry
    enabled = settings.use_custom_emoji if use_custom is None else use_custom
    # DB/admin-set qiymatlarni escape qilamiz (parse_mode=HTML injection oldini — root
    # ishonchli bo'lsa ham defense-in-depth: fallback yoki id buzuq bo'lsa xabar buzilmasin).
    if enabled:
        eid, efb = html.escape(cid, quote=True), html.escape(fallback)
        return f'<tg-emoji emoji-id="{eid}">{efb}</tg-emoji>'
    return html.escape(fallback)


def icon(name: str) -> str | None:
    """Inline tugma ikoni uchun custom_emoji_id (use_custom_emoji yoqilgan bo'lsa)."""
    if not settings.use_custom_emoji:
        return None
    entry = _REGISTRY.get(name) or DEFAULT_SLOTS.get(name)
    return entry[0] if entry else None


def emoji_map() -> dict[str, str]:
    """i18n format() uchun barcha slot nomlari → HTML/fallback."""
    return {name: ce(name) for name in _REGISTRY}


def set_slot(slot: str, emoji_id: str, fallback: str) -> None:
    """Registry'ni darhol yangilaydi (admin o'zgartirgach — DB commit'dan keyin)."""
    _REGISTRY[slot] = (emoji_id, fallback)


CUSTOM_EMOJI = DEFAULT_SLOTS


def slot_count() -> int:
    return len(_REGISTRY)
