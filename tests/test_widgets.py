# -*- coding: utf-8 -*-
"""C1 pro / ko'p-guruh — dashboard HTML/state birligi."""
import json
import zlib

from vectorguard.db.models import Group
from vectorguard.services.widgets import (
    _active_preset,
    _state,
    _state_json,
    build_dashboard_html,
)

_STATS = {"approved": 42, "conversion": 88, "bots_stopped": 7, "joins_7d": 10,
          "bans": 2, "mutes": 3, "kicks": 1, "warns": 5}
_D7 = [1, 0, 3, 2, 5, 1, 4]
_GL = [["-100111", "Alpha"], ["-100222", "Beta"]]


def _group():
    g = Group(id=-1001234567890, title="Test")
    g.antiad_enabled = True
    g.filter_links = True
    g.clean_service = False
    g.flood_max = 10
    g.captcha_mode = "slider"
    g.warn_limit = 3
    g.language = "uz"
    return g


def test_state_keys_and_values():
    st = _state(_group(), _STATS, _D7, 123, _GL)
    assert st["g"] == "-1001234567890"
    assert st["mc"] == 123 and st["gl"] == _GL
    assert st["ap"] == 42 and st["cv"] == 88 and st["bs"] == 7
    assert st["bn"] == 2 and st["wn"] == 5 and st["mu"] == 3 and st["kk"] == 1
    assert st["d7"] == _D7
    assert st["ad"] == 1 and st["fl"] == 1 and st["cl"] == 0 and st["lg"] == "uz"


def test_active_preset_matches_medium():
    g = _group()
    assert _active_preset(g) == "medium"
    g.warn_limit = 999
    assert _active_preset(g) == ""


def test_state_json_escapes_angle_bracket():
    g = _group()
    g.title = "</script><b>x"
    js = _state_json(_state(g, _STATS, _D7, 5, _GL))
    assert "</script>" not in js and "\\u003c" in js


def test_html_has_switcher_tabs_theme_and_no_placeholder():
    html = build_dashboard_html(_group(), _STATS)
    assert "__STATE__" not in html
    assert "TelegramWidget.request" in html
    assert "themeChanged" in html          # theme-aware
    assert "data-t='s'" in html and "data-t='c'" in html  # tabs
    assert "id='pv'" in html and "id='nx'" in html        # group switcher
    assert "id='mc'" in html               # member count


def test_html_within_size_limits():
    html = build_dashboard_html(_group(), _STATS)
    raw = html.encode("utf-8")
    assert len(raw) <= 32768, f"raw {len(raw)} > 32768"
    comp = len(zlib.compress(raw, 9))
    assert comp <= 4096, f"compressed {comp} > 4096"


def test_state_json_fits_answer_limit_with_groups():
    g = _group()
    g.title = "a" * 40
    big_gl = [[str(-100000 - i), "Guruh " + str(i)] for i in range(8)]
    js = _state_json(_state(g, _STATS, _D7, 9999, big_gl))
    assert len(js.encode("utf-8")) <= 1024
    assert json.loads(js.replace("\\u003c", "<"))["ap"] == 42
