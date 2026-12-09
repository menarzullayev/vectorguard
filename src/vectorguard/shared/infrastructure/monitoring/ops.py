"""Ops port (0007): /health, /ready and /metrics on 127.0.0.1:OPS_PORT, apart from the public port.

The public port (cloudflared tunnel) keeps /health only: the production watchdog reads it there.
/ready is cached for READY_CACHE_SEC seconds, so a poller never hits the database and Telegram
on every request. OPS_PORT empty means the ops server is off.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import time
from collections.abc import Callable

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select, text

from vectorguard.shared.infrastructure.core.metrics import active_groups
from vectorguard.shared.infrastructure.core.registry import all_bots
from vectorguard.shared.infrastructure.db import Group, async_session_factory
from vectorguard.shared.infrastructure.monitoring.heartbeat import Heartbeat, Readiness

log = logging.getLogger(__name__)

READY_CACHE_SEC = 5.0


async def health_payload() -> dict[str, object]:
    """DB ping and the bot count. Served on the public port and on the ops port."""
    db_ok = True
    try:
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {"ok": db_ok, "db": "up" if db_ok else "down", "bots": len(all_bots())}


async def metrics_response() -> Response:
    try:
        async with async_session_factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(Group).where(Group.bot_present.is_(True))
            )
        active_groups.set(count or 0)
    except Exception:
        log.exception("metrics: active_groups not updated")
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class ReadyCache:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._value: tuple[float, Readiness] | None = None

    async def get(self, heartbeat: Heartbeat) -> Readiness:
        now = self._clock()
        if self._value is not None and now - self._value[0] < READY_CACHE_SEC:
            return self._value[1]
        state = await heartbeat.readiness()
        self._value = (now, state)
        return state


def build_ops_app(
    get_heartbeat: Callable[[], Heartbeat | None], clock: Callable[[], float] = time.monotonic
) -> FastAPI:
    app = FastAPI(title="VectorGuard ops", docs_url=None, redoc_url=None)
    cache = ReadyCache(clock)

    @app.get("/health")
    async def health() -> dict[str, object]:
        return await health_payload()

    @app.get("/ready")
    async def ready() -> Response:
        heartbeat = get_heartbeat()
        if heartbeat is None:
            return JSONResponse({"ok": False, "starting": True}, status_code=503)
        state = await cache.get(heartbeat)
        return JSONResponse(state.as_dict(), status_code=200 if state.ok else 503)

    @app.get("/metrics")
    async def metrics() -> Response:
        return await metrics_response()

    return app


def ops_port(setting: str) -> int | None:
    """OPS_PORT: empty or blank means off."""
    value = setting.strip()
    return int(value) if value else None


class OpsServer:
    """A running ops server: its uvicorn server and the task that serves it."""

    def __init__(self, server: uvicorn.Server, task: asyncio.Task[None]) -> None:
        self.server = server
        self.task = task


async def start_ops_server(app: FastAPI, port: int) -> OpsServer | None:
    """Serve `app` on 127.0.0.1:port. A busy port is logged and skipped: the bot keeps running.

    No log_config, log_level or access_log is passed: uvicorn's global logging stays as the main
    server set it up.
    """
    try:
        sock = socket.create_server(("127.0.0.1", port))
    except OSError as exc:
        log.error("ops port %s is not available, running without it: %s", port, exc)
        return None
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_config=None))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    log.info("ops server listening on 127.0.0.1:%s", port)
    return OpsServer(server, task)


async def stop_ops_server(ops: OpsServer | None) -> None:
    """Stops the ops server and waits for it. Never raises: the caller still cancels its tasks."""
    if ops is None:
        return
    ops.server.should_exit = True
    with contextlib.suppress(BaseException):
        await asyncio.wait_for(ops.task, timeout=5.0)
    if not ops.task.done():
        ops.task.cancel()
        with contextlib.suppress(BaseException):
            await ops.task
