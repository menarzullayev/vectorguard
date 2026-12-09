import asyncio
from logging.config import fileConfig

from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from vectorguard.config import settings
from vectorguard.shared.infrastructure.db.models import Base

config = context.config
# CLI (`alembic upgrade`) o'z logging'ini sozlaydi. Ilova ichidan (startup migratsiya)
# chaqirilganda esa YO'Q: fileConfig ilova handler'larini almashtirib, mavjud logger'larni
# o'chirardi — migratsiyadan keyingi barcha bot loglari yo'qolardi.
if config.config_file_name and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# DATABASE_URL — .env'dan (config orqali). Dialekt-agnostik (SQLite/Postgres/MySQL).
DATABASE_URL = settings.database_url

# SQLite ALTER TABLE cheklangan → batch mode. render_as_batch barcha dialektlarda xavfsiz.
_IS_SQLITE = DATABASE_URL.startswith("sqlite")


def _configure(connection=None) -> None:  # type: ignore[no-untyped-def]
    context.configure(
        connection=connection,
        url=None if connection else DATABASE_URL,
        target_metadata=target_metadata,
        compare_type=True,  # ustun turi o'zgarishlarini ham sezadi
        render_as_batch=_IS_SQLITE,  # SQLite: ADD/DROP COLUMN uchun batch
        literal_binds=connection is None,
    )


def run_migrations_offline() -> None:
    _configure()
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as conn:
        await conn.run_sync(lambda sync_conn: _configure(sync_conn))
        async with conn.begin():
            await conn.run_sync(lambda _: context.run_migrations())
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
