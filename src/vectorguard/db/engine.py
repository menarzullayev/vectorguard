"""DB-agnostik engine — SQLite (dev), PostgreSQL / MySQL (prod).

Dialekt farqlari shu yerda yopiladi: connect_args, connection pool. App kodi
DATABASE_URL almashtirilganda o'zgarmaydi (SQLite → Postgres/MySQL — kodsiz).
"""

import logging
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from vectorguard.config import settings

log = logging.getLogger(__name__)


def _engine_kwargs(database_url: str) -> dict[str, Any]:
    """Dialektga qarab engine sozlamalari."""
    backend = make_url(database_url).get_backend_name()  # sqlite | postgresql | mysql
    kwargs: dict[str, Any] = {"echo": False}

    if backend == "sqlite":
        # aiosqlite: async'da bitta ulanish, thread cheklovi o'chiriladi.
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # PostgreSQL / MySQL: server-based — connection pool va uzilishlarni tekshirish.
        kwargs["pool_pre_ping"] = True   # uzilgan ulanishni qayta tiklaydi
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        kwargs["pool_recycle"] = 1800    # 30 daqiqada ulanishni yangilaydi

    return kwargs


DB_BACKEND = make_url(settings.database_url).get_backend_name()

engine = create_async_engine(settings.database_url, **_engine_kwargs(settings.database_url))


def set_sqlite_pragmas(dbapi_conn: Any, _record: Any = None) -> None:
    """SQLite konkurentlik pragmalari (har yangi ulanishda).

    WAL — o'quvchi/yozuvchi parallel; busy_timeout — "database is locked" o'rniga
    5s kutadi; synchronous=NORMAL — fsync yukini kamaytiradi (ACID saqlanadi).
    webhook handler + /verify + sweep loop bir vaqtda yozgani uchun zarur.
    """
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA busy_timeout=5000")
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


if DB_BACKEND == "sqlite":
    # DIALEKT-HIMOYA: faqat SQLite'da — Postgres/MySQL bu pragmalarga tegmaydi.
    # async engine uchun listener sync_engine'ga ulanadi (async wrapper connect eventi yo'q).
    event.listen(engine.sync_engine, "connect", set_sqlite_pragmas)


async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
