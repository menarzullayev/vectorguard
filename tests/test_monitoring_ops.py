"""Ops port (/ready cache, /metrics), the public port without /ready and /metrics, and the multi-bot
rule: the pulse uses the main bot only, so a revoked clone token does not make /ready fail.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx2
import pytest

from vectorguard.shared.infrastructure.monitoring import ops, wiring
from vectorguard.shared.infrastructure.monitoring.heartbeat import Heartbeat, Pinger

MAIN_TOKEN = "".join(["111111111", ":", "Main-", "bot-", "token-", "x" * 24])


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Flags:
    def __init__(self) -> None:
        self.db_ok = True

    async def check_db(self) -> None:
        if not self.db_ok:
            raise RuntimeError("database unreachable")


def _heartbeat(flags: Flags, clock: Clock) -> Heartbeat:
    async def get_me() -> object:
        return object()

    async def send(url: str) -> None:
        raise AssertionError("no key, nothing may be sent")

    return Heartbeat(
        get_me=get_me,
        check_db=flags.check_db,
        check_redis=None,
        pinger=Pinger("", "vectorguard-api", send=send),
        clock=clock,
    )


async def _client(app: Any) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://ops")


async def test_ready_is_cached_for_five_seconds() -> None:
    flags, clock = Flags(), Clock()
    heartbeat = _heartbeat(flags, clock)
    await heartbeat.pulse()  # a good Telegram call first; the probe sends nothing without a key
    app = ops.build_ops_app(lambda: heartbeat, clock=clock)
    async with await _client(app) as client:
        first = await client.get("/ready")
        assert first.status_code == 200
        flags.db_ok = False
        clock.now += 4.0  # still inside the cache window: the old answer
        assert (await client.get("/ready")).status_code == 200
        clock.now += 2.0  # 6 s: the cache has expired, the database is asked again
        down = await client.get("/ready")
        assert down.status_code == 503
        assert down.json()["db"] is False


async def test_ready_is_503_until_the_heartbeat_exists() -> None:
    app = ops.build_ops_app(lambda: None)
    async with await _client(app) as client:
        response = await client.get("/ready")
    assert response.status_code == 503 and response.json()["starting"] is True


async def test_ops_app_serves_metrics_and_health_routes() -> None:
    app = ops.build_ops_app(lambda: None)
    paths = {route.path for route in app.routes if hasattr(route, "path")}
    assert {"/health", "/ready", "/metrics"} <= paths


async def test_public_port_keeps_health_and_drops_ready_and_metrics(client: Any) -> None:
    assert (await client.get("/ready")).status_code == 404
    assert (await client.get("/metrics")).status_code == 404
    assert (await client.get("/health")).status_code == 200


async def test_ops_port_setting_empty_means_off() -> None:
    assert ops.ops_port("") is None
    assert ops.ops_port("  ") is None
    assert ops.ops_port("8002") == 8002


async def test_clone_token_revoked_does_not_fail_readiness(monkeypatch: pytest.MonkeyPatch) -> None:
    from vectorguard.shared.infrastructure.core import registry

    main = SimpleNamespace(id=111111111, get_me=AsyncMock(return_value=object()))
    clone = SimpleNamespace(id=222222222, get_me=AsyncMock(side_effect=RuntimeError("revoked")))
    monkeypatch.setattr(wiring.settings, "bot_token", MAIN_TOKEN)
    monkeypatch.setattr(wiring, "get_bot", lambda bot_id: main if bot_id == 111111111 else clone)
    monkeypatch.setattr(registry, "_bots", {111111111: main, 222222222: clone}, raising=False)
    flags, clock = Flags(), Clock()
    heartbeat = wiring.build_heartbeat()
    heartbeat._check_db = flags.check_db  # the database probe is the only one replaced
    state = await heartbeat.pulse()
    assert state.ok is True
    main.get_me.assert_awaited()
    clone.get_me.assert_not_awaited()
    assert clock.now == 0.0
