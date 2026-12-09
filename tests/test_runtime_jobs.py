"""Characterization of runtime/jobs.py: each loop does one pass with the expected effect.

The loops sleep forever. The fake sleep lets the first call through and raises CancelledError on the
next one, so each loop runs one pass and stops. Database, Telegram and the other services are fakes.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from vectorguard.runtime import jobs


class _Result:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self) -> _Result:
        return self

    def all(self) -> list[Any]:
        return self._rows


class _Session:
    def __init__(self, groups: list[Any] | None = None, user: Any = None) -> None:
        self.groups = groups or []
        self.user = user
        self.commits = 0

    async def execute(self, *_a: Any, **_k: Any) -> _Result:
        return _Result(self.groups)

    async def commit(self) -> None:
        self.commits += 1

    async def get(self, _model: Any, _pk: Any) -> Any:
        return self.user


class _CM:
    def __init__(self, session: _Session) -> None:
        self.session = session

    async def __aenter__(self) -> _Session:
        return self.session

    async def __aexit__(self, *_exc: object) -> None:
        return None


def _use_session(monkeypatch: pytest.MonkeyPatch, session: _Session) -> None:
    monkeypatch.setattr(jobs, "async_session_factory", lambda: _CM(session))


def _sleeps(monkeypatch: pytest.MonkeyPatch, passes: int) -> list[float]:
    """Let `passes` sleeps through, then cancel the loop."""
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)
        if len(delays) > passes:
            raise asyncio.CancelledError

    monkeypatch.setattr(jobs, "asyncio", SimpleNamespace(sleep=fake_sleep))
    return delays


class _Bot:
    def __init__(self, *, fail_send: bool = False, username: str = "vg_bot") -> None:
        self.fail_send = fail_send
        self.username = username
        self.sent: list[tuple[Any, str]] = []

    async def send_message(self, chat_id: int, text: str, **_k: Any) -> None:
        if self.fail_send:
            raise RuntimeError("telegram down")
        self.sent.append((chat_id, text))

    async def get_chat_member_count(self, _chat_id: int) -> int:
        return 42

    async def me(self) -> SimpleNamespace:
        return SimpleNamespace(username=self.username)


@pytest.fixture(autouse=True)
def _plain_translations(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "t", lambda key, _lang, **_kw: key)


async def test_send_to_owner_uses_first_bot_that_delivers(monkeypatch: pytest.MonkeyPatch) -> None:
    failing, working = _Bot(fail_send=True), _Bot()
    monkeypatch.setattr(jobs, "all_bots", lambda: [failing, working])
    assert await jobs._send_to_owner(7, "hi") is True
    assert working.sent == [(7, "hi")]


async def test_send_to_owner_without_bots_returns_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "all_bots", lambda: [])
    assert await jobs._send_to_owner(7, "hi") is False


async def test_sweep_loop_runs_each_task_once(monkeypatch: pytest.MonkeyPatch) -> None:
    session = _Session()
    _use_session(monkeypatch, session)
    seen: dict[str, Any] = {}

    async def timeout_sweep(_s: Any) -> int:
        seen["sweep"] = True
        return 2

    async def purge_old_modlogs(_s: Any, days: int) -> int:
        seen["modlog_days"] = days
        return 1

    async def activity_purge(_s: Any, days: int) -> int:
        seen["activity_days"] = days
        return 0

    async def activity_summary(_s: Any) -> dict[str, int]:
        return {"dau": 1, "wau": 2, "mau": 3, "reach_30d": 4}

    async def referral_job() -> None:
        seen["referral"] = True

    async def reminder_job() -> None:
        seen["reminder"] = True

    monkeypatch.setattr(jobs, "timeout_sweep", timeout_sweep)
    # sweep timers compare against monotonic time: make every timer due on the first pass
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: 10**7))
    monkeypatch.setattr(jobs, "purge_old_modlogs", purge_old_modlogs)
    monkeypatch.setattr(jobs.activity, "purge", activity_purge)
    monkeypatch.setattr(jobs.activity, "summary", activity_summary)
    monkeypatch.setattr(jobs, "_referral_job", referral_job)
    monkeypatch.setattr(jobs, "_setup_reminder_job", reminder_job)
    delays = _sleeps(monkeypatch, passes=1)

    with pytest.raises(asyncio.CancelledError):
        await jobs._sweep_loop()

    assert delays[0] == 60
    assert seen["sweep"] and seen["referral"] and seen["reminder"]
    assert "modlog_days" in seen and "activity_days" in seen
    assert session.commits == 0


async def test_sweep_loop_alerts_once_and_backs_off_on_repeated_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_session(monkeypatch, _Session())
    alerts: list[str] = []

    async def failing_sweep(_s: Any) -> int:
        raise ValueError("db gone")

    async def record_alert(text: str, **_k: Any) -> None:
        alerts.append(text)

    monkeypatch.setattr(jobs, "timeout_sweep", failing_sweep)
    monkeypatch.setattr(jobs, "alert_admin", record_alert)
    delays = _sleeps(monkeypatch, passes=2)

    with pytest.raises(asyncio.CancelledError):
        await jobs._sweep_loop()

    # first failure alerts; the identical second failure is only logged; delay grows 60 -> 120
    assert len(alerts) == 1
    assert "db gone" in alerts[0]
    assert delays == [60, 120, 240]


async def test_referral_job_rewards_due_referrer_once(monkeypatch: pytest.MonkeyPatch) -> None:
    group = SimpleNamespace(
        id=-100, title="Shop", referred_by=7, referral_rewarded=False, member_count=0
    )
    user = SimpleNamespace(language="uz")
    session = _Session(groups=[group], user=user)
    _use_session(monkeypatch, session)
    monkeypatch.setattr(jobs, "all_bots", lambda: [_Bot()])
    sent: list[tuple[int, str]] = []

    async def record_owner(uid: int, text: str) -> bool:
        sent.append((uid, text))
        return True

    async def due_referrals(_s: Any) -> list[Any]:
        return [group]

    async def grant(_s: Any, _referrer: int, _days: int) -> bool:
        return True

    from vectorguard.shared.infrastructure import growth as growth_db

    monkeypatch.setattr(growth_db, "due_referrals", due_referrals)
    monkeypatch.setattr(growth_db, "grant_referral_reward", grant)
    monkeypatch.setattr(jobs, "_send_to_owner", record_owner)

    await jobs._referral_job()

    assert group.member_count == 42
    assert group.referral_rewarded is True
    assert sent == [(7, "referral_reward_applied")]
    assert session.commits == 1


async def test_setup_reminder_sends_once_per_72_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    fresh = SimpleNamespace(
        id=-200,
        title="New",
        owner_user_id=9,
        language=None,
        setup_reminded_at=None,
        created_at=now,
    )
    recently_reminded = SimpleNamespace(
        id=-201,
        title="Old",
        owner_user_id=9,
        language=None,
        setup_reminded_at=now - timedelta(hours=1),
        created_at=now,
    )
    session = _Session(groups=[fresh, recently_reminded])
    _use_session(monkeypatch, session)
    bot = _Bot()
    monkeypatch.setattr(jobs, "all_bots", lambda: [bot])

    from vectorguard.modules.setup_health.application import setup_health

    async def check_group(_bot: Any, _gid: int) -> list[str]:
        return ["critical"]

    from vectorguard.modules.setup_health.presentation import checks as setup_checks

    monkeypatch.setattr(setup_checks, "check_group", check_group)
    monkeypatch.setattr(setup_health, "has_critical", lambda checks: bool(checks))
    monkeypatch.setattr(setup_health, "render", lambda *_a, **_k: "render")
    sent: list[tuple[int, str]] = []

    async def record_owner(uid: int, text: str) -> bool:
        sent.append((uid, text))
        return True

    monkeypatch.setattr(jobs, "_send_to_owner", record_owner)

    await jobs._setup_reminder_job()

    assert len(sent) == 1 and sent[0][0] == 9
    assert fresh.setup_reminded_at is not None
    assert session.commits == 1


async def test_digest_loop_disabled_returns_without_sleeping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jobs.settings, "digest_enabled", False)
    delays = _sleeps(monkeypatch, passes=5)
    await jobs._digest_loop()
    assert delays == []


async def test_digest_loop_sends_stats_to_each_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs.settings, "digest_enabled", True)
    monkeypatch.setattr(jobs.settings, "digest_interval_days", 7)
    group = SimpleNamespace(id=-300, title="Digest", owner_user_id=11, language=None)
    _use_session(monkeypatch, _Session(groups=[group]))

    async def stats(_s: Any, _gid: int) -> dict[str, int]:
        return {"members": 5}

    monkeypatch.setattr(jobs, "extended_stats", stats)
    sent: list[tuple[int, str]] = []

    async def record_owner(uid: int, text: str) -> bool:
        sent.append((uid, text))
        return True

    monkeypatch.setattr(jobs, "_send_to_owner", record_owner)
    delays = _sleeps(monkeypatch, passes=1)

    with pytest.raises(asyncio.CancelledError):
        await jobs._digest_loop()

    assert delays[0] == 7 * 86400
    assert [uid for uid, _ in sent] == [11]


async def test_digest_loop_alerts_when_the_pass_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs.settings, "digest_enabled", True)
    monkeypatch.setattr(jobs.settings, "digest_interval_days", 1)

    def broken(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("db down")

    monkeypatch.setattr(jobs, "async_session_factory", broken)
    alerts: list[str] = []

    async def record_alert(text: str, **_k: Any) -> None:
        alerts.append(text)

    monkeypatch.setattr(jobs, "alert_admin", record_alert)
    _sleeps(monkeypatch, passes=1)

    with pytest.raises(asyncio.CancelledError):
        await jobs._digest_loop()

    assert alerts == ["Digest loop xato"]


async def test_announce_loop_sends_due_announcement_and_reschedules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    due = SimpleNamespace(group_id=-400, text="Hello", interval_hours=2, next_run_at=None)
    _use_session(monkeypatch, _Session())
    bot = _Bot()
    monkeypatch.setattr(jobs, "all_bots", lambda: [bot])

    from vectorguard.modules.announcements.infrastructure import announcements

    async def due_announcements(_s: Any, _now: Any) -> list[Any]:
        return [due]

    monkeypatch.setattr(announcements, "due_announcements", due_announcements)

    class _Limiter:
        def slot(self, _gid: int) -> _Slot:
            return _Slot()

    class _Slot:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *_exc: object) -> None:
            return None

    monkeypatch.setattr(jobs, "_send_limiter", _Limiter())
    _sleeps(monkeypatch, passes=1)

    with pytest.raises(asyncio.CancelledError):
        await jobs._announce_loop()

    assert bot.sent == [(-400, "Hello")]
    assert due.next_run_at > datetime.now(UTC)


async def test_announce_loop_tries_next_bot_when_send_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    due = SimpleNamespace(group_id=-401, text="Retry")
    _use_session(monkeypatch, _Session())
    failing, working = _Bot(fail_send=True), _Bot()
    monkeypatch.setattr(jobs, "all_bots", lambda: [failing, working])

    from vectorguard.modules.announcements.infrastructure import announcements

    async def due_announcements(_s: Any, _now: Any) -> list[Any]:
        return [due]

    monkeypatch.setattr(announcements, "due_announcements", due_announcements)

    class _Slot:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *_exc: object) -> None:
            return None

    class _Limiter:
        def slot(self, _gid: int) -> _Slot:
            return _Slot()

    monkeypatch.setattr(jobs, "_send_limiter", _Limiter())
    _sleeps(monkeypatch, passes=1)

    with pytest.raises(asyncio.CancelledError):
        await jobs._announce_loop()

    assert working.sent == [(-401, "Retry")]
