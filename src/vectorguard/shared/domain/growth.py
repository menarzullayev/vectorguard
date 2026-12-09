"""W6 growth qoidalari (pure): konstantalar, referral ref parsing, deep-link URL, kogorta."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from vectorguard.shared.admin_rights import ADMIN_RIGHTS
from vectorguard.shared.domain.tiers import TierHolder, effective_tier

RETAIN_DAYS = 14

ACTIVE_WINDOW_DAYS = 7

REFERRAL_MIN_MEMBERS = 20

REFERRAL_REWARD_DAYS = 30

NEW_GROUP_WINDOW = timedelta(hours=1)

_REF_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

_REFERRAL_RE = re.compile(r"^r(\d{1,20})$")


def parse_ref(payload: str | None) -> tuple[str | None, int | None]:
    """`/start <payload>` → (ref, referrer_user_id). Yaroqsiz → (None, None)."""
    if not payload or not _REF_RE.match(payload) or payload == "true":
        return None, None
    m = _REFERRAL_RE.match(payload)
    return payload, (int(m.group(1)) if m else None)


def add_to_group_url(bot_username: str, ref: str = "true") -> str:
    """Admin huquqlari oldindan belgilangan "guruhga qo'shish" havolasi (+ kanal belgisi)."""
    return f"https://t.me/{bot_username}?startgroup={ref}&admin={ADMIN_RIGHTS}"


def referral_ref(user_id: int) -> str:
    return f"r{user_id}"


@dataclass
class Cohort:
    ref: str
    added: int = 0
    present: int = 0
    eligible: int = 0  # ≥14 kun oldin qo'shilgan
    retained: int = 0  # eligible + hali guruhda + oxirgi 7 kunda faol


class BrandingHolder(TierHolder, Protocol):
    @property
    def show_branding(self) -> bool | None: ...


def branding_enabled(group: BrandingHolder | None) -> bool:
    """ "@bot himoyasida" yozuvi: faqat amaldagi Premium o'chira oladi (muddati tugasa qaytadi)."""
    if group is None or group.show_branding:
        return True
    return effective_tier(group) != "premium"
