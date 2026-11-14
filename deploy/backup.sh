#!/usr/bin/env bash
# VectorGuard SQLite zaxira (audit E06). Online `.backup` API (jonli WAL bilan xavfsiz)
# + integrity_check + gzip + rotatsiya. Jail'da cron yo'q — watchdog.sh kuniga bir chaqiradi.
#
# Qo'lda:  deploy/backup.sh [KEEP]      (KEEP = saqlanadigan nusxa soni, default 14)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
KEEP="${1:-14}"

# DATABASE_URL dan SQLite fayl yo'lini ajratamiz (yo'q bo'lsa default vectorguard.db)
DB_URL="$(grep -E '^DATABASE_URL=' .env 2>/dev/null | head -1 | cut -d= -f2- || true)"
[ -z "$DB_URL" ] && DB_URL="sqlite+aiosqlite:///./vectorguard.db"
case "$DB_URL" in
  sqlite*) DBFILE="$(printf '%s' "$DB_URL" | sed -E 's#^sqlite(\+[a-z]+)?:///##')" ;;
  *) echo "backup: DATABASE_URL SQLite emas ($DB_URL) — bu skript faqat SQLite uchun" >&2; exit 2 ;;
esac
DBFILE="${DBFILE#./}"
[ -f "$DBFILE" ] || { echo "backup: DB fayl topilmadi: $ROOT/$DBFILE" >&2; exit 3; }

DEST="$ROOT/backups"
mkdir -p "$DEST"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="$DEST/vectorguard-$TS.db"

python3 - "$DBFILE" "$OUT" <<'PY'
import sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
# src ni rw ochamiz (timeout bilan) — WAL'dagi commit qilingan ma'lumot ham ko'rinadi
s = sqlite3.connect(src, timeout=30)
d = sqlite3.connect(dst)
with d:
    s.backup(d)  # online backup — jonli yozuvchi bilan xavfsiz (sahifama-sahifa)
s.close()
chk = d.execute("PRAGMA integrity_check").fetchone()[0]
d.close()
print("integrity:", chk)
if chk != "ok":
    sys.exit(f"integrity_check FAILED: {chk}")
PY

gzip -f "$OUT"
echo "backup: $OUT.gz ($(du -h "$OUT.gz" | cut -f1))"

# Rotatsiya: faqat oxirgi KEEP nusxa qoladi
ls -1t "$DEST"/vectorguard-*.db.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r f; do
  rm -f "$f" && echo "rotated out: $(basename "$f")"
done
