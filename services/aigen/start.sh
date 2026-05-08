#!/usr/bin/env bash
# Start the aigen measurement service on port 80.
# Run once: sudo setcap 'cap_net_bind_service=+ep' "$(command -v python3)"
# Or run as root, or change PORT to e.g. 8080 and proxy with nginx.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SCRIPT_DIR/.venv"

# Create virtualenv on first run
if [[ ! -d "$VENV" ]]; then
    echo "[aigen] Creating virtualenv …"
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet --upgrade pip
    "$VENV/bin/pip" install --quiet -r "$SCRIPT_DIR/requirements.txt"
fi

HOST="${AIGEN_HOST:-0.0.0.0}"
PORT="${AIGEN_PORT:-80}"

echo "[aigen] Starting measurement service on ${HOST}:${PORT} …"
cd "$SCRIPT_DIR"
exec "$VENV/bin/python" main.py
