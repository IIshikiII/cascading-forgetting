#!/usr/bin/env bash
# The first run installs dependencies and builds the web app.
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in
  ""|--replay) export DEMO_MODE=replay; deps=requirements.txt ;;
  --live) export DEMO_MODE=live; deps=requirements-live.txt ;;
  *) echo "Usage: ./start.sh [--replay | --live]" >&2; exit 2 ;;
esac

# Reinstall only on a missing environment or dependency change.
fingerprint="$(cat requirements.txt "$deps" | cksum)"
if [[ ! -x .venv/bin/python || "$(cat .venv/.installed-$DEMO_MODE 2>/dev/null || true)" != "$fingerprint" ]]; then
  if command -v uv >/dev/null; then
    [[ -x .venv/bin/python ]] || uv venv --python ">=3.11" .venv
    uv pip install --python .venv/bin/python -r "$deps"
  else
    [[ -x .venv/bin/python ]] || python3 -m venv .venv
    .venv/bin/python -m pip install -r "$deps"
  fi
  echo "$fingerprint" > .venv/.installed-$DEMO_MODE
fi
(
  cd frontend
  if [[ ! -d node_modules || package-lock.json -nt node_modules/.package-lock.json ]]; then
    npm ci --no-audit --no-fund
  fi
  if [[ ! -f dist/index.html || -n "$(find src *.json *.ts *.html *.svg -newer dist/index.html -print -quit 2>/dev/null)" ]]; then
    npm run build
  fi
)

echo "Starting $DEMO_MODE mode at http://127.0.0.1:${PORT:-8000}"
exec .venv/bin/python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port "${PORT:-8000}"
