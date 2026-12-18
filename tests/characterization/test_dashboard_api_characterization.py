"""Characterization of the dashboard routes (modules/dashboard/presentation): Mini App HTTP.

Covers the auth gates (401 / 403 / 404 / 429), the whitelist and value clamping of /setting,
preset application, and the announcement endpoints. Written before PR2c moves the module.
"""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_TOKEN, make_init_data
from vectorguard.config import settings
from vectorguard.modules.dashboard.presentation import routes as dashboard
from vectorguard.shared.infrastructure.db.models import Group

GID = -1004001
ADMIN = 61001
PLAIN = 61002


@pytest.fixture(autouse=True)
def _token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "bot_token", TEST_BOT_TOKEN)


@pytest.fixture(autouse=True)
def _reset_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dashboard, "_rate_hits", {})


@pytest.fixture
def db(session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> AsyncSession:
    @asynccontextmanager
    async def _factory() -> Any:
        yield session

    monkeypatch.setattr(dashboard, "async_session_factory", _factory)
    return session


@pytest.fixture
def admin_bot(mock_bot: AsyncMock) -> AsyncMock:
    async def get_chat_member(chat_id: int, user_id: int) -> SimpleNamespace:
        status = "administrator" if user_id == ADMIN else "member"
        return SimpleNamespace(status=status)

    mock_bot.get_chat_member = AsyncMock(side_effect=get_chat_member)
    mock_bot.me = AsyncMock(return_value=SimpleNamespace(username="vg_bot"))
    return mock_bot


async def _group(db: AsyncSession, **kw: Any) -> Group:
    g = Group(id=GID, title="Dash Group", bot_present=True, **kw)
    db.add(g)
    await db.commit()
    return g


def _init(uid: int = ADMIN) -> str:
    return make_init_data(TEST_BOT_TOKEN, user_id=uid)


# ── auth gates ──────────────────────────────────────────────────────────────────
async def test_invalid_init_data_is_401_on_every_endpoint(client: httpx2.AsyncClient) -> None:
    bad = {"init_data": "x=1&hash=00", "group_id": GID, "field": "rules_text", "value": "x"}
    paths = {
        "/api/dashboard/group": {"init_data": "x=1&hash=00", "group_id": GID},
        "/api/dashboard/setting": bad,
        "/api/dashboard/preset": {"init_data": "x=1&hash=00", "group_id": GID, "level": "soft"},
        "/api/dashboard/announce_add": {
            "init_data": "x=1&hash=00",
            "group_id": GID,
            "text": "t",
            "interval_hours": 1,
        },
    }
    for path, payload in paths.items():
        r = await client.post(path, json=payload)
        assert r.status_code == 401, path
        assert r.json() == {"detail": "Invalid initData"}


async def test_non_admin_is_403_and_missing_group_is_404(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    r = await client.post("/api/dashboard/group", json={"init_data": _init(PLAIN), "group_id": GID})
    assert r.status_code == 403
    assert r.json() == {"detail": "Not an admin"}

    r2 = await client.post("/api/dashboard/group", json={"init_data": _init(), "group_id": GID})
    assert r2.status_code == 404
    assert r2.json() == {"detail": "Group not found"}


async def test_setting_rate_limit_is_30_writes_per_minute(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    payload = {
        "init_data": _init(),
        "group_id": GID,
        "field": "rules_text",
        "value": "r",
    }
    for _ in range(dashboard._RATE_MAX):
        assert (await client.post("/api/dashboard/setting", json=payload)).status_code == 200
    blocked = await client.post("/api/dashboard/setting", json=payload)
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many requests"}


# ── /group (read) ───────────────────────────────────────────────────────────────
async def test_group_returns_settings_with_defaults_and_stats(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    r = await client.post("/api/dashboard/group", json={"init_data": _init(), "group_id": GID})
    assert r.status_code == 200
    body = r.json()
    s = body["settings"]
    assert s["title"] == "Dash Group"
    assert s["welcome_message"] == "" and s["rules_text"] == ""
    assert s["captcha_mode"] == "slider"
    assert s["warn_action"] == "mute"
    assert s["warn_limit"] == 3
    assert s["flood_max"] == 12
    assert s["language"] == "" and s["verified_tag"] == ""
    assert set(s) == {
        "title",
        "welcome_message",
        "rules_text",
        "verify_timeout_min",
        "language",
        "clean_service",
        "clean_commands",
        "antichannelpin",
        "cleanlinked",
        "lock_action",
        "blocklist_action",
        "filter_links",
        "antiad_enabled",
        "admin_error",
        "anon_admin",
        "antiraid_auto",
        "captcha_mode",
        "warn_action",
        "warn_limit",
        "flood_max",
        "verified_tag",
        "preset",
    }
    assert "conversion" in body["stats"] or "total" in body["stats"]


# ── /setting (write) ────────────────────────────────────────────────────────────
async def test_setting_text_field_truncates_and_empty_becomes_null(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    long_text = "x" * 2500
    r = await client.post(
        "/api/dashboard/setting",
        json={
            "init_data": _init(),
            "group_id": GID,
            "field": "welcome_message",
            "value": long_text,
        },
    )
    assert r.json() == {"ok": True}
    await db.refresh(await db.get(Group, GID))
    assert (await db.get(Group, GID)).welcome_message == "x" * 1000  # the column length

    await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "rules_text", "value": ""},
    )
    assert (await db.get(Group, GID)).rules_text is None


async def test_setting_int_field_is_clamped_to_range(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    for field, raw, expected in (
        ("verify_timeout_min", 999, 60),
        ("warn_limit", 0, 1),
        ("flood_max", "7", 7),
        ("flood_max", 1000, 50),
    ):
        await client.post(
            "/api/dashboard/setting",
            json={"init_data": _init(), "group_id": GID, "field": field, "value": raw},
        )
        assert getattr(await db.get(Group, GID), field) == expected


async def test_setting_int_rejects_non_numeric(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    r = await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "warn_limit", "value": "many"},
    )
    assert r.status_code == 400
    assert r.json() == {"detail": "Bad value"}


async def test_setting_enum_whitelist(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    ok = await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "captcha_mode", "value": "button"},
    )
    assert ok.status_code == 200
    assert (await db.get(Group, GID)).captcha_mode == "button"

    bad = await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "warn_action", "value": "nuke"},
    )
    assert bad.status_code == 400


