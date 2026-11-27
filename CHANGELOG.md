# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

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
