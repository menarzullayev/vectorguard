"""Structured logging — structlog + stdlib birlashtirilgan.

Dev: rangli console. Prod (LOG_JSON=true): JSON qatorlar (parse/qidiruv oson).
Barcha loglar (vectorguard, uvicorn, aiogram, alembic) bir formatga tushadi.
Exception'lar to'liq traceback bilan — crash sababini aniq ko'rsatadi.
"""

import logging

import structlog

from vectorguard.config import settings


def setup_logging() -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    timestamper = structlog.processors.TimeStamper(fmt="iso", utc=True)
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,  # bind qilingan kontekst (bot_id, user_id)
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        timestamper,
        structlog.processors.StackInfoRenderer(),
    ]

    # structlog loggerlari (structlog.get_logger) — stdlib'ga uzatiladi
    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Renderer: JSON (prod) yoki rangli console (dev)
    renderer: object = (
        structlog.processors.JSONRenderer()
        if settings.log_json
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    # stdlib loglar (uvicorn/aiogram/alembic) ham shu formatga tushadi
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,  # exception → to'liq traceback
            renderer,
        ],
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)

    # Shovqinni kamaytirish
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)
