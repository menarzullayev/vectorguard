"""Bot messages in uz, ru and en, kept in Fluent files (0007.16).

Messages live in src/vectorguard/i18n/locales/<lang>/messages.ftl, one message per line. Each
language's file is parsed and its bundle built once, on first use.

Placeholders are Fluent variables ({ $name }). Emoji placeholders (shield, lock, ...) are filled
from the emoji registry; keyword arguments override them. If a placeholder has no value, t()
returns the message as its python-format source, placeholder included, as it did before the
migration. Literal braces are string placeables in the files; t() returns them as the single or
doubled braces the old templates used.
"""

from __future__ import annotations

import functools
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from fluent.runtime import FluentBundle
from fluent.runtime.resolver import MAX_PART_LENGTH
from fluent.runtime.resolver import Pattern as RuntimePattern
from fluent.syntax import parse
from fluent.syntax.ast import (
    Message,
    Pattern,
    Placeable,
    StringLiteral,
    TextElement,
    VariableReference,
)

DEFAULT_LANG = "en"
SUPPORTED = ("uz", "ru", "en")

log = logging.getLogger(__name__)

_LOCALES = Path(__file__).parent / "locales"
_UNICODE_ESCAPE = re.compile(r"\\u([0-9A-Fa-f]{4})")


@dataclass(frozen=True)
class _Entry:
    pattern: RuntimePattern  # the compiled Fluent pattern
    variables: frozenset[str]  # placeholder names the message needs
    raw: str  # python-format source, returned when a placeholder has no value
    static: str | None  # the rendered text when the message has no variables


@dataclass(frozen=True)
class _Locale:
    bundle: FluentBundle
    entries: dict[str, _Entry]


def _raw_source(pattern: Pattern) -> str:
    """The python-format source of a pattern: the inverse of the .ftl encoding."""
    out: list[str] = []
    for el in pattern.elements:
        if isinstance(el, TextElement):
            out.append(el.value)
        elif isinstance(el, Placeable) and isinstance(el.expression, VariableReference):
            out.append("{" + el.expression.id.name + "}")
        elif isinstance(el, Placeable) and isinstance(el.expression, StringLiteral):
            text = _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), el.expression.value)
            out.append("{{" if text == "{" else "}}" if text == "}" else text)
        else:
            raise ValueError(f"unexpected element in messages.ftl: {el!r}")
    return "".join(out)


def _variables(pattern: Pattern) -> frozenset[str]:
    return frozenset(
        el.expression.id.name
        for el in pattern.elements
        if isinstance(el, Placeable) and isinstance(el.expression, VariableReference)
    )


@functools.cache
def _locale(lang: str) -> _Locale:
    resource = parse((_LOCALES / lang / "messages.ftl").read_text(encoding="utf-8"))
    bundle = FluentBundle([lang], use_isolating=False)
    bundle.add_resource(resource)
    entries: dict[str, _Entry] = {}
    for entry in resource.body:
        if isinstance(entry, Message) and entry.value is not None:
            pattern = bundle.get_message(entry.id.name).value
            if pattern is None:
                continue
            names = _variables(entry.value)
            static = None if names else str(bundle.format_pattern(pattern, {})[0])
            entries[entry.id.name] = _Entry(pattern, names, _raw_source(entry.value), static)
    return _Locale(bundle, entries)


def normalize_lang(language_code: str | None) -> str:
    """'ru', 'en-US', 'uz-UZ' → qo'llab-quvvatlanadigan til kodi."""
    if not language_code:
        return DEFAULT_LANG
    base = language_code.split("-", 1)[0].lower()
    return base if base in SUPPORTED else DEFAULT_LANG


def t(key: str, language_code: str | None = None, **kwargs: object) -> str:
    from vectorguard.shared.domain.emoji import emoji_map

    fmt = {**emoji_map(), **kwargs}
    lang = normalize_lang(language_code)
    for code in (lang, DEFAULT_LANG):
        locale = _locale(code)
        found = locale.entries.get(key)
        if found is None:
            continue
        if found.static is not None:
            return found.static
        args: dict[str, str] = {}
        for name in found.variables:
            if name not in fmt:
                return found.raw
            args[name] = format(fmt[name], "")
        # fluent.runtime turns an argument longer than MAX_PART_LENGTH into {???}. The python
        # source formats it exactly as the old templates did, so use that for such values.
        if any(len(value) > MAX_PART_LENGTH for value in args.values()):
            return found.raw.format(**args)
        value, errors = locale.bundle.format_pattern(found.pattern, args)
        if errors:
            log.warning("i18n %s (%s): %d render error(s)", key, code, len(errors))
        return str(value)
    # Unknown key: the key itself, formatted with the same values as before.
    try:
        return key.format(**fmt)
    except KeyError, IndexError:
        return key
