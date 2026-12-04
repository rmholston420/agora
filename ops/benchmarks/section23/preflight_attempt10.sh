#!/usr/bin/env bash
# Pre-GPU-burn 10-point pre-flight (READ-ONLY) for the r10 n=3 round.
# User directive (2026-12-03): run this as ONE script and clear every red
# before firing a >=1h GPU burn. The state-changing drain/rebuild lives in
# boundary_attempt10.sh (run inside the launcher); this gate only READS.
set -u
AGORA=/home/rmholston/dev/agora
PASS=0; FAIL=0
ok()  { echo "  [PASS] $*"; PASS=$((PASS+1)); }
red() { echo "  [FAIL] $*"; FAIL=$((FAIL+1)); }
PG()  { docker exec agora-app-postgres psql -U agora -d "$1" -tAc "$2" 2>/dev/null; }

echo "=== r10 pre-GPU-burn 10-point pre-flight $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# 1. git state — HEAD carries the pin; tracked tree clean (ignore untracked)
cd "$AGORA"
PIN="b5eadd0"
if git merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then ok "1a. pin $PIN is an ancestor of HEAD ($(git rev-parse --short HEAD))"; else red "1a. pin $PIN NOT an ancestor of HEAD"; fi
TRACKDIRTY=$(git status --porcelain | grep -v '^??' | wc -l)
[ "$TRACKDIRTY" -eq 0 ] && ok "1b. tracked tree clean (untracked output CSVs ignored)" || red "1b. tracked tree dirty ($TRACKDIRTY files) — commit before firing"

# 2. persistent-shell DB env — no leaked packaged-DB URL
# (grep -c prints the count AND exits 1 on zero matches — capture with || true,
#  NOT `|| echo 0`, or a zero count double-appends "0\n0" and breaks the test.)
LEAK=$(env | grep -cE 'AGORA_DATABASE_URL|DBOS_SYSTEM_DATABASE_URL' 2>/dev/null || true); LEAK=${LEAK:-0}
[ "$LEAK" -eq 0 ] && ok "2. no AGORA/DBOS DATABASE_URL in the persistent shell" || red "2. $LEAK DATABASE_URL var(s) leaked into the shell — unset before firing"

# 3. stray host workers — every pgrep hit must be the legit container worker
STRAY=0; N=0
for pid in $(pgrep -af 'agora[.]runtime[.]worker' | awk '{print $1}'); do
  N=$((N+1))
  cg=$(cat /proc/$pid/cgroup 2>/dev/null | head -1)
  case "$cg" in
    *docker-*) : ;;  # in a container cgroup = the legit container worker
    *) STRAY=$((STRAY+1)); red "3. pid=$pid looks HOST-side (cgroup=$cg) — a stray benchmark-DB worker";;
  esac
done
[ "$STRAY" -eq 0 ] && ok "3. $N worker pid(s) all in container cgroups (no host stray)" || red "3. $STRAY host-side stray worker(s)"

# 4. containers — worker+api healthy, searxng present (order-independent)
HAVE_API=$(docker ps --filter name=agora-app-api --format '{{.Names}}' | grep -c agora-app-api || true); HAVE_API=${HAVE_API:-0}
HAVE_SEARX=$(docker ps --filter name=agora-app-searxng --format '{{.Names}}' | grep -c agora-app-searxng || true); HAVE_SEARX=${HAVE_SEARX:-0}
if [ "${HAVE_API:-0}" -ge 1 ] && [ "${HAVE_SEARX:-0}" -ge 1 ]; then
  ok "4. api+searxng present (worker presence is 4b)"
else
  red "4. missing a container (api=$HAVE_API searxng=$HAVE_SEARX)"
fi
WHEALTH=$(docker ps --filter name=agora-app-worker --filter health=healthy --format '{{.Names}}' | wc -l)
AHEALTH=$(docker ps --filter name=agora-app-api --filter health=healthy --format '{{.Names}}' | wc -l)
[ "$WHEALTH" -ge 1 ] && ok "4b. worker healthy" || red "4b. worker NOT healthy"
[ "$AHEALTH" -ge 1 ] && ok "4c. api healthy" || red "4c. api NOT healthy"

# 5. RERUN-5 sidecar — in-worker search 200
SIDE=$(docker exec agora-app-worker curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8080/search?q=test&format=json' 2>/dev/null || echo 000)
[ "$SIDE" = "200" ] && ok "5. in-worker sidecar search HTTP 200" || red "5. sidecar HTTP $SIDE (RERUN-5 trap)"

# 6. :8090 serving
M8090=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/health 2>/dev/null || echo 000)
[ "$M8090" = "200" ] && ok "6. :8090 /health HTTP 200" || red "6. :8090 /health HTTP $M8090"

# 7. no live round state (packaged DB)
LIVE=$(PG agora "select count(*) from runs where state in ('active','awaiting_operator') and kind='forum_session'")
QUEUED=$(PG agora "select count(*) from activations where state in ('queued','running')")
[ "${LIVE:-9}" -eq 0 ] && ok "7a. 0 live forum runs" || red "7a. $LIVE live forum runs"
[ "${QUEUED:-9}" -eq 0 ] && ok "7b. 0 queued/running activations" || red "7b. $QUEUED queued/running activations"

# 8. budgets — report the day-scope spend (the boundary resets it; red only if absent)
SPENT=$(PG agora "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1")
ok "8. global_social day-scope spent=${SPENT:-?} tokens (boundary resets to 0 before the round)"

# 9. launcher lock free — the lock file does not exist until the launcher
#    creates out/r10-forum/, so its absence IS "free". Only if it exists do we
#    try a non-blocking flock in a subshell (a bare `flock -n 9` on an unopened
#    fd always fails and reads "HELD" — false positive).
LOCKFILE="$AGORA/ops/benchmarks/section23/out/r10-forum/.launch.lock"
if [ ! -e "$LOCKFILE" ]; then
  ok "9. .launch.lock absent (no round has ever started) — free"
elif ( flock -n 9 ) 9>"$LOCKFILE" 2>/dev/null; then
  ok "9. .launch.lock free (no round currently running)"
else
  red "9. .launch.lock HELD — a round may already be running"
fi

# 10. image-content dry-run — the SDX-033 markers the boundary's step 4c asserts
#     must exist in the SOURCE tree (so the rebuilt image will carry them).
#     grep -c exits 1 on zero matches — use || true + ${VAR:-0}.
M1=$(grep -c 'forum_stance_position_diversity' backend/src/agora/eval/metrics.py 2>/dev/null || true); M1=${M1:-0}
M2=$(grep -c 'forum_disagreement_rate' backend/src/agora/eval/metrics.py 2>/dev/null || true); M2=${M2:-0}
M3=$(grep -c 'sdx_dynamics_metrics' backend/src/agora/eval/collect.py 2>/dev/null || true); M3=${M3:-0}
[ "${M1:-0}" -ge 1 ] && [ "${M2:-0}" -ge 1 ] && [ "${M3:-0}" -ge 1 ] \
  && ok "10. SDX-033 markers in source (metrics diversity=$M1 disagreement=$M2, collect sdx_dynamics=$M3) — rebuilt image will carry them" \
  || red "10. SDX-033 markers MISSING in source (diversity=$M1 disagreement=$M2 sdx_dynamics=$M3) — the boundary would FAIL"

echo "=== pre-flight $([ $FAIL -eq 0 ] && echo 'ALL GREEN' || echo "$FAIL RED") ==="
[ $FAIL -eq 0 ] && echo "OK to fire: bash ops/benchmarks/section23/launch_r10_forum.sh"
exit $FAIL
