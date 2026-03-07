#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ ! -f .env && -f .env.example ]]; then
  cp .env.example .env
fi

echo "[virtual-factory] Syncing Python environment with uv..."
uv sync

echo "[virtual-factory] Starting MongoDB and Mosquitto dependencies..."
docker compose up -d mongodb mongodb-rs-init mosquitto

echo "[virtual-factory] Starting simulator service on http://localhost:${PORT:-5050}"
exec env PYTHONPATH="$SCRIPT_DIR/src" uv run uvicorn main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-5050}"
