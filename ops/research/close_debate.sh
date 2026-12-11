#!/usr/bin/env bash
# close_debate.sh — one-command Agora research-debate close (proposal 1).
#
# Collapses the ~15 per-motion close tool calls (artifact copy, wall/state,
# tokens, driver telemetry, seat map, CLI cross-check, G5 scan) into ONE
# command. It does NOT write the adjudication, run Bolt, update the index,
# archive the room, or commit — those stay manual because the synthesis must
# be read and adjudicated in between. It emits a pre-filled metrics header
# (markdown, paste-ready) plus the full telemetry + G5 report to stdout and
# writes <id>-close-report.txt next to the copied artifacts.
#
# Usage:
#   bash ops/research/close_debate.sh <motion_id> <run_id> <room_id>
#   bash ops/research/close_debate.sh 08 01a26104-f308-7770-8203-9bf54b113ec3 01a26104-f0e6-720f-865c-584f702ef249
#
# DB access: the packaged agora-app-postgres container, PGUSER=agora.
# (NOT -U; the role is 'agora'. psql -tA is pipe-delimited; use -F$'\t' for TSV.)

set -uo pipefail

ID="${1:-}"
RUN="${2:-}"
ROOM="${3:-}"

if [ -z "$ID" ]; then
  echo "usage: close_debate.sh <motion_id> <run_id> <room_id>" >&2
  exit 2
fi

# If run/room not given, derive from the room title 'debate <id> <stamp>'.
if [ -z "$ROOM" ]; then
  ROOM=$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
    -c "SELECT id FROM rooms WHERE title LIKE 'debate ${ID} %' ORDER BY created_at DESC LIMIT 1;" 2>/dev/null | tr -d '[:space:]')
fi
if [ -z "$RUN" ]; then
  RUN=$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
    -c "SELECT id FROM runs WHERE room_id='$ROOM' ORDER BY id DESC LIMIT 1;" 2>/dev/null | tr -d '[:space:]')
fi
if [ -z "$ROOM" ] || [ -z "$RUN" ]; then
  echo "ERROR: could not resolve run/room for motion $ID" >&2
  exit 3
fi

cd "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
ADJ="ops/research/adjudications/debate-${ID}"
mkdir -p "$ADJ"

# 1. Copy artifacts out of the API container (teardown is `rm -f`, so do this
#    BEFORE the driver is gone).
docker cp agora-app-api:/tmp/debate-${ID}/. "$ADJ/" 2>/dev/null
echo "== artifacts copied to $ADJ =="
ls "$ADJ" 2>/dev/null

# NOTE: `psql -tA` is PIPE-delimited (not tab) — split fields on '|'.
# 2+3. Wall/state/tokens — PREFER the driver's authoritative <id>-metrics.json
#      (written at teardown from the same run; a-1 = 48.3 min / 52 calls /
#      1,765,942 tok). Fall back to the DB join only for pre-bundle runs. This
#      keeps the hand-maintained logical_key join off the hot path (it was the
#      most error-prone manual query in the close — the trailing '%' wildcard
#      is required or it silently returns 0 rows).
BUNDLE="$ADJ/${ID}-metrics.json"
read -r RSTATE RWALL NCALLS PROMPT COMP TOTAL BUNDLE_SRC <<<"$(python3 - "$BUNDLE" <<'PY' 2>/dev/null
import json, sys
try:
    m = json.load(open(sys.argv[1]))
    mc = m["model_calls"]
    print(m.get("final_state", "?"), m.get("wall_seconds", 0), mc["count"],
          mc["prompt_tokens"], mc["completion_tokens"], mc["total_tokens"], "bundle")
except Exception:
    print("MISSING")
PY
)"
if [ "${BUNDLE_SRC:-}" = "bundle" ] && [ "${RSTATE:-MISSING}" != "MISSING" ]; then
  WALLMIN=$(awk "BEGIN{printf \"%.1f\", ${RWALL:-0}/60}")
  TOTM=$(awk "BEGIN{printf \"~%.2fM\", ${TOTAL:-0}/1000000}")
  SRC="(driver metrics bundle — authoritative)"
else
  # Fallback: the DB join (pre-bundle runs).
  read -r RSTATE RWALL <<<"$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
    -c "SELECT state, wall_elapsed_seconds FROM runs WHERE id='$RUN';" 2>/dev/null | tr '|' ' ')"
  read -r NCALLS PROMPT COMP <<<"$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
    -c "SELECT count(*), coalesce(sum((mc.usage->>'prompt_tokens')::int),0), coalesce(sum((mc.usage->>'completion_tokens')::int),0)
         FROM model_calls mc WHERE EXISTS (SELECT 1 FROM activations a
          WHERE a.run_id='$RUN' AND mc.logical_key LIKE 'act:'||a.id::text||':%');" 2>/dev/null | tr '|' ' ')"
  TOTAL=$(( ${PROMPT:-0} + ${COMP:-0} ))
  WALLMIN=$(awk "BEGIN{printf \"%.1f\", ${RWALL:-0}/60}")
  TOTM=$(awk "BEGIN{printf \"~%.2fM\", ${TOTAL}/1000000}")
  SRC="(DB fallback — no metrics bundle)"
fi

