# VectorGuard — Production-readiness ledger (2026-11-14, v1.1.0)

Stack: FastAPI (webhook) + aiogram 3.31 + SQLite (aiosqlite) + Mini App (static HTML/JS),
yagona instans, reverse proxy (TLS) orqali. Non-root jarayon.
391 test. Telegram identity (parol/login UI yo'q) → ko'p B/C bandlari NA.

| ID | Item | Status | Priority | Evidence |
|----|------|--------|----------|----------|
| A01 | Environment Variables | PASS | - | `config.py` pydantic-settings; majburiy BOT_TOKEN/WEBHOOK_SECRET; `.env` ignored |
| A02 | Secrets Management | PASS | - | `.gitignore`: `.env`,`.env.*`,`!.env.example`; `git ls-files` da `.env` yo'q |
| A03 | Secret Rotation | PASS | - | token `.env` da; tahrir + restart bilan rotatsiya (`_mp_boot`/force-restart) |
| A04 | API Keys | PASS | - | BOT_TOKEN/WEBHOOK_SECRET `.env`da, URL/logda emas (structlog redaksiya) |
| B01 | Authentication | PASS | - | webhook `x-telegram-bot-api-secret-token` (api/presentation/routes.py); Mini App initData HMAC |
| B02 | Authorization | PASS | - | har panel/widget/picker/announce/dashboard amalida server-side admin tekshiruvi |
| B03 | Session Management | NA | - | sessiya yo'q (Telegram identity, FSM MemoryStorage) |
| B04 | Two-Factor Authentication | NA | - | parol login yo'q; Telegram akkaunt o'z 2FA'si |
| B05 | Token Expiration and Refresh | NA | - | foydalanuvchi tokeni yo'q; initData Telegram tomonidan imzolanadi |
| B06 | Cookie Flags | NA | - | cookie-auth yo'q (initData body'da, secret header) |
| B07 | Password Reset Flows | NA | - | parol yo'q |
| B08 | Magic Links | NA | - | magic-link auth yo'q; kirish Telegram identity orqali |
| B09 | Passkeys | NA | - | WebAuthn/passkey taklif qilinmaydi; auth Telegram tomonidan |
| B10 | Single Sign-On | NA | - | SSO/OAuth oqimi yo'q; foydalanuvchi Telegram akkaunti bilan aniqlanadi |
| B11 | Role-Based Access Control | PASS | - | `_is_group_admin`/`PanelAuthMiddleware` markaziy; Telegram admin/creator |
| B12 | Row-Level Security | PASS | - | har amal `group_id`+admin bilan cheklangan; announce toggle/remove group_id tekshiradi |
| B13 | Brute Force Protection | NA | - | parol endpoint yo'q; auth = HMAC/secret-token (taxmin qilib bo'lmaydi) |
| B14 | Account Lockout | NA | - | parol yo'q |
| B15 | Principle of Least Privilege | PASS | - | non-root jarayon, bot token doirali; DB lokal fayl |
| B16 | Hashing vs Encryption | NA | - | parol saqlanmaydi |
| B17 | Salting | NA | - | parol yo'q |
| C01 | Input Validation | PASS | - | enum/clamp: preset/captcha/warn/interval(1-720)/tag sanitize; `_INT_FIELDS` range |
| C02 | Data Validation on the Server | PASS | - | barcha tekshiruv serverda (bot/API), client'ga ishonmaydi |
| C03 | SQL Injection | PASS | - | SQLAlchemy ORM (parametrlangan); xom SQL yo'q |
| C04 | XSS | PASS | - | Mini App `esc()` (dashboard.html:82) user kontentga; widget `<`→`<`; welcome apply_fillings escape |
| C05 | CSRF | NA | - | cookie-auth yo'q; API initData body + webhook secret header |
| C06 | File Upload Security | NA | - | fayl upload yo'q (welcome media = Telegram file_id) |
| C07 | SSRF | PASS | - | user-URL fetch yo'q; gphoto ichki Telegram (cid int) |
| C08 | Open Redirects | NA | - | redirect yo'q |
| C09 | Path Traversal | PASS | - | webapp static qat'iy yo'l (`WEBAPP_DIR/"index.html"`), user input yo'q |
| C10 | Command Injection | PASS | - | bot app'da shell exec yo'q; ishga tushirish skriptlari (infra) alohida, user-input'siz |
| C11 | Mass Assignment | PASS | - | Mini App setting field whitelist (_STR/_INT/_BOOL/_ENUM); owner yozilmaydi (test) |
| C12 | IDOR | PASS | - | har obyekt lookup admin+group_id tekshiradi; test `owner_user_id` yozilmasligi |
| C13 | Clickjacking | PASS | - | SecurityHeadersMiddleware CSP frame-ancestors self+telegram.org+web.telegram.org; X-Frame-Options ataylab yo`q (test_security_headers.py) |
| C14 | Content Security Policy | PASS | - | CSP har javobda (shared/presentation/security_headers.py); script/style inline + telegram.org web-app skripti |
| C15 | Security Headers | PASS | - | HSTS 2y includeSubDomains + X-Content-Type-Options nosniff + Referrer-Policy no-referrer (SecurityHeadersMiddleware) |
| C16 | HTTPS / TLS | PASS | - | Cloudflare Tunnel TLS termination (`run_tunnel.sh` cloudflared) |
| C17 | Dependency Vulnerabilities | PASS | - | CI audit job: uv export -> pip-audit (44 pinned, No known vulnerabilities); har push/PR |
| C18 | Encryption at Rest | NA | - | QABUL QILINGAN XAVF: botda parol/pul/karta/sezgir ustun yo`q; SQLCipher qo`shilmadi (qaror 2026-11-14) |
| C19 | Encryption in Transit | PASS | - | Telegram API TLS (aiogram), tunnel TLS |
| C20 | Audit Logs | PASS | - | audit_admin -> ModLog: preset/antiad/member/vtag/announce (panel + Mini App API); test_audit.py (4 test) |
| C21 | Penetration Testing | PASS | - | deploy/pentest_probe.sh baseline (11 PASS/0 FAIL) localhost+public tunnel; docs/PENTEST_REPORT.md; nuclei=kelajak |
| C22 | Data Privacy (GDPR) | PASS | - | `/forgetme` + `webapp/privacy.html` mavjud; data export |
| D01 | HTTP Status Codes | PASS | - | 401/403/404/400 dashboard API + webhook 403 |
| D02 | Error Handling | PASS | - | webhook global try/except → 200 + log.exception; javobда stack yo'q |
| D03 | API Versioning | PASS | - | /api/v1/dashboard/* aliaslar + /api/version endpoint; eski /api/dashboard/* mos qoladi (api/presentation/routes.py) |
| D04 | API Documentation | PASS | - | FastAPI avto OpenAPI (`/openapi.json`) |
| D05 | Rate Limiting | PASS | - | dashboard yozuv endpointlari user_id bo`yicha sliding-window 30/60s -> 429 (_rate_limit); test_api_hardening.py |
| D06 | Idempotency | PASS | - | verify 'approved' tekshiruvi; announce reschedule; webhook Telegram retry |
| D07 | Webhooks | PASS | - | kiruvchi: secret-token tekshiriladi (api/presentation/routes.py), noma'lum bot 404 |
| D08 | API Gateways | NA | - | yagona servis |
| E01 | Database Indexing | PASS | - | group_id/next_run_at/created_at indekslari (migratsiyalar) |
| E02 | Database Migrations | PASS | - | alembic versioned, startup'da `upgrade_to_head` (runtime/app.py lifespan), bo'sh DB'dan |
| E03 | Database Normalization | PASS | - | asosli sxema; takror manba yo'q |
| E04 | Soft Deletes | NA | - | Group `is_active`; announce/warn hard-delete (tiklash shart emas) |
| E05 | Connection Pooling | NA | - | SQLite yagona fayl (aiosqlite), pool kerakmas |
| E06 | Backups | PASS | - | deploy/backup.sh online .backup (integrity ok, 488K gz) + watchdog kunlik, 14 rotatsiya; restore_drill.sh tikladi (26 jadval, 14 groups) |
| E07 | Read Replicas | NA | - | replika yo'q |
| E08 | Race Conditions | PASS | - | announce loop yagona task; welcome `_welcome_lock`; verify approved-check+commit |
| E09 | Time Zones | PASS | - | `DateTime(timezone=True)` + UTC (`datetime.now(UTC)`) |
| E10 | Character Encoding | PASS | - | UTF-8 (SQLite/Python); uz/ru/custom emoji ishlaydi |
| F01 | Load Balancing | NA | - | yagona instans (hujjatlashtirilган; bitta bot jarayoni) |
| F02 | Reverse Proxies | PASS | - | Cloudflare Tunnel; client IP auth uchun ishlatilmaydi (token/HMAC) |
| F03 | Caching | PASS | - | antiad_cache/filter_cache/allowed_channel_cache |
| F04 | Cache Invalidation | PASS | - | yozuvда `invalidate()` (antiad/filter/dashboard setting) |
| F05 | CDNs | NA | - | static kichik (dashboard.html ~8KB), CDN kerakmas |
| F06 | Timeouts | PASS | - | aiogram session request_timeout; telegram_resilience |
| F07 | Exponential Backoff | PASS | - | `shared/infrastructure/core/telegram_resilience.py` retry middleware |
| F08 | Circuit Breakers | NA | - | kam bog'liqlik (Telegram API + SQLite) |
| F09 | Message Queues | NA | - | navbat yo'q; fon loop'lar yetarli |
| F10 | Background Jobs | PASS | - | sweep/digest/announce loop; DB-backed next_run restart'dan omon qoladi |
| F11 | Cron Jobs | PASS | - | watchdog (wd-heartbeat), FORCE-restart flag single-run |
| F12 | Horizontal/Vertical Scaling | NA | - | yagona instans qarori (SQLite, in-proc FSM) |
| F13 | Stateless Services | NA | - | FSM MemoryStorage (restart'da yo'qoladi) — yagona instans, qabul qilingan |
| F14 | Health Checks | PASS | - | `/health` (db+bots); watchdog o'qiydi |
| F15 | Graceful Shutdown | PASS | - | lifespan task.cancel + close_bots + antiad.cancel_tasks |
| F16 | Concurrency | PASS | - | async yagona jarayon; shared state cache lock bilan |
| F17 | Async / Await | PASS | - | aiosqlite async; loop'lar async; bloklovchi I/O yo'q |
| F18 | Memory Leaks | PASS | - | chegaralangan cache'lar; log fayllar watchdog kesadi |
| F19 | Disaster Recovery | PASS | - | docs/DR.md RPO<=24h RTO~2-5daq + restore_drill.sh (integrity ok) + update.sh auto-rollback |
| F20 | Load Testing | NA | - | kichik bot; peak yuk past (14 guruh) |
| G01 | Logging | PASS | - | structlog so'rov/hodisa; secret redaksiya |
| G02 | Structured Logging | PASS | - | JSON (`{"event":...,"level":...}`) |
| G03 | Monitoring | PASS | - | `/metrics` Prometheus (verify/slide/approve) |
| G04 | Alerting | PASS | - | watchdog health/tunnel fail -> deploy/alert.py TG DM (30daq throttle) + in-app alert_admin |
| G05 | Distributed Tracing | NA | - | yagona servis |
| G06 | Error Tracking | PASS | - | o`z-host alert_admin -> root admin TG (webhook/sweep/announce/digest xatolari, 10daq throttle); test_alerting.py |
| G07 | Uptime Monitoring | PASS | - | watchdog heartbeat (3daq liveness) + health-fail TG alert = uptime; docs/OBSERVABILITY.md (faceid probe=kelajak) |
| G08 | Cost Monitoring | NA | - | o'z-hostда (cloud xarajat yo'q) |
| G09 | Profiling | NA | - | kichik yuk; bottleneck yo'q |
| H01 | Docker | NA | - | konteyner emas; uvicorn to'g'ridan-to'g'ri ishlaydi |
| H02 | CI/CD | PASS | - | .github/workflows/ci.yml: uv sync -> ruff -> pytest(380) -> pip-audit; har push/PR gate |
| H03 | Infrastructure as Code | PASS | - | deploy skriptlari repo'da (update.sh/run_api/run_tunnel/watchdog) |
| H04 | Staging Environments | PASS | - | docs/STAGING.md: Test-guruh=staging + CI gate (yengil qaror) |
| H05 | Feature Flags | PASS | - | settings (digest_enabled/use_custom_emoji) deploy'siz o'chiriladi |
| H06 | Code Review | PASS | - | docs/SELF_REVIEW_CHECKLIST.md (yakka ishlab chiquvchi, har merge oldidan) |
| H07 | Branching Strategies | PASS | - | main + qisqa branch'lar (shu sessiya: har feature branch→ff-merge) |
| H08 | Semantic Versioning | PASS | - | CHANGELOG.md (Keep a Changelog) + git tag v1.1.0 + pyproject version 1.1.0 |
| H09 | Automated Testing | PASS | - | 375 test (auth/preset/tag/widget/announce/dashboard auth) |
| H10 | Unit/Integration/E2E | PASS | - | unit + TestClient integration + Test guruhда jonli E2E |
| I01 | Accessibility | NA | - | Mini App ichki admin vositasi; a11y audit o'tkazilmagan |
| I02 | Mobile Responsiveness | PASS | - | Mini App/widget Telegram mobil-first (375px) |
| I03 | Performance Budgets | NA | - | static kichik; budjet kerakmas |
| J01 | Debugging | PASS | - | announce parse_mode P1 audit orqali reproduce qilindi va tuzatildi (d570f79) |
| J02 | Reading Documentation | PASS | - | widget/tags API rasmiy Telegram docs'dan tekshirildi (ixtiro yo'q) |
| J03 | Reading Error Messages | PASS | - | CHAT_ADMIN_REQUIRED, set\|dict TypeError xom keltirilib tuzatildi |
| J04 | Technical Debt | PASS | - | memory + bu ledger'da qayd (CI, security headers, audit log, rate-limit) |

## Open items (three-database phase)

- CI matrix: SQLite runs on every push; the PostgreSQL and MySQL legs are not in the caller yet.
- `alembic-roundtrip` is on for SQLite only; the other engines still need the round trip.
- The db-matrix exception stays until the three-database phase (owner decision 0008.117).
