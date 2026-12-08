# EXP-1 A3 canary runbook — B-5-arm-cost_baseline (fire-ready, 2026-12-08)

Operator GO required before ANY launch (>=1h GPU burn, single :8090 slot,
serial). Manifest frozen `11b373b6…` (A1+A2+A3). The canary tests the
DEPLOYED ADR-0081 mute gate under real conditions: the two ballast seats
(observer-1, observer-2) are `muted=true` at room create; the universal
scheduler gate (`scheduler._create_activation`) must never activate them.

## Launch (ONE command, background + notify)

```
cd /home/rmholston/dev/agora && AGORA_DEBATE_ARM=cost_baseline \
  AGORA_DEBATE_OUT=/tmp/debate-B-5-arm-cost_baseline \
  AGORA_DEBATE_HOST_OUT=/home/rmholston/dev/agora/ops/research/adjudications/exp1/B-5-arm-cost_baseline \
  bash ops/research/launch_debate.sh B-5 ops/research/motions/b-5.md
```

The launcher re-runs the 12-point pre-flight fail-closed (a RED aborts before
any GPU minute), `docker cp`s the A3 driver + arms fresh from the repo (so
the in-container code always matches commit `cf7c3e9`), and logs `EXP-1 arm:
cost_baseline`. Expected driver log lines proving A3 is on the wire:

- `agents created: 3 seats=['synthesizer', 'observer-1', 'observer-2'] MUTED=['observer-1', 'observer-2']`
- round-1 nudge contains `You are the sole working seat; the ballast
  observers are muted (platform-level, non-voting) and will not post.`

## Per-round status probes (every ~10 min, read-only, zero GPU)

```
DB() { docker exec agora-app-postgres psql -U agora -d agora -tAc "$1"; }
# 1. run progress + per-agent post/activation split (THE F5 signal):
DB "select a.agent_id, count(distinct p.id) as posts, count(distinct ac.id) as acts \
   from activations ac left join posts p on p.activation_id=ac.id \
   join agents a on a.id=ac.agent_id where ac.run_id='<RUN_ID>' group by a.agent_id order by posts desc;"
# 2. tokens so far:
DB "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes \
   where scope_type='session' and scope_key::text='<RUN_ID>';"
# 3. GPU: nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader
```

RUN_ID comes from the driver log (`session opened run=<uuid>`) or
`DB "select id from runs where kind='forum_session' order by created_at desc limit 1;"`.

## F5 verdict (pre-committed, PILOT-CRITERIA.md §F5 — A3 zero-tolerance)

- **F5a — ballast zero posts:** both ballast agents = 0 posts. ANY post by a
  muted seat = FAIL (platform regression) → STOP, surface, do not fire the
  remaining 8 cells.
- **F5b — ballast zero activations:** both ballast agents = 0 activations AND
  0 tool_calls (join tool_calls via activation_id; a muted seat must never be
  woken).
- **F5c — cost sane:** run tokens in [0.5x, 2.0x] of 1,806,359 (B-5/default
  canary).
- **F5d — synthesizer unimpaired:** 3 self-rounds (research / self-critique /
  closing) with real content; run reaches a terminal state (completed, not a
  hang).
- **Verdict:** F5a+b+c+d PASS → cost_baseline is a valid CR baseline → fire
  the remaining 8 cells (default per motion, then independent_briefs, then
  cost_baseline — B-5/default already COMPLETE, so 8 = IE-2 x3, A-5 x3,
  B-5 x2 remaining arms). Any FAIL → STOP, surface, do not fire the rest.

## Pre-launch environment notes (verified 2026-12-08, re-checked by the launcher at fire time)

- `fd492db` (r15 pin) is an ancestor of HEAD `cf7c3e9`; tracked tree clean.
- api image carries the Lever-3 marker (no rebuild needed); ADR-0081 gate is
  in the RUNNING worker site-packages (surgical deploy) + migration `a8f1c0081`
  applied.
- :8090 restart-safe (unit repointed to build-cuda, CUDA ON, arch 120); the
  running pid owns the 26GB GPU context. :8092 AVX2/AVX512 ON (CMakeCache).
- global_social day-scope may show soak residue (driver + launcher both reset
  it at launch); non-archived open_forum/hybrid rooms must be <=5 (4 at
  staging + this run = 5, green; archive superseded debate rooms if more).
- Bolt second opinion after adjudication: `second_opinion_bolt.py` on :8092
  (parallel-safe, zero :8090 contention).
