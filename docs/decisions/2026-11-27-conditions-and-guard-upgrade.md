# Qarorlar: conditionlar tahlili va 1.2.0 reliz (2026-11-27)

Manba: prod DB va loglar tahlili (baseline: `docs/baseline/2026-11-27-pre-release.md`).

## Qabul qilingan qarorlar

| # | Masala | Qaror | Sabab | CTO tavsiyasi |
|---|---|---|---|---|
| Q1 | O'lchov asosi | Instrumentation + aniq bug'lar parallel, tuning data kelgach | Konversiya sababi (ochmadimi / tashlab ketdimi) noma'lum edi | qabul |
| Q2 | `query_id`siz so'rovlar | DM fallback (`user_chat_id`) | Captcha'siz rad etish real odamlarni yo'qotardi | qabul |
| Q3 | Captcha timeout | 5 daqiqa qoladi | 95.6% 30 s ichida yechadi, 2-5 daq atigi 0.7% | qabul |
| Q4 | Captcha rejimi | `math` qoladi | UX muammo yo'q; bot-resistant variant data kelgach | qabul |
| Q5 | Antiraid auto | O'chiq qoladi | Foydalanuvchi qarori | **qabul qilinmadi** (tavsiya: hammada 8/20 s) |
| Q6a | AntiAd | Sozlama o'zgarmaydi, FP yozuvida asl sabab saqlanadi | `ad_selfdel` asosan haqiqiy reklama; FP ~11 ta | qabul |
| Q6b | Antiflood | Data kelguncha o'zgarmaydi | Flood harakatlari umuman yozilmagan edi | qabul |
| Q6c | Presetlar | Onboarding DM (mavjud edi) + o'lchov, presetlarda captcha `math` | Hech bir guruh preset qo'llamagan | qabul |
| D1 | Test | `@joinadmitbot` = staging bot | Foydalanuvchi qarori | **qabul qilinmadi** (tavsiya: yangi bot) |
| D2 | Staging joylashuvi | Alohida papka/DB/port, prod tunnelga ingress | Prod'ga yaqin muhit | **qabul qilinmadi** (tavsiya: alohida tunnel) |
| D3 | aiogram | 3.34 (Bot API 10.5) birinchi qadam | Yangi API'lar unga bog'liq | qabul |
| D4 | Yangi API | P-Join + P-Ephemeral + P-Rich | Native Welcome Messages'da Bot API metodi yo'q | qabul |
| D5 | Reliz | Bitta reliz | Foydalanuvchi qarori | **qabul qilinmadi** (tavsiya: 3 bosqich) |
| D6 | Test guruh | Yangi "VG Staging" | Prod bot bilan aralashmaslik | qabul |

D4 Q2'ning shartini o'zgartirdi: DM yuborilmasa so'rov rad etilmaydi, adminlarga qoladi (`queued`).

## Reliz davomida topilgan va tuzatilgan muammolar
- Per-guruh `verify_timeout_min` panelda o'zgarardi, lekin hech qayerda o'qilmasdi.
- Alembic `fileConfig` startup'dan keyingi barcha ilova loglarini o'chirardi.
- `watchdog.sh` loglarni `mv` bilan qisqartirib, uvicorn'ni o'chirilgan faylga yozdirardi.
- DM dublikat filtri admin rad etgandan keyingi yangi so'rovga captcha yubormasdi.

## Ochiq masalalar
- `record_join` DM yo'lida ham chaqiriladi (endi ikkala yo'l bir xil); antiraid auto baribir o'chiq.
- Math savoli WebApp URL'ida ochiq — skript-botga qarshi kuchsiz (Q4-B, data kelgach).
- Avval tasdiqlangan va chiqib ketgan a'zo qaytib kirsa `restricted → restricted` bo'ladi; kirish handler'i faqat `member`ni kutadi (oldindan mavjud).
- `alembic check` eski jadvallarda (clone_bots, connections, fed_bans, federations, keyword_filters, report_admins) model↔migratsiya farqini ko'rsatadi (oldindan mavjud).
- `/stats` "to'xtatilgan bot/spam" = declined + timeout; timeout'larning ko'pi real odamlar.

## Keyingi qadam
7-14 kundan keyin (≈ 2026-12-04 … 12-11): voronka (`opened_at`, `source`, `queued`), flood chastotasi, DM fallback samarasi → Q4-B va Q6b qayta ko'riladi.
