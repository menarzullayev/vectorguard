# Observability — VectorGuard (audit G01–G07)

O'z-hostda, tashqi SaaS yo'q (Sentry/UptimeRobot ishlatilmaydi — qaror: o'z-host).

## Logging (G01/G02)
- `structlog` — har so'rov/hodisa. `log_json=True` → JSON qatorlar (prod, parse oson).
- Sirlar redaksiya qilinadi. Log fayllar `logs/` da, watchdog 1 MB dan oshsa kesadi.

## Metrics (G03)
- `/metrics` — Prometheus (verify/slide/approve/mod_actions + active_groups gauge).

## Health (F14)
- `/health` — DB ping + bot soni. watchdog har ~3 daqiqa o'qiydi.

## Error tracking (G06) — o'z-host
- `services/alerting.py::alert_admin` — jiddiy xato root adminga Telegram DM.
  Ulangan joylar: webhook handler istisnosi, sweep/announce/digest loop xatolari.
- Throttle: dedup kaliti bo'yicha 10 daqiqada bir marta (spam oldini).

## Alerting (G04) — o'z-host
- **In-app:** yuqoridagi `alert_admin` (ilova ichidagi xatolar).
- **Watchdog:** `deploy/watchdog.sh` API `/health` javob bermasa yoki tunnel o'chsa →
  `deploy/alert.py` (aiogram orqali, Kerio SSL bilan ishlaydi) root adminga DM. Stamp bilan
  30 daqiqada bir marta.

## Uptime monitoring (G07) — o'z-host
- **Liveness:** watchdog HOST-cron har ~3 daqiqa ishlaydi (`logs/wd-heartbeat.log` — tirik ekani isboti).
  O'lik bo'lsa health-fail alert (G04) yuboriladi → bu uptime monitor vazifasini bajaradi.
- **Tashqi probe (ixtiyoriy, kelajak):** faceid serveridan (alohida host) kuniga `guard.bugvector.uz/health`
  ni tekshirib, muvaffaqiyatsiz bo'lsa alert — to'liq tashqi uptime uchun. Hozir ichki watchdog yetarli
  (kichik bot, yagona instans).

## Chegara (ma'lum)
- Distributed tracing (G05) / profiling (G09) — yagona servis, past yuk; kerak emas (NA).
