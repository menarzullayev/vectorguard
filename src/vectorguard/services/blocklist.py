"""W3 — Blocklist matching engine: glob / typed / lookalike matcherlar.

Rejimlar:
  word       — butun so'z (default; \\b chegara)
  substring  — matn ichida qism sifatida
  glob       — * (0+ belgi) va ? (1 belgi) bilan
  prefix     — matn shu bilan boshlansa
  exact      — butun matn aynan teng
  lookalike  — homoglyph (kirill/lotin/raqam) normalizatsiyadan keyin butun so'z
  file       — document.file_name bo'yicha (glob yoki substring)
  name       — yuboruvchi to'liq ismi bo'yicha
  username   — yuboruvchi username bo'yicha

Pattern: `/addblocklist <spec> [{action}] [reason]`. spec — bitta token; typed
`mode:pattern` ko'rinishida bo'lishi mumkin. {action}: delete|warn|mute|ban|kick.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from aiogram.types import Message

MODES = (
    "word",
    "substring",
    "glob",
    "prefix",
    "exact",
    "lookalike",
    "file",
    "name",
    "username",
)
# Faqat xabar MATNI bo'yicha ishlaydigan rejimlar (keyword filter shulardan foydalanadi).
TEXT_MODES = ("word", "substring", "glob", "prefix", "exact", "lookalike")
ACTIONS = ("delete", "warn", "mute", "ban", "kick")

# Homoglyph → lotin (lookalike rejim uchun).
_CONFUSABLES = str.maketrans(
    {
        "а": "a",
        "в": "b",
        "е": "e",
        "к": "k",
        "м": "m",
        "н": "h",
        "о": "o",
        "р": "p",
        "с": "c",
        "т": "t",
        "у": "y",
        "х": "x",
        "і": "i",
        "ѕ": "s",
        "ј": "j",
        "ԁ": "d",
        "ԛ": "q",
        "ԝ": "w",
        "ё": "e",
        "г": "r",
        "п": "n",
        "α": "a",
        "β": "b",
        "ε": "e",
        "ι": "i",
        "κ": "k",
        "ο": "o",
        "ρ": "p",
        "τ": "t",
        "υ": "u",
        "χ": "x",
        "ν": "v",
        "0": "o",
        "1": "l",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "＠": "@",
    }
)


def normalize_lookalike(s: str) -> str:
    return s.lower().translate(_CONFUSABLES)


def glob_full_match(pat: str, s: str) -> bool:
    """`*` (0+ belgi) va `?` (1 belgi) bilan TO'LIQ moslik. Chiziqli, backtracking YO'Q.

    Regex'siz — klassik ikki-ko'rsatkichli greedy algoritm (LeetCode 44). ReDoS bo'lmaydi:
    i/j/match_i faqat oldinga siljiydi → O(n*m), eksponensial portlash yo'q.
    """
    n, m = len(s), len(pat)
    i = j = 0
    star = -1
    match_i = 0
    while i < n:
        if j < m and (pat[j] == "?" or pat[j] == s[i]):
            i += 1
            j += 1
        elif j < m and pat[j] == "*":
            star = j
            match_i = i
            j += 1
        elif star != -1:
            j = star + 1
            match_i += 1
            i = match_i
        else:
            return False
    while j < m and pat[j] == "*":
        j += 1
    return j == m


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _word_regex(pattern: str) -> re.Pattern[str]:
    """`\\b` faqat pattern chekkasi so'z-belgi bo'lganda (masalan 'spam!' hech qachon
    mos kelmasligi muammosini oldini oladi)."""
    left = r"\b" if pattern[:1] and _is_word_char(pattern[0]) else ""
    right = r"\b" if pattern[-1:] and _is_word_char(pattern[-1]) else ""
    return re.compile(left + re.escape(pattern) + right)


@dataclass
class BlockItem:
    pattern: str
    mode: str
    action: str | None = None
    reason: str | None = None
    rx: re.Pattern[str] | None = field(default=None, compare=False)


def compile_item(pattern: str, mode: str, action: str | None, reason: str | None) -> BlockItem:
    # word/lookalike — literal (re.escape) so'z-chegara regex (ReDoS xavfsiz).
    # glob/file/name/username — regex EMAS, chiziqli glob_full_match ishlatiladi.
    it = BlockItem(pattern=pattern, mode=mode, action=action, reason=reason)
    if mode == "word":
        it.rx = _word_regex(pattern)
    elif mode == "lookalike":
        it.rx = _word_regex(normalize_lookalike(pattern))
    return it


def _target_hit(it: BlockItem, target: str) -> bool:
    """file/name/username: wildcard bo'lsa chiziqli glob (to'liq), aks holda substring."""
    if not target:
        return False
    if "*" in it.pattern or "?" in it.pattern:
        return glob_full_match(it.pattern, target)
    return it.pattern in target


def text_matches(it: BlockItem, text: str, look: str | None = None) -> bool:
    """Matn rejimlari (word/glob/prefix/exact/substring/lookalike) uchun bitta item testi.

    Filter (W5) va blocklist shu yerdan foydalanadi. file/name/username bu yerda EMAS.
    """
    m = it.mode
    if m == "word":
        return bool(text and it.rx and it.rx.search(text))
    if m == "glob":
        return bool(text) and any(glob_full_match(it.pattern, tok) for tok in text.split())
    if m == "substring":
        return it.pattern in text
    if m == "prefix":
        return text.startswith(it.pattern)
    if m == "exact":
        return text.strip() == it.pattern
    if m == "lookalike":
        norm = look if look is not None else normalize_lookalike(text)
        return bool(it.rx and it.rx.search(norm))
    return False


def match(msg: Message, items: list[BlockItem]) -> BlockItem | None:
    """Birinchi mos BlockItem yoki None."""
    text = (msg.text or msg.caption or "").lower()
    look: str | None = None
    fname = msg.document.file_name.lower() if msg.document and msg.document.file_name else ""
    uname = (msg.from_user.username or "").lower() if msg.from_user else ""
    full = (msg.from_user.full_name or "").lower() if msg.from_user else ""
    for it in items:
        m = it.mode
        if m in ("word", "glob", "substring", "prefix", "exact", "lookalike"):
            if m == "lookalike" and look is None:
                look = normalize_lookalike(text)
            if text_matches(it, text, look):
                return it
        elif m == "file":
            if _target_hit(it, fname):
                return it
        elif m == "name":
            if _target_hit(it, full):
                return it
        elif m == "username" and _target_hit(it, uname):
            return it
    return None


def parse_add(arg: str) -> tuple[str, str, str | None, str | None] | None:
    """`<pattern...> [{action}] [reason...]` → (pattern, mode, action, reason).

    `{action}` bo'lsa — undan OLDINGISI pattern (ko'p so'zli bo'lishi mumkin, masalan
    `exact:buy now {ban} sabab`), keyingisi reason. `{action}` bo'lmasa — hammasi pattern.
    """
    toks = arg.split()
    if not toks:
        return None
    action: str | None = None
    action_idx = -1
    for i, tk in enumerate(toks):
        if tk.startswith("{") and tk.endswith("}") and tk[1:-1].lower() in ACTIONS:
            action, action_idx = tk[1:-1].lower(), i
            break
    if action_idx == -1:
        spec_tokens, reason = toks, None
    else:
        spec_tokens = toks[:action_idx]
        reason = " ".join(toks[action_idx + 1 :]).strip() or None
    if not spec_tokens:
        return None
    spec = " ".join(spec_tokens)

    mode = "word"
    pattern = spec.lower()
    pre = spec_tokens[0].partition(":")[0].lower()
    if ":" in spec_tokens[0] and pre in MODES:
        mode = pre
        pattern = spec.lower().split(":", 1)[1].strip()
    if mode == "word" and ("*" in pattern or "?" in pattern):
        mode = "glob"
    if not pattern:
        return None
    return pattern[:128], mode, action, (reason[:200] if reason else None)
