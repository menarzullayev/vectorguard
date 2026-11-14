# Disaster Recovery — VectorGuard (audit E06 / F19)

## Nima zaxiralanadi
SQLite DB `vectorguard.db` (DATABASE_URL'dan aniqlanadi). Bu yagona holat manbai —
guruh sozlamalari, tierlar, e'lonlar, warn/mod loglar. Kod GitHub'da (`menarzullayev/vectorguard`),
`.env` lokal vault'da (serverda ham mavjud).

## Zaxira mexanizmi
- `deploy/backup.sh` — SQLite online `.backup` API (jonli WAL bilan xavfsiz) → `backups/vectorguard-<TS>.db.gz`,
  har nusxada `integrity_check`, oxirgi **14** nusxa saqlanadi (rotatsiya).
- **Jadval bo'yicha:** jail'da cron yo'q → `deploy/watchdog.sh` (HOST-cron, har ~3 daq) kuniga bir marta
  `backup.sh` chaqiradi (`logs/.last-backup-date` sanasi bilan himoyalangan, kuniga 1 marta).
- Qo'lda: `deploy/backup.sh [KEEP]`.

## Tiklash (restore)
1. Zaxirani tanlang: `ls -1t backups/vectorguard-*.db.gz | head`.
2. API'ni to'xtating yoki flag bilan (jail): `pkill -f "uvicorn vectorguard"` HOST-ns orqali ishlamaydi —
   `_sup_boot`/watchdog orqali to'xtating; yoki shunchaki tiklab, keyin `.force-restart`.
3. Tiklang:
   ```bash
   gunzip -c backups/vectorguard-<TS>.db.gz > vectorguard.db
   rm -f vectorguard.db-wal vectorguard.db-shm   # eski WAL/SHM ni olib tashlang
   touch deploy/.force-restart                   # watchdog yangi DB bilan qayta ishga tushiradi
   ```
4. Tasdiq: `curl -sf http://127.0.0.1:8001/health` → `{"ok":true,"db":"up",...}`.

## Drill (muntazam tekshiruv)
`deploy/restore_drill.sh` — oxirgi zaxirani vaqtinchalik joyga tiklab, `integrity_check` + jadval sanog'ini
tekshiradi (jonli DB'ga tegmaydi). Zaxira haqiqatan tiklanishini isbotlaydi.

## RPO / RTO
- **RPO (ma'lumot yo'qolishi):** ≤ 24 soat (kunlik zaxira). Zarur bo'lsa `backup.sh` chaqiruvini
  watchdog'da tez-tez qilish mumkin (masalan har 6 soat).
- **RTO (tiklanish vaqti):** ~2–5 daqiqa (gunzip + nusxa + `.force-restart`; watchdog ~3 daq ichida ko'taradi).

## Chegara (ma'lum)
- Zaxiralar **o'sha serverda** (`backups/`). To'liq disk-yo'qolishiga qarshi off-site nusxa hozircha yo'q —
  kelajak ishi (masalan faceid serveriga rsync). Hozirgi xavf: past (kichik bot, kritik moliyaviy ma'lumot yo'q).
