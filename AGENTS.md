# AGENTS.md

Guidance for automated and human contributors working in this repository.

## Layout

- `src/vectorguard/runtime/`: application factory, lifespan and background jobs (composition root).
- `src/vectorguard/api/`: HTTP entry point (`vectorguard.api.app:create_app`) and its presentation routes.
- `src/vectorguard/modules/<feature>/`: one folder per feature, split into `application` (pure rules),
  `infrastructure` (queries, Telegram calls) and `presentation` (handlers, routes).
- `src/vectorguard/shared/`: `domain` (pure), `application` (pure rules), `infrastructure`, `presentation`.
- `tests/`: pytest suite; `tests/characterization/` pins behaviour before a move.

## Layer rules (enforced by import-linter in CI)

- `application` imports neither `infrastructure` nor `presentation`.
- `infrastructure` imports neither `application` nor `presentation`.
- `shared` does not import feature modules.
- `domain` imports no framework and no outer layer.
- Features do not import each other, except the named exceptions in `pyproject.toml`
  (each has a reason next to it).

## Commands

```powershell
uv run --no-sync --with import-linter==2.17 lint-imports --no-cache
ruff check --select E,F,W,I,N,UP,B,A,C4,SIM,S,ASYNC,RUF,PT,T20,DTZ,TID,PGH src tests
ruff format --check src tests
mypy --strict
pytest -q
```

Run `lint-imports --no-cache` after moving modules: the cache goes stale and sees fewer edges than CI.

## Rules for changes

- A move changes no string or number constant: check with the constants comparison before review.
- Paths built from `__file__` must still resolve to the same folder (`tests/test_paths_after_move.py`).
- Never commit `.env` files or secrets. `.env.example` lists the variables without values.
- Public repository: keep commit messages, pull requests and issue text neutral.
