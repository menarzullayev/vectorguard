"""W6 — Federation qoidalari (pure). Chat aynan bitta fedga tegishli; fban = fed bo'ylab ban.

Enforcement tartibi: chat fed'i, keyin uning obunalari (max 5, bir daraja). DB o'qish:
modules/federation/infrastructure/federation.py; tekshiruv: modules/federation/presentation/enforce.py.
"""

from __future__ import annotations

from collections.abc import Sequence

MAX_SUBS = 5


def enforcement_order(fed_id: str | None, sub_fed_ids: Sequence[str]) -> list[str]:
    """Tekshiriladigan fedlar tartibi: chat fed'i, keyin obunalar (MAX_SUBS gacha). fed yo'q bo'lsa []."""
    if fed_id is None:
        return []
    return [fed_id, *list(sub_fed_ids)[:MAX_SUBS]]
