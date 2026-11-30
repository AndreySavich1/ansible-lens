#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "==> Backend"
if [[ ! -d backend/.venv ]]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -e "backend/[dev]"
fi

export ANSIBLE_INFRA_PATH="${ANSIBLE_INFRA_PATH:-$ROOT/backend/tests/fixtures/ansible-infra}"
echo "    ANSIBLE_INFRA_PATH=$ANSIBLE_INFRA_PATH"

backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-exclude 'data/*' --reload-exclude '**/.git/*' &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "==> Frontend"
if [[ ! -d node_modules ]]; then
  npm install
fi

echo ""
echo "API  http://127.0.0.1:8000/docs"
echo "UI   http://localhost:4242/"
echo ""

npm run dev
