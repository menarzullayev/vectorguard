# Three-database phase: what is left

Status: SQLite runs on every push. PostgreSQL and MySQL are supported by the code paths below but are not yet
run in CI (`db-matrix` is off). Measured on the release head.

## 1. What runs only on SQLite today

| Where | What | Consequence on PostgreSQL / MySQL |
|---|---|---|
| `shared/infrastructure/db/engine.py` | `check_same_thread=False` and the `PRAGMA busy_timeout`, `journal_mode=WAL`, `synchronous=NORMAL` settings (SQLite branch only) | Not applied on the other engines. Their pool settings are the server defaults. Not tested. |
| `alembic/env.py` | `render_as_batch` is on only for SQLite | Other engines use direct `ALTER TABLE`. Migrations are tested on SQLite only. |
| `alembic/versions/20261127_a7b8c9d0e1f2_user_activity.py` | the `date()` function branch for the SQLite dialect | The other branch (PostgreSQL and MySQL) has no test. |
| `alembic/versions/20260713_c7d8e9f0a1b2_antiad.py` | explicitly avoids `batch_alter_table` (SQLite recreates the table) | Needs review on the other engines. |
| `shared/infrastructure/widgets.py` | `func.date(...)` in the 7-day chart | SQLite `date()` is a function; PostgreSQL and MySQL need the same result tested. |
| The round trip test (`alembic-roundtrip` in CI) | runs on SQLite only | Needs the same test on each engine. |

## 2. Known differences in the code

- Timezones: `DateTime(timezone=True)` loses the time zone on SQLite. The code normalises with `as_utc`
  (`shared/domain/time.py`) in the antiad, join-request, moderation and monetize handlers and in the export.
  PostgreSQL keeps the zone; the normalisation must stay harmless there. Test on both.
- Naive datetimes: comparisons with naive values work on SQLite only. The export (`shared/domain/export.py`)
  treats a naive SQLite value as UTC.
- Booleans and defaults: `server_default=sa.false()` and `sa.true()` are used in migrations; render as 0/1 on SQLite
  and as true/false elsewhere. Check the migrated defaults on each engine.
- Unique constraints and `IntegrityError`: duplicate inserts are handled by catching `IntegrityError`
  (verification, activity). The error types and the transaction state after the error differ by engine.
- Case sensitivity of `LIKE`: SQLite's `LIKE` is case-insensitive for ASCII; PostgreSQL's is case-sensitive;
  MySQL depends on the collation. The blocklist and the warn search use `like` (`modules/antiad/presentation/handlers.py`).
- Length limits: the models declare `String(n)` limits; SQLite does not enforce them. Test on the server engines
  (`models.py` comment: SQLite would accept more and hide the bug).

## 3. What the three-database phase must do

1. Enable the PostgreSQL 18 and MySQL 8.4 legs in CI (`db-matrix`; the owner decision 0008.117 keeps it off until now).
2. Run the Alembic round trip (`upgrade head`, `downgrade base`, `upgrade head`) on each engine.
3. Run the db-marked test subset on each engine; the coverage gate for those legs is set to zero in the central
   workflow (about 63 percent total on the server legs).
4. Add tests for the `func.date`, `LIKE`, timezone and `IntegrityError` cases above, per engine.
5. Review the engine settings for server databases (pool size, timeouts) in `shared/infrastructure/db/engine.py`.
6. Review the migrations that use the batch path or the SQLite branch (section 1) on the server engines.
7. Document the connection string format for each engine in `.env.example` (no values).
