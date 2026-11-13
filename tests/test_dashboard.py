"""Mini App dashboard API — initData auth + endpoint himoyasi."""

from fastapi.testclient import TestClient

from tests.conftest import make_init_data
from vectorguard.api.dashboard import _BOOL_FIELDS, _ENUM_FIELDS, _INT_FIELDS, _STR_FIELDS, _user_id
from vectorguard.config import settings


def test_user_id_valid():
    init = make_init_data(settings.bot_token, user_id=42)
    assert _user_id(init) == 42


def test_user_id_rejects_bad():
    assert _user_id("bad=data") is None
    assert _user_id("") is None


def test_setting_whitelist():
    # Faqat ma'lum maydonlar yoziladi (SSRF/ixtiyoriy-yozuv oldini)
    assert "welcome_message" in _STR_FIELDS
    assert "verify_timeout_min" in _INT_FIELDS
    assert {"clean_service", "filter_links"} <= _BOOL_FIELDS
    # egani (owner) yoki boshqa maydonni API orqali o'zgartirib bo'lmaydi
    assert "owner_user_id" not in (_STR_FIELDS | set(_INT_FIELDS) | _BOOL_FIELDS | set(_ENUM_FIELDS))


def test_dashboard_groups_requires_valid_init(client: TestClient):
    r = client.post("/api/dashboard/groups", json={"init_data": "bad"})
    assert r.status_code == 401


def test_dashboard_group_requires_valid_init(client: TestClient):
    r = client.post("/api/dashboard/group", json={"init_data": "bad", "group_id": -1})
    assert r.status_code == 401
