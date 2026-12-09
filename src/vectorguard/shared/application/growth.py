"""W6 growth: "@bot himoyasida" yozuvi qoidasi (pure).

DB: shared/infrastructure/growth.py. Konstantalar, ref, kogorta: shared/domain/growth.py.
"""

from __future__ import annotations

from vectorguard.shared.domain.growth import add_to_group_url


def branding_html(lang: str | None, bot_username: str, ref: str) -> str:
    """Bot xabari oxiriga qo'shiladigan viral yozuv (qaror G4-2)."""
    import html

    from vectorguard.i18n import t

    url = add_to_group_url(bot_username, ref)
    return "\n\n" + t("branding", lang, bot=html.escape(bot_username), url=html.escape(url))
