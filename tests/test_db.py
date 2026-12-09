"""DB qatlami: join request saqlash/olish, resolve, guruh upsert."""

from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_BOT_ID
from vectorguard.modules.verification.infrastructure.verification import (
    get_pending_by_nonce,
    get_pending_by_user,
    resolve_request,
    store_join_request,
    upsert_group,
)
from vectorguard.shared.infrastructure.analytics import get_group_stats

GID = -1001234567890
UID = 555


async def _store(session: AsyncSession, nonce: str = "n1", user_id: int = UID):
    await upsert_group(session, chat_id=GID, title="Test")
    return await store_join_request(
        session,
        group_id=GID,
        bot_id=TEST_BOT_ID,
        user_id=user_id,
        username="tester",
        full_name="Test User",
        query_id=f"q_{nonce}",  # nonce noyob → query_id ham noyob
        nonce=nonce,
    )


async def test_store_and_get_by_nonce(session: AsyncSession):
    await _store(session, nonce="abc")
    await session.commit()
    req = await get_pending_by_nonce(session, nonce="abc")
    assert req is not None
    assert req.user_id == UID
    assert req.status == "pending"


async def test_get_by_nonce_missing_returns_none(session: AsyncSession):
    assert await get_pending_by_nonce(session, nonce="nope") is None


async def test_get_pending_by_user(session: AsyncSession):
    await _store(session, nonce="u1")
    await session.commit()
    req = await get_pending_by_user(session, group_id=GID, user_id=UID)
    assert req is not None and req.nonce == "u1"


async def test_get_pending_by_user_returns_latest(session: AsyncSession):
    await _store(session, nonce="old")
    await _store(session, nonce="new")
    await session.commit()
    req = await get_pending_by_user(session, group_id=GID, user_id=UID)
    assert req is not None and req.nonce == "new"  # eng so'nggi (id desc)


async def test_resolve_request_approved(session: AsyncSession):
    req = await _store(session, nonce="r1")
    await session.commit()
    await resolve_request(session, req, status="approved", slide_ms=800)
    await session.commit()
    # Endi pending emas — nonce bilan topilmaydi
    assert await get_pending_by_nonce(session, nonce="r1") is None
    assert req.status == "approved"
    assert req.slide_ms == 800


async def test_upsert_group_idempotent(session: AsyncSession):
    g1 = await upsert_group(session, chat_id=GID, title="First")
    g2 = await upsert_group(session, chat_id=GID, title="Renamed")
    assert g1.id == g2.id  # bir xil qator
    assert g2.title == "Renamed"


async def test_upsert_group_concurrent_onboard_drops_nobody(tmp_path):
    """Rank 3b fix: bot guruhga qo'shilganda burst — parallel yangi-guruh insert'lar
    (groups.id PK race) ikkala foydalanuvchini ham saqlaydi, birortasi tushmaydi."""
    import asyncio

    from sqlalchemy import event, func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from vectorguard.shared.infrastructure.db.engine import set_sqlite_pragmas
    from vectorguard.shared.infrastructure.db.models import Base, Group, JoinRequest

    db = tmp_path / "race.db"
    eng = create_async_engine(f"sqlite+aiosqlite:///{db}")
    event.listen(eng.sync_engine, "connect", set_sqlite_pragmas)  # busy_timeout=5000
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(eng, expire_on_commit=False)

    rgid = -100999  # DB'da hali mavjud bo'lmagan guruh

    async def onboard(uid: int) -> None:
        async with factory() as s:
            await upsert_group(s, chat_id=rgid, title="Burst")
            await store_join_request(
                s,
                group_id=rgid,
                bot_id=TEST_BOT_ID,
                user_id=uid,
                username=None,
                full_name="U",
                query_id=f"q{uid}",
                nonce=f"n{uid}",
            )
            await s.commit()

    # 5 ta parallel onboard — get()==None burst → groups.id PK to'qnashuvi ehtimoli yuqori
    await asyncio.gather(*(onboard(uid) for uid in range(1, 6)))

    async with factory() as s:
        groups = await s.scalar(select(func.count()).select_from(Group))
        reqs = await s.scalar(select(func.count()).select_from(JoinRequest))
    assert groups == 1  # bitta guruh (race xavfsiz birlashtirildi)
    assert reqs == 5  # BARCHA 5 foydalanuvchi saqlangan — hech kim tushmadi
    await eng.dispose()


async def test_group_stats(session: AsyncSession):
    r1 = await _store(session, nonce="s1", user_id=1)
    r2 = await _store(session, nonce="s2", user_id=2)
    await resolve_request(session, r1, status="approved", slide_ms=500)
    await resolve_request(session, r2, status="timeout")
    await session.commit()
    stats = await get_group_stats(session, group_id=GID)
    assert stats["total"] == 2
    assert stats["approved"] == 1
    assert stats["timeout"] == 1
