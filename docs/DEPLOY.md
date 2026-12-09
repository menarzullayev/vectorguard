# Deploy page

Public-safe: no host names, addresses or secrets. Values are set by the operator on the server and never
stored in the repository.

## 1. Versions

| Item | Value |
|---|---|
| Minimum SHA for this release | the commit on `main` that contains this page (`docs/DEPLOY.md`); the code is identical to `66e224b` |
| Server runs today | `af0f60e` on top of `2eccf13` |
| Fix in `af0f60e` | antiad button callback: the admin check uses a confirmed member lookup and fails closed |
| Same fix on `main` | `b82e5f0` (`fix(antiad): buttons require a confirmed admin lookup (#60)`), `modules/antiad/presentation/handlers.py`, `_cb_guard` |
| `af0f60e` on GitHub | no. Kept as a git bundle by the operator (the hotfix branch `local/antiad-buttons`). |

The code of `af0f60e` and `b82e5f0` differs only in the layout of the L3 refactor; the callback check is the same.

## 2. New environment variables

| Variable | Default | Meaning |
|---|---|---|
| `OPS_PORT` | empty (off) | Loopback port for `/health`, `/ready`, `/metrics`. Set a free port on `127.0.0.1`. |
| `HC_PING_KEY` | empty (off) | Healthchecks ping key. Empty: no pings are sent. |
| `HC_SLUG` | `vectorguard-api` | Healthchecks check slug. |
| `SENTRY_DSN` | empty (off) | Sentry project address. Empty: Sentry is not started. |
| `LOG_FORMAT` | `json` | `json` for production; `console` only for local runs. |

Removed: `LOG_JSON`, `LOG_FILE`, `LOG_FILE_MAX_MB`, `LOG_FILE_BACKUPS`. Logs go to stdout.

The existing variables (`BOT_TOKEN`, `WEBHOOK_SECRET`, `WEBAPP_URL`, `VERIFY_URL`, `WEBHOOK_BASE_URL`, and
the rest of `.env.example`) are unchanged.

## 3. `/metrics` moved off the public port

- Before: `/metrics` was served by the public application port.
- Now: `/metrics` is served only on `127.0.0.1:OPS_PORT`, when `OPS_PORT` is set.
- The public port keeps `/health` only.
- Before the deploy, find out who reads `/metrics` (a scraper, a dashboard, a script on the same host).
  Such a reader must use the ops port after the deploy, or it stops receiving data.
  The repository contains no scraper configuration.

## 4. Dependencies changed since `2eccf13`

Runtime and development packages (from `uv.lock`):

- Changed version: `cryptography` 50.0.2 to 51.0.1; `fastapi` 0.165.0 to 0.165.2; `pydantic-settings` 2.16.3 to 2.16.4;
  `sqlalchemy` 2.1.9 to 2.1.10; `uvicorn` 0.55.0 to 0.56.0; `redis` 8.2.0 to 5.3.1 (the arq package needs redis below 6).
- Removed: `apscheduler` (its time-zone packages `tzdata` and `tzlocal` go with it). The background jobs run on asyncio.
- Added: `fluent-runtime` 0.4.0 and `fluent-syntax` 0.19.0 (translations), `sentry-sdk` 3.0.2 (error reporting),
  `aiolimiter` 1.3.0, `pydantic` and `starlette` pinned.
- Development only: pytest plugins, `hypothesis`, `diff-cover`.

`redis` is used only when a Redis URL is configured.

## 5. Migrations

- Revisions since `2eccf13`: none new. The set of 32 revisions is the same at `2eccf13` and at the release.
- One migration module changed its import path (`20261115_c3d4e5f6a7b8_encrypt_clone_tokens.py` now imports
  the crypto helper from `vectorguard.shared.infrastructure.core.crypto`). It affects only a fresh database.
- Steps (on a copy of the production database first):
  1. Backup: `deploy/backup.sh` (online SQLite backup with an integrity check). Keep the file until the checks pass.
  2. `alembic current` must report the head revision `b8c9d0e1f2a3`.
  3. `alembic upgrade head`: no-op expected.
  4. Downgrade: not needed for this release. If a later release adds a migration, its downgrade is tested by the
     round trip (`upgrade head`, `downgrade base`, `upgrade head`) on SQLite, which passes on this head.
- Round trip result on this head (a temporary SQLite file in a clean export, not the server): upgrade, downgrade
  and upgrade again all succeed, final revision `b8c9d0e1f2a3`.

## 6. Before the deploy

1. Confirm the reader of `/metrics` (section 3).
2. Choose `OPS_PORT` (a free loopback port) and check it is free.
3. Decide on `HC_PING_KEY` and `SENTRY_DSN`; empty values are safe.
4. Backup (section 5).
5. Record the running state: the process, the commit, the health answer.

## 7. Deploy

The app is started from a checkout, not from an image:

```
uvicorn vectorguard.api.app:create_app --factory   (from the checkout's virtual environment)
```

1. Put the checkout at the release commit (no local changes in the working tree).
2. Set the variables in the environment file used by the service.
3. Restart the API process. Startup runs the migrations (none new) and starts the ops server if `OPS_PORT` is set.
4. The process supervision of the server decides the restart mechanism. Use the one in use today.

`deploy/update.sh` is not used for this release and is not changed.

## 8. After the deploy: checks

- Public health: the health endpoint on the application port returns `{"ok": true, ...}`.
- Ops port (if set): `/ready` returns 200 and `/metrics` answers on loopback only.
- The public port returns 404 for `/metrics` and `/ready`.
- Logs: one JSON object per line on stdout; no token, initData or message text.
- Healthchecks (if `HC_PING_KEY` is set): the check turns green within a minute.
- Sentry (if `SENTRY_DSN` is set): a test error logged by the project logger appears once, without values.
- Webhook: a test update reaches the handler (a log line with `update_id`).

## 9. Rollback

- Target: `af0f60e`. Do not roll back to `2eccf13`: it does not contain the antiad button fix.
- `af0f60e` is not on GitHub. The operator restores it from the git bundle kept with the release notes.
- No migration needs reversing. The new variables can stay: empty values switch the new parts off.
- Keep the journal of the failed release for the first hour.

## 10. Not in this release

- The three-database phase (PostgreSQL and MySQL): see `docs/THREE-DATABASE.md`.
- Any change to the server's `deploy/update.sh` procedure.
