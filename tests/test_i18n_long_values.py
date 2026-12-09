"""t() with long arguments (0007.16).

fluent.runtime turns a string argument longer than MAX_PART_LENGTH (2500 characters) into {???}.
Admin lists (blocklist_list, filters_list, rules_show) can carry longer text, so t() renders
such values from the python-format source, which gives the same text as before the migration.
"""

import json
import logging
from pathlib import Path

import pytest

from vectorguard import i18n
from vectorguard.i18n import t

FIXTURE = Path(__file__).parent / "fixtures" / "i18n_snapshot.json"
KEYS = ("blocklist_list", "filters_list", "rules_show")
LANGS = ("uz", "ru", "en")
LENGTHS = (2500, 2501, 6000)


def _names_and_raw(key: str, lang: str) -> tuple[list[str], str]:
    """Placeholder names (union over languages) and the python-format source for one language."""
    entries = json.loads(FIXTURE.read_text(encoding="utf-8"))["entries"]
    names = next(e["names"] for e in entries if e["key"] == key and e["lang"] == lang)
    raw = next(
        e["expected"]
        for e in entries
        if e["key"] == key and e["lang"] == lang and e["mode"] == "none"
    )
    return names, raw


@pytest.mark.parametrize("length", LENGTHS)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("key", KEYS)
def test_long_argument_is_rendered_not_replaced(key: str, lang: str, length: int) -> None:
    names, raw = _names_and_raw(key, lang)
    args = dict.fromkeys(names, "Q" * length)
    got = t(key, lang, **args)
    assert "{???}" not in got
    assert got == raw.format(**args)


def test_fluent_error_is_logged_without_the_values(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    bundle = i18n._locale("en").bundle

    def failing(pattern: object, args: object) -> tuple[str, list[Exception]]:
        return "x", [ValueError("boom")]

    monkeypatch.setattr(bundle, "format_pattern", failing)
    with caplog.at_level(logging.WARNING, logger="vectorguard.i18n"):
        t("wiz_done", "en", level="SECRET-LEVEL")
    assert any("wiz_done" in r.getMessage() and "en" in r.getMessage() for r in caplog.records)
    assert all("SECRET-LEVEL" not in r.getMessage() for r in caplog.records)
