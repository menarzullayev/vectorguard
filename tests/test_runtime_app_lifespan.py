"""Characterization of the runtime lifespan (runtime/app.py): startup order and shutdown cleanup.

Every external step (migrations, Telegram calls, Sentry, the ops server, the background loops) is
replaced with a fake that records the call, so the test checks the sequence without network or DB.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from vectorguard.runtime import app as runtime_app


class _Bot:
    def __init__(self, bot_id: int) -> None:
        self.id = bot_id

    async def set_my_settings(self, **_k: Any) -> None:
        return None

    async def set_webhook(self, **_k: Any) -> None:
        return None

    async def get_me(self) -> SimpleNamespace:
        return SimpleNamespace(username="vg")

    async def delete_webhook(self) -> None:
        return None


class _CM:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, *_exc: object) -> None:
        return None


async def _loop_forever() -> None:
    await asyncio.sleep(3600)


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    log: list[str] = []

    async def upgrade() -> None:
        log.append("upgrade")

    async def seed(_s: Any) -> None:
        log.append("seed")

    async def load_clones(_s: Any) -> None:
        log.append("load_clones")

    async def setup_commands(_bot: Any) -> None:
        log.append("setup_commands")

    async def close_bots() -> None:
        log.append("close_bots")

    async def close_cache() -> None:
        log.append("close_cache")

    async def cancel_tasks() -> None:
        log.append("antiad.cancel_tasks")

    async def stop_ops(ops: object) -> None:
        log.append(f"stop_ops:{ops}")

    class _Heartbeat:
        async def run(self, stop: asyncio.Event) -> None:
            try:
                await stop.wait()
            finally:
                # shutdown sets the event and then cancels the task: record the stop either way
                log.append("heartbeat_stopped")

    bots = {1: _Bot(1), 2: _Bot(2)}
    monkeypatch.setattr(runtime_app, "configure_logging", lambda _lvl: log.append("logging"))
    monkeypatch.setattr(runtime_app, "upgrade_to_head", upgrade)
    monkeypatch.setattr(runtime_app, "async_session_factory", lambda: _CM())
    monkeypatch.setattr(runtime_app, "build_bots", lambda: bots)
    monkeypatch.setattr(runtime_app, "all_bots", lambda: list(bots.values()))
    monkeypatch.setattr(runtime_app, "setup_commands", setup_commands)
    monkeypatch.setattr(runtime_app, "close_bots", close_bots)
    monkeypatch.setattr(runtime_app, "close_cache", close_cache)
    monkeypatch.setattr(runtime_app.antiad, "cancel_tasks", cancel_tasks)
    monkeypatch.setattr(runtime_app, "_sweep_loop", _loop_forever)
    monkeypatch.setattr(runtime_app, "_digest_loop", _loop_forever)
    monkeypatch.setattr(runtime_app, "_announce_loop", _loop_forever)
    monkeypatch.setattr(runtime_app.settings, "webhook_base_url", "")
    monkeypatch.setattr(runtime_app, "init_sentry", lambda: log.append("sentry"))
    monkeypatch.setattr(runtime_app, "build_heartbeat", lambda: _Heartbeat())
    monkeypatch.setattr(runtime_app, "ops_port", lambda _s: None)
    monkeypatch.setattr(runtime_app, "stop_ops_server", stop_ops)

    import vectorguard.modules.clone.infrastructure.clone as clone_mod
    import vectorguard.shared.infrastructure.emoji as emoji_mod

    monkeypatch.setattr(clone_mod, "load_clones", load_clones)
    monkeypatch.setattr(emoji_mod, "seed_emoji", seed)
    return log


async def test_lifespan_startup_then_clean_shutdown(app: Any, events: list[str]) -> None:
    async with app.router.lifespan_context(app):
        assert app.state.dp is not None
        assert app.state.heartbeat is not None
        assert events[:4] == ["logging", "upgrade", "seed", "load_clones"]
        assert events.count("setup_commands") == 2
        assert "sentry" in events

    # shutdown order: heartbeat stop, ops stop, antiad tasks, bots, cache
    assert "stop_ops:None" in events  # stop_ops_server runs even when no ops port is set
    assert events.index("antiad.cancel_tasks") < events.index("close_bots")
    assert events.index("close_bots") < events.index("close_cache")


async def test_lifespan_continues_when_non_critical_steps_fail(
    monkeypatch: pytest.MonkeyPatch, app: Any, events: list[str]
) -> None:
    async def broken(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("telegram down")

    monkeypatch.setattr(runtime_app, "setup_commands", broken)

    async with app.router.lifespan_context(app):
        assert app.state.dp is not None
    assert "close_cache" in events
