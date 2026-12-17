"""Kontent qulfi turlari (pure)."""

from __future__ import annotations

LOCK_TYPES: frozenset[str] = frozenset(
    {
        # media / content
        "photo",
        "video",
        "gif",
        "audio",
        "document",
        "sticker",
        "voice",
        "videonote",
        "poll",
        "dice",
        "game",
        "location",
        "venue",
        "contact",
        "media",
        # manba / uzatish
        "forward",
        "inline",
        # matn-entity
        "url",
        "email",
        "phone",
        "mention",
        "hashtag",
        "cashtag",
        "command",
        "customemoji",
        "invitelink",
        # skript / matn
        "rtl",
        "cyrillic",
        "arabic",
        "cjk",
        "zalgo",
        "text",
        # media / forward kengaytmalari (Bot API 7.x–10.x)
        "spoiler",
        "externalreply",
        "paidmedia",
        "giveaway",
        "checklist",
        "album",
        "forwardchannel",
        "forwarduser",
        "forwardbot",
        "all",
    }
)

# Qulf enforcement harakatlari (Group.lock_action va per-lock Lock.action uchun yagona manba).
LOCK_ACTIONS: frozenset[str] = frozenset({"delete", "warn", "mute", "ban", "kick"})
