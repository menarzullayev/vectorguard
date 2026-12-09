"""B2 — sanitize_tag birligi."""

from vectorguard.modules.member_tags.application.member_tags import TAG_MAX, sanitize_tag


def test_truncates_to_16():
    assert sanitize_tag("a" * 30) == "a" * 16
    assert len(sanitize_tag("x" * 100)) == TAG_MAX


def test_strips_emoji_and_symbols():
    s = sanitize_tag("✅Tasdiqlangan\U0001f389")  # checkmark + party
    assert "✅" not in s and "\U0001f389" not in s
    assert s == "Tasdiqlangan"


def test_keeps_latin_cyrillic_digits_space():
    assert sanitize_tag("Pro 1") == "Pro 1"
    assert sanitize_tag("Проверен") == "Проверен"


def test_empty_when_only_emoji_or_space():
    assert sanitize_tag("\U0001f389\U0001f389") == ""
    assert sanitize_tag("   ") == ""
    assert sanitize_tag("") == ""


def test_leading_emoji_then_text():
    assert sanitize_tag("✅ Tasdiq") == "Tasdiq"