# 4. Driver seat telemetry (from the copied state.json — the driver's OWN record).
DRV=$(python3 - "$ADJ/${ID}-state.json" <<'PY' 2>/dev/null
import json,sys
try:
    d=json.load(open(sys.argv[1]))
except Exception as e:
    print("n/a (state.json unreadable: %s)"%e); sys.exit()
t=d.get('seat_telemetry') or d.get('telemetry') or {}
print(f"n={t.get('n')} {json.dumps(t.get('counts',{}))} in_seat_rate={t.get('in_seat_rate')} crosstalk_rate={t.get('crosstalk_rate')} drift_rate={t.get('drift_rate')}")
PY
)

# 5. Seat map (agent_id=seat) → build the CLI --assign string.
SEATMAP=$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
  -c "SELECT agent_id||'='||COALESCE(seat,'') FROM room_members WHERE room_id='$ROOM' ORDER BY created_at;" 2>/dev/null)
ASSIGN=$(echo "$SEATMAP" | grep '=' | paste -sd,)

# 6. CLI cross-check (must agree with the driver).
ROWS="/tmp/rows-${ID}.tsv"
docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA -F$'\t' \
  -c "SELECT author, replace(replace(body,chr(10),' '),chr(9),' ') FROM posts WHERE room_id='$ROOM' AND body LIKE '%SEAT: %' ORDER BY created_at,id;" 2>/dev/null > "$ROWS"
CLI=$(python3 ops/research/seat_telemetry.py --rows "$ROWS" --assign "$ASSIGN" 2>/dev/null | grep -E '"n"|_rate|in_seat":|crosstalk":|drift":|other":')

# 7. G5 scan: citations + self-corrections in the transcript.
TR="$ADJ/${ID}-transcript.md"
CITES=$(grep -oE 'arXiv:[0-9]{4}\.[0-9]+|doi:[0-9]+|10\.[0-9]+/[a-zA-Z0-9]+' "$TR" 2>/dev/null | sort -u | paste -sd', ')
# G5 venue pass (post-41/41 lesson): the arXiv/DOI grep above MISSES named-venue
# citations — "ICML 2024, PMLR 235" (a-1) and "Mathes, JIABS 48" (b-4) — that
# still need live verification. A venue citation is expected and legitimate, so
# this is a MANUAL-CONFIRM listing (surface the markers), not a gate trip.
VENUES=$(grep -oiE '(ICML|NeurIPS|ICLR|IJCAI|AAAI|EMNLP|ACL|CVPR|KDD|SIGKDD|SIGMOD|OSDI|SOSP|USENIX|PLDI|POPL|ICSE|FSE|CHI)[[:space:]]*[0-9]{4}|PMLR[[:space:]]+[0-9]+|[Vv]ol\.?[[:space:]]+[0-9]+|[Vv]olume[[:space:]]+[0-9]+' "$TR" 2>/dev/null | sort -u | paste -sd', ')
VENUELINES=$(grep -ciE '(ICML|NeurIPS|ICLR|IJCAI|AAAI|EMNLP|ACL|CVPR|KDD|SIGKDD|SIGMOD|OSDI|SOSP|USENIX|PLDI|POPL|ICSE|FSE|CHI)[[:space:]]*[0-9]{4}|PMLR[[:space:]]+[0-9]+|[Vv]ol\.?[[:space:]]+[0-9]+|[Vv]olume[[:space:]]+[0-9]+' "$TR" 2>/dev/null)
RETRACT=$(grep -niE 'unverif|retract|fabricat|no such|cannot confirm' "$TR" 2>/dev/null | wc -l)

# 8. Guard #8 count (pre-archive).
GUARD=$(docker exec -e PGUSER=agora agora-app-postgres psql -d agora -tA \
  -c "SELECT count(*) FROM rooms WHERE mode IN ('open_forum','hybrid') AND archived_at IS NULL;" 2>/dev/null | tr -d '[:space:]')

# Emit the report.
REPORT="$ADJ/${ID}-close-report.txt"
{
  echo "### pre-filled metrics header (paste into ${ID}-adjudication.md) ###"
  echo
  echo '| | |'
  echo '|---|---|'
  echo "| Wall | ${RWALL:-?} s ≈ **${WALLMIN} min** |"
  echo "| Posts | $(wc -l < "$ROWS" 2>/dev/null | tr -d '[:space:]') raw 'SEAT:' rows (build_report n below is authoritative — agent-authors only) |"
  echo "| Model calls | ${NCALLS:-?} ${SRC:-} |"
  echo "| Tokens | ${PROMPT:-?} prompt + ${COMP:-?} completion = **${TOTM}** ${SRC:-} |"
  echo
  echo "### driver telemetry ###  ${DRV}"
  echo
  echo "### CLI cross-check (MUST match driver) ###"
  echo "$CLI"
  echo
  echo "### seat map (agent_id=seat) ###"
  echo "$SEATMAP"
  echo
  echo "### G5 ###"
  echo "unique citations: ${CITES:-none}"
  echo "venue citations (MANUAL-CONFIRM — not in the arXiv/DOI gate): ${VENUES:-none} (${VENUELINES:-0} line(s))"
  echo "self-correction / unverif / retract markers: ${RETRACT}"
  echo
  echo "### guard #8 (pre-archive) ###  ${GUARD}"
  echo
  echo "### run/room ###  run=$RUN room=$ROOM state=$RSTATE"
} | tee "$REPORT"

echo
echo "== close report written to $REPORT =="
echo "NEXT: read synthesis (tail of $TR), write ${ID}-adjudication.md,"
echo "      run Bolt, append Bolt via bolt_calibration.py, update index,"
echo "      (room auto-archived by the driver at teardown; if not, manual: UPDATE rooms SET archived_at=now() WHERE id='$ROOM'), commit."
