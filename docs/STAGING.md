# Staging muhiti

**Qaror (2026-11-27, D1/D2):** prod'ga yaqin alohida staging instans. Avvalgi "Test-guruh =
staging" yondashuvi o'rnini bosadi: yangi kod endi prod botiga tegmasdan sinaladi.

| Qism | Prod | Staging |
|---|---|---|
| Bot | `@joinentrybot` | `@joinadmitbot` (prod `.env`dan olib tashlangan) |
| Papka | `~/apps/Telegram/vectorguard` (`main`) | `~/apps/Telegram/vectorguard-staging` (istalgan branch) |
| DB | `vectorguard.db` | `staging.db` (alohida, prod ma'lumoti yo'q) |
| Port | 8001 | 8002 |
| Domen | `guard.bugvector.uz` | `guard-stg.bugvector.uz` (o'sha tunnel, alohida ingress) |
| Jarayon | host-cron `deploy/watchdog.sh` | supervisord program `vectorguard-staging` |
| Test guruh | — | "VG Staging" (egasi `menarzullayev`, faqat staging bot admin) |

## Qoidalar
- Staging botini prod bot bor guruhga qo'shmang: ikkala bot bir join so'rovni oladi.
- Prod `.env`da `BOT_TOKEN_2` bo'lmasligi shart — aks holda prod startup staging botining
  webhook'ini o'ziga qaytarib oladi.
- Staging tokeni faqat staging `.env`da; repo'ga, logga, chatga chiqmaydi.

## Reliz oqimi
1. Branch → `ruff` + `pytest` (CI bilan bir xil env).
2. Staging: `git -C ~/apps/Telegram/vectorguard-staging fetch && git checkout <branch>` →
   `uv sync` → `supervisorctl restart vectorguard-staging` → `/health`.
3. E2E "VG Staging"da: `narzullayevs` begona foydalanuvchi sifatida join qiladi (query va DM
   yo'llari, captcha, antiad, buyruqlar).
4. Prod: backup → merge `main` → server `git pull` → `touch deploy/.force-restart` → health/smoke.

## Tunnel
Ingress `~/.cloudflared/vectorguard.yml`da. Config o'zgarsa tunnel qayta ishga tushishi kerak:
`touch deploy/.force-restart-tunnel` (host-cron watchdog keyingi tick'da bajaradi, bir necha
soniya uzilish).