async def test_setting_bool_and_language_rules(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "filter_links", "value": 1},
    )
    assert (await db.get(Group, GID)).filter_links is True

    await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "language", "value": "ru"},
    )
    assert (await db.get(Group, GID)).language == "ru"
    await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "language", "value": "de"},
    )
    assert (await db.get(Group, GID)).language is None


async def test_setting_verified_tag_is_sanitised(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    await client.post(
        "/api/dashboard/setting",
        json={
            "init_data": _init(),
            "group_id": GID,
            "field": "verified_tag",
            "value": "✅ Tasdiqlangan\U0001f389",
        },
    )
    assert (await db.get(Group, GID)).verified_tag == "Tasdiqlangan"


async def test_setting_unknown_field_is_400(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    r = await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "bot_token", "value": "x"},
    )
    assert r.status_code == 400
    assert r.json() == {"detail": "Unknown field"}


async def test_setting_writes_audit_row(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    from sqlalchemy import select

    from vectorguard.shared.infrastructure.db.models import ModLog

    await _group(db)
    await client.post(
        "/api/dashboard/setting",
        json={"init_data": _init(), "group_id": GID, "field": "clean_service", "value": True},
    )
    rows = (await db.execute(select(ModLog))).scalars().all()
    assert [r.action for r in rows] == ["cfg_clean_service"]
    assert rows[0].actor_id == ADMIN


# ── /preset ─────────────────────────────────────────────────────────────────────
async def test_preset_rejects_unknown_level_and_applies_known(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    from vectorguard.shared.application.presets import PRESETS

    await _group(db)
    bad = await client.post(
        "/api/dashboard/preset",
        json={"init_data": _init(), "group_id": GID, "level": "ultra"},
    )
    assert bad.status_code == 400
    assert bad.json() == {"detail": "Bad level"}

    level = next(iter(PRESETS))
    ok = await client.post(
        "/api/dashboard/preset",
        json={"init_data": _init(), "group_id": GID, "level": level},
    )
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}


# ── announcements ───────────────────────────────────────────────────────────────
async def test_announcement_add_list_toggle_remove_cycle(
    client: httpx2.AsyncClient, db: AsyncSession, admin_bot: AsyncMock
) -> None:
    await _group(db)
    base = {"init_data": _init(), "group_id": GID}

    empty = await client.post("/api/dashboard/announcements", json=base)
    assert empty.json() == {"announcements": []}

    added = await client.post(
        "/api/dashboard/announce_add", json={**base, "text": "Hello", "interval_hours": 0}
    )
    assert added.status_code == 200
    ann_id = added.json()["id"]
    assert added.json()["ok"] is True

    listed = (await client.post("/api/dashboard/announcements", json=base)).json()["announcements"]
    assert listed[0]["id"] == ann_id and listed[0]["text"] == "Hello"
    assert listed[0]["enabled"] is True

    t1 = await client.post("/api/dashboard/announce_toggle", json={**base, "ann_id": ann_id})
    assert t1.json() == {"ok": True, "enabled": False}

    t2 = await client.post("/api/dashboard/announce_toggle", json={**base, "ann_id": 999999})
    assert t2.json() == {"ok": False, "enabled": False}

    rm = await client.post("/api/dashboard/announce_remove", json={**base, "ann_id": ann_id})
    assert rm.json() == {"ok": True}
    rm2 = await client.post("/api/dashboard/announce_remove", json={**base, "ann_id": ann_id})
    assert rm2.json() == {"ok": False}


async def test_announcement_add_rejected_when_limit_reached(
    client: httpx2.AsyncClient,
    db: AsyncSession,
    admin_bot: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from vectorguard.modules.announcements.application import announcements

    await _group(db)
    monkeypatch.setattr(announcements, "MAX_PER_GROUP", 0, raising=False)
    r = await client.post(
        "/api/dashboard/announce_add",
        json={"init_data": _init(), "group_id": GID, "text": "x", "interval_hours": 2},
    )
    assert r.status_code == 400
    assert r.json() == {"detail": "Limit reached"}
