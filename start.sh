#!/usr/bin/env bash
# One command to run Storey locally: ./start.sh, then open http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Storey needs $1. $2"; exit 1; }; }
need python3 "Install it from https://www.python.org/downloads/ (3.11 or newer)."
need npm "Install Node.js from https://nodejs.org (the LTS version)."

echo "› Setting up the analysis server (first run takes a few minutes)…"
[ -d backend/.venv ] || python3 -m venv backend/.venv
backend/.venv/bin/pip install -q --upgrade pip
backend/.venv/bin/pip install -q -r backend/requirements.txt

echo "› Building the web app…"
(cd web && { [ -d node_modules ] || npm ci --silent; } && npm run build --silent)

mkdir -p backend/data
[ -f .env ] && set -a && . ./.env && set +a   # optional: ANTHROPIC_API_KEY=... for photos and scanned drawings

echo "› Storey is running at http://localhost:8000  (press Ctrl+C to stop)"
( sleep 3; command -v open >/dev/null && open http://localhost:8000 || true ) &
cd backend && STOREY_WEB_DIST=../web/dist exec .venv/bin/uvicorn app.main:app --port 8000
