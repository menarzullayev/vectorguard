"""Alembic migratsiyalarni startup'da qo'llash (create_all o'rniga).

DB schema versioning — o'zgarishlar alembic revision bilan boshqariladi.
Startup'da `alembic upgrade head` avtomatik ishga tushadi (WorkingDirectory=loyiha ildizi).
"""

import asyncio
import logging
import pathlib

log = logging.getLogger(__name__)

# alembic.ini at the repo root (src/vectorguard/shared/infrastructure/db/migrate.py: 5 levels up)
_ALEMBIC_INI = pathlib.Path(__file__).resolve().parents[5] / "alembic.ini"  # repo root


async def upgrade_to_head() -> None:
    """Migratsiyalarni head'gacha qo'llaydi (alohida thread'da — env.py asyncio.run ishlatadi)."""
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_ALEMBIC_INI.parent / "alembic"))
    cfg.attributes["configure_logger"] = False  # ilova logging'i saqlansin (env.py)

    # DB boot'da qisqa vaqt yetib bo'lmasligi mumkin (ayniqsa Postgres/MySQL app bilan
    # birga ko'tarilsa) — 3 marta backoff bilan urinamiz. Baribir muvaffaqiyatsiz bo'lsa
    # KRITIK: xato ko'tariladi, startup to'xtaydi (systemd StartLimit bilan surfaces).
    for attempt in range(1, 4):
        try:
            await asyncio.to_thread(command.upgrade, cfg, "head")
            log.info("db.migrated to head")
            return
        except Exception:
            if attempt == 3:
                log.exception("db.migration failed after 3 attempts")
                raise
            log.warning("db.migration attempt %d failed, retrying", attempt)
            await asyncio.sleep(2 ** (attempt - 1))
