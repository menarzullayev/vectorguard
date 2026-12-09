"""The log context survives an error until the framework logs it (0008.76 standard fix).

Before the fix, the middlewares cleared the context in `finally`, so the line that logs a handler
or route error had no update_id, user_id, chat_id or request_id. These tests read the context
right after the error leaves the middleware, which is when the framework logs it, and check that
the next request or update does not inherit the previous ids.
"""

import structlog
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from vectorguard.shared.infrastructure.core.context_aiogram import (
    HandlerLogContext,
    UpdateLogContext,
)
from vectorguard.shared.infrastructure.core.context_asgi import RequestLogContext

UPDATE_ID = 900001
USER_ID = 4242
CHAT_ID = -100777


def _update() -> Update:
    return Update.model_validate(
        {
            "update_id": UPDATE_ID,
            "message": {
                "message_id": 1,
                "date": 1_700_000_000,
                "chat": {"id": CHAT_ID, "type": "supergroup", "title": "G"},
                "from": {"id": USER_ID, "is_bot": False, "first_name": "U"},
                "text": "hi",
            },
        }
    )


async def test_aiogram_handler_error_keeps_update_ids_for_the_log_line() -> None:
    structlog.contextvars.clear_contextvars()
    dp = Dispatcher()
    dp.update.outer_middleware(UpdateLogContext())
    dp.message.middleware(HandlerLogContext())
    seen: dict[str, object] = {}

    @dp.message()
    async def failing(message: object) -> None:
        raise ValueError("handler broke")

    @dp.error()
    async def on_error(event: object) -> None:
        # the framework's error callback runs inside the update middleware, as the log line does
        seen.update(structlog.contextvars.get_contextvars())

    await dp.feed_update(Bot("123456789:AAFakeTokenFakeTokenFakeTokenFake1"), _update())
    assert seen["update_id"] == UPDATE_ID
    assert seen["user_id"] == USER_ID
    assert seen["chat_id"] == CHAT_ID
    assert "handler" in seen


async def test_next_update_does_not_inherit_the_previous_ids() -> None:
    structlog.contextvars.clear_contextvars()
    dp = Dispatcher()
    dp.update.outer_middleware(UpdateLogContext())
    seen: list[dict[str, object]] = []

    @dp.message()
    async def ok(message: object) -> None:
        seen.append(dict(structlog.contextvars.get_contextvars()))

    bot = Bot("123456789:AAFakeTokenFakeTokenFakeTokenFake1")
    await dp.feed_update(bot, _update())
    other = _update().model_copy(update={"update_id": UPDATE_ID + 1})
    await dp.feed_update(bot, other)
    assert seen[1]["update_id"] == UPDATE_ID + 1
    assert seen[1]["user_id"] == USER_ID  # same sender, but the id is the new update's
    assert len({s["update_id"] for s in seen}) == 2


async def test_asgi_error_keeps_request_id_after_the_app_raises() -> None:
    structlog.contextvars.clear_contextvars()
    after: dict[str, object] = {}

    async def boom(request: object) -> PlainTextResponse:
        raise RuntimeError("route broke")

    app = RequestLogContext(Starlette(routes=[Route("/boom", boom)]))
    sent: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/boom",
        "query_string": b"",
        "headers": [(b"x-request-id", b"req-abc-1")],
    }
    try:
        await app(scope, receive, send)
    except RuntimeError:
        after.update(structlog.contextvars.get_contextvars())
    assert after.get("request_id") == "req-abc-1"
    assert after.get("path") == "/boom"


async def test_next_request_does_not_inherit_the_previous_request_id() -> None:
    structlog.contextvars.clear_contextvars()
    seen: list[str] = []

    async def page(request: object) -> PlainTextResponse:
        seen.append(str(structlog.contextvars.get_contextvars().get("request_id")))
        return PlainTextResponse("ok")

    app = RequestLogContext(Starlette(routes=[Route("/page", page)]))

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        return None

    for rid in (b"first-id-1", b"second-id-2"):
        await app(
            {
                "type": "http",
                "method": "GET",
                "path": "/page",
                "query_string": b"",
                "headers": [(b"x-request-id", rid)],
            },
            receive,
            send,
        )
    assert seen == ["first-id-1", "second-id-2"]
