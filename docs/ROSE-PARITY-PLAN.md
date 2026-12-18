# Rose → VectorGuard: to'liq parite + schema hardening — REJA va PROGRESS

> Maqsad (owner, 2026-12-18): VectorGuard Rose'ning umumiy imkoniyatlarining 100% ini
> qamrasin; ERD bo'yicha aniqlangan shubhali nuqtalar (S1–S9) qadamma-qadam tuzatilsin;
> porting'да eng so'nggi Bot API imkoniyatlaridan foydalanilsin.
>
> **Xavfsizlik chegarasi:** barcha ish `feat/rose-parity` branch'да; har o'zgarish
> kod + Alembic migratsiya + testlar bilan, CI yashil. **Tirik prod DB (Oracle) va bot
> kechasi O'ZGARTIRILMAYDI.** Riskli/qaytmas migratsiyalar tayyorlanadi, lekin prodga
> **deploy faqat owner ertalabki ruxsati bilan.**
>
> Baza hujjatlar: [ERD.md](ERD.md) · Rose export namunasi: `C:\Users\nsn\Downloads\telegram_-1001914880235_477996_*.txt`

## Progress (jonli — har qadamda yangilanadi)

| # | Ish | Holat | Risk | Prod-deploy kerakmi |
|---|---|---|---|---|
| P0 | Baseline CI yashil (test env bilan) | ✅ | — | yo'q |
| P1 | Export/import — VG o'z barcha maydonlariga to'liq qamrov | ✅ | past | migration yo'q |
| P2a | Locks: `reason`+`action` ustunlari + per-lock override | ✅ | past (additive) | ha (migration) |
| P2b | Yangi lock turlari (spoiler, externalreply, forward*, cjk/zalgo, ...) | ✅ | past (additive) | yo'q (kod) |
| P3 | Pins moduli (antichannelpin, cleanlinked) | ✅ | past (additive) | ha (migration) |
| P4 | Per-tur clean_service / clean_command | ⬜ | past (additive) | ha (migration) |
| P5 | Greetings granularligi (kick_after/mute_for/mute_mode) | ⬜ | o'rta | ha (migration) |
| P6 | Rose-format import adapter (DSL + mapping) | ✅ | o'rta | yo'q (kod) |
| P4 | Per-tur clean_service / clean_command | ⏸ | past | kechiktirildi (pastда sabab) |
| P5 | Greetings granularligi | ⏸ | — | mavjud maydonlar bilan qoplangan |
| P7 | FK+cascade + orphan cleanup | ⏸ | yuqori | SQLite'da kam qiymat (Postgres uchun) |
| P8 | C-guruh: enum/CHECK, tier dedup, sentinel | ⏸ | o'rta | owner qarori |

### P4/P5/P7 bahosi (2026-12-18, nega kechiktirildi — ponytail: kam qiymatли refinement qurilmaydi)

- **P4 (per-tur clean):** global `clean_service`/`clean_commands` bool allaqachon xizmat/buyruq
  xabarlarini tozalash *qobiliyatini* beradi. Per-tur selektivlik (join'ni tozalab pin'ni qoldirish)
  kam ishlatiladigan refinement. P6 import adapteri Rose'ning per-turini VG global'iga to'g'ri
  o'giradi (biror tur tozalansa → VG hammasini tozalaydi). Funksional parite bor. Kerak bo'lsa alohida so'rov bilan qo'shiladi.
- **P5 (greetings granularligi):** VG join-request captcha modeli Rose'ning in-chat mute captcha'sidan
  farq qiladi. Rose maydonlari VG ekvivalentlari bilan ifodalanadi: `verify_timeout_min`≈kick_after,
  `captcha_mode`≈mute_mode, welcome/goodbye mavjudligi≈should_*, `clean_welcome`≈should_clean.
  P6 bularни map qiladi. Yangi ustun shart emas.
- **P7 (FK+cascade+orphan):** (1) guruhlar `groups`dan **hech qachon o'chirilmaydi** → orphan yo'q;
  (2) SQLite `foreign_keys` pragma **o'chiq** → FK constraint majburlanmaydi (dekorativ), yoqilsa
  xatti-harakat riski. Real qiymat faqat Postgres migratsiyasida. SQLite prodда qilinmaydi.

Belgilar: ⬜ boshlanmagan · ⏳ jarayonda · ✅ bajarildi (test yashil, commit) · ⏸ owner qaroriga qoldirildi

---

## Faza A — Parite bo'shliqlari (additive, past-risk)

