"""P0a pin: the "add to group" link carries the same admin rights as before the move to shared/."""

from vectorguard.shared.application.growth import add_to_group_url

EXPECTED_RIGHTS = (
    "change_info+delete_messages+invite_users+restrict_members+pin_messages+promote_members"
    "+manage_video_chats+manage_chat+manage_topics+post_stories+edit_stories+delete_stories"
    "+manage_tags"
)


def test_add_to_group_url_keeps_admin_rights() -> None:
    assert add_to_group_url("vg_bot", "app") == (
        f"https://t.me/vg_bot?startgroup=app&admin={EXPECTED_RIGHTS}"
    )
