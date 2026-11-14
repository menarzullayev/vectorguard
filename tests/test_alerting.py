"""Audit G04/G06 — admin alert (throttle + fail-safe)."""

from __future__ import annotations

import vectorguard.core.registry as registry
from vectorguard.services import alerting


async def test_alert_sends_then_throttles(mock_bot) -> None:  # type: ignore[no-untyped-def]
    alerting._last_sent.clear()
    ok1 = await alerting.alert_admin("test xato", dedup_key="k", throttle=600)
    assert ok1 is True
    mock_bot.send_message.assert_awaited()
    # Oynada ikkinchi chaqiruv — throttled (yuborilmaydi)
    ok2 = await alerting.alert_admin("test xato", dedup_key="k", throttle=600)
    assert ok2 is False


async def test_alert_no_bots_returns_false(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    alerting._last_sent.clear()
    monkeypatch.setattr(registry, "_bots", {})
    assert await alerting.alert_admin("x", dedup_key="none") is False


async def test_alert_different_keys_not_throttled(mock_bot) -> None:  # type: ignore[no-untyped-def]
    alerting._last_sent.clear()
    assert await alerting.alert_admin("a", dedup_key="k1", throttle=600) is True
    assert await alerting.alert_admin("b", dedup_key="k2", throttle=600) is True