### P1. Export/import to'liq qamrov
**Muammo:** VG `/export` o'z Group modelining ~12 maydonини beradi, lekin modelда ~48 maydon
+ bir nechta child jadval bor. Ya'ni VG export o'z imkoniyatining ham ~25% ini qamraydi.
**Yechim (migration YO'Q — faqat serializatsiya):**
- `_build_export`'ga qo'shish: `filter_links, clean_welcome, admin_error, anon_admin,
  clean_commands, flood_max/window/mute/action, antiraid_auto, antiad_enabled/action/threshold/grace_sec,
  verified_tag, open_captcha, verify_timeout_min, language, action_topic_id, log_chat_id/bot_id,
  welcome_media_id/type, goodbye_text`.
- Child jadvallar: `approved_users[], allowed_channels[], disabled_commands[], report_admins[]`.
- `_apply_import`'ni shu maydonlar + child jadvallar bilan kengaytirish (validatsiya + tier limit).
- Export versiyasini `2` ga ko'tarish (orqaga-mos: v1 import ishlayveradi).
**Test:** round-trip (export→import→export teng); qisman JSON; buzuq qiymat; tier limit.
**Qiymat:** VG export haqiqiy backup bo'ladi + Rose-mapping uchun to'liq nishon.

### P2. Locks — reason + yangi turlar
**Muammo (S4):** `Lock(group_id, lock_type)` — per-lock sabab/amal yo'q; 32 tur (Rose ~55).
**Yechim:**
- Migration: `locks.reason String(200) nullable`, `locks.action String(16) nullable`
  (None = `Group.lock_action`).
- `LOCK_TYPES`'ga xabardan aniqlanadigan yangi turlar: `spoiler, emojionly, forwardchannel,
  forwardbot, forwardstory, externalreply, botlink, richmessage, stickerpremium, stickeranimated,
  checklist, phonenumber(bor), paidmedia, giveaway`. Har biri `_message_locks` da aniqlanadi
  (aiogram/Bot API maydonlari: `has_media_spoiler, external_reply, forward_origin.type,
  paid_media, giveaway, checklist`).
- `_enforce`/`lock_cache` — per-lock reason/action'ni hisobga olish.
- i18n (uz/ru/en): yangi turlar locktypes ro'yxatiga.
- export/import P1 bilan birga locks'ni `{type,reason,action}` ko'rinishда.
**Test:** har yangi tur aniqlanishi; reason/action enforcement; export/import round-trip.
**Bot API:** 10.x `external_reply`, `paid_media`, `checklist`, `giveaway`, `has_media_spoiler`.

### P3. Pins moduli (yangi)
**Muammo (S9):** VG'да yo'q. Rose: `antichannelpin` (linked-kanal auto-pin'ини bekor qilish),
`cleanlinked` (linked-kanaldan avto-forward postlarни o'chirish).
**Yechim:** Group'ga 2 bool ustun + `modules/pins/` (handler: `/antichannelpin`, `/cleanlinked`;
enforcement: `message` da `is_automatic_forward` tekshiruvi). i18n + migration + test.
**Bot API:** `Message.is_automatic_forward`, `pinned_message` service.

### P4. Per-tur clean_service / clean_command
**Muammo (S9):** VG `clean_service`/`clean_commands` — global bool; Rose per-tur.
**Yechim:** eng kam o'zgarish — yangi jadval `clean_rules(group_id, category, kind, enabled)`
YOKI bitmask ustun. Qaror: bitmask (`clean_service_mask Integer`) — migration yengil, child jadval shart emas.
Turlar: join/leave/photo/title/pin/videochat/other (service); admin/user/other (command).
Eski global bool → mask'ga migratsiya (backfill). i18n + test.

### P5. Greetings granularligi
**Muammo (S9):** Rose: `kick_after`, `mute_for`, `mute_mode(math/button)`, `should_*` bayroqlar.
VG captcha'si join-request modeli (Mini App) — paradigма farqi.
**Yechim (dizayn qarori kerak — P5a owner bilan):** VG join-request captcha'siga `kick_after`
(timeout'da kick vs decline), `should_goodbye/should_welcome` bayroqlari. Rose'ning in-chat mute
captcha'si VG'ning `open_captcha` (guruh ichidagi) rejimiga moslanadi.
**Status:** qisman additive (bayroqlar), qisman dizayn qarori.

### P6. Rose-format import adapter
**Muammo:** yuqoridagilar VG o'z formatи; Rose→VG uchun Rose JSON'ни o'qib mapping kerak.
**Yechim:** `modules/admin_ux/.../rose_import.py` — Rose `{bot_id,version,data{16 modul}}` ni
VG importga map qiladi:
- `blocklists.filters[].reason` DSL (`{del}{ban}{tmute 30s}{notify}`) → VG `action`+`reason` (parser).
- `locks.locks{type:{locked,reason}}` → VG `Lock{type,reason}`.
- `greetings.welcome/goodbye/mute_mode/kick_after` → VG maydonlari.
- `warns/antiflood/rules/notes/filters/...` → VG.
- Qamralmaydiganlar (`legacy_admin`, Rose-ga xos) → log + hisobotда ko'rsatiladi.
- Buyruq: `/importrose` (reply Rose faylга) yoki `/import` avtoматик format aniqlash.
**Test:** haqiqiy Rose fayl (crypto_games_chat) → import → kutilган VG holat.

---

## Faza B — Yaxlitlik/tozalash (TAYYORLASH, prod deploy owner qaroriga)

### P7. FK + cascade + orphan cleanup
**Muammo (S1,S2,S5):** faqat `join_requests`да FK; 25 jadval orphan qoldiradi.
**Yechim (ehtiyot — mavjud prod ma'lumot):**
- Avval orphan tozalash skripti (guruh/fed yo'q bo'lган child qatorlar) — DRY-RUN rejimi bilan.
- Keyin `ForeignKey(... ondelete="CASCADE")` migratsiyasi — lekin SQLite ALTER cheklovlari
  (batch_alter) + prodда ma'lumot borligi uchun bosqichli. **Prodga deploy owner bilan.**
- `users` roster: `upsert_user` ni /start va boshqa kirish nuqtalariga qo'shish (S2).
**Status:** migratsiya + skript tayyorlanadi, test yoziladi, PROD DEPLOY QILINMAYDI.

---

## Faza C — Sifat (owner qaroriga)
- P8: `action/match_mode/status/tier` uchun DB CHECK yoki app-enum markazlashtirish (S7).
- tier dedup: `groups.tier` ni `payments`'dan derived qilish yoki izohlash (S6).
- sentinel qiymatlar (S8): `group_id=0` vs `NULL` ni hujjatlash/birlashtirish.
- god-table (S3): refactor — eng katta, ehtimol bo'linmaydi (ADR bilan qaror).

---

## Bajarilган ishlar jurnali (commits)
_(bu yerga har commit yoziladi)_
