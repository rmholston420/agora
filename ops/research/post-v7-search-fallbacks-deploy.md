# Post-v7: search fallbacks deploy + startpage experiment (ADR-0088)

Staged while §23 v7 runs (pin `4f42873` freezes `backend/`/`frontend/`).
Nothing here may run until the v7 launcher exits — the worker must not be
rebuilt or restarted mid-round.

Branch: `feat/search-fallbacks-openserp-degoog` (57b6216 + init.sh fix).
Code: `OpenSERPProvider`/`DegoogProvider`/`FallbackSearchProvider`,
`AGORA_SEARCH_FALLBACKS`, `HardenedFetcher.fetch_json`, compose services
`openserp` (:7001) + `degoog` (:4444, worker netns), `deploy/degoog/init.sh`.

## 1. Deploy the fallbacks

```bash
cd ~/dev/agora
# 1. Confirm v7 finished, then merge.
tail -3 ops/benchmarks/section23/out/v7/launch_driver.log   # launcher exited
git checkout main && git merge feat/search-fallbacks-openserp-degoog

# 2. Set the Degoog admin password in deploy/.env.deploy (container reads it).
#    (AGORA_SEARCH_FALLBACKS stays unset for the first boot — inert.)

# 3. Rebuild worker/api (new provider code) and start the fallback sidecars.
export AGORA_LIVE=1 AGORA_LIVE_DISPATCH=true AGORA_LIVE_AUTH=AGORA_OPERATOR_TOKEN  # ADR-0082: export levers BEFORE recreate
docker compose -f deploy/compose.app.yaml --env-file deploy/.env.deploy \
  up -d --build worker api openserp degoog
unset AGORA_LIVE AGORA_LIVE_DISPATCH AGORA_LIVE_AUTH

# 4. One-time Degoog init (compat mode + engines).
bash deploy/degoog/init.sh

# 5. Enable the chain and restart the worker (in-memory settings).
#    Edit deploy/.env.deploy: AGORA_SEARCH_FALLBACKS=degoog,openserp
#    ORDER MATTERS: deployed 2026-12-21, Degoog gate-verified 10/10 and
#    fast; OpenSERP alone scored 4/10 through the hardened fetcher (6 cold
#    queries exceed the 60s fallback deadline) — last-resort diversity only.
#    After ANY worker recreate, force-recreate the sidecars too:
#    network_mode: "service:worker" binds the netns at container creation,
#    so a recreated worker orphans them in the old (dead) netns.
docker compose -f deploy/compose.app.yaml --env-file deploy/.env.deploy up -d worker api
docker compose -f deploy/compose.app.yaml --env-file deploy/.env.deploy up -d --force-recreate openserp degoog
```

## 2. Gate-verify each fallback (the gate is the fitness test, ADR-0088 §5)

With fallbacks enabled and a deliberately dead primary, the real
`search_gate_probe` exercises the chain end-to-end. Deployed results
(2026-12-21): Degoog **10/10**, OpenSERP alone **4/10** (cold-query
timeout tail) — hence `AGORA_SEARCH_FALLBACKS=degoog,openserp`.

```bash
# OpenSERP only
docker exec -e AGORA_SEARXNG_URL=http://127.0.0.1:5999 \
  -e AGORA_SEARCH_FALLBACKS=openserp agora-app-worker \
  python -m agora.eval.search_gate_probe
# Degoog only
docker exec -e AGORA_SEARXNG_URL=http://127.0.0.1:5999 \
  -e AGORA_SEARCH_FALLBACKS=degoog agora-app-worker \
  python -m agora.eval.search_gate_probe
# Chain order: openserp then degoog
docker exec -e AGORA_SEARXNG_URL=http://127.0.0.1:5999 \
  -e AGORA_SEARCH_FALLBACKS=openserp,degoog agora-app-worker \
  python -m agora.eval.search_gate_probe
```

Expect: OpenSERP ≥ 6/10 (scratch baseline 10/10, thin), Degoog ≥ 6/10
(scratch baseline 8/10). A fallback below 6/10 is dead for §23 purposes —
remove it from `AGORA_SEARCH_FALLBACKS` (do not weaken the gate).

## 3. v7 closeout

```bash
python3 ops/benchmarks/section23/analyze_round.py \
  --round-csv ops/benchmarks/section23/out/v7/benchmark-r7.csv \
  --out ops/benchmarks/section23/out/v7/benchmark-r7-analysis.md
```

## 4. Startpage single-variable experiment (optional, after fallbacks verified)

Hypothesis: Degoog's Startpage transport answered from this IP while
SearXNG's was suspended — transport, not IP reputation. One variable:

```bash
# deploy/searxng/settings.yml: startpage disabled: true -> false (only change)
docker restart agora-app-searxng
bash ops/benchmarks/section23/preflight_search.sh   # 0 = PASS
```

Keep only if the gate passes with `dead=0` and relevant ≥ the pre-experiment
baseline (record both runs). Otherwise revert the single line and restart.
Do not batch this with any other engine change.
