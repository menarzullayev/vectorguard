# Self-review checklist (audit H06)

Yakka ishlab chiquvchi — rasmiy PR review o'rniga har merge oldidan shu ro'yxat.
(Branch → test → shu checklist → `main`ga merge → deploy.)

## Har o'zgarishda
- [ ] `uv run ruff check src tests` — toza.
- [ ] `uv run pytest -q` — hammasi yashil (son kamaymagan).
- [ ] Yangi tekshiruv/guard uchun **negative test** bor (guard'ni olib tashlab test tushadi).
- [ ] Diff ko'rildi: begona fayl, sir (`.env`, token), debug/print qolmagan.
- [ ] Jonli prod'ga ta'sir: migratsiya bormi? qaytmas amalmi? → DR/rollback aniq.

## Xavfsizlik
- [ ] User input: validatsiya/escape (XSS/inj), whitelist (mass-assignment) saqlanган.
- [ ] Yangi endpoint: auth (initData/secret) + admin tekshiruvi + rate-limit.
- [ ] Sir log/URL/javobga chiqmaydi (structlog redaksiya).

## Deploy
- [ ] Branch'da test → Test-guruhda jonli E2E (kerak bo'lsa).
- [ ] `main`ga merge, ishchi daraxt `main`da (watchdog xavfsiz).
- [ ] `.force-restart` → `curl /health` `{"ok":true}` tasdiq.
- [ ] Ledger (`PRODUCTION-READINESS.md`) va `CHANGELOG.md` yangilangan.
- [ ] Commit: Conventional Commits, **AI attribution YO'Q**.
