"""W6 growth: "@bot himoyasida" yozuvi qoidasi (pure).

DB: shared/infrastructure/growth.py. Konstantalar, ref, kogorta: shared/domain/growth.py.
"""

from __future__ import annotations

from typing import Protocol

from vectorguard.shared.application.tiers import TierHolder, effective_tier
from vectorguard.shared.domain.growth import add_to_group_url


class BrandingHolder(TierHolder, Protocol):
    @property
    def show_branding(self) -> bool | None: ...


def branding_enabled(group: BrandingHolder | None) -> bool:
    """ "@bot himoyasida" yozuvi: faqat amaldagi Premium o'chira oladi (muddati tugasa qaytadi)."""
    if group is None or group.show_branding:
        return True
    return effective_tier(group) != "premium"


def branding_html(lang: str | None, bot_username: str, ref: str) -> str:
    """Bot xabari oxiriga qo'shiladigan viral yozuv (qaror G4-2)."""
    import html

    from vectorguard.i18n import t

    url = add_to_group_url(bot_username, ref)
    return "\n\n" + t("branding", lang, bot=html.escape(bot_username), url=html.escape(url))
