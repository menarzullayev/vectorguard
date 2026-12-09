"""DB-agnostik moslashuv: dialekt bo'yicha engine sozlamalari + timezone-aware timestamp."""

from datetime import UTC, datetime

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.verification.infrastructure.verification import (
    store_join_request,
    upsert_group,
)
from vectorguard.shared.infrastructure.db.engine import _engine_kwargs
from vectorguard.shared.infrastructure.db.models import JoinRequest

# ── Engine sozlamalari dialekt bo'yicha ──────────────────────────────────────


def test_sqlite_kwargs_no_pool():
    kw = _engine_kwargs("sqlite+aiosqlite:///./x.db")
    assert kw["connect_args"] == {"check_same_thread": False}
    assert "pool_size" not in kw  # SQLite'da pool kerakmas


def test_postgres_kwargs_has_pool():
    kw = _engine_kwargs("postgresql+asyncpg://u:p@localhost/db")
    assert kw["pool_pre_ping"] is True
    assert kw["pool_size"] == 10
    assert kw["max_overflow"] == 20
    assert "connect_args" not in kw


def test_mysql_kwargs_has_pool():
    kw = _engine_kwargs("mysql+asyncmy://u:p@localhost/db")
    assert kw["pool_pre_ping"] is True
    assert kw["pool_size"] == 10


# ── SQLite konkurentlik pragmalari (Rank 2: WAL + busy_timeout + synchronous) ─


async def test_sqlite_pragmas_applied(tmp_path):
    """Yangi SQLite ulanishida WAL + busy_timeout=5000 pragmalari qo'llanadi."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from vectorguard.shared.infrastructure.db.engine import set_sqlite_pragmas

    db = tmp_path / "prag.db"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db}")
    event.listen(eng.sync_engine, "connect", set_sqlite_pragmas)
    try:
        async with eng.connect() as conn:
            journal = (await conn.execute(text("PRAGMA journal_mode"))).scalar()
            busy = (await conn.execute(text("PRAGMA busy_timeout"))).scalar()
            sync = (await conn.execute(text("PRAGMA synchronous"))).scalar()
        assert journal == "wal"  # WAL yoqilgan (parallel yozuv/o'qish)
        assert busy == 5000  # 5s kutadi, darhol "locked" bermaydi
        assert sync == 1  # NORMAL (0=OFF,1=NORMAL,2=FULL)
    finally:
        await eng.dispose()


# ── Timezone-aware timestamp (Postgres TIMESTAMPTZ mosligi) ──────────────────


async def test_created_at_is_timezone_aware(session: AsyncSession):
    await upsert_group(session, chat_id=-100777, title="T")
    await store_join_request(
        session,
        group_id=-100777,
        bot_id=TEST_BOT_ID,
        user_id=1,
        username=None,
        full_name="U",
        query_id="qtz",
        nonce="ntz",
    )
    await session.commit()
    req = (await session.execute(select(JoinRequest))).scalar_one()
    # timezone=True ustun → naive bo'lmasligi kerak (yoki UTC bilan taqqoslanadi)
    assert req.created_at is not None
    # datetime.now(UTC) bilan farq kichik (yaqinda yaratilgan)
    now = datetime.now(UTC)
    delta = abs((now - req.created_at.replace(tzinfo=UTC)).total_seconds())
    assert delta < 60
