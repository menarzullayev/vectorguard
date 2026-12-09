# VectorGuard — Handoff / ish hujjati (2026-11-13)

> Boshqa agent (yoki keyingi sessiya) uchun to'liq kontekst. Bu sessiyada vectorguard
> keng ko'lamda modernizatsiya qilindi (A1–A6, B1–B3, C1 widget, native picker, jadvalli
> e'lonlar, Mini App), prod-readiness audit o'tkazildi. Hammasi jonli, `main`, 375 test.

---

## 1. Loyiha nima va qayerda

- **VectorGuard** — Telegram guruh himoya/moderatsiya boti (slider-captcha join-verify +
  Rose uslubidagi moderatsiya: warns, locks, antiad, blacklist, filters, federations, notes).
- **Server:** `hsm` (HestiaCP jail, uid 1047, non-root, Docker/systemd/root YO'Q).
  Yo'l: `~/apps/Telegram/vectorguard`.
- **Jonli:** `https://guard.bugvector.uz` (Cloudflare Tunnel → localhost:8001).
- **Repo:** `github.com/menarzullayev/vectorguard` (https remote, server gh token bilan push).
- **Stack:** Python 3.12, aiogram 3.31 (Bot API 10.3), FastAPI (webhook), SQLite (`vectorguard.db`,
  aiosqlite), Alembic, uv. 2 bot: `@joinentrybot` (8040165305), `@joinadmitbot`. ~14 guruh.
- **Egasi:** @menarzullayev (Premium, custom emoji animatsion ishlaydi).

## 2. Serverga ulanish va deploy

**SSH:**
```
ssh -i /c/Users/nsn/.config/servers/keys/hsm_openssh.key -p 9138 \
    -o PubkeyAcceptedAlgorithms=+ssh-rsa -o HostKeyAlgorithms=+ssh-rsa hsm@hsm.sammu.uz
```
Kerio VPN yoniq bo'lishi kerak. **DIQQAT:** foydalanuvchi Cloudflare WARP yoqsa Kerio→hsm
uzilishi mumkin (hozircha uzilmadi). Uzilsa — GitHub'dan lokal klon qilib ishlab, keyin deploy.

**Deploy arxitekturasi (jail'да root/systemd/cron YO'Q):**
- API = `uvicorn vectorguard.api.app:create_app` HOST-namespace'da, working-tree'dan kod yuklaydi.
- **Deploy:** `git checkout main && git merge <branch> && git push` → `touch deploy/.force-restart`.
  HOST-cron watchdog (har ~3 daqiqa, minut%3==0 da :01) flagни ko'rib uvicorn'ni qayta yuklaydi.
  **Jail SSH'dan pkill HOST uvicorn'ga YETMAYDI** — faqat `.force-restart` flag ishlaydi.
- `deploy/update.sh` — qo'lda: fetch→reset origin/main→uv sync→restart→60s health yoki rollback.
- Migratsiya startup'da avtomatik: `app.py:111 upgrade_to_head()`.
- **Branch'ни merge'siz jonli test:** branch'ga commit → `git checkout` branch → `.force-restart`
  (watchdog branch kodini yuklaydi). Test o'tgach ishchi daraxtni **main'ga qaytar** (aks holda
  watchdog restart sinalmagan branch kodini yuklaydi!), so'ng merge+deploy.
- Health: `curl -sf http://127.0.0.1:8001/health` → `{"ok":true,"db":"up","bots":2}`.
- sqlite3 CLI yo'q → `python3 -c "import sqlite3..."`. Test: `uv run pytest -q`.
- **Tuzoq:** patch scriptni repo papkasiga `cat >` qilma — xato bo'lsa `rm` ishlamay git add
  uni qamrab oladi; `~/` (HOME) yoki `/tmp`ga yoz.

## 3. Bu sessiyada bajarilgan ishlar (hammasi jonli, main)

| Commit | Funksiya |
|---|---|
| `b97bdfa` | **A1** avto-setup DM (bot admin bo'lганда qo'shган adminga) + **A2** presetlar (soft/medium/strict) |
| `d9a1a03` | Toggle holat so'zlari bir xil (`✅ Yoniq / ⚪ O'chiq`) |
| `1e5bfea` | **B1** Welcome preview (👁 Ko'rish) |
| `5f6ce0d` | **A5** Sehrgar (til→preset) + **A6** custom-emoji ikonkalar |
| `7b171c4` | **B2** Member Tags (`setChatMemberTag`, `verified_tag` ustuni, `can_manage_tags` kerak) |
| `bcf0b32`+`45707ae` | **C1** interaktiv HTML widget (Bot API 10.4 `sendWidget`) + `widget_query` webhook fix |
| `719ef22` | C1 **pro** (2 tab, 7-kun grafik, toggle/til, theme-aware) |
| `40c1a51` | C1 **ko'p-guruh** (◀▶ guruh almashish + 👥 a'zo soni) |
| `45b6d26` | C1 **jurnal** tab (so'nggi moderatsiya hodisalari) |
| `b384041` | **Emoji consistency** (tag/eye slot, xabar emojilari custom, 3 tugma ikonka) |
| `940489b` | **Native user picker** (`KeyboardButtonRequestUsers` → tag/ban/unban) |
| `011cc77`…`784f877` | **Jadvalli e'lonlar** (model+migration+service+loop+panel UI, 7 test) |
| `2288954` | **Mini App parity** (dashboard API: antiad/captcha/warn/tag + preset endpoint) |
| `ab7716e` | **Mini App e'lon boshqaruvi** (4 initData-auth endpoint + card) |
| `d570f79` | **fix:** announce `parse_mode=None` (xom matn, HTML parse buzmasin) |
| `1f0d974` | **docs:** production-readiness ledger (107 band, P0 yo'q) |

**B3 rich /rules** allaqachon bor edi (tasdiqlandi).

## 4. Arxitektura — asosiy fayllar va tushunchalar

- **Panel:** `/panel` (DM) → `groups_keyboard` → `cb_group` → `panel_keyboard` (18 tugma).
  `modules/panel/presentation/handlers.py`. `PanelAuthMiddleware` har bosishda admin tekshiradi.
  `_PANEL_PREFIXES` — guruh-doir callback prefikslari.
- **Presetlar:** `modules/presets/application/presets.py` PRESETS{soft,medium,strict} + `apply_preset`. callback
  `pre:{gid}:{level}`. Enum: warn/flood_action=mute|ban|kick, captcha=slider|button|math,
  antiad DEFAULT_THRESHOLD=65.
- **Member Tags (B2):** `modules/member_tags/application/member_tags.py` sanitize_tag (≤16, emojisiz) + tag_member.
  `group.verified_tag`. **`can_manage_tags` huquqi kerak** (MCP edit_admin_rights qamramaydi —
  egasi Telegram ilovasidан beradi).
- **Widget (C1):** `shared/application/widgets.py`. `sendWidget`/`answerWidgetQuery` = custom aiogram
  `TelegramMethod` (aiogram qamramaydi; raw aiohttp Kerio SSL'да yiqiladi, aiogram sessiyasi ishlaydi).
  QuickJS sandbox (tarmoq yo'q, inline script/style, custom emoji YO'Q, ≤4096 siqilgan HTML,
  ≤1024 javob). Webhook `widget_query`ни aiogram'dan OLDIN ushlaydi. **MUHIM:** `registry.ALLOWED_UPDATES`ga
  `widget_query` qo'lda qo'shilmasа Telegram update yubormaydi. Protokol: `r:GID`/`p:LVL:GID`/
  `t:FIELD:GID`/`l:LANG:GID` (≤64 bayt).
- **Native picker:** `KeyboardButtonRequestUsers` reply-klaviatura → `users_shared` → inline
  tag/ban/unban (`ma:action:gid:uid`, self-authz). FSM `MemberFSM.picking`. **Restart MemoryStorage
  FSM holatini o'chiradi** (picking yo'qoladi).
- **Jadvalli e'lonlar:** `modules/announcements/application/announcements.py` (CRUD, due, reschedule, 1–720h, max 10) +
  `_announce_loop` (app.py, har ~60s) + panel `📢 E'lonlar` (`p:ann:`/`ana:`/`ant:`/`anr:`).
  Model `Announcement`, alembic `a1b2c3d4e5f6`. E'lon xom matn (`parse_mode=None`).
- **Mini App:** `webapp/dashboard.html` + `modules/dashboard/presentation/routes.py` (initData HMAC auth). Endpointlar:
  groups/group/setting/preset + announcements/announce_add/toggle/remove. WebApp button
  `/start` → "Boshqaruv paneli".
- **Emoji:** `bot/emoji.py` `_REGISTRY=dict(DEFAULT_SLOTS)`, `load_registry` DB ustiga qo'shadi.
  DEFAULT_SLOTS'ga slot qo'shsa runtime'да ishlaydi. Katalog `data/emoji_packs.json`
  (`{"emoji_id","base"}`). Tugma matni/toast/widget ichidagi emoji custom BO'LMAYDI (Telegram cheklovi).

## 5. Production-readiness audit natijasi

`PRODUCTION-READINESS.md` (repo + `1f0d974`). Validator **READY** (exit 0):
PASS=57, FAIL=18 (P0 YO'Q), NA=32. Xavfsizlik yadrosi o'tdi (auth/authz/SQLi/XSS/mass-assign/IDOR/
secrets/TLS). Shuда tuzatildi: announce parse_mode (latent P1).

## 6. KELAJAKDA bajariladigan ishlar (ustuvorlik bo'yicha)

### A. Audit kamchiliklari (prod sifatini oshirish)
1. **P1 — H02 CI:** `.github/workflows/ci.yml` — push'да `uv run pytest` + lint + `pip-audit` gate.
2. **P2 — E06 Backup:** `vectorguard.db` avtomatik zaxira (supervisord/cron) + tasdiqlangan restore.
3. **P2 — C20 Audit log:** yangi admin amallari (preset, picker-ban/tag, announce add/remove)
   ModLog'ga yozilsin (hozir faqat moderatsiya buyruqlari yoziladi).
4. **P2 — Observability:** alert (health fail → TG/log kanal), Sentry (error tracking), tashqi
   uptime probe (G04/G06/G07).
5. **P2 — Security headers:** FastAPI'ga HSTS/X-Content-Type/Referrer-Policy +
   Mini App uchun `frame-ancestors https://telegram.org` CSP (C13–C15).
6. **P2 — D05 rate-limit** dashboard API; **C17** dep-audit CI'da; **C18** at-rest (ixtiyoriy);
   **H04/H06/H08** staging/review/semver-tag.

### B. Kechiktirilgan funksiyalar
- **C2–C4** (BLOK C qoldig'i): ephemeral callback tasdiqlari (qisman bor), bank_card entity
  (pullik tier bilan), ikkinchi bot username.
- **Mini App'ni yana boyitish:** member actions (request_users WebApp'да emas — boshqa yo'l),
  jurnal (read-only), locks sozlamasi.
- **B4 Slayder Mini App UX** — timeout/konversiya tahlili asosida (28% real konversiya).

### C. ASOSIY MAQSAD (sessiya boshidagi) — hali boshlanmagan
- **@OliyMatematikaTVbot** — yangi rasmiy bot, **MalakaPro** kodbazasida. Ekotizim:
  kanal @Differensial_TenglamaTV, guruh @oliy_matematika_tv (Oliy Matematika TV).
- Qabul qilingan qarorlar: freemium (kunlik limit + Premium); P2P to'lov karta orqali
  (CardXabarBot/UzCard + HUMOcardbot/HUMO, "so'm" suffiks, chek rasmi); AI yechim tg-solver orqali
  (ikkalasi birga, @menarzullayev 5y Premium, Sonnet default + kunlik limit); hybrid chat + Mini App;
  Premium narx/imkoniyat admin paneldan boshqariladi; Stars + Click/Payme keyinroq (YATT/MCHJ ochilгач).
- To'lov botlari tahlili: `@HUMOcardbot` (HUMO), `https://t.me/CardXabarBot` (UzCard).
- Hisobotlar: `D:\Linux\Projects\tg-audit-difftv\out\bots\` (SINTEZ.md, malakapro_*, yuzdanyuz_*,
  cardbot_tolov_analiz.md, vectorguard_features.md, QARORLAR.md).

## 7. Muhim tuzoqlar (bu sessiyada o'rganildi)

- Kerio proxy SSL interception → **raw aiohttp cert'ni rad etadi, aiogram sessiyasi ishlaydi**.
- aiogram `allowed_updates`ни handlerlardan chiqaradi → `widget_query` kabi yangi update turini
  `registry.ALLOWED_UPDATES`ga **qo'lda** qo'shish SHART.
- **Restart MemoryStorage FSM'ni o'chiradi** — ko'p qadamli flow test'ini qayta boshlash kerak.
- Tugma matni/callback toast/widget ichida **custom emoji ishlamaydi** — faqat `icon_custom_emoji_id`
  (tugma ikonka) va xabar matnidagi `<tg-emoji>` (`{placeholder}` → `ce()`).
- **MCP cheklovi:** native picker reply-tugmasi va widget ichidagi JS tugmalarини MCP bosa olmaydi —
  interaktiv test uchun foydalanuvchi kerak (men loglardан/DB'dan kuzataman).
- Panel `log.info` api.log'ga chiqmaydi (structlog config) — debug uchun DB/natijaдан foydalan.
- Patch scriptда anchor: bir qatorning o'rtasidagi matn oldiga bo'sh joy qo'yma.
- i18n `{tag}` emoji slot nomi qiymat kwargi bilan to'qnashdi → qiymatni `{name}`ga.

## 8. Credentials / kirish

- SSH kalit: `C:\Users\nsn\.config\servers\keys\hsm_openssh.key` (parolsiz).
- Barcha server kalitlari: `C:\Users\nsn\.config\servers\CREDENTIALS.md` (MAXFIY, git'ga qo'yilmaydi).
- Memory: `vectorguard-dev-deploy.md`, `server-credentials-vault.md`, `difftv-ecosystem-audit.md`.
- Test guruh: `-1004478930151` (@menarzullayev creator). @NarzullayevS (1396503733) oddiy a'zo.
- Mini App DB (Adminer): `https://hsm.sammu.uz/db-70c3cde9/` (vault'да parol).

## 9. Holat (2026-11-13 oxiri)

- vectorguard `main` = `1f0d974`, jonli, health OK, 375 test, prod-audit o'tgan (P0 yo'q).
- Barcha branch'lar merge+o'chirilган; working tree toza (main).
- Ishchi daraxt **main'да** (watchdog restart xavfsiz kod yuklaydi).
