# VectorGuard

Guruhga kirish so'rovlarini **Telegram Mini App (slayder)** orqali tekshiruvchi
professional, ko'p-botli (multi-bot) Telegram guard bot.

> Eski PHP VectorGuard o'rniga noldan qayta yozilgan — Python, aiogram 3, Bot API 10.1.

## Oqim

```
1. Foydalanuvchi havola orqali guruhga kirish so'rovi yuboradi (chat_join_request)
2. Bot 10s ichida WebApp (slayder) ko'rsatadi — sendChatJoinRequestWebApp (Bot API 10.1)
3. Foydalanuvchi slayderni oxirigacha suradi
4. WebApp → /verify → bot foydalanuvchini guruhga qabul qiladi (approveChatJoinRequest)
```

## Stack

Python 3.12 · **aiogram 3.29** (Bot API 10.1) · FastAPI · SQLAlchemy 2 async + Alembic ·
vanilla WebApp (HTML/CSS/JS) · uv.

## Imkoniyatlar

- **Multi-bot** — bir xil kod, bir nechta token (`@joinentrybot`, `@joinadmitbot`).
  Qaysi bot so'rovni qabul qilsa, **o'sha bot** approve qiladi (`bot_id` tracking).
- **aiogram native** — `ChatJoinRequest.send_webapp()`, `bot.approve_chat_join_request()`
  (raw HTTP emas — type-safe, API yangilanishida avtomatik mos).
- **i18n** — uz / ru / en, Telegram `language_code` bo'yicha avtomatik (bot + WebApp).
- **Xavfsizlik qatlamlari**:
  - Telegram initData HMAC imzosi (aynan shu bot tokeni bilan)
  - `slide_ms` anti-cheat (juda tez surish = bot)
  - `user_id` bo'yicha rate-limit (daqiqada 5)
  - bir martalik **nonce** (qayta ishlatib bo'lmaydi)
  - timeout sweep (javobsiz so'rovlar avtomatik rad etiladi)
- **Admin buyruqlar** — `/start`, `/stats`, `/setwelcome` (faqat adminlar).

## Talablar (BotFather)

Har bir bot uchun **Join Request Queries** yoqilgan bo'lishi shart
(`getMe.supports_join_request_queries=True`). Bot start'da buni log ga chiqaradi.

Guruhda esa: **"Approve New Members"** (Yangi a'zolarni tasdiqlash) yoqilishi va
bot **admin** ("Add Members" huquqi bilan) bo'lishi kerak.

## O'rnatish (dev)

```bash
uv sync
cp .env.example .env     # BOT_TOKEN, WEBHOOK_SECRET, WEBAPP_URL, VERIFY_URL to'ldiring
```

## Ishga tushirish

### Dev — polling (WebApp HTTPS kerak emas, bot logikasini sinash uchun)

```bash
uv run python -m vectorguard.bot          # ikkala bot parallel polling
```

### Dev/Prod — webhook (yagona FastAPI server: bot + WebApp + verify)

```bash
# .env: WEBHOOK_BASE_URL=https://your-domain.example
uv run uvicorn vectorguard.api.app:create_app --factory --host 0.0.0.0 --port 8000
```

`WEBHOOK_BASE_URL` sozlangan bo'lsa, FastAPI startup'da har bir bot uchun
`https://<base>/webhook/<bot_id>` webhook o'rnatadi (secret token bilan himoyalangan).
Bo'sh bo'lsa — faqat verify + WebApp API ishlaydi (botni polling bilan alohida yuriting).

> ⚠️ Polling va webhook **bir vaqtda** ishlamaydi — Telegram konflikt beradi.
> Production'da faqat `vectorguard-api.service` (webhook) kerak.

## Production (systemd)

`deploy/*.service` → `~/.config/systemd/user/`:
- `vectorguard-api.service` — FastAPI (webhook + WebApp + verify) — **prod uchun shu yetarli**
- `vectorguard-bot.service` — polling (faqat webhook'siz dev muqobili)

## Arxitektura

```
src/vectorguard/
  config.py            — Settings (bir nechta token, webhook URL)
  core/registry.py     — bot_id → Bot (webhook va verify uchun yagona manba)
  db/                  — SQLAlchemy modellar (Group, JoinRequest+nonce)
  services/            — HMAC, nonce, rate-limit, approve/decline, timeout sweep
  bot/                 — aiogram handlerlar (join_request, commands) + middleware
  api/                 — FastAPI (app: webhook+static, verify: xavfsizlik qatlamlari)
  i18n/                — uz/ru/en matnlar
  webapp/index.html    — Mini App slayder (i18n + nonce)
```

## Ma'lumotlar bazasi (DB-agnostik)

Kod SQLite / PostgreSQL / MySQL bilan **kodsiz** ishlaydi — faqat `DATABASE_URL`
almashtiriladi. Dialekt farqlari (pool, timezone) `shared/infrastructure/db/engine.py`da avtomatik yopiladi.

```bash
# Dev — SQLite (hech narsa o'rnatish shart emas):
DATABASE_URL=sqlite+aiosqlite:///./vectorguard.db

# Prod — PostgreSQL:
uv sync --extra postgres
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/vectorguard

# Prod — MySQL:
uv sync --extra mysql
DATABASE_URL=mysql+asyncmy://user:pass@localhost/vectorguard
```

Barcha timestamp'lar **timezone-aware** (`DateTime(timezone=True)`), modellar sof ORM —
dialekt-maxsus SQL yo'q. `shared/infrastructure/db/engine.py`: SQLite → `check_same_thread`; server DB → pool
(`pool_pre_ping`, `pool_size=10`, `pool_recycle=1800`).

### Migratsiyalar (Alembic)

Schema versioning — `create_all` o'rniga alembic. Startup'da avtomatik `upgrade head`.

```bash
# Model o'zgartirgandan keyin — yangi migratsiya:
alembic revision --autogenerate -m "add xyz column"
alembic upgrade head        # qo'llash (startup ham avtomatik qiladi)
alembic current             # joriy versiya
alembic history             # tarix
alembic downgrade -1        # bir qadam orqaga
```

SQLite'da `render_as_batch` (ALTER cheklovlari), `compare_type` (ustun turi) yoqilgan.
⚠️ SQLite batch mode'da parent jadvalga `ADD COLUMN` FK CASCADE bilan ehtiyot bo'ling.

## Sifat

```bash
uv run ruff check src/      # lint
uv run pytest -q            # 34 test (HMAC, nonce, verify, sweep, DB-agnostik)
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md): layout and layer rules.
- [docs/DEPLOY.md](docs/DEPLOY.md): deploy page (versions, variables, migrations, checks, rollback).
- [docs/THREE-DATABASE.md](docs/THREE-DATABASE.md): what is left for PostgreSQL and MySQL.
- [HANDOFF.md](HANDOFF.md), [PRODUCTION-READINESS.md](PRODUCTION-READINESS.md), [CHANGELOG.md](CHANGELOG.md).
