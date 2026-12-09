"""Guruh sozlamasi tekshiruvi (qaror G2-B): bot jim ishlamay qoladigan holatlarni topadi.

Begona guruhlardagi churn'ning asosiy sabablari: bot oddiy a'zo sifatida qo'shilgan (huquqsiz)
yoki kerakli admin huquqi yo'q. Qoidalar shu yerda (pure); o'qish: infrastructure; birlashtirish: presentation/checks.py.
"""

from __future__ import annotations

import html
from collections.abc import Mapping
from dataclasses import dataclass

from vectorguard.i18n import t

# Kritik huquqlar: ularsiz asosiy himoya ishlamaydi.
RIGHTS = (
    ("can_restrict_members", "chk_restrict"),  # captcha davomida mute, flood
    ("can_delete_messages", "chk_delete"),  # antiad, filtrlar, locks
    ("can_invite_users", "chk_invite"),  # join so'rovlarni approve/decline
)


@dataclass(frozen=True)
class Check:
    key: str
    ok: bool
    critical: bool = True


def build_checks(status: str, flags: Mapping[str, bool]) -> list[Check]:
    """status — bot a'zolik holati; flags — RIGHTS attributlari (attr -> bool)."""
    is_admin = status in ("administrator", "creator")
    checks = [Check("chk_admin", is_admin)]
    for attr, key in RIGHTS:
        checks.append(Check(key, is_admin and bool(flags.get(attr, False))))
    return checks


def guard_check(dm_joins: int) -> Check:
    """Guard tayinlanmagan: so'rovlar query_id'siz (DM fallback) kelyapti — tavsiya, kritik emas."""
    return Check("chk_guard", not dm_joins, critical=False)


def has_critical(checks: list[Check]) -> bool:
    return any(c.critical and not c.ok for c in checks)


def render(checks: list[Check], lang: str | None, title: str, add_url: str | None = None) -> str:
    lines = [t("health_title", lang, title=html.escape(title)), ""]
    for c in checks:
        mark = "✅" if c.ok else ("❌" if c.critical else "⚠️")
        lines.append(f"{mark} {t(c.key, lang)}")
    lines.append("")
    if has_critical(checks):
        lines.append(t("health_fix", lang))
        if add_url:
            lines.append(t("health_readd", lang, url=html.escape(add_url)))
    elif any(not c.ok for c in checks):
        lines.append(t("health_tip", lang))
    else:
        lines.append(t("health_ok", lang))
    return "\n".join(lines)
