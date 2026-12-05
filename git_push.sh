#!/usr/bin/env bash
# Helper de push/pull seguro: carga el token desde .env y lo usa SOLO en la URL
# efimera del comando (nunca queda en .git/config ni en el historial).
# Uso: ./git_push.sh [push|pull]
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
    echo "ERROR: falta .env (crea uno con GITHUB_TOKEN=...)" >&2
    exit 1
fi
set -a; source .env; set +a

ACTION="${1:-push}"
BRANCH="main"
URL_AUTH="https://x-access-token:${GITHUB_TOKEN}@github.com/0xstylus-wq/quantus-hunter.git"

if [ "$ACTION" = "pull" ]; then
    git pull "$URL_AUTH" "$BRANCH"
else
    git push "$URL_AUTH" "$BRANCH"
fi

echo "OK — token usado solo en la URL efimera; .git/config queda limpio."
