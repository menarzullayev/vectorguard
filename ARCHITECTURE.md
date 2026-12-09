# Architecture

VectorGuard is one FastAPI process (webhook and HTTP API) that also runs the background jobs. The
package is `src/vectorguard/`.

## Top-level folders

| Path | Role |
|---|---|
| `api/` | HTTP entry point (`api/app.py`, re-exports `create_app`) and route definitions (`api/presentation/routes.py`). |
| `runtime/` | Composition root: `runtime/app.py` (app factory, middleware, lifespan), `runtime/jobs.py` (background loops). |
| `modules/<feature>/` | One folder per feature (see below). |
| `shared/` | Cross-feature code (see below). |
| `bot/` | Long-polling entry point for development (`bot/__main__.py`). Production uses the webhook. |
| `config.py` | Settings from environment variables. |
| `i18n/` | Translator and Fluent locale files (`i18n/locales/<lang>/messages.ftl`). |
| `webapp/` | Mini App pages (`index.html`, `dashboard.html`, `privacy.html`, images). |
| `assets/`, `data/` | Static images and JSON catalogs read at run time. |

## Feature modules

Each feature has up to three layers:

- `application/`: pure rules (no database, no Telegram calls).
- `infrastructure/`: queries and Telegram calls.
- `presentation/`: aiogram handlers and HTTP routes. They compose the other two layers.

Dependencies point inward: presentation may import application and infrastructure; application imports
neither infrastructure nor presentation; infrastructure imports neither application nor presentation.

## Shared code

- `shared/domain/`: pure values and rules shared by several features (activity kinds, growth references,
  tier rules, the emoji registry, the blocklist matcher).
- `shared/application/`: pure rules used by several features (presets, widget state, member tag rules).
- `shared/infrastructure/`: database (`db/`), caches (`core/`), monitoring, member actions, Telegram helpers.
- `shared/presentation/`: keyboards, middleware, composed operations (for example `at_limit`, `apply_preset`).

Shared code never imports a feature module.

## Enforcement

- `import-linter` (`pyproject.toml`, `[tool.importlinter]`): seven contracts. Feature modules may import each
  other only through the named exceptions listed there, each with a reason.
- `mypy --strict` and `ruff` with the CI rule set.
- Tests under `tests/` pin behaviour, including `tests/characterization/` before a move.

## Background jobs

Started in the lifespan of `runtime/app.py`: the timeout sweep and retention purge, the referral and
setup-reminder jobs, the weekly digest, the scheduled announcements, and the monitoring heartbeat.
