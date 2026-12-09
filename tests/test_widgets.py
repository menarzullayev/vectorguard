"""C1 — dashboard HTML/state birligi (ko'p-guruh + jurnal)."""

import json
import zlib

from vectorguard.shared.application.widgets import (
    _active_preset,
    _state,
    _state_json,
    build_dashboard_html,
)
from vectorguard.shared.infrastructure.db.models import Group

_STATS = {
    "approved": 42,
    "conversion": 88,
    "bots_stopped": 7,
    "joins_7d": 10,
    "bans": 2,
    "mutes": 3,
    "kicks": 1,
    "warns": 5,
}
_D7 = [1, 0, 3, 2, 5, 1, 4]
_GL = [["-100111", "Alpha"], ["-100222", "Beta"]]
_EV = [["warn", "6733", "07-13 16:18"], ["ban", "9001", "07-12 10:00"]]


def _group():
    g = Group(id=-1001234567890, title="Test")
    g.antiad_enabled = True
    g.filter_links = True
    g.clean_service = False
    g.flood_max = 10
    g.captcha_mode = "math"
    g.warn_limit = 3
    g.language = "uz"
    return g


def test_state_keys_and_values():
    st = _state(_group(), _STATS, _D7, 123, _GL, _EV)
    assert st["g"] == "-1001234567890"
    assert st["mc"] == 123 and st["gl"] == _GL and st["ev"] == _EV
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
    js = _state_json(_state(g, _STATS, _D7, 5, _GL, _EV))
    assert "</script>" not in js and "\\u003c" in js


def test_html_has_three_tabs_switcher_theme():
    html = build_dashboard_html(_group(), _STATS)
    assert "__STATE__" not in html
    assert "TelegramWidget.request" in html and "themeChanged" in html
    assert "data-t='s'" in html and "data-t='c'" in html and "data-t='j'" in html  # 3 tabs
    assert "id='pv'" in html and "id='nx'" in html and "id='mc'" in html
    assert "id='jl'" in html  # journal list container


def test_html_within_size_limits():
    html = build_dashboard_html(_group(), _STATS)
    raw = html.encode("utf-8")
    assert len(raw) <= 32768, f"raw {len(raw)} > 32768"
    comp = len(zlib.compress(raw, 9))
    assert comp <= 4096, f"compressed {comp} > 4096"


def test_state_json_fits_answer_limit_full():
    g = _group()
    g.title = "a" * 40
    big_gl = [[str(-100000 - i), "Guruh " + str(i)] for i in range(8)]
    big_ev = [["autowarn", str(1000 + i), "07-13 16:18"] for i in range(5)]
    js = _state_json(_state(g, _STATS, _D7, 9999, big_gl, big_ev))
    assert len(js.encode("utf-8")) <= 1024
    assert json.loads(js.replace("\\u003c", "<"))["ap"] == 42
