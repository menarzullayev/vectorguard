#!/usr/bin/env bash
# Restore-from-zero drill (audit F19): oxirgi zaxirani vaqtincha joyga tiklab,
# integrity_check + jadval sanog'ini tekshiradi. Jonli DB'ga TEGINMAYDI.
#
# Qo'lda:  deploy/restore_drill.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

LATEST="$(ls -1t "$ROOT"/backups/vectorguard-*.db.gz 2>/dev/null | head -1 || true)"
[ -n "$LATEST" ] || { echo "restore-drill: zaxira topilmadi — avval deploy/backup.sh ishlating" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
gunzip -c "$LATEST" > "$TMP/restored.db"

python3 - "$TMP/restored.db" <<'PY'
import sqlite3, sys
db = sys.argv[1]
c = sqlite3.connect(db)
chk = c.execute("PRAGMA integrity_check").fetchone()[0]
print("integrity:", chk)
if chk != "ok":
    sys.exit(f"integrity_check FAILED: {chk}")
tables = [r[0] for r in c.execute(
    "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("tables:", len(tables))
if "groups" in tables:
    print("groups rows:", c.execute("SELECT count(*) FROM groups").fetchone()[0])
c.close()
PY

echo "restore-drill: OK <- $(basename "$LATEST")"
