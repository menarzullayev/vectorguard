# Staging strategiyasi (audit H04)

Yakka ishlab chiquvchi + yagona instans → alohida to'liq staging muhiti QURILMAYDI (ortiqcha
infratuzilma). O'rniga **yengil, isbotlangan** oqim:

## Test-guruh = staging
- Ajratilган **Test Telegram guruhi** (bot admin) jonli xulq-atvorni sinash maydoni.
- Yangi xususiyat: branch'da kod → `.force-restart` bilan vaqtincha jonli → **Test-guruhda** E2E
  (panel/preset/picker/widget/announce) → ishlasa → ishchi daraxt `main`ga qaytariladi → merge.
  (Xavf: watchdog sinalmagan kodni yuklamasligi uchun ishchi daraxt doim `main`da qolsin.)

## Avtomatlashtirilган "staging gate"
- **CI** (`.github/workflows/ci.yml`) — har push/PR: ruff + pytest(391) + pip-audit. Bu kod sifatini
  merge'dan oldin ushlaydi (staging testlarining avtomatik qismi).
- **In-memory DB testlar** — har test toza SQLite'da (prod DB'ga tegmaydi).

## Nega to'liq staging emas
- Yagona instans, SQLite, in-proc FSM (qabul qilingan arxitektura) — ikkinchi muhit qiymatdan
  ko'ra murakkablik qo'shadi. Kerak bo'lsa kelajakda: alohida `.env` + port + tunnel bilan staging
  instans (`DATABASE_URL=...staging.db`).
