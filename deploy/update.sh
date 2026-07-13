#!/usr/bin/env bash
# VectorGuard — serverni GitHub'dan yangilaydi.
#
#   ssh hsm '/home/hsm/apps/Telegram/vectorguard/deploy/update.sh'
#
# Oqim: fetch → (yangilik bormi?) → reset → uv sync → restart → health.
# Health 60s ichida ko'tarilmasa → AVVALGI commit'ga QAYTARADI va qayta ishga tushiradi.
set -uo pipefail

APP=/home/hsm/apps/Telegram/vectorguard
UV=/home/hsm/.local/bin/uv
HEALTH=http://127.0.0.1:8001/health
cd "$APP" || exit 1

say() { echo "[$(date '+%F %T')] $*"; }

wait_health() {           # $1 = necha soniya kutamiz
  local deadline=$((SECONDS + $1))
  while [ $SECONDS -lt $deadline ]; do
    curl -sf -m 5 "$HEALTH" -o /dev/null && return 0
    sleep 3
  done
  return 1
}

restart_api() {
  pkill -f "uvicorn vectorguard.api.app:create_app" 2>/dev/null
  sleep 2
  setsid nohup "$APP/deploy/run_api.sh" </dev/null >/dev/null 2>&1 &
}

PREV=$(git rev-parse HEAD)

say "fetch…"
git fetch -q origin main || { say "FETCH XATO — to'xtatildi"; exit 1; }

NEW=$(git rev-parse origin/main)
if [ "$PREV" = "$NEW" ]; then
  say "yangilik yo'q ($(git rev-parse --short HEAD)) — hech nima qilinmadi"
  exit 0
fi

say "yangilanish: $(git rev-parse --short HEAD) → $(git rev-parse --short origin/main)"
git reset --hard -q origin/main || { say "RESET XATO"; exit 1; }
chmod +x "$APP"/deploy/*.sh          # rsync/git ruxsatni yo'qotsa ham ishlasin

say "bog'liqliklar (uv sync)…"
"$UV" sync --extra dev -q || { say "UV SYNC XATO"; }

say "qayta ishga tushirish…"
restart_api

if wait_health 60; then
  say "✅ OK — $(git log --oneline -1)"
  exit 0
fi

say "❌ HEALTH KO'TARILMADI → $(git rev-parse --short $PREV) ga QAYTARILMOQDA"
git reset --hard -q "$PREV"
chmod +x "$APP"/deploy/*.sh
"$UV" sync --extra dev -q
restart_api
if wait_health 60; then
  say "↩️  rollback muvaffaqiyatli — eski versiya ishlayapti"
else
  say "🔥 ROLLBACK'dan KEYIN HAM O'LIK — qo'lda aralashuv kerak! logs/api.log ga qara"
fi
exit 1
