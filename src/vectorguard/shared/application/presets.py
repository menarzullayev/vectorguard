"""Himoya presetlari — bitta bosishda guruhni sozlash (yumshoq / o'rta / qattiq).

Yangi admin barcha qoidalarni qo'lda sozlashi shart emas: preset tanlasa, panel
toggle'lari va enforcement sozlamalari (antiflood, antiad, captcha, warn, link
filtri, service tozalash) birdan o'rnatiladi. Faqat himoya knoblariga tegadi —
welcome/rules/til/tarif/log/owner saqlanadi.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

LEVELS = ("soft", "medium", "strict")


@dataclass(frozen=True)
class Preset:
    # Panel toggle'lari
    clean_service: bool
    clean_commands: bool
    filter_links: bool
    admin_error: bool
    anon_admin: bool
    # Antiraid / captcha
    antiraid_auto: bool
    captcha_mode: str  # slider | button | math
    # Warn
    warn_limit: int
    warn_action: str  # mute | ban | kick
    warn_time_min: int
    # Antiflood
    flood_max: int
    flood_window: int
    flood_mute: int
    flood_action: str  # mute | ban | kick
    # Anti-reklama
    antiad_enabled: bool
    antiad_action: str | None  # None = warn (engine default)
    antiad_threshold: int | None  # None = engine DEFAULT_THRESHOLD (65)
    antiad_grace_sec: int | None  # None = engine default


# Qiymatlar enforcement enum'lariga mos (config.py / services.antiad.ACTIONS):
#   warn/flood_action: mute|ban|kick · antiad_action: delete|warn|mute|ban|kick
#   captcha_mode: hamma presetda math — yagona server-tekshiradigan rejim (slider/button
#   javobni klient o'zi "tasdiqlaydi"). antiad threshold default 65 (past = sezgir).
PRESETS: dict[str, Preset] = {
    # Yumshoq — minimal to'siq: botlar to'xtaydi, odamlarga xalaqit kam.
    "soft": Preset(
        clean_service=True,
        clean_commands=True,
        filter_links=False,
        admin_error=True,
        anon_admin=False,
        antiraid_auto=False,
        captcha_mode="math",
        warn_limit=4,
        warn_action="mute",
        warn_time_min=60,
        flood_max=15,
        flood_window=6,
        flood_mute=15,
        flood_action="mute",
        antiad_enabled=False,
        antiad_action=None,
        antiad_threshold=None,
        antiad_grace_sec=None,
    ),
    # O'rta — muvozanat (tavsiya): ko'p guruhlar uchun eng to'g'ri.
    "medium": Preset(
        clean_service=True,
        clean_commands=True,
        filter_links=True,
        admin_error=True,
        anon_admin=False,
        antiraid_auto=True,
        captcha_mode="math",
        warn_limit=3,
        warn_action="mute",
        warn_time_min=120,
        flood_max=10,
        flood_window=6,
        flood_mute=30,
        flood_action="mute",
        antiad_enabled=True,
        antiad_action="warn",
        antiad_threshold=65,
        antiad_grace_sec=60,
    ),
    # Qattiq — maksimal himoya: spam/reklama/floodga nol tolerantlik.
    "strict": Preset(
        clean_service=True,
        clean_commands=True,
        filter_links=True,
        admin_error=True,
        anon_admin=False,
        antiraid_auto=True,
        captcha_mode="math",
        warn_limit=2,
        warn_action="ban",
        warn_time_min=0,
        flood_max=6,
        flood_window=6,
        flood_mute=60,
        flood_action="ban",
        antiad_enabled=True,
        antiad_action="mute",
        antiad_threshold=50,
        antiad_grace_sec=0,
    ),
}


def preset_values(level: str) -> dict[str, Any]:
    """Preset maydonlari (Group ustunlari nomi -> qiymat). ValueError — noma'lum level."""
    p = PRESETS.get(level)
    if p is None:
        raise ValueError(f"unknown preset level: {level!r}")
    return asdict(p)
