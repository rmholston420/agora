#!/usr/bin/env bash
# T0.2: Stop Agora development dependencies. Preserves volumes (data) unless
# the operator passes --destroy (destructive teardown, spec §20.4).
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env.local ]]; then set -a; . ./.env.local; set +a; fi

if command -v podman-compose >/dev/null 2>&1; then
  PC="podman-compose"
else
  PC="podman compose"
fi
if [[ "${AGORA_SEARCH_PROVIDER:-fake}" == "searxng" ]]; then
  COMPOSE="$PC -f deploy/compose.yaml -f deploy/compose.searxng.yaml"
else
  COMPOSE="$PC -f deploy/compose.yaml"
fi

if [[ "${1:-}" == "--destroy" ]]; then
  echo "destructive teardown: removing containers AND volumes"
  $COMPOSE down -v
else
  echo "stopping containers (volumes preserved)"
  $COMPOSE stop
fi
