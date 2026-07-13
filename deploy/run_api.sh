#!/usr/bin/env bash
# VectorGuard API (FastAPI webhook) — server (hsm.sammu.uz).
set -euo pipefail
APP=/home/hsm/apps/Telegram/vectorguard
cd "$APP"
mkdir -p logs
exec .venv/bin/uvicorn vectorguard.api.app:create_app --factory \
     --host 127.0.0.1 --port 8001 >> logs/api.log 2>&1
