"""Telegram member actions (shared/infrastructure/member_actions.py), every failure path.

Each action returns False and logs when there is no bot, when Telegram refuses (bad request or other
API error), or on an unexpected error; on success it returns True and calls the matching method.
kick is ban followed by unban; when the unban fails the user stays banned and an error is logged.
"""

import logging
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest

from vectorguard.shared.infrastructure import member_actions as ma

BOT_ID = 111222333
CHAT = -100777
USER = 4242
MSG = 9001

ACTIONS: list[tuple[Callable[..., Any], tuple[Any, ...], dict[str, Any], str]] = [
    (ma.restrict_member, (BOT_ID, CHAT, USER), {"can_send": False}, "restrict_chat_member"),
    (ma.kick_member, (BOT_ID, CHAT, USER), {}, "ban_chat_member"),
    (ma.ban_member, (BOT_ID, CHAT, USER), {}, "ban_chat_member"),
    (ma.unban_member, (BOT_ID, CHAT, USER), {}, "unban_chat_member"),
    (ma.promote_member, (BOT_ID, CHAT, USER), {}, "promote_chat_member"),
    (ma.demote_member, (BOT_ID, CHAT, USER), {}, "promote_chat_member"),
    (ma.pin_message, (BOT_ID, CHAT, MSG), {}, "pin_chat_message"),
    (ma.unpin_message, (BOT_ID, CHAT, MSG), {}, "unpin_chat_message"),
]
IDS = [fn.__name__ for fn, _, _, _ in ACTIONS]


def _bot(method: str, **behaviour: Any) -> AsyncMock:
    bot = AsyncMock()
    getattr(bot, method).configure_mock(**behaviour)
    return bot


@pytest.fixture
def bot_for(monkeypatch: pytest.MonkeyPatch) -> Callable[[AsyncMock | None], None]:
    def install(bot: AsyncMock | None) -> None:
        monkeypatch.setattr(ma, "get_bot", lambda bot_id: bot)

    return install


@pytest.mark.parametrize(("fn", "args", "kwargs", "method"), ACTIONS, ids=IDS)
async def test_no_registered_bot_returns_false(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any], method: str, bot_for: Any
) -> None:
    bot_for(None)
    assert await fn(*args, **kwargs) is False


@pytest.mark.parametrize(("fn", "args", "kwargs", "method"), ACTIONS, ids=IDS)
async def test_success_calls_the_telegram_method_and_returns_true(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any], method: str, bot_for: Any
) -> None:
    bot = AsyncMock()
    getattr(bot, method).return_value = True
    bot_for(bot)
    assert await fn(*args, **kwargs) is True
    getattr(bot, method).assert_awaited()


@pytest.mark.parametrize(("fn", "args", "kwargs", "method"), ACTIONS, ids=IDS)
async def test_bad_request_returns_false_and_logs(
    fn: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    method: str,
    bot_for: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    bot_for(_bot(method, side_effect=TelegramBadRequest(method=None, message="chat not found")))
    with caplog.at_level(logging.WARNING, logger=ma.log.name):
        assert await fn(*args, **kwargs) is False
    assert any(r.levelno >= logging.WARNING for r in caplog.records)


@pytest.mark.parametrize(("fn", "args", "kwargs", "method"), ACTIONS, ids=IDS)
async def test_other_api_error_returns_false(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any], method: str, bot_for: Any
) -> None:
    bot_for(_bot(method, side_effect=TelegramAPIError(method=None, message="too many requests")))
    assert await fn(*args, **kwargs) is False


@pytest.mark.parametrize(("fn", "args", "kwargs", "method"), ACTIONS, ids=IDS)
async def test_unexpected_error_returns_false_and_logs_the_traceback(
    fn: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    method: str,
    bot_for: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    bot_for(_bot(method, side_effect=RuntimeError("network blew up")))
    with caplog.at_level(logging.WARNING, logger=ma.log.name):
        assert await fn(*args, **kwargs) is False
    assert any(r.levelno >= logging.WARNING for r in caplog.records)


async def test_kick_bans_then_unbans(bot_for: Any) -> None:
    bot = AsyncMock()
    bot_for(bot)
    assert await ma.kick_member(BOT_ID, CHAT, USER) is True
    bot.ban_chat_member.assert_awaited_once_with(chat_id=CHAT, user_id=USER)
    bot.unban_chat_member.assert_awaited_once_with(chat_id=CHAT, user_id=USER)


async def test_kick_stops_after_a_failed_ban(bot_for: Any) -> None:
    bot = AsyncMock()
    bot.ban_chat_member.side_effect = TelegramBadRequest(method=None, message="no rights")
    bot_for(bot)
    assert await ma.kick_member(BOT_ID, CHAT, USER) is False
    bot.unban_chat_member.assert_not_awaited()


async def test_kick_whose_unban_fails_reports_the_user_still_banned(
    bot_for: Any, caplog: pytest.LogCaptureFixture
) -> None:
    bot = AsyncMock()
    bot.unban_chat_member.side_effect = RuntimeError("unban down")
    bot_for(bot)
    with caplog.at_level(logging.ERROR, logger=ma.log.name):
        assert await ma.kick_member(BOT_ID, CHAT, USER) is False
    bot.ban_chat_member.assert_awaited_once()
    assert any("BANNED" in r.getMessage() and r.levelno == logging.ERROR for r in caplog.records)
