"""Audit D05 (rate-limit) + D03 (API versioning)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from vectorguard.modules.dashboard.presentation.routes import _RATE_MAX, _rate_hits, _rate_limit


def test_rate_limit_blocks_after_max() -> None:
    _rate_hits.clear()
    uid = 9999
    for _ in range(_RATE_MAX):
        _rate_limit(uid)  # limit ichida — o'tadi
    with pytest.raises(HTTPException) as exc:
        _rate_limit(uid)  # +1 → bloklanadi
    assert exc.value.status_code == 429


def test_rate_limit_per_user_isolated() -> None:
    _rate_hits.clear()
    for _ in range(_RATE_MAX):
        _rate_limit(1)
    _rate_limit(2)  # boshqa user — o'z oynasi, bloklanmaydi


def test_api_version(client: TestClient) -> None:
    r = client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["api"] == "v1"


def test_v1_alias_exists(client: TestClient) -> None:
    # /api/v1/dashboard/groups mavjud (auth rad etadi — 401, 404 emas)
    r = client.post("/api/v1/dashboard/groups", json={"init_data": "bad"})
    assert r.status_code == 401
    # eski yo'l ham ishlaydi
    r2 = client.post("/api/dashboard/groups", json={"init_data": "bad"})
    assert r2.status_code == 401
