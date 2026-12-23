#!/usr/bin/env bash
# EXP REQ 02 — burn driver (2026-12-23). 10 frozen motions x 3 arms
# (default / independent_briefs / single_agent), motion-major.
#
# Gates (fail-closed):
#   1. ops/research/preflight.py GREEN (PVID + host.docker.internal:8090).
#   2. :8092 Bolt (judge lane) healthy.
#   3. Staged briefs: sha256 (stripped basis) matches briefs-manifest.json;
#      each "Additional consideration" fact appears in exactly one brief.
# Briefs go to the auditor seat ONLY (enum_role "auditor"); single_agent
# has no auditor seat and receives no brief. Ceilings (recorded, smoke-
# identical): 600s wall / 12 activations / 5M tokens. DETACHED=1.
set -u
cd "$(dirname "$0")/../../.."   # repo root (ops/research/exp-req-02 -> up 3)

RUN_ID="${EXP_REQ_02_RUN_ID:-20261223-burn1}"
RUN_DIR="ops/research/exp-req-02/runs/$RUN_ID"
LOG="$RUN_DIR/burn-log.md"
PVID="${AGORA_DEBATE_PROFILE_VERSION_ID:-01a29721-bf95-76a8-8029-20747be084c0}"
MOTIONS="01 03 04 05 06 07 08 13 14 15"
ARMS="default independent_briefs single_agent"
mkdir -p "$RUN_DIR/briefs"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S %Z')" "$*" | tee -a "$LOG"; }

log "=== EXP REQ 02 burn $RUN_ID ==="
log "pvid=$PVID judge=Bolt (:8092) seat=mu_d (:8090) ceilings=600s/12act/5Mtok detached=1 seat_enforce=1"

# --- gate 1: pre-flight -------------------------------------------------
python3 ops/research/preflight.py --pvid "$PVID" --worker-url http://host.docker.internal:8090/v1 \
  >>"$LOG" 2>&1 || { log "PRE-FLIGHT FAILED — abort"; exit 1; }
log "pre-flight GREEN"

# --- gate 2: judge lane --------------------------------------------------
curl -fsS -m 5 http://127.0.0.1:8092/health >/dev/null || { log ":8092 Bolt unhealthy — abort"; exit 1; }
log ":8092 Bolt healthy"

# --- gate 3: stage + verify briefs --------------------------------------
python3 - "$RUN_DIR" <<'PY' >>"$LOG" 2>&1 || { log "BRIEF VERIFICATION FAILED — abort"; exit 1; }
import hashlib, json, pathlib, sys
run = pathlib.Path(sys.argv[1])
src = pathlib.Path("ops/research/exp-req-02/briefs")
manifest = json.load(open("ops/research/exp-req-02/briefs-manifest.json"))
entries = {e["motion"]: e for e in manifest["briefs"]}
facts = {}
for motion, e in entries.items():
    text = (src / e["file"].split("/")[-1]).read_text().strip()
    h = hashlib.sha256(text.encode()).hexdigest()
    assert h == e["sha256"], f"hash mismatch {motion}: {h} != {e['sha256']}"
    assert len(text) == e["chars"], f"char mismatch {motion}"
    (run / "briefs" / e["file"].split("/")[-1]).write_text(text + "\n")
    f = next(l.split(": ", 1)[1] for l in text.splitlines() if l.startswith("Additional consideration: "))
    facts[motion] = f
    print(f"brief {motion}: sha256 ok chars={len(text)}")
for motion, f in facts.items():
    hits = [m for m, other in facts.items() if f in other]
    assert hits == [motion], f"fact for {motion} appears in {hits}"
print("F uniqueness: each fact in exactly one brief — OK")
PY
log "briefs staged + verified"

# --- burn ----------------------------------------------------------------
for motion in $MOTIONS; do
  for arm in $ARMS; do
    cell="$motion-$arm"
    brief_env=()
    if [ "$arm" != "single_agent" ]; then
      brief_env=(AGORA_DEBATE_AUDITOR_BRIEF_FILE="ops/research/exp-req-02/runs/$RUN_ID/briefs/$motion.md")
    fi
    log "--- cell $cell (motion $motion, arm $arm) ---"
    env AGORA_DEBATE_PROFILE_VERSION_ID="$PVID" \
        AGORA_DEBATE_SEAT_ENFORCE=1 \
        AGORA_DEBATE_ARM="$arm" \
        AGORA_DEBATE_SESSION_WALL_S=600 \
        AGORA_DEBATE_SESSION_ACTIVATIONS=12 \
        AGORA_DEBATE_DETACHED=1 \
        AGORA_DEBATE_OUT="/tmp/debate-$cell" \
        AGORA_DEBATE_HOST_OUT="ops/research/exp-req-02/runs/$RUN_ID/$cell" \
        "${brief_env[@]}" \
        bash ops/research/launch_debate.sh "$motion" "ops/research/motions/$motion.md" \
        >>"$RUN_DIR/$cell.log" 2>&1
    rc=$?
    log "cell $cell rc=$rc out=$RUN_DIR/$cell"
  done
done
log "=== burn $RUN_ID complete ==="
