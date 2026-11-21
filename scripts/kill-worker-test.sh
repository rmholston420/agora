#!/usr/bin/env bash
# T3.8: spec §21.4 crash-harness entry point.
#
# Runs the fault suite (pytest -m fault) — four acceptance tests (T-REC-1,
# T-REC-2, T-REC-3, control-recovery), each five consecutive SIGKILL →
# recover cycles. Every cycle spawns a REAL fake-mode worker process
# (``agora.fault_runner``), arms a crash point via the fault env, waits for
# the in-process signal, sends SIGKILL, then verifies the durable state with
# SQL/API assertions and recovers via the real restart path (DBOS startup
# recovery). Mocked exceptions are not involved (spec §21.4).
#
# Guards:
#   * Postgres must be ready on 127.0.0.1:5435 (run ./scripts/dev-up.sh first),
#     otherwise every cycle would SIGKILL a worker that never started.
#   * The real pytest exit code is propagated — no ``| tail`` pipeline that
#     would report tail's exit 0 on a failed suite.
#
# Poison-queue self-healing: the suite's session fixture purges
# dead-executor ENQUEUED/PENDING/ERROR rows from the DBOS system database
# before and after the run, so an interrupted prior run (Ctrl-C, orphaned
# debug probe) cannot wedge this one.
set -euo pipefail
cd "$(dirname "$0")/.."

[[ -f .env.local ]] && set -a && . ./.env.local && set +a

echo "==> verifying Postgres readiness (127.0.0.1:5435)"
ok=""
for i in $(seq 1 30); do
  if python3 -c "import socket; socket.create_connection(('127.0.0.1',5435),3).close()" >/dev/null 2>&1; then
    ok=1
    break
  fi
  sleep 1
done
[[ -n "$ok" ]] || {
  echo "FAIL: Postgres not reachable on 127.0.0.1:5435 — run ./scripts/dev-up.sh first"
  exit 1
}
echo "ok: Postgres ready"

echo "==> running the §21.4 fault suite (T-REC-1/2/3 + control recovery, 5 cycles each)"
cd backend
set +e
uv run pytest -m fault -v
rc=$?
set -e
cd ..
if [[ $rc -ne 0 ]]; then
  echo "FAIL: fault suite exited $rc"
  exit "$rc"
fi
echo "kill-worker-test: §21.4 crash harness PASSED (4 tests x 5 SIGKILL/recover cycles)"
