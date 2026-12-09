"""Admin rights requested by the "add to group" deep link (startgroup admin=)."""

# invite_users — join request'larni boshqarish (approve/decline) uchun ZARUR.
# manage_tags — a'zo teglarini tahrirlash (Bot API 9.5). anonymous YO'Q (anonimlik o'chiq).
ADMIN_RIGHTS = "+".join(
    [
        "change_info",
        "delete_messages",
        "invite_users",
        "restrict_members",
        "pin_messages",
        "promote_members",
        "manage_video_chats",
        "manage_chat",
        "manage_topics",
        "post_stories",
        "edit_stories",
        "delete_stories",
        "manage_tags",
    ]
)
