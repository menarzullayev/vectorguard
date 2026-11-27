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
# SUPERVISORD-ENSURE (2026-11-19): _sup_boot.php no longer works (PHP proc_open disabled); host cron restarts supervisord
SUPCONF=/home/hsm/.config/supervisor/supervisord.conf
if ! /home/hsm/.local/bin/supervisorctl -c "$SUPCONF" pid >/dev/null 2>&1; then
  (
    flock -n 200 || exit 0
    echo "$(ts) supervisord down -> restart" >> "$LOG"
    rm -f /home/hsm/.local/run/supervisor.sock /home/hsm/.local/run/supervisord.pid 2>/dev/null
    if ! pgrep -u hsm -x postgres >/dev/null 2>&1; then
      rm -f /home/hsm/.local/pgsql/data/postmaster.pid /home/hsm/.local/pgsql/run/.s.PGSQL.5992* 2>/dev/null
    fi
    setsid /home/hsm/.local/bin/supervisord -c "$SUPCONF" </dev/null >/dev/null 2>&1
  ) 200>/home/hsm/.local/run/sup-launch.lock
  alert supervisord "supervisord was down -> restarted by watchdog"
fi
# --- FORCE TUNNEL RESTART (ingress config o'zgarganda; jail'dan pkill host'ga yetmaydi) ---
if [ -f "$APP/deploy/.force-restart-tunnel" ]; then
  echo "$(ts) FORCE tunnel restart (flag) -> yangi ingress config" >> "$LOG"
  rm -f "$APP/deploy/.force-restart-tunnel"
  pkill -f "cloudflared tunnel --config /home/hsm/.cloudflared/vectorguard.yml" 2>/dev/null
  sleep 2
  setsid nohup "$APP/deploy/run_tunnel.sh" >/dev/null 2>&1 &
fi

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

# Log fayl kattalashib ketmasin (1 MB dan oshsa kesamiz). JOYIDA qisqartiriladi (copy-truncate):
# `mv tmp f` inode'ni almashtirardi — uvicorn/cloudflared (>> O_APPEND) o'chirilgan eski faylga
# yozishda davom etib, log yo'qolardi va disk ko'rinmasdan to'lardi.
for f in "$LOG" "$APP/logs/api.log" "$APP/logs/tunnel.log"; do
  if [ -f "$f" ] && [ "$(stat -c %s "$f")" -gt 1048576 ]; then
    tail -c 200000 "$f" > "$f.tmp" && cat "$f.tmp" > "$f" && rm -f "$f.tmp"
  fi
done
exit 0
