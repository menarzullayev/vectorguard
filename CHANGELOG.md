# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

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
