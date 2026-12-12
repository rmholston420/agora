#!/usr/bin/env bash
# ============================================================================
# A-3 injected-failure ablation — Phase B (GPU fire) PRE-FLIGHT GATE
# ============================================================================
# Encodes the 12-point pre-GPU-burn double-check (agora-development skill,
# references/pre-gpu-burn-double-check.md) for the A-3 Phase B fire, adapted:
#   - A-3 Phase B burns :8090 ONLY (33 model scenarios ≈ ~100K completion
#     tokens @ 30.9 tok/s ≈ 50-60 min). :8092 (Bolt) is NOT part of Phase B.
#   - A-3 is a standalone ops/ driver on HERMETIC scratch DB pairs
#     (agora_test_app_*/agora_test_dbos_* on :5435) — NOT a packaged-stack run.
#     So the packaged items (SearXNG sidecar, worker recreate, run-start
#     state, global_social budget) do NOT apply and are marked N/A here.
#   - The load-bearing extra gate for A-3 is the EXCLUSIVE-SLOT check (P9b):
#     :8090 is a SINGLE-SLOT server and this agent's own inference rides it.
#     If the slot is busy, the fire serializes behind it and corrupts the
#     per-completion timing the metrics depend on.
#
# READ-ONLY: this script touches NO state (no kill, no drop, no recreate).
# FAIL-CLOSED: any critical red → exit 1 (ABORT) with the offending points
# listed. The launcher must treat a non-zero exit as "do not fire".
#
# Usage:  bash preflight_phase_b.sh
#         (run from anywhere; it pins its own dirs)
# ============================================================================
set -u

REPO="/home/rmholston/dev/agora"
PIN="${A3_PIN:-HEAD}"   # expected git pin; override with A3_PIN=<sha>
FAILS=()

pass() { printf '  [PASS] %s\n' "$1"; }
red()  { printf '  [FAIL] %s\n' "$1"; FAILS+=("$1"); }
na()   { printf '  [  N/A] %s\n' "$1"; }
note() { printf '         %s\n' "$1"; }

echo "=================================================================="
echo " A-3 Phase B — pre-GPU-burn double-check (read-only, fail-closed)"
echo " $(date '+%Y-%m-%d %H:%M:%S %Z')"
echo "=================================================================="

# --- P1 git state -----------------------------------------------------------
echo "P1  git state (HEAD carries pin, tracked tree clean)"
cd "$REPO" || { echo "  [FAIL] cannot cd $REPO"; exit 1; }
git merge-base --is-ancestor "$PIN" HEAD 2>/dev/null \
  && pass "HEAD is descendant of $PIN" \
  || red "HEAD is NOT descendant of $PIN (wrong revision — measures wrong code)"
DT=$(git status --porcelain --untracked-files=no | wc -l | tr -d ' ')
[ "$DT" -eq 0 ] && pass "tracked tree clean" || red "tracked tree DIRTY ($DT files)"

# --- P2 persistent-shell DB env must be 0 ----------------------------------
echo "P2  persistent-shell DB env (must be 0)"
NE=$(env | grep -cE 'AGORA_DATABASE_URL|DBOS_SYSTEM_DATABASE_URL' || true)
[ "${NE:-0}" -eq 0 ] && pass "no leaked DB URLs in shell" \
  || red "leaked AGORA_DATABASE_URL/DBOS URL — unset before firing (attempt-6 invalidation)"

# --- P3 stray HOST workers on :5435 (READ-ONLY: classify, do not kill) -----
# A-3 drives HERMETIC scratch DB pairs on :5435. The ONLY worker that can
# interfere is one whose DB host is :5435/127.0.0.1 (a DEV/host worker that
# could claim scratch-DB activation rows). A containerized packaged worker
# (AGORA_DATABASE_URL host = postgres / :5432) CANNOT touch :5435 → benign.
echo "P3  worker on the scratch-DB host :5435 (a container worker on :5432 is benign)"
WPS=$(pgrep -af 'agora[.]runtime[.]worker' 2>/dev/null || true)
if [ -z "$WPS" ]; then
  pass "no agora.runtime.worker processes"
else
  DEV_HIT=0
  # shellcheck disable=SC2086
  echo "$WPS" | while read -r p _; do
    [ -n "${p:-}" ] || continue
    # DB host from the worker's own env (authoritative over AGORA_ENV alone)
    DBU=$(tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | grep -E '^AGORA_DATABASE_URL=' | head -1 | sed 's/^AGORA_DATABASE_URL=//')
    CG=$(cut -d: -f3 /proc/$p/cgroup 2>/dev/null | head -1)
    HOST=""
    case "$DBU" in
      *127.0.0.1:5435*|*:5435*|*localhost:5435*) HOST=":5435-DEV" ;;
      *postgres*|*:5432*)                          HOST=":5432-CONTAINER" ;;
      *)                                           HOST="<unset:$DBU>" ;;
    esac
    note "  pid=$p db=$HOST cgroup=${CG:-?}"
  done
  # Re-scan outside the subshell so the flag survives (pipe subshell can't set parent vars)
  while read -r p _; do
    [ -n "${p:-}" ] || continue
    DBU=$(tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | grep -E '^AGORA_DATABASE_URL=' | head -1 | sed 's/^AGORA_DATABASE_URL=//')
    case "$DBU" in
      *5435*|*localhost:5435*) DEV_HIT=1 ;;
    esac
  done <<< "$WPS"
  if [ "${DEV_HIT:-0}" -eq 1 ]; then
    red "a worker is pointed at the scratch-DB host :5435 — it can claim scratch activation rows; stop it before firing (identify pid above)"
  else
    pass "no worker on the :5435 scratch-DB host (container worker on :5432 cannot touch A-3's scratch pair)"
  fi
