#!/usr/bin/env bash
# Deploy from a workstation: copy this checkout to a server over SSH and (re)build it there.
#   deploy/deploy.sh <ssh-host> [remote-dir]        remote-dir defaults to "modelshop"
# The server needs Docker with the compose plugin. .env and the projects folder on the
# server are never touched by the sync; the first run creates .env through init.sh.
# Extra compose files: COMPOSE_FILES="-f compose.yaml -f compose.caddy.yaml" deploy/deploy.sh ...
set -euo pipefail

HOST="${1:?usage: deploy/deploy.sh <ssh-host> [remote-dir]}"
DIR="${2:-modelshop}"
COMPOSE_FILES="${COMPOSE_FILES:-}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

ssh "$HOST" "mkdir -p '$DIR'"
rsync -az --delete \
  --exclude .git --exclude .venv --exclude __pycache__ --exclude node_modules \
  --exclude 'web/dist' --exclude .DS_Store --exclude /.env --exclude /projects \
  "$REPO/" "$HOST:$DIR/"

ssh "$HOST" "DIR='$DIR' COMPOSE_FILES='$COMPOSE_FILES' bash -s" <<'REMOTE'
set -euo pipefail
cd "$DIR"
[ -f .env ] || ./init.sh
docker compose $COMPOSE_FILES up -d --build --remove-orphans
port="$(grep '^MODELSHOP_PORT=' .env | cut -d= -f2-)"
for i in $(seq 1 30); do
  if docker compose $COMPOSE_FILES exec -T app python -c \
      "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8090/api/health', timeout=3).read().decode())" 2>/dev/null; then
    echo "modelshop is up on port ${port:-8090}"; exit 0
  fi
  sleep 2
done
echo "modelshop did not become healthy"; docker compose $COMPOSE_FILES ps; exit 1
REMOTE
