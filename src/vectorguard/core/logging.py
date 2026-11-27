"""Structured logging — structlog + stdlib birlashtirilgan.

Dev: rangli console. Prod (LOG_JSON=true): JSON qatorlar (parse/qidiruv oson).
Barcha loglar (vectorguard, uvicorn, aiogram, alembic) bir formatga tushadi.
Exception'lar to'liq traceback bilan — crash sababini aniq ko'rsatadi.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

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
    handlers: list[logging.Handler] = [handler]
    if settings.log_file:
        Path(settings.log_file).parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            settings.log_file,
            maxBytes=settings.log_file_max_mb * 1024 * 1024,
            backupCount=settings.log_file_backups,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)
    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(level)

    # Shovqinni kamaytirish
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)
