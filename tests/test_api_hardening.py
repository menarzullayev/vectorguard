"""Audit D05 (rate-limit) + D03 (API versioning)."""

from __future__ import annotations

import httpx2
import pytest
from fastapi import HTTPException

from vectorguard.modules.dashboard.presentation.routes import _RATE_MAX, _rate_hits, _rate_limit


async def test_rate_limit_blocks_after_max() -> None:
    _rate_hits.clear()
    uid = 9999
    for _ in range(_RATE_MAX):
        _rate_limit(uid)  # limit ichida — o'tadi
    with pytest.raises(HTTPException) as exc:
        _rate_limit(uid)  # +1 → bloklanadi
    assert exc.value.status_code == 429


async def test_rate_limit_per_user_isolated() -> None:
    _rate_hits.clear()
    for _ in range(_RATE_MAX):
        _rate_limit(1)
    _rate_limit(2)  # boshqa user — o'z oynasi, bloklanmaydi


async def test_api_version(client: httpx2.AsyncClient) -> None:
    r = await client.get("/api/version")
    assert r.status_code == 200
    assert r.json()["api"] == "v1"


async def test_v1_alias_exists(client: httpx2.AsyncClient) -> None:
    # /api/v1/dashboard/groups mavjud (auth rad etadi — 401, 404 emas)
    r = await client.post("/api/v1/dashboard/groups", json={"init_data": "bad"})
    assert r.status_code == 401
    # eski yo'l ham ishlaydi
    r2 = await client.post("/api/dashboard/groups", json={"init_data": "bad"})
    assert r2.status_code == 401
