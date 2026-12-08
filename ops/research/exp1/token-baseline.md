# EXP-1 token baseline (per-run, read-only, 2026-12-08)

Source: `resource_budget_scopes` (`scope_type='room_social'`, keyed by the
run's room id, summed for the run's created day) — the platform's
authoritative meter. NOT `model_calls` (its `logical_key` is truncated to
36 chars and non-equi joins are unreliable).

## Debate-series runs (all D1/D2, 4-seat, 12-07 unless noted)

| Room (title)        | Run id prefix | Tokens     | Note                                  |
|---------------------|---------------|-----------:|---------------------------------------|
| ie-1  073242        | 01a24f6b      | 1,354,682  | pre-ADR-0080 (search broken)          |
| i-2   105236        | 01a25022      | 2,679,475  |                                       |
| 02    124745        | 01a2508b      |   944,246  | shorter — fewer posts                 |
| b-1   210704        | 01a25254      | 1,923,382  | B-1 anchor (also in scorer validation)|
| ie-1-rerun 224121   | 01a252ab      | 1,771,133  | ADR-0080 field test (search working)  |
| ANE-1 000848        | 01a252fb      | 267,489*   | *in flight at capture                 |

## What this anchors for EXP-1

- A **4-seat D1/D2 debate** costs **~0.9–2.7M tokens** (median ≈ 1.9M).
- The **default arm** (debate-from-start, 4 seats) baseline is the
  B-1/ie-1-rerun cluster ≈ **1.8–1.9M tokens/run**.
- Compute-match (±10%) in the scorer compares each non-default arm's
  `resource_budget_scopes` total against the default arm's for the SAME
  motion. These rows are the reference magnitudes.
- Pilot estimate holds: 3 arms × 3 motions ≈ **15–20M tokens** ≈
  8–10 h on the single :8090 slot.

## How to refresh

```
docker exec -i agora-app-postgres psql -U agora -d agora -tA -c \
 "select r.room_id::text,
   (select sum((spent->>'tokens')::numeric) from resource_budget_scopes s
     where s.scope_type='room_social' and s.scope_key=r.room_id::text
       and s.window_start::date=r.created_at::date)
 from runs r where r.kind='forum_session' order by r.created_at;"
```

Join run→room by the shared id time-prefix (8 hex chars) when the exact
room id is not at hand (the room uuid ≠ the run uuid even when the prefix
matches).
