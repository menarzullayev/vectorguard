# -*- coding: utf-8 -*-
"""C1 — dashboard HTML/state birligi."""
import json
import zlib

from vectorguard.db.models import Group
from vectorguard.services.widgets import _state, _state_json, build_dashboard_html

_STATS = {"approved": 42, "conversion": 88, "bots_stopped": 7, "joins_7d": 10,
          "bans": 2, "mutes": 3, "kicks": 1}


def _group():
    g = Group(id=-1001234567890, title="Test")
    g.antiad_enabled = True
    g.flood_max = 10
    g.captcha_mode = "slider"
    g.warn_limit = 3
    return g


def test_state_keys_and_values():
    st = _state(_group(), _STATS)
    assert st["g"] == "-1001234567890"
    assert st["ap"] == 42 and st["cv"] == 88 and st["bs"] == 7
    assert st["ad"] == 1 and st["fm"] == 10 and st["cap"] == "slider" and st["wl"] == 3


def test_state_json_escapes_angle_bracket():
    g = _group()
    g.title = "</script><b>x"
    js = _state_json(_state(g, _STATS))
    assert "</script>" not in js
    assert "\\u003c" in js


def test_html_has_state_and_no_placeholder():
    html = build_dashboard_html(_group(), _STATS)
    assert "__STATE__" not in html
    assert "TelegramWidget.request" in html
    assert "<script>" in html and "<style>" in html


def test_html_within_size_limits():
    html = build_dashboard_html(_group(), _STATS)
    raw = html.encode("utf-8")
    assert len(raw) <= 32768, "raw HTML over 32768 bytes"
    assert len(zlib.compress(raw, 9)) <= 4096, "compressed HTML over 4096 bytes"


def test_state_json_fits_answer_limit():
    g = _group()
    g.title = "a" * 48
    js = _state_json(_state(g, _STATS))
    assert len(js.encode("utf-8")) <= 1024
    assert json.loads(js.replace("\\u003c", "<"))["ap"] == 42
