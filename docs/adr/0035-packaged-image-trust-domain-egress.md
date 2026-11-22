# ADR-0035 — Packaged app image, trust domain, and SEC-13 egress layering (T8.2)

**Status:** accepted (2026-11-22, T8.2)

## Context

Spec §20 (packaged deployment), §19.4/SEC-13 (egress isolation), §2.3 (host
inference route), §16.1/SEC-1 (loopback-only publication, operator auth), and
§19.2 (GPU sampler) require a self-contained production deployment: one
application image (API + worker), a compose stack with generated secrets, an
authenticated loopback UI, no published admin surfaces, research egress that
cannot reach private surfaces, and the GPU sampler working from inside the
stack — while dev continues on its own disjoint stack.

The research fetcher (`tools/transport.py`) is a raw-socket client with **no
proxy support**: there is no application-level egress knob to firewall, and
`network_policy`-style network membership alone is not an egress firewall
(SEC-13 states this explicitly). The destination policy (`tools/ssrf.py`) is
the primary egress constraint; network topology is defense-in-depth.

## Decision

1. **One image, two roles** (`deploy/Dockerfile`): multi-stage
   (node:20-alpine pnpm build of the Vite SPA → python:3.12-slim `uv sync
   --frozen --no-dev` → slim runtime with `libnvidia-ml1`, non-root uid 1000,
   frontend dist served by the API per §20.3). The `agora` package is
   installed `--no-deps` on top of the uv-managed venv (the venv is the
   authority on dependency versions). Runtime user `agora` (SEC-2 least
   privilege); no package-registry access is needed at runtime.
2. **Separate packaged compose file** `deploy/compose.app.yaml` (project
   `agora-app`), not a profile inside dev `compose.yaml`: disjoint container
   names, volume, and host ports (15435 unused / 18400 published) so the two
   stacks can run concurrently. `AGORA_ENV=prod`, generated operator token +
   PG password (`make app-token`, written to gitignored `.env.local`), DB
   reachable only by compose service name on an **internal** network
   (`agora-app-net`, `internal: true` — no published ports, no egress);
   api/worker additionally join `agora-egress` (their only outbound path:
   public research fetch + host model endpoint).
3. **Host inference via the validated bridge (§2.3):** `extra_hosts:
   host.docker.internal:host-gateway` + `AGORA_MODEL_BASE_URL=
   http://host.docker.internal:8090/v1`, admitted through the explicit trust
   domain `AGORA_TRUSTED_LOCAL_HOSTS=postgres,host.docker.internal` (ADR-0035
   setting). The container's own loopback is never admitted — the model is
   not on the container's loopback in the packaged stack.
4. **Egress is two layers, both tested** (`tests/integration/
   test_network_policy_t82.py`): (a) application layer — `ssrf.py` rejects
   every private/CGNAT/metadata/loopback destination before any socket
   (always runs); (b) network layer — live `net_policy` proofs that the
   postgres container has no DNS and no public route (internal net) while
   api resolves and connects to the host-gateway model bridge. Offline
   compose-topology assertions pin the shape: postgres has no `ports`, no
   egress network; every published port is `127.0.0.1:`-bound.
5. **NVML in the worker, graceful degradation elsewhere:** the image ships
   `libnvidia-ml1` + `nvidia-ml-py`; the worker mounts the host control
   nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm[-tools]`).
   `NvmlBackend` degrades to `available()=False` on `nvmlInit` failure
   (existing T7.2 behavior) — containers without the mounts report
   unavailable, never crash. Live proofs: worker NVML available; api NVML
   degraded.
6. **Entrypoint readiness is real, not a sleep:** `deploy/entrypoint.sh`
   probes both databases with a live `SELECT 1` (60s bounded), runs
   `alembic upgrade head` (idempotent in both containers), then `exec`s the
   command so signals reach uvicorn/worker directly.
7. **Packaged restore:** `make test-restore` runs the T8.2 round-trip
   (`-m restore`) against the live dev DBs into scratch databases with full
   verification and cleanup (manifest, alembic head, DBOS versions, row
   counts) — the packaged image itself carries no backup tooling dependency
   change; pg_dump/pg_restore run host-side.

## Consequences

- Dev (`make dev-up`) and packaged (`make app-up`) stacks are fully
  independent; a packaged soak can run alongside dev without port or volume
  collision.
- The app containers have real public egress for research fetches; the
  guarantee that "research cannot reach private surfaces" rests on the
  destination policy, with the internal network as a second, independently
  asserted barrier (SEC-13 layering is explicit in the compose header).
- Adding a second public egress member in the future requires moving it onto
  `agora-egress` and re-passing the `net_policy` offline assertions.
