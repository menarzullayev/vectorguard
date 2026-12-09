"""apply_preset: preset qiymatlari (application) Group'ga yoziladi (infrastructure)."""

from __future__ import annotations

from vectorguard.shared.application.presets import preset_values
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.infrastructure.presets import write_values


def apply_preset(group: Group, level: str) -> None:
    """Preset qiymatlarini Group obyektiga yozadi (commit chaqiruvchida).

    ValueError — noma'lum level.
    """
    write_values(group, preset_values(level))
