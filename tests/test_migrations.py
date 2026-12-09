"""Alembic: head'ga chiqish, oxirgi revision'ni qaytarish va qayta chiqish (SQLite fayl)."""

import pathlib
import sqlite3

from alembic.config import Config

from alembic import command
from vectorguard.config import settings

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _alembic(db: pathlib.Path, action: str, target: str) -> None:
    """Runs a real migration in-process (as db/migrate.py does), against the SQLite file `db`.

    A subprocess per call paid the full app import (~2 s) every time; the migrations themselves
    are the real cost and still run here. ``configure_logger`` stays off so env.py does not reset
    the logging configuration of the test process.
    """
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["configure_logger"] = False
    previous = settings.database_url
    settings.database_url = f"sqlite+aiosqlite:///{db.as_posix()}"  # env.py reads it
    try:
        getattr(command, action)(cfg, target)
    finally:
        settings.database_url = previous


def _cols(db: pathlib.Path, table: str) -> dict[str, int]:
    with sqlite3.connect(db) as con:
        return {r[1]: r[3] for r in con.execute(f"pragma table_info({table})")}  # name → notnull


def test_join_instrumentation_upgrade_downgrade(tmp_path: pathlib.Path):
    db = tmp_path / "m.db"
    _alembic(db, "upgrade", "head")
    cols = _cols(db, "join_requests")
    assert {"source", "opened_at", "decline_reason"} <= cols.keys()
    assert cols["query_id"] == 0  # DM fallback uchun nullable
    assert "guard_alert_at" in _cols(db, "groups")

    with sqlite3.connect(db) as con:
        # NOT NULL + server default'siz ustunlar (ORM default beradi) — qo'lda to'ldiramiz
        req = [r[1] for r in con.execute("pragma table_info(groups)") if r[3] and r[4] is None]
        vals = dict.fromkeys(req, 0) | {"id": 1, "title": "g"}
        con.execute(
            f"insert into groups ({', '.join(vals)}) values ({', '.join('?' * len(vals))})",
            list(vals.values()),
        )
        con.execute(
            "insert into join_requests (group_id, bot_id, user_id, full_name, query_id, nonce, "
            "status, source) values (1, 1, 1, 'u', 'q', 'n1', 'pending', 'query'), "
            "(1, 1, 2, 'u', NULL, 'n2', 'pending', 'dm')"
        )

    _alembic(db, "downgrade", "e5f6a7b8c9d0")
    cols = _cols(db, "join_requests")
    assert "source" not in cols and cols["query_id"] == 1
    with sqlite3.connect(db) as con:  # query_id'siz (DM) qatorlar NOT NULL uchun o'chirildi
        assert con.execute("select nonce from join_requests").fetchall() == [("n1",)]

    _alembic(db, "upgrade", "head")
    assert "source" in _cols(db, "join_requests")


async def test_startup_migration_keeps_app_logging(tmp_path: pathlib.Path, monkeypatch):
    """Startup migratsiyasi ilova log handler'larini almashtirmasligi va logger'larni
    o'chirmasligi kerak (avval alembic fileConfig migratsiyadan keyingi loglarni yo'qotardi)."""
    import logging

    from vectorguard.config import settings
    from vectorguard.shared.infrastructure.db.migrate import upgrade_to_head

    monkeypatch.setattr(
        settings, "database_url", f"sqlite+aiosqlite:///{(tmp_path / 'a.db').as_posix()}"
    )
    import alembic.config  # noqa: F401  (env.py settings'ni import vaqtida o'qiydi)

    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    marker = logging.StreamHandler()
    root = logging.getLogger()
    root.addHandler(marker)
    app_log = logging.getLogger("vectorguard.test_marker")
    try:
        await upgrade_to_head()
        assert marker in root.handlers
        assert app_log.disabled is False
    finally:
        root.removeHandler(marker)


def test_user_activity_backfill_from_history(tmp_path: pathlib.Path):
    """MAU hisoblagichi mavjud tarixdan boshlanadi: join, webapp, verified, private."""
    db = tmp_path / "a.db"
    _alembic(db, "upgrade", "f6a7b8c9d0e1")
    with sqlite3.connect(db) as con:
        req = [r[1] for r in con.execute("pragma table_info(groups)") if r[3] and r[4] is None]
        vals = dict.fromkeys(req, 0) | {"id": 1, "title": "g"}
        con.execute(
            f"insert into groups ({', '.join(vals)}) values ({', '.join('?' * len(vals))})",
            list(vals.values()),
        )
        con.execute(
            "insert into join_requests (group_id, bot_id, user_id, full_name, query_id, nonce, "
            "status, source, created_at, opened_at, resolved_at) values "
            "(1, 1, 10, 'a', 'q1', 'n1', 'approved', 'query', '2026-11-01 10:00:00', "
            "'2026-11-01 10:00:05', '2026-11-01 10:00:09'), "
            "(1, 1, 10, 'a', 'q2', 'n2', 'timeout', 'query', '2026-11-01 12:00:00', NULL, NULL), "
            "(1, 1, 11, 'b', 'q3', 'n3', 'timeout', 'query', '2026-11-02 09:00:00', NULL, NULL)"
        )
        con.execute("insert into users (id, created_at) values (12, '2026-11-03 08:00:00')")

    _alembic(db, "upgrade", "head")

    with sqlite3.connect(db) as con:
        rows = sorted(con.execute("select day, user_id, kind, group_id from user_activity"))
    assert rows == [
        ("2026-11-01", 10, "join", 1),
        ("2026-11-01", 10, "verified", 1),
        ("2026-11-01", 10, "webapp", 1),
        ("2026-11-02", 11, "join", 1),
        ("2026-11-03", 12, "private", 0),
    ]
