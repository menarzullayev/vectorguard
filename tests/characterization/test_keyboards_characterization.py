"""Characterization of bot/keyboards.py: pins the current button text and callback_data.

The snapshot was recorded from the code on origin/main before any refactor (PR2c moves the module).
A change here means the user-visible keyboard changed: update the snapshot only with a reason.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from aiogram.types import InlineKeyboardMarkup

from vectorguard.shared.presentation import keyboards as k

SNAPSHOT: dict[str, Any] = json.loads(
    (Path(__file__).parent / "keyboards_snapshot.json").read_text(encoding="utf-8")
)
LANGS: list[str | None] = [None, "uz", "ru", "en"]


def _rows(markup: InlineKeyboardMarkup) -> list[list[list[str]]]:
    return [
        [[b.text, b.callback_data or b.url or ""] for b in row] for row in markup.inline_keyboard
    ]


CASES: dict[str, Callable[[str | None], InlineKeyboardMarkup]] = {
    "antiad_keyboard": lambda lang: k.antiad_keyboard(7, lang),
    "antiad_undo_keyboard": lambda lang: k.antiad_undo_keyboard(7, lang),
    "stats_keyboard": lambda lang: k.stats_keyboard(-100, lang),
    "welcome_keyboard": lambda lang: k.welcome_keyboard(-100, lang),
    "rules_keyboard": lambda lang: k.rules_keyboard(-100, lang),
    "timeout_keyboard": lambda lang: k.timeout_keyboard(-100, lang),
    "lang_keyboard": lambda lang: k.lang_keyboard(-100, lang),
    "setup_dm_keyboard": lambda lang: k.setup_dm_keyboard(-100, lang),
    "wizard_preset_keyboard": lambda lang: k.wizard_preset_keyboard(-100, lang),
    "wizard_done_keyboard": lambda lang: k.wizard_done_keyboard(-100, lang),
    "vtag_keyboard": lambda lang: k.vtag_keyboard(-100, lang),
    "start_keyboard": lambda lang: k.start_keyboard("botname", lang),
}


@pytest.mark.parametrize("name", sorted(CASES))
@pytest.mark.parametrize("lang", LANGS, ids=lambda v: f"lang-{v}")
def test_keyboard_matches_snapshot(name: str, lang: str | None) -> None:
    assert _rows(CASES[name](lang)) == SNAPSHOT[name][str(lang)]


def test_wizard_lang_keyboard_matches_snapshot() -> None:
    assert _rows(k.wizard_lang_keyboard(-100)) == SNAPSHOT["wizard_lang_keyboard"]
