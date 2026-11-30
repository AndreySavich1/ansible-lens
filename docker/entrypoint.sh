#!/bin/bash
set -e

mkdir -p "$(dirname "${DATABASE_PATH:-/data/ansible-lens.db}")" "${REPOS_ROOT:-/data/repos}"
if [[ -f /run/lens_host_key ]]; then
  cp /run/lens_host_key /tmp/lens_ssh_key
  chmod 600 /tmp/lens_ssh_key
  export ANSIBLE_PRIVATE_KEY_FILE=/tmp/lens_ssh_key
  export LENS_SSH_KEY_FILE=/tmp/lens_ssh_key
  export LENS_SSH_RUNTIME_KEY=/tmp/lens_ssh_key
fi

cd /app/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!

cd /app
export HOST=127.0.0.1
export PORT=3000
node .output/server/index.mjs &
WEB_PID=$!

nginx -c /app/docker/nginx.conf -g 'daemon off;' &
NGINX_PID=$!

trap 'kill "$API_PID" "$WEB_PID" "$NGINX_PID" 2>/dev/null' INT TERM
wait -n "$API_PID" "$WEB_PID" "$NGINX_PID"
exit $?
