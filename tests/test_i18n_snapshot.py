"""Snapshot of vectorguard.i18n.t() output, taken before the Fluent migration (0007.16).

tests/fixtures/i18n_snapshot.json holds, for every message key, the placeholder names and the
exact t() output for each language (uz, ru, en), for the unknown-language fallback (xx), and for
three argument modes:

- "str": every placeholder gets a string with HTML, quotes, braces and a non-ASCII character
- "int": every placeholder gets an int
- "none": no arguments, so the template is returned unformatted when a placeholder is missing

The migration must not change any of these outputs. The fixture is generated from the base commit
(origin/main aac0420) and is not regenerated in the migration.
"""

import json
from pathlib import Path
from typing import Any

from vectorguard.i18n import t

FIXTURE = Path(__file__).parent / "fixtures" / "i18n_snapshot.json"
MODES = ("str", "int", "none")
STR_VALUE = "V<{x}>&\"' Ё"


def build_args(names: list[str], mode: str) -> dict[str, Any]:
    if mode == "none":
        return {}
    if mode == "int":
        return dict.fromkeys(names, 1234567)
    return dict.fromkeys(names, STR_VALUE)


def load_snapshot() -> list[dict[str, Any]]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["entries"]


def test_snapshot_fixture_is_present_and_substantial() -> None:
    entries = load_snapshot()
    assert len(entries) > 4000
    assert {e["lang"] for e in entries} >= {"uz", "ru", "en", "xx"}


def test_t_output_matches_the_pre_migration_snapshot() -> None:
    mismatches = []
    for e in load_snapshot():
        got = t(e["key"], e["lang"], **build_args(e["names"], e["mode"]))
        if got != e["expected"]:
            mismatches.append((e["key"], e["lang"], e["mode"], e["expected"][:80], got[:80]))
    assert not mismatches, f"{len(mismatches)} mismatches, first: {mismatches[:3]}"
