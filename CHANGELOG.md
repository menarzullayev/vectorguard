# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

## [Unreleased]

### Added
- Ops port on loopback (`OPS_PORT`): `/health`, `/ready` and `/metrics` on `127.0.0.1`. An empty `OPS_PORT` turns it off.
- Heartbeat: the main bot is called every 60 seconds; readiness is database up and a recent Telegram call.
- Healthchecks pings (`HC_PING_KEY`, `HC_SLUG`); nothing is sent without a key.
- Sentry (`SENTRY_DSN`) with scrubbing: no local variables, request bodies or user data are sent.
- Fluent: long argument values (over 2500 characters) render instead of becoming `{???}`.
- Documents: `AGENTS.md`, `CLAUDE.md`, `SECURITY.md`, `.editorconfig`, `ARCHITECTURE.md`.

### Changed
- Layers: queries and Telegram calls moved out of the application layer; feature modules are split into
  `application`, `infrastructure` and `presentation`. The API entry point is unchanged.
- `/metrics` is no longer served on the public port. A scraper must use the ops port on loopback.
- Runtime code (app factory, lifespan, background jobs) moved to `runtime/`.

### Fixed
- Member actions log and return `False` when the bot is missing or Telegram refuses; kick reports a failed unban.
- Request and update context no longer leaks into the next request or handler error line.

## [1.4.0] - 2026-11-27

O'sish relizi — qarorlar: `docs/decisions/2026-11-27-growth.md`.

