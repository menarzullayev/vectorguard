"""The ops server (start_ops_server / stop_ops_server) never takes the bot down.

- A busy OPS_PORT is logged and skipped; the app keeps running.
- A free port serves /ready and /health over real HTTP; stopping frees the port again.
- uvicorn's loggers keep their level and handlers (no log_config, log_level or access_log passed).
"""

import logging
import socket

import httpx2
import pytest

from vectorguard.shared.infrastructure.monitoring import ops


def _free_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as sock:
        return int(sock.getsockname()[1])


def _uvicorn_state() -> list[tuple[str, int, list[object]]]:
    names = ["uvicorn", "uvicorn.error", "uvicorn.access"]
    return [(n, logging.getLogger(n).level, list(logging.getLogger(n).handlers)) for n in names]


async def test_busy_port_is_logged_and_skipped(caplog: pytest.LogCaptureFixture) -> None:
    port = _free_port()
    with (
        socket.create_server(("127.0.0.1", port)),  # someone else holds the port
        caplog.at_level(logging.ERROR, logger=ops.log.name),
    ):
        started = await ops.start_ops_server(ops.build_ops_app(lambda: None), port)
    assert started is None
    assert any(
        "not available" in r.getMessage() and r.levelno == logging.ERROR for r in caplog.records
    )


async def test_free_port_serves_ready_and_stopping_frees_it() -> None:
    port = _free_port()
    started = await ops.start_ops_server(ops.build_ops_app(lambda: None), port)
    assert started is not None
    try:
        async with httpx2.AsyncClient() as client:
            response = await client.get(f"http://127.0.0.1:{port}/ready")
        assert response.status_code == 503 and response.json()["starting"] is True
    finally:
        await ops.stop_ops_server(started)
    with socket.create_server(("127.0.0.1", port)):  # the port is free again
        pass


async def test_uvicorn_logging_is_left_alone() -> None:
    before = _uvicorn_state()
    port = _free_port()
    started = await ops.start_ops_server(ops.build_ops_app(lambda: None), port)
    assert started is not None
    await ops.stop_ops_server(started)
    assert _uvicorn_state() == before


async def test_stop_is_a_no_op_without_a_server_and_never_raises() -> None:
    await ops.stop_ops_server(None)
    port = _free_port()
    started = await ops.start_ops_server(ops.build_ops_app(lambda: None), port)
    assert started is not None
    started.task.cancel()  # the ops task already died
    await ops.stop_ops_server(started)  # must not raise
