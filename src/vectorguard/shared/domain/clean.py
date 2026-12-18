"""Clean (xizmat/buyruq xabarlar) tur kategoriyalari + bitmask (pure) — per-tur tozalash.

Master bayroq (Group.clean_service / clean_commands) yoqilganda: mask==0 → HAMMA tur,
aks holda faqat mask bitlari o'rnatilgan turlar tozalanadi (Rose per-tur pariteti).
"""

from __future__ import annotations

# Xizmat xabar kategoriyasi → bit.
SERVICE_BITS: dict[str, int] = {
    "join": 1,
    "leave": 2,
    "photo": 4,
    "title": 8,
    "pin": 16,
    "other": 32,
}
# aiogram content_type → kategoriya.
_SERVICE_CATEGORY: dict[str, str] = {
    "new_chat_members": "join",
    "left_chat_member": "leave",
    "new_chat_photo": "photo",
    "delete_chat_photo": "photo",
    "new_chat_title": "title",
    "pinned_message": "pin",
    "group_chat_created": "other",
    "supergroup_chat_created": "other",
    "message_auto_delete_timer_changed": "other",
}
# Buyruq yuboruvchi kategoriyasi → bit.
COMMAND_BITS: dict[str, int] = {"admin": 1, "user": 2, "other": 4}


def service_bit(content_type: str) -> int:
    """content_type uchun kategoriya biti (0 = noma'lum/tozalanmaydi)."""
    cat = _SERVICE_CATEGORY.get(content_type)
    return SERVICE_BITS.get(cat, 0) if cat else 0


def mask_from_names(names: list[str], bits: dict[str, int]) -> int:
    """Kategoriya nomlaridan bitmask (noma'lum nom e'tiborsiz). 'all' → 0 (hammasi)."""
    m = 0
    for n in names:
        key = n.strip().lower()
        if key == "all":
            return 0
        m |= bits.get(key, 0)
    return m


def should_clean(mask: int, bit: int) -> bool:
    """bit!=0 VA (mask==0 → hammasi, aks holda bit mask ichida)."""
    return bit != 0 and (mask == 0 or bool(mask & bit))
