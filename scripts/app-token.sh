#!/usr/bin/env bash
# T8.2: generate the packaged-app secrets into the ignored .env.local (once).
#
# §20.1: "packaged deployment uses generated secrets." The two values the
# compose.app.yaml requires:
#   AGORA_APP_OPERATOR_TOKEN — the prod operator token (>= 32 bytes, §16.1)
#   AGORA_APP_PG_PASSWORD    — the packaged Postgres credential
# Both are 256-bit URL-safe tokens written 0600; existing values are preserved.
set -euo pipefail
cd "$(dirname "$0")/.."

gen() { python3 -c 'import secrets; print(secrets.token_urlsafe(32))'; }

touch .env.local
chmod 600 .env.local

for name in AGORA_APP_OPERATOR_TOKEN AGORA_APP_PG_PASSWORD; do
  if grep -q "^${name}=" .env.local 2>/dev/null; then
    echo "kept: ${name} (already present)"
  else
    tmp=$(mktemp)
    chmod 600 "$tmp"
    { cat .env.local; echo "${name}=$(gen)"; } > "$tmp"
    mv "$tmp" .env.local
    chmod 600 .env.local
    echo "generated: ${name}"
  fi
done
