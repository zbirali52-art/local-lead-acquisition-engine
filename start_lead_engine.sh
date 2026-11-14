#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

# Port collision guard
for p in 8787; do
  if ss -ltn 2>/dev/null | grep -q ":${p} "; then
    echo "❌ Port $p is already in use. Free it first."
    exit 1
  fi
done

# Python venv
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

# Ensure data dir
mkdir -p data logs backups

echo "🚀 Convertix Lead Engine starting on http://127.0.0.1:8787"
exec /usr/bin/python3.14 -m uvicorn server:app --host 127.0.0.1 --port 8787