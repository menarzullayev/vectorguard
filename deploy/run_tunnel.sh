#!/usr/bin/env bash
# Cloudflare tunnel: guard.bugvector.uz -> localhost:8001 (tunnel: vectorguard-srv)
set -euo pipefail
APP=/home/hsm/apps/Telegram/vectorguard
cd "$APP"
mkdir -p logs
exec /home/hsm/.local/bin/cloudflared tunnel \
     --config /home/hsm/.cloudflared/vectorguard.yml \
     --no-autoupdate run >> logs/tunnel.log 2>&1
