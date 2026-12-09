"""Heartbeat, readiness and Healthchecks pings (core/monitoring, /ready).

The clock is fake: each pulse advances it by PULSE_SEC. Healthchecks sends are recorded, not made.
"""

import asyncio
import logging
from typing import Any

import pytest

from vectorguard.shared.infrastructure.monitoring import heartbeat as hb
from vectorguard.shared.infrastructure.monitoring.heartbeat import PULSE_SEC, Heartbeat, Pinger

SECRET_KEY = "SECRETKEY-123"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Probe:
    """Controls the three dependencies: get_me, the database and Redis."""

    def __init__(self) -> None:
        self.telegram_ok = True
        self.db_ok = True
        self.redis_ok = True

    async def get_me(self) -> object:
        if not self.telegram_ok:
            raise RuntimeError("telegram unreachable")
        return object()

    async def check_db(self) -> None:
        if not self.db_ok:
            raise RuntimeError("database unreachable")

    async def check_redis(self) -> None:
        if not self.redis_ok:
            raise RuntimeError("redis unreachable")


def _heartbeat(
    probe: Probe, clock: Clock, key: str = SECRET_KEY, *, with_redis: bool = False
) -> tuple[Heartbeat, list[str]]:
    sent: list[str] = []

    async def send(url: str) -> None:
        sent.append(url)

    hbeat = Heartbeat(
        get_me=probe.get_me,
        check_db=probe.check_db,
        check_redis=probe.check_redis if with_redis else None,
        pinger=Pinger(key, "vectorguard-api", send=send),
        clock=clock,
    )
    return hbeat, sent


def _kinds(sent: list[str]) -> list[str]:
    return ["fail" if url.endswith("/fail?create=1") else "ping" for url in sent]


async def test_without_a_key_nothing_is_sent_and_readiness_is_ok() -> None:
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock, key="")
    state = await hbeat.pulse()
    assert state.ok is True
    assert sent == []


async def test_ten_quiet_minutes_send_only_normal_pings() -> None:
    # No webhook traffic: the pulse alone keeps the bot ready.
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock)
    for _ in range(10):
        await hbeat.pulse()
        clock.advance(PULSE_SEC)
    assert len(sent) == 10
    assert set(_kinds(sent)) == {"ping"}


async def test_first_pulse_runs_at_once_and_pings_when_ready() -> None:
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock)
    state = await hbeat.pulse()
    assert state.ok is True
    assert state.telegram_age_sec == 0.0
    assert _kinds(sent) == ["ping"]


async def test_get_me_failing_within_the_grace_window_still_pings() -> None:
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock)
    await hbeat.pulse()  # last good call at t=0
    probe.telegram_ok = False
    for _ in range(4):  # 60..240 s without a good call: still within 300 s
        clock.advance(PULSE_SEC)
        await hbeat.pulse()
    assert set(_kinds(sent)) == {"ping"}


async def test_get_me_failing_beyond_the_grace_window_sends_fail() -> None:
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock)
    await hbeat.pulse()
    probe.telegram_ok = False
    for _ in range(6):  # 360 s without a good call
        clock.advance(PULSE_SEC)
        await hbeat.pulse()
    assert _kinds(sent)[-1] == "fail"
    assert "fail" in _kinds(sent) and _kinds(sent)[0] == "ping"


async def test_database_down_sends_fail_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hb, "DB_TIMEOUT_SEC", 0.05)
    probe, clock = Probe(), Clock()
    probe.db_ok = False
    hbeat, sent = _heartbeat(probe, clock)
    state = await hbeat.pulse()
    assert state.db is False and state.ok is False
    assert _kinds(sent) == ["fail"]


async def test_database_that_hangs_is_not_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hb, "DB_TIMEOUT_SEC", 0.05)
    clock = Clock()

    async def hang() -> None:
        await asyncio.sleep(10)

    probe = Probe()
    hbeat = Heartbeat(
        get_me=probe.get_me,
        check_db=hang,
        check_redis=None,
        pinger=Pinger("", "vectorguard-api", send=_never),
        clock=clock,
    )
    state = await hbeat.readiness()
    assert state.db is False


async def _never(url: str) -> None:
    raise AssertionError(url)  # no key means no request


async def test_redis_is_part_of_readiness_only_when_configured() -> None:
    probe, clock = Probe(), Clock()
    hbeat, sent = _heartbeat(probe, clock, with_redis=False)
    assert (await hbeat.pulse()).redis is None

    probe.redis_ok = False
    hbeat, sent = _heartbeat(probe, clock, with_redis=True)
    state = await hbeat.pulse()
    assert state.redis is False and state.ok is False
    assert _kinds(sent) == ["fail"]


async def test_the_key_never_reaches_a_log(caplog: pytest.LogCaptureFixture) -> None:
    probe, clock = Probe(), Clock()
    probe.db_ok = False

    async def send_error(url: str) -> None:
        raise RuntimeError(f"cannot reach {url}")  # an error that carries the URL

    hbeat = Heartbeat(
        get_me=probe.get_me,
        check_db=probe.check_db,
        check_redis=None,
        pinger=Pinger(SECRET_KEY, "vectorguard-api", send=send_error),
        clock=clock,
    )
    with caplog.at_level(logging.DEBUG):
        await hbeat.pulse()
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert SECRET_KEY not in text
    assert "vectorguard-api" in text  # the check slug is allowed


async def test_ready_route_reports_200_when_ready_and_503_when_not(client: Any, app: Any) -> None:
    probe, clock = Probe(), Clock()
    hbeat, _sent = _heartbeat(probe, clock, key="")
    app.state.heartbeat = hbeat
    await hbeat.pulse()
    ok = await client.get("/ready")
    assert ok.status_code == 200 and ok.json()["ok"] is True

    probe.db_ok = False
    down = await client.get("/ready")
    assert down.status_code == 503 and down.json()["db"] is False


async def test_ready_route_is_503_before_the_heartbeat_starts(client: Any, app: Any) -> None:
    if hasattr(app.state, "heartbeat"):
        delattr(app.state, "heartbeat")
    response = await client.get("/ready")
    assert response.status_code == 503 and response.json()["starting"] is True
