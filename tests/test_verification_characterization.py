"""Characterization of the verification Telegram actions (approve, decline, webapp, unpin).

Written before the verification module is split into application, infrastructure and
presentation: each branch (unknown bot, success, "already resolved" errors, other Telegram errors, other exceptions)
is pinned so the move keeps the same behaviour.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest

from vectorguard.modules.verification.application import verification as v


def _bot(**methods: AsyncMock) -> MagicMock:
    bot = MagicMock()
    for name, mock in methods.items():
        setattr(bot, name, mock)
    return bot


def _bad(message: str) -> TelegramBadRequest:
    return TelegramBadRequest(method=MagicMock(), message=message)


def _api_error() -> TelegramAPIError:
    return TelegramAPIError(method=MagicMock(), message="boom")


@pytest.fixture
def no_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(v, "get_bot", lambda _bid: None)


@pytest.fixture
def bot_with(monkeypatch: pytest.MonkeyPatch):
    def install(**methods: AsyncMock) -> MagicMock:
        bot = _bot(**methods)
        monkeypatch.setattr(v, "get_bot", lambda _bid: bot)
        return bot

    return install


# unknown bot: every action reports "nothing done"
async def test_unknown_bot_returns_negative_results(no_bot: None) -> None:
    assert await v.send_webapp_to_join_requester(1, "q", "https://x") is False
    assert await v.approve_join(1, -100, 5) is False
    assert await v.decline_join(1, -100, 5) is False
    assert await v.unpin_all(1, -100) is False
    assert await v.send_message(1, -100, "hi") is None


# send_webapp_to_join_requester
async def test_webapp_success_returns_telegram_result(bot_with) -> None:
    send = AsyncMock(return_value=True)
    bot_with(send_chat_join_request_web_app=send)
    assert await v.send_webapp_to_join_requester(1, "qid", "https://app") is True
    send.assert_awaited_once_with(chat_join_request_query_id="qid", web_app_url="https://app")


async def test_webapp_telegram_error_is_false(bot_with) -> None:
    bot_with(send_chat_join_request_web_app=AsyncMock(side_effect=_api_error()))
    assert await v.send_webapp_to_join_requester(1, "qid", "https://app") is False


async def test_webapp_other_exception_is_false(bot_with) -> None:
    bot_with(send_chat_join_request_web_app=AsyncMock(side_effect=RuntimeError("x")))
    assert await v.send_webapp_to_join_requester(1, "qid", "https://app") is False


# approve_join
async def test_approve_success(bot_with) -> None:
    approve = AsyncMock(return_value=True)
    bot_with(approve_chat_join_request=approve)
    assert await v.approve_join(1, -100, 5) is True
    approve.assert_awaited_once_with(chat_id=-100, user_id=5)


@pytest.mark.parametrize("message", ["USER_ALREADY_PARTICIPANT", "HIDE_REQUESTER_MISSING"])
async def test_approve_already_resolved_counts_as_success(bot_with, message: str) -> None:
    bot_with(approve_chat_join_request=AsyncMock(side_effect=_bad(message)))
    assert await v.approve_join(1, -100, 5) is True


async def test_approve_other_bad_request_is_false(bot_with) -> None:
    bot_with(approve_chat_join_request=AsyncMock(side_effect=_bad("CHAT_ADMIN_REQUIRED")))
    assert await v.approve_join(1, -100, 5) is False


async def test_approve_telegram_error_and_exception_are_false(bot_with) -> None:
    bot_with(approve_chat_join_request=AsyncMock(side_effect=_api_error()))
    assert await v.approve_join(1, -100, 5) is False
    bot_with(approve_chat_join_request=AsyncMock(side_effect=RuntimeError("x")))
    assert await v.approve_join(1, -100, 5) is False


# decline_join
async def test_decline_success(bot_with) -> None:
    decline = AsyncMock(return_value=True)
    bot_with(decline_chat_join_request=decline)
    assert await v.decline_join(1, -100, 5) is True
    decline.assert_awaited_once_with(chat_id=-100, user_id=5)


@pytest.mark.parametrize("message", ["HIDE_REQUESTER_MISSING", "USER_ALREADY_PARTICIPANT"])
async def test_decline_already_resolved_counts_as_success(bot_with, message: str) -> None:
    bot_with(decline_chat_join_request=AsyncMock(side_effect=_bad(message)))
    assert await v.decline_join(1, -100, 5) is True


async def test_decline_other_errors_are_false(bot_with) -> None:
    bot_with(decline_chat_join_request=AsyncMock(side_effect=_bad("OTHER")))
    assert await v.decline_join(1, -100, 5) is False
    bot_with(decline_chat_join_request=AsyncMock(side_effect=_api_error()))
    assert await v.decline_join(1, -100, 5) is False
    bot_with(decline_chat_join_request=AsyncMock(side_effect=RuntimeError("x")))
    assert await v.decline_join(1, -100, 5) is False


# unpin_all
async def test_unpin_all_success_and_failure(bot_with) -> None:
    unpin = AsyncMock()
    bot_with(unpin_all_chat_messages=unpin)
    assert await v.unpin_all(1, -100) is True
    unpin.assert_awaited_once_with(chat_id=-100)
    bot_with(unpin_all_chat_messages=AsyncMock(side_effect=RuntimeError("x")))
    assert await v.unpin_all(1, -100) is False


# send_message
async def test_send_message_delivers(bot_with) -> None:
    send = AsyncMock()
    bot_with(send_message=send)
    assert await v.send_message(1, -100, "hi") is None
    send.assert_awaited_once_with(chat_id=-100, text="hi")


async def test_send_message_swallows_telegram_and_other_errors(bot_with) -> None:
    bot_with(send_message=AsyncMock(side_effect=_api_error()))
    assert await v.send_message(1, -100, "hi") is None
    bot_with(send_message=AsyncMock(side_effect=RuntimeError("x")))
    assert await v.send_message(1, -100, "hi") is None
