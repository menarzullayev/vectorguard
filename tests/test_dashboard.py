"""Mini App dashboard API — initData auth + endpoint himoyasi."""

import httpx2

from tests.conftest import make_init_data
from vectorguard.config import settings
from vectorguard.modules.dashboard.presentation.routes import (
    _BOOL_FIELDS,
    _ENUM_FIELDS,
    _INT_FIELDS,
    _STR_FIELDS,
    _user_id,
)


async def test_user_id_valid():
    init = make_init_data(settings.bot_token, user_id=42)
    assert _user_id(init) == 42


async def test_user_id_rejects_bad():
    assert _user_id("bad=data") is None
    assert _user_id("") is None


def _init_with_lang(code: str | None) -> str:
    import json
    import urllib.parse

    user = {"id": 77, "first_name": "T"} | ({"language_code": code} if code else {})
    return urllib.parse.urlencode({"user": json.dumps(user)})


async def test_dashboard_lang_follows_bot_rule(session, monkeypatch):
    """Dashboard tili botniki bilan bir xil: /start'da tanlangan til, aks holda language_code."""
    from contextlib import asynccontextmanager

    from vectorguard.modules.dashboard.presentation import routes as dashboard
    from vectorguard.shared.infrastructure.db.models import User

    @asynccontextmanager
    async def _factory():
        yield session

    monkeypatch.setattr(dashboard, "async_session_factory", _factory)

    assert await dashboard._dashboard_lang(_init_with_lang("ru"), 77) == "ru"
    assert await dashboard._dashboard_lang(_init_with_lang("uz-UZ"), 77) == "uz"
    assert await dashboard._dashboard_lang(_init_with_lang("de"), 77) == "en"  # unsupported → en
    assert await dashboard._dashboard_lang(_init_with_lang(None), 77) == "en"
    session.add(User(id=77, language="uz"))
    await session.commit()
    assert await dashboard._dashboard_lang(_init_with_lang("ru"), 77) == "uz"  # explicit pick wins


async def test_setting_whitelist():
    # Faqat ma'lum maydonlar yoziladi (SSRF/ixtiyoriy-yozuv oldini)
    assert "welcome_message" in _STR_FIELDS
    assert "verify_timeout_min" in _INT_FIELDS
    assert {"clean_service", "filter_links"} <= _BOOL_FIELDS
    # egani (owner) yoki boshqa maydonni API orqali o'zgartirib bo'lmaydi
    assert "owner_user_id" not in (
        _STR_FIELDS | set(_INT_FIELDS) | _BOOL_FIELDS | set(_ENUM_FIELDS)
    )


async def test_dashboard_groups_requires_valid_init(client: httpx2.AsyncClient):
    r = await client.post("/api/dashboard/groups", json={"init_data": "bad"})
    assert r.status_code == 401


async def test_dashboard_group_requires_valid_init(client: httpx2.AsyncClient):
    r = await client.post("/api/dashboard/group", json={"init_data": "bad", "group_id": -1})
    assert r.status_code == 401


async def test_announcement_endpoints_require_valid_init(client):
    """Yangi e'lon endpointlari ham bad initData'ni rad etadi (401)."""
    for path, payload in [
        ("/api/dashboard/announcements", {"init_data": "bad", "group_id": -1}),
        (
            "/api/dashboard/announce_add",
            {"init_data": "bad", "group_id": -1, "text": "x", "interval_hours": 1},
        ),
        ("/api/dashboard/announce_toggle", {"init_data": "bad", "group_id": -1, "ann_id": 1}),
        ("/api/dashboard/announce_remove", {"init_data": "bad", "group_id": -1, "ann_id": 1}),
    ]:
        r = await client.post(path, json=payload)
        assert r.status_code == 401, path


async def test_dashboard_add_url_uses_app_ref(monkeypatch):
    """G5: Main Mini App'dagi "guruhga qo'shish" — admin huquqlari + ref=app."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import vectorguard.shared.infrastructure.core.registry as registry
    from vectorguard.modules.dashboard.presentation.routes import _add_url

    bot = AsyncMock()
    bot.me = AsyncMock(return_value=SimpleNamespace(username="joinentrybot"))
    monkeypatch.setattr(registry, "_bots", {1: bot})

    url = await _add_url()

    assert url is not None and url.startswith("https://t.me/joinentrybot?startgroup=app&admin=")
    monkeypatch.setattr(registry, "_bots", {})
    assert await _add_url() is None
