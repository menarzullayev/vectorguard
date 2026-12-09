# VectorGuard: handoff

For the next contributor or session. Status as of the final L3 phase (main at `bb1f386`, 1020 tests).
Operational details (hosts, accounts, keys, addresses) are kept outside this repository.

## 1. What it is and where it lives

- VectorGuard is a Telegram group protection bot: slider captcha on join, moderation (warns, locks,
  anti-advertising, blocklists, filters, federations, notes), a Mini App dashboard and a Bot API widget.
- Stack: Python 3.12, aiogram 3, FastAPI (webhook and HTTP API), SQLAlchemy 2 with Alembic migrations,
  uv for dependencies, Fluent for translations (`src/vectorguard/i18n/locales/<lang>/messages.ftl`).
- Repository layout: see `ARCHITECTURE.md`. Engineering rules: `AGENTS.md`.

## 2. Running and checking

```powershell
uv sync
uv run pytest -q
uv run --no-sync --with import-linter==2.17 lint-imports --no-cache
```

- Configuration comes from environment variables; `.env.example` lists them with no values.
- Startup runs the migrations (`runtime/app.py`, lifespan: `upgrade_to_head`).
- Health: `GET /health` on the public port (liveness: DB check and bot count).
- Readiness and metrics: `/ready` and `/metrics` only on `127.0.0.1:OPS_PORT` (empty `OPS_PORT` turns them off).

## 3. Deploy

The deploy page (versions, variables, migrations, checks, rollback) is in [docs/DEPLOY.md](docs/DEPLOY.md).

- The API runs as `uvicorn vectorguard.api.app:create_app`. The factory is `create_app`; the entry point name is part of
  the deploy scripts and must not change.
- Deploys are done by the operator through the server's release path. `deploy/update.sh` is the manual
  procedure (fetch, reset to `origin/main`, sync, restart, health check, rollback on failure).
  Per-release steps and the environment changes are written in the release notes, not here.
- Migrations run at startup. Before a release that adds a migration, take a backup (`deploy/backup.sh`).

## 4. Architecture in brief

- `runtime/`: application factory, lifespan, background jobs (composition root).
- `api/`: HTTP entry point and route definitions (`api/presentation/routes.py`).
- `modules/<feature>/`: `application` (pure rules), `infrastructure` (queries, Telegram calls),
  `presentation` (handlers and routes).
- `shared/`: `domain` (pure), `application` (pure rules), `infrastructure` (DB, caches, Telegram helpers),
  `presentation` (keyboards, composed operations).
- Layer rules are checked by import-linter in CI (seven contracts). Named exceptions between features are
  listed in `pyproject.toml` with a reason each.

## 5. Recent work (main)

| Change | Summary |
|---|---|
| L3 application layer (#68, #69, #70, #71) | Queries and Telegram calls moved out of application; the application-to-infrastructure contract has no exceptions; feature exceptions 46 to 26. |
| Monitoring (#66) | Heartbeat, `/ready`, Healthchecks pings, Sentry with scrubbing, ops port on loopback. |
| Bot layer (#67) | Member actions covered; bot modules moved to their layers. |
| Dashboard and widgets | Mini App, interactive widget (Bot API), announcements, member tags, native user picker. |

## 6. Open work

- Three-database phase (PostgreSQL and MySQL legs of CI): see [docs/THREE-DATABASE.md](docs/THREE-DATABASE.md).
- Documentation of the ops port for the release environment (which reader scrapes `/metrics`).
- Typing debt: 17 `type: ignore` lines remain, each with a reason in the code.

## 7. Pitfalls

- Moves: run `lint-imports --no-cache` after moving modules (the cache misses new edges), and check that no
  string or number constant changed (`consts_diff`).
- Paths built from `__file__` must still resolve to the same folder (`tests/test_paths_after_move.py`).
- Tests that patch a name must patch the module where the code runs, not where it was defined.

## 8. Secrets

- Tokens, webhook secrets and keys are never stored in the repository or in logs.
- The access procedure for the production environment is kept by the operator outside the repository.

## 9. Status

- Tests: 1020 passing. Lint, format, mypy (strict) and the seven import contracts are clean.
- Diff coverage gate: 80 percent. Total coverage gate: 80 percent.