fi

# --- P4 :8090 serving -------------------------------------------------------
echo "P4  :8090 serving"
H=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8090/health 2>/dev/null || echo 000)
[ "$H" = "200" ] && pass ":8090/health = 200" || red ":8090/health = $H (not serving)"

# --- P9b EXCLUSIVE-SLOT gate (THE A-3-specific gate) ------------------------
echo "P9b :8090 EXCLUSIVE slot (single-slot server; agent inference rides it)"
EST=$(ss -tn state established '( sport = :8090 )' 2>/dev/null | tail -n +2 | wc -l | tr -d ' ')
# Allow 0. A single lingering EST is often a check-time race — warn, don't hard-fail,
# but require the operator to confirm the slot is really idle (this gate is read-only).
if [ "${EST:-0}" -eq 0 ]; then
  pass "no ESTABLISHED :8090 connections — slot idle"
elif [ "${EST:-0}" -eq 1 ]; then
  note "  1 ESTABLISHED :8090 conn — likely a check-time race (a request mid-flight)"
  note "  OPERATOR: confirm no other :8090 client is running, else the fire serializes + corrupts timing"
  red "EXCLUSIVE slot UNCONFIRMED (1 EST conn) — operator must clear before fire"
else
  red "EXCLUSIVE slot BUSY ($EST EST conns) — fire would serialize behind them; ABORT"
fi

# --- P12 GPU-lane restart-ISA tripwire (invisible until :8090 restarts) -----
echo "P12 GPU-lane restart-ISA tripwire (:8090 is the agent's model — do NOT restart)"
PIDS=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader,nounits 2>/dev/null | sort -u | tr '\n' ' ')
note "  GPU compute pids: ${PIDS:-<none>}"
# Find the :8090 listener pid
LPID=$(ss -tlnp 'sport = :8090' 2>/dev/null | grep -oP 'pid=\K[0-9]+' | head -1)
if [ -n "${LPID:-}" ]; then
  RIN=$(stat -c %i "/proc/$LPID/exe" 2>/dev/null || echo "?")
  for bd in build build-cuda build-cpu; do
    BIN="$HOME/llama.cpp/$bd/bin/llama-server"
    [ -f "$BIN" ] || continue
    DIN=$(stat -c %i "$BIN" 2>/dev/null)
    CU=$(grep -E '^GGML_CUDA:' "$HOME/llama.cpp/$bd/CMakeCache.txt" 2>/dev/null | head -1)
    note "  $bd: inode=$DIN ${CU:-?}  $([ "$RIN" = "$DIN" ] && echo '(== RUNNING pid)' || true)"
  done
  pass "tripwire surfaced (P12 (a)+(b)+(c) — running pid owns GPU ctx + ExecStart build dir GGML_CUDA) — see notes; if ExecStart build dir CMakeCache is GGML_CUDA=ON, restart is SAFE"
else
  note "  could not resolve :8090 listener pid via ss (may be fine); confirm :8090 GPU context with nvidia-smi"
fi

# --- N/A items (packaged-stack only, not A-3 Phase B) -----------------------
echo "N/A (A-3 is a standalone hermetic-DB driver, not a packaged-stack run):"
na "P4c containers (agora-app-*) — not used by A-3 Phase B"
na "P5  SearXNG sidecar — A-3 recovery-decision call is raw-HTTP :8090, no web search in-loop"
na "P7  live round state (packaged DB) — A-3 uses its own scratch DB pairs"
na "P8  global_social budget — A-3 does not go through the Agora budget gates"
na "P9  launcher lock — A-3 driver is serial by design (one scenario at a time)"
na "P10 CPU-lane ISA (:8092 Bolt) — NOT part of Phase B (Bolt is close-out only)"

# --- Scratch-DB residue from prior A-3/dry runs -----------------------------
# CRITICAL: scratch DBs live on the DEV instance at :5435 (podman agora-postgres),
# NOT the packaged :5432 (docker agora-app-postgres). Querying the wrong instance
# silently reports 0 (the attempt-N false-negative class).
echo "P13 scratch-DB residue on :5435 dev instance (leftover agora_test_* = prior incomplete run)"
SR=$(podman exec agora-postgres psql -U agora -d postgres -tA -c \
     "select count(*) from pg_database where datname like 'agora_test_%'" 2>/dev/null || echo "?")
[ "${SR:-0}" = "0" ] && pass "no leftover scratch DBs on :5435" \
  || red "leftover scratch DBs on :5435 ($SR) — prior run did not drop them; clean before firing (see probe_scratch_db.py teardown)"

# --- Verdict ----------------------------------------------------------------
echo "=================================================================="
if [ "${#FAILS[@]}" -eq 0 ]; then
  echo " VERDICT: ALL GREEN — A-3 Phase B may fire (operator GO required)."
  echo "=================================================================="
  exit 0
else
  echo " VERDICT: ABORT — ${#FAILS[@]} red point(s):"
  for f in "${FAILS[@]}"; do echo "   - $f"; done
  echo " Resolve every red, re-run this gate, then fire."
  echo "=================================================================="
  exit 1
fi