### Added
- **Guruh ichidagi captcha** (ochiq kirish, join request'siz): yangi a'zo mute, guruhda unga atalgan
  math savol (faqat u bosa oladi, server tekshiradi); to'g'ri → welcome, 3 xato / timeout → kick.
- **Sozlama tekshiruvi:** bot qo'shilganda admin huquqlari checklist'i (DM yoki guruhda), `/health`,
  yangi guruhlarda kritik muammo qolsa 72 soatda bir eslatma.
- **Kanal kuzatuvi:** `?startgroup=<ref>` (admin huquqlari bilan), manba yoziladi; `/mau`da manba
  bo'yicha qo'shilgan / hali bor / 14 kun+ / ushlab qolingan guruhlar.
- **Viral loop:** captcha muvaffaqiyat ekranida "guruhimga qo'shish"; welcome va antiad xabarlarida
  "@bot himoyasida" yozuvi (`/branding off` — faqat Premium).
- **Referal:** `/referral` — shaxsiy havola; tavsiya qilingan guruh yangi, ≥20 a'zo va 14 kun faol
  bo'lsa +30 kun Premium (guruhi yo'q bo'lsa kredit saqlanadi).
- **Guest mode:** istalgan chatda reply + @bot → "Bu reklamami?" bahosi (jazosiz).
- **Main Mini App:** dashboard'da "guruhga qo'shish" tugmasi.

## [1.3.0] - 2026-11-27

### Added
- **O'z MAU hisoblagichimiz** (`user_activity`, `services/activity.py`): Telegram botning MAU'sini
  API'da bermaydi (`bot_active_users` faqat ~10k dan yuqori botlarda). Har muloqot kunlik yoziladi:
  join, webapp, verified, command, button, private, inline, setup. Guruhdagi oddiy xabar — `seen`
  (qamrov, MAU'ga kirmaydi). Migratsiya mavjud tarixni (join so'rovlar, shaxsiy chat) to'ldiradi.
- `/mau` (ROOT, shaxsiy chat): DAU/WAU/MAU, qamrov, tur bo'yicha, eng faol guruhlar (rich jadval).
- `/stats`: guruhning 30 kunlik faol a'zolari va qamrovi.
- Prometheus: `vectorguard_active_users{window=1d|7d|30d}`, `vectorguard_reach_users_30d`.
- `ACTIVITY_RETENTION_DAYS` (default 400).

## [1.2.0] - 2026-11-27

### Added
- **DM fallback** (Bot API 6.5 `user_chat_id`): bot join so'rovlarga tayinlanmagan guruhda
  so'rov endi captcha'siz RAD ETILMAYDI — foydalanuvchiga shaxsiy xabarda WebApp captcha.
  DM ketmasa so'rov adminlarga qoladi (`queued`).
- **Guard-bot sozlash eslatmasi**: `query_id` kelmasa guruh egasiga (24 soatda bir marta) botni
  join so'rovlarni qayta ishlashga tayinlash haqida xabar; startup'da
  `setMySettings(supports_join_request_queries=True)` (Bot API 10.5).
- **Queue**: `sendChatJoinRequestWebApp` xato bersa `answerChatJoinRequestQuery(result="queue")`
  — Telegram'ning 10s default-approve'i (captcha'siz kirish) o'rniga.
- **Instrumentation**: WebApp ochilishi (`POST /verify/opened`, `join_requests.opened_at`),
  rad sabablari (`decline_reason`), manba (`source`: query|dm), flood jazolari `mod_logs`ga,
  Prometheus `vectorguard_join_flow_total` va `vectorguard_onboarding_total`, `/stats` voronkasi.
- **Ephemeral** (Bot API 10.2-10.4): antiad ogohlantirishi faqat muallifga; `/modlog`, `/warns`,
  `/antiadstats` javoblari faqat so'raganga; `/modlog` va `/warns` menyuda ephemeral buyruq.
- **Rich messages**: `/stats` va `/modlog` jadval ko'rinishida (`<tg-time>` mahalliy vaqt).
- Loglar faylga (`LOG_FILE`, rotatsiya), `mod_logs` retention (`MODLOG_RETENTION_DAYS`).

### Changed
- aiogram 3.31 → **3.34** (Bot API 10.5).
- Per-guruh `verify_timeout_min` (panel/dashboard) endi haqiqatan ishlaydi — avval faqat global
  `VERIFY_TIMEOUT_MIN` o'qilardi.
- Barcha presetlarda captcha `math` (yagona server-tekshiradigan rejim).
- Antiad "xato edi"/"reklama emas" yozuvlarida asl ball va signallar saqlanadi.
- DM so'rovini admin qo'lda tasdiqlasa a'zo mute qilinmaydi (`admin_approved`).

### Fixed
- `test_circuit_half_open_then_close` Windows'da flaky edi (soxta soat bilan deterministik).

## [1.1.0] - 2026-11-14

### Added
- **Xavfsizlik header'lari** (`SecurityHeadersMiddleware`): CSP, HSTS, X-Content-Type-Options,
  Referrer-Policy; CSP `frame-ancestors` Telegram WebView'ni ruxsat etadi, boshqa saytni bloklaydi.
- **CI/CD** (`.github/workflows/ci.yml`): ruff + pytest + pip-audit — har push/PR gate.
- **SQLite backup + DR**: `deploy/backup.sh` (online `.backup`, kunlik, 14 rotatsiya),
  `deploy/restore_drill.sh`, `docs/DR.md` (RPO/RTO).
- **Audit log**: admin sozlama amallari (preset/toggle/member/vtag/announce) ModLog'ga yoziladi.
- **O'z-host alerting**: jiddiy xatolar/health muammolari root adminga Telegram DM
  (`services/alerting.py` + watchdog `deploy/alert.py`), `docs/OBSERVABILITY.md`.
- **API hardening**: dashboard yozuv endpointlarida user bo'yicha rate-limit (30/60s → 429);
  `/api/v1/*` versiyalangan aliaslar + `/api/version`.
- Jarayon hujjatlari: `CHANGELOG.md`, `docs/SELF_REVIEW_CHECKLIST.md`, `docs/STAGING.md`,
  `docs/PENTEST_REPORT.md`.

### Changed
- Repo lint tozalandi (ruff: F821 import tuzatildi, UP009/I001 auto-fix, E501 stilistik → ignore).

### Security
- Production-readiness ledger: 18 FAIL yopildi (1×P1 CI + xavfsizlik header/audit/backup/observability/API).
  C18 (disk shifrlash) = qabul qilingan xavf (sezgir ma'lumot yo'q).

## [1.0.0] - 2026-07
- Dastlabki production relizi: join-verify (WebApp slider), moderatsiya, antiraid/antiflood,
  antiad, locks/filters, federation, tier/monetize, preset/wizard, Mini App dashboard, widget.
