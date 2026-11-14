#!/usr/bin/env bash
# Har 3 daqiqada HOST-cron chaqiradi: API sog'ligi + tunnel tirikligi.
# O'lgan bo'lsa qayta ishga tushiradi. (Serverda root/linger yo'q — systemd o'rniga.)
#
# MUHIM: `ssh hsm` Hestia bwrap jail'iga tushadi (--die-with-parent + alohida PID ns),
# shuning uchun jail'dan restart HOST jarayoniga yetmaydi. Deploy (update.sh) endi
# `.force-restart` flag qoldiradi; bu skript HOST-namespace'da ishlab, flag'ni ko'rib
# eski uvicorn'ni o'ldiradi va yangi kod bilan qayta ishga tushiradi.
APP=/home/hsm/apps/Telegram/vectorguard
LOG="$APP/logs/watchdog.log"
mkdir -p "$APP/logs"
ts() { date "+%F %T"; }
UV=/home/hsm/.local/bin/uv

# Alert (audit G04): root adminga Telegram DM, 30 daqiqada bir marta (stamp bilan throttle).
alert() {  # $1=key  $2=text
  local stamp="$APP/logs/.alert-$1" nowm lastm
  nowm=$(date +%s); lastm=$(cat "$stamp" 2>/dev/null || echo 0)
  if [ $((nowm - lastm)) -ge 1800 ]; then
    echo "$nowm" > "$stamp"
    ( cd "$APP" && "$UV" run python deploy/alert.py "$2" >/dev/null 2>&1 & )
  fi
}

# --- HEARTBEAT (host-cron tirikligini tasdiqlash uchun) ---
echo "$(ts) tick" >> "$APP/logs/wd-heartbeat.log"
[ -f "$APP/logs/wd-heartbeat.log" ] && [ "$(stat -c %s "$APP/logs/wd-heartbeat.log")" -gt 200000 ] && tail -c 50000 "$APP/logs/wd-heartbeat.log" > "$APP/logs/wd-heartbeat.log.tmp" && mv "$APP/logs/wd-heartbeat.log.tmp" "$APP/logs/wd-heartbeat.log"

# --- FORCE RESTART (deploy signali; host-namespace'da pkill ishlaydi) ---
if [ -f "$APP/deploy/.force-restart" ]; then
  echo "$(ts) FORCE restart (flag) -> yangi kod yuklanadi" >> "$LOG"
  rm -f "$APP/deploy/.force-restart"
  pkill -f "uvicorn vectorguard.api.app:create_app" 2>/dev/null
  sleep 2
  setsid nohup "$APP/deploy/run_api.sh" >/dev/null 2>&1 &
  exit 0
fi

# --- API ---
if ! curl -sf -m 8 http://127.0.0.1:8001/health -o /dev/null; then
  echo "$(ts) API health FAIL -> restart" >> "$LOG"
  pkill -f "uvicorn vectorguard.api.app:create_app" 2>/dev/null
  sleep 2
  setsid nohup "$APP/deploy/run_api.sh" >/dev/null 2>&1 &
  alert api "API /health javob bermadi -> qayta ishga tushirildi"
fi

# --- TUNNEL ---
if ! pgrep -f "cloudflared tunnel --config /home/hsm/.cloudflared/vectorguard.yml" >/dev/null; then
  echo "$(ts) TUNNEL o'lik -> restart" >> "$LOG"
  setsid nohup "$APP/deploy/run_tunnel.sh" >/dev/null 2>&1 &
  alert tunnel "Cloudflare tunnel o'chgan -> qayta ishga tushirildi"
fi

# --- DAILY BACKUP (audit E06) — kuniga bir marta SQLite zaxira ---
STAMP="$APP/logs/.last-backup-date"
TODAY="$(date +%F)"
if [ "$(cat "$STAMP" 2>/dev/null)" != "$TODAY" ]; then
  if bash "$APP/deploy/backup.sh" >> "$APP/logs/backup.log" 2>&1; then
    echo "$TODAY" > "$STAMP"
    echo "$(ts) backup OK" >> "$LOG"
  else
    echo "$(ts) backup FAIL (rc=$?)" >> "$LOG"
  fi
fi

# Log fayl kattalashib ketmasin (1 MB dan oshsa kesamiz)
for f in "$LOG" "$APP/logs/api.log" "$APP/logs/tunnel.log"; do
  [ -f "$f" ] && [ "$(stat -c %s "$f")" -gt 1048576 ] && tail -c 200000 "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
exit 0
