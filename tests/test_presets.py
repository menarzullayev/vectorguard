"""A2 himoya presetlari — apply_preset birligi."""

import pytest

from vectorguard.modules.antiad.domain.antiad import ACTIONS as ANTIAD_ACTIONS
from vectorguard.shared.application.presets import LEVELS, PRESETS
from vectorguard.shared.infrastructure.db.models import Group
from vectorguard.shared.presentation.presets import apply_preset

_WARN_FLOOD_ACTIONS = ("mute", "ban", "kick")
_CAPTCHA_MODES = ("slider", "button", "math")


def _group() -> Group:
    return Group(id=-1001234567890, title="Test")


def test_levels_match_presets():
    assert set(LEVELS) == set(PRESETS)
    assert LEVELS == ("soft", "medium", "strict")


@pytest.mark.parametrize("level", list(LEVELS))
def test_apply_sets_valid_enums(level):
    g = _group()
    apply_preset(g, level)
    assert g.warn_action in _WARN_FLOOD_ACTIONS
    assert g.flood_action in _WARN_FLOOD_ACTIONS
    assert g.captcha_mode in _CAPTCHA_MODES
    if g.antiad_action is not None:
        assert g.antiad_action in ANTIAD_ACTIONS
    assert isinstance(g.clean_service, bool)
    assert isinstance(g.filter_links, bool)
    assert isinstance(g.antiad_enabled, bool)
    assert g.warn_limit >= 1
    assert g.flood_max >= 1
    assert g.flood_window >= 1


def test_strict_is_tougher_than_soft():
    soft, strict = _group(), _group()
    apply_preset(soft, "soft")
    apply_preset(strict, "strict")
    assert strict.warn_limit < soft.warn_limit
    assert strict.flood_max < soft.flood_max
    assert strict.antiad_enabled and not soft.antiad_enabled
    assert strict.filter_links and not soft.filter_links


def test_medium_recommended_defaults():
    g = _group()
    apply_preset(g, "medium")
    assert g.antiad_enabled is True
    assert g.antiad_action == "warn"
    assert g.captcha_mode == "math"
    assert g.antiraid_auto is True


def test_unknown_level_raises():
    with pytest.raises(ValueError):
        apply_preset(_group(), "nope")


def test_preset_does_not_touch_identity_fields():
    g = _group()
    g.welcome_message = "Salom {name}"
    g.rules_text = "Qoidalar"
    g.tier = "premium"
    g.owner_user_id = 777
    g.language = "ru"
    g.log_chat_id = -100999
    apply_preset(g, "strict")
    assert g.welcome_message == "Salom {name}"
    assert g.rules_text == "Qoidalar"
    assert g.tier == "premium"
    assert g.owner_user_id == 777
    assert g.language == "ru"
    assert g.log_chat_id == -100999


def test_keyboards_expose_preset_callbacks():
    from vectorguard.shared.presentation.keyboards import panel_keyboard, setup_dm_keyboard

    gid = -1001234567890
    cbs = {btn.callback_data for row in panel_keyboard(gid, "uz").inline_keyboard for btn in row}
    for lvl in ("soft", "medium", "strict"):
        assert f"pre:{gid}:{lvl}" in cbs

    dm_cbs = {
        btn.callback_data for row in setup_dm_keyboard(gid, "uz").inline_keyboard for btn in row
    }
    assert f"pre:{gid}:medium" in dm_cbs
    assert f"g:{gid}" in dm_cbs
