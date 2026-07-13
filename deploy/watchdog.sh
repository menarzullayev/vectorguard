#!/usr/bin/env bash
# Har 3 daqiqada cron chaqiradi: API sog'ligi + tunnel tirikligi.
# O'lgan bo'lsa qayta ishga tushiradi. (Serverda root/linger yo'q — systemd o'rniga.)
APP=/home/hsm/apps/Telegram/vectorguard
LOG="$APP/logs/watchdog.log"
mkdir -p "$APP/logs"
ts() { date "+%F %T"; }

# --- API ---
if ! curl -sf -m 8 http://127.0.0.1:8001/health -o /dev/null; then
  echo "$(ts) API health FAIL -> restart" >> "$LOG"
  pkill -f "uvicorn vectorguard.api.app:create_app" 2>/dev/null
  sleep 2
  setsid nohup "$APP/deploy/run_api.sh" >/dev/null 2>&1 &
fi

# --- TUNNEL ---
if ! pgrep -f "cloudflared tunnel --config /home/hsm/.cloudflared/vectorguard.yml" >/dev/null; then
  echo "$(ts) TUNNEL o'lik -> restart" >> "$LOG"
  setsid nohup "$APP/deploy/run_tunnel.sh" >/dev/null 2>&1 &
fi

# Log fayl kattalashib ketmasin (1 MB dan oshsa kesamiz)
for f in "$LOG" "$APP/logs/api.log" "$APP/logs/tunnel.log"; do
  [ -f "$f" ] && [ "$(stat -c %s "$f")" -gt 1048576 ] && tail -c 200000 "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
exit 0
