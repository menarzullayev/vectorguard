"""Preset qiymatlarini Group obyektiga yozish (commit chaqiruvchida)."""

from __future__ import annotations

from collections.abc import Mapping


def write_values(group: object, values: Mapping[str, object]) -> None:
    for name, value in values.items():
        setattr(group, name, value)
