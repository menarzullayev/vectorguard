"""Alembic: head'ga chiqish, oxirgi revision'ni qaytarish va qayta chiqish (SQLite fayl)."""

import os
import pathlib
import sqlite3
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _alembic(db: pathlib.Path, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{db.as_posix()}"}
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), *args],
        cwd=ROOT, env=env, check=True, capture_output=True,
    )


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
        vals = {c: 0 for c in req} | {"id": 1, "title": "g"}
        con.execute(
            f"insert into groups ({', '.join(vals)}) values ({', '.join('?' * len(vals))})",
            list(vals.values()),
        )
        con.execute(
            "insert into join_requests (group_id, bot_id, user_id, full_name, query_id, nonce, "
            "status, source) values (1, 1, 1, 'u', 'q', 'n1', 'pending', 'query'), "
            "(1, 1, 2, 'u', NULL, 'n2', 'pending', 'dm')"
        )

    _alembic(db, "downgrade", "-1")
    cols = _cols(db, "join_requests")
    assert "source" not in cols and cols["query_id"] == 1
    with sqlite3.connect(db) as con:  # query_id'siz (DM) qatorlar NOT NULL uchun o'chirildi
        assert con.execute("select nonce from join_requests").fetchall() == [("n1",)]

    _alembic(db, "upgrade", "head")
    assert "source" in _cols(db, "join_requests")


async def test_startup_migration_keeps_app_logging(tmp_path: pathlib.Path, monkeypatch):  # type: ignore[no-untyped-def]
    """Startup migratsiyasi ilova log handler'larini almashtirmasligi va logger'larni
    o'chirmasligi kerak (avval alembic fileConfig migratsiyadan keyingi loglarni yo'qotardi)."""
    import logging

    from vectorguard.config import settings
    from vectorguard.db.migrate import upgrade_to_head

    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{(tmp_path / 'a.db').as_posix()}")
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
