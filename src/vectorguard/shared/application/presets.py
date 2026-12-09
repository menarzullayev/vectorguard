"""Himoya presetlari — bitta bosishda guruhni sozlash (yumshoq / o'rta / qattiq).

Yangi admin barcha qoidalarni qo'lda sozlashi shart emas: preset tanlasa, panel
toggle'lari va enforcement sozlamalari (antiflood, antiad, captcha, warn, link
filtri, service tozalash) birdan o'rnatiladi. Faqat himoya knoblariga tegadi —
welcome/rules/til/tarif/log/owner saqlanadi.
"""

from __future__ import annotations

from dataclasses import dataclass

from vectorguard.shared.infrastructure.db.models import Group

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


def apply_preset(group: Group, level: str) -> None:
    """Preset qiymatlarini Group obyektiga yozadi (commit chaqiruvchida).

    ValueError — noma'lum level. Faqat himoya maydonlariga tegadi.
    """
    p = PRESETS.get(level)
    if p is None:
        raise ValueError(f"unknown preset level: {level!r}")
    group.clean_service = p.clean_service
    group.clean_commands = p.clean_commands
    group.filter_links = p.filter_links
    group.admin_error = p.admin_error
    group.anon_admin = p.anon_admin
    group.antiraid_auto = p.antiraid_auto
    group.captcha_mode = p.captcha_mode
    group.warn_limit = p.warn_limit
    group.warn_action = p.warn_action
    group.warn_time_min = p.warn_time_min
    group.flood_max = p.flood_max
    group.flood_window = p.flood_window
    group.flood_mute = p.flood_mute
    group.flood_action = p.flood_action
    group.antiad_enabled = p.antiad_enabled
    group.antiad_action = p.antiad_action
    group.antiad_threshold = p.antiad_threshold
    group.antiad_grace_sec = p.antiad_grace_sec
