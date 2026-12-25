"""Agora runtime settings (spec §20.1, §2.5, SEC-1/SEC-4).

Loading settings is also the *safety gate*: unsafe configurations are rejected
at construction time, so the process never starts with a bad configuration
(spec T0.3 acceptance: "unsafe settings rejected").
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_NAMES = {"127.0.0.1", "localhost", "::1"}


class UnsafeSettingsError(RuntimeError):
    """Raised when the environment contains a configuration that violates a
    security invariant (SEC-1 loopback-only, SEC-4 distinct destination policies)."""


def _is_loopback(host: str) -> bool:
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class AgoraSettings(BaseSettings):
    """Agora settings. All published services must be loopback-only (SEC-1)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- environment & API (SEC-1) ---
    AGORA_ENV: str = Field(default="dev", pattern="^(dev|prod)$")
    AGORA_API_HOST: str = "127.0.0.1"
    AGORA_API_PORT: int = Field(default=8400, ge=1, le=65535)

    # --- database (SEC-1) ---
    AGORA_DATABASE_URL: str = "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
    DBOS_SYSTEM_DATABASE_URL: str = "postgresql://agora:agora@127.0.0.1:5435/agora_dbos"

    # --- model gateway (fake by default; live requires explicit opt-in) ---
    AGORA_MODEL_FAKE: bool = True
    #: P7 / §21.5: when live (``AGORA_MODEL_FAKE=False``), the worker opens
    #: the live gateway's capability tripwire at boot ONLY if this flag is set
    #: AND a profile version targeting ``AGORA_MODEL_BASE_URL`` has a USABLE
    #: capability report (``_endpoint_capability_demonstrated``). Off by
    #: default so a live worker still refuses every call until the operator
    #: has both demonstrated capability and explicitly authorized dispatch.
    #: The per-profile-version gate (``workflow._profile_capability_ok``)
    #: re-checks the live report on every activation regardless of this flag.
    AGORA_LIVE_DISPATCH: bool = False
    AGORA_MODEL_BASE_URL: str = "http://127.0.0.1:8090/v1"
    AGORA_MODEL_API_KEY: str = "EMPTY"
    AGORA_GLOBAL_ACTIVATION_SLOTS: int = Field(default=4, ge=1)
    AGORA_ROOM_MAX_CONCURRENT: int = Field(default=2, ge=1)
    AGORA_GLOBAL_INFERENCE_SLOTS: int = Field(default=1, ge=1)
    AGORA_GLOBAL_TOOL_SLOTS: int = Field(default=2, ge=1)
    #: Worker main loop: seconds between scheduler + outbox dispatch passes.
    #: Small (dev) so control commands (pause/step) are honored quickly; the
    #: scheduler + dispatcher are idempotent, so a short tick is cheap.
    AGORA_WORKER_TICK_S: float = Field(default=0.5, gt=0)
    #: Dev fake gateway: per-call delay (seconds) stretching each activation
    #: so the operator can pause mid-run (T4.5 e2e). 0 = instant (default).
    AGORA_FAKE_DELAY_S: float = Field(default=0.0, ge=0)
    #: §16.6 dev evidence fixture: the loopback port the fake-mode worker
    #: serves the fixture document on (the operator/e2e inject-evidence
    #: source URL is http://127.0.0.1:<port>/dev-evidence.html). Ignored
    #: outside fake mode (the server is never started there).
    AGORA_DEV_FIXTURE_PORT: int = Field(default=8631, ge=1, le=65535)
    #: §9.5 runtime reconciliation grace window (seconds). A `running`
    #: activation whose workflow is terminal-ERROR but owned by the LIVE
    #: worker is left alone for this long (DBOS recovery may still be acting);
    #: after the window it is finalized as failed. A dead executor's terminal
    #: workflow is finalized immediately (it can never recover).
    AGORA_ACTIVATION_RECONCILE_GRACE_S: float = Field(default=120.0, ge=0)
    #: Motion 03-F6 / ADR-0015 option (c): the code-version checkpoint +
    #: reconciliation-rule wiring (F6-config-c). When on, every durable
    #: activation step writes a ``code_checkpoints`` row (the step's
    #: code-signature hash) and a worker-startup recovery pass reconciles the
    #: checkpoint against the RUNNING code's step signatures, re-executing any
    #: flagged step (bounded to MAX_REEXECUTE) through the frozen
    #: ``core.reconciliation.reconcile`` rule. Off (default) until the live
    #: burn opens it — the burn spec wires this on for the F6-config-c run.
    #: Purely additive: off = no checkpoint rows, no reconcile pass.
    AGORA_FEATURE_F6_CODE_RECONCILE: bool = Field(default=False)
    #: Motion 03-F6 / ADR-0015: explicit stable DBOS executor id for this
    #: worker. When set, the worker uses it verbatim on every launch, so a
    #: restart of the same deployment recovers its own interrupted PENDING
    #: workflows (``recover_workflows`` is executor-scoped). Empty (default)
    #: => the worker derives a hostname-stable id instead of the old random
    #: per-launch one (a ``docker restart`` of the same container preserves
    #: the hostname, so recovery still sees the prior process's PENDINGs).
    AGORA_EXECUTOR_ID: str = Field(default="")
    #: Outbox dispatcher: terminal-failure attempts before the §11.4
    #: exhaustion protocol (spec §11.4: "after ten failed attempts").
    AGORA_OUTBOX_MAX_ATTEMPTS: int = Field(default=10, ge=1)
    #: Outbox dispatcher: lease TTL for a claimed row (seconds). The §11.4
    #: recovery path reclaims a crashed dispatcher's expired lease; T3.8's
    #: crash harness shortens it so a real SIGKILL between enqueue and
    #: acknowledge expires fast without waiting a minute.
    AGORA_OUTBOX_LEASE_S: int = Field(default=60, ge=1)
    #: Outbox dispatcher: rows claimed per dispatch pass.
    AGORA_DISPATCH_BATCH: int = Field(default=20, ge=1)
    AGORA_AGENT_COOLDOWN_S: int = Field(default=5, ge=0)
    AGORA_MAX_DECISIONS: int = Field(default=6, ge=1)
    AGORA_MODEL_TIMEOUT_S: int = Field(default=180, ge=1)
    #: §11.3 inference-gate slot-acquire bound: how long a queued model
    #: request waits for a free inference slot before failing with
    #: GateTimeoutError. Must comfortably exceed the worst case of N
    #: concurrent activations each holding the single slot for one full
    #: AGORA_MODEL_TIMEOUT_S — on a single-slot endpoint a 27B generation
    #: under concurrent load routinely exceeds 600 s of queueing, so the
    #: default is 3600 s (10x the model timeout). T8.2 live-run defect fix:
    #: the hardcoded 600 s killed activations that would otherwise have
    #: completed. Operators on faster endpoints can lower it.
    AGORA_GATE_ACQUIRE_TIMEOUT_S: float = Field(default=3600.0, gt=0)
    #: ADR-SDX-038: per-call budget for the §21.5 capability suite's
    #: `long_context` probe (builds a REAL bundle at 80% of the profile's
    #: input_limit, so the call is dominated by PREFILL). The 300 s default
    #: presumes GPU-lane prefill (~122k tok in 172 s, ADR-SDX-019). A CPU
    #: fallback lane prefilling the same 23k-token depth at ~74 tok/s needs
    #: ~330 s of prefill alone — the probe would time out through no fault of
    #: the model (P9-1 (b), report 01a241b8). Operators running the
    #: capability suite against a CPU lane raise this (e.g. 600 s) so
    #: `long_context` measures depth competence, not prefill speed.
    AGORA_CAPABILITY_LONG_CONTEXT_TIMEOUT_S: float = Field(default=300.0, gt=0)

    # --- embeddings / hybrid library search (P9.1 / ADR-0036) ---
    #: Local-only embedding endpoint (OpenAI `/v1/embeddings` shape). Empty
    #: (default) = embeddings DISABLED: no embedder is constructed and
    #: `library_search` behaves exactly as the T5.4 FTS-only path. §10.6:
    #: no cloud fallback for future embeddings — the URL is operator-pinned
    #: and non-loopback hosts are rejected outside the trust domain.
    AGORA_EMBED_BASE_URL: str = ""
    #: Operator-supplied live embedding model ID (required when enabled —
    #: the same discipline as §10.6's requirement for a live model ID).
    AGORA_EMBED_MODEL: str = ""
    AGORA_EMBED_API_KEY: str = "EMPTY"
    #: Expected embedding dimension. 0 = take it from the first live
    #: response and validate every later vector against it; a positive
    #: value is enforced on every response (mismatch = failed call).
    AGORA_EMBED_DIM: int = Field(default=0, ge=0)
    #: Effective `library_search` mode. `fts` (default) never calls the
    #: embedder. `hybrid`/`vector` require an enabled embedder and degrade
    #: to FTS per call when it fails (ADR-0036 §4).
    AGORA_LIBRARY_SEARCH_MODE: str = Field(default="fts", pattern="^(fts|hybrid|vector)$")
    #: ADR-0036 §1 / P9.1: per-call embed deadline (httpx timeout).
    #: Distinct from AGORA_FETCH_TOTAL_DEADLINE_S (the web-fetcher's 30 s
    #: envelope) — a CPU embedding model is slower per call than a network
    #: fetch: a full 64-passage batch (~59K chars) on
    #: Qwen3-Embedding-0.6B (llama.cpp, 16 cores) measures ~71 s, which
    #: exceeds 30 s and made EVERY backfill batch time out (0 rows
    #: embedded). 120 s default = 1.7x the measured 64-batch cost.
    AGORA_EMBED_TIMEOUT_S: float = Field(default=120.0, gt=0)

    # --- search & fetch (SEC-4: distinct destination policies) ---
    AGORA_SEARCH_PROVIDER: str = Field(default="fake", pattern="^(fake|searxng|tavily)$")
    AGORA_SEARXNG_URL: str = "http://127.0.0.1:8889"
    #: ADR-0058: keyed search provider (Tavily). Escapes the datacenter
    #: IP-level search-engine degradation the internal SearXNG path is
    #: subject to (ADR-0057): results are computed on the provider's
    #: infrastructure, not this IP. The key is operator-held (never
    #: model-supplied — the model supplies only the query); the endpoint is
    #: a fixed public https destination (no §12.2 loopback pin — that is the
    #: internal SearXNG's policy, not a public keyed API's).
    AGORA_TAVILY_BASE_URL: str = "https://api.tavily.com"
    AGORA_TAVILY_API_KEY: str = ""
    #: ADR-0088: exception-only fallback providers, tried in order when the
    #: primary returns a non-`ok` outcome (transport failure or empty).
    #: Comma-separated subset of `openserp,degoog`; empty (default) = no
    #: fallback — behaviour identical to ADR-0087. Fallbacks are internal
    #: loopback services like SearXNG (SEC-4, same pin discipline); the
    #: gate (ADR-0057/0060), not the provider name, decides fitness.
    AGORA_SEARCH_FALLBACKS: str = ""
    AGORA_OPENSERP_URL: str = "http://127.0.0.1:7001"
    AGORA_DEGOOG_URL: str = "http://127.0.0.1:4444"
    #: ADR-0089: browser-rendered general-web leg for the merged primary.
    #: Empty (default) = pure SearXNG, behaviour identical to ADR-0087/0088.
    #: When set, `build_search_provider` merges SearXNG (academic APIs) with
    #: Forage (browser-rendered Google/Bing/DDG SERPs) — the transport that
    #: breaks the fingerprint blocks that suspend HTTP scrapers. Same
    #: loopback/trusted pin discipline as the fallbacks.
    AGORA_FORAGE_URL: str = ""
    AGORA_FETCH_MAX_BYTES: int = Field(default=5242880, ge=1)
    AGORA_FETCH_MAX_REDIRECTS: int = Field(default=5, ge=0)
    #: §12.3(11): connect timeout and total deadline (including redirects,
    #: reads, and the extraction handoff).
    AGORA_FETCH_CONNECT_TIMEOUT_S: float = Field(default=10.0, gt=0)
    AGORA_FETCH_TOTAL_DEADLINE_S: float = Field(default=30.0, gt=0)
    #: §12.3(10): bound BOTH the compressed transfer and the decompressed
    #: body. The decoded cap is AGORA_FETCH_MAX_BYTES (5 MiB default); the
    #: compressed cap must be >= it so a fully-incompressible body still fits.
    AGORA_FETCH_MAX_COMPRESSED_BYTES: int = Field(default=10485760, ge=1)
    #: §12.3(15): the only User-Agent this client sends.
    AGORA_FETCH_USER_AGENT: str = "AgoraResearchBot/1.0 (+local)"
    #: §12.3 note: TEST-ONLY exemption admitting loopback fixture destinations.
    #: Production startup REJECTS this (validate_safety).
    AGORA_FETCH_ALLOW_LOCAL_FIXTURES: bool = False
    #: §12.3(4): additional explicit deny CIDRs (comma-separated) on top of
    #: the built-in private/CGNAT/metadata classes.
    AGORA_FETCH_DENY_NETWORKS: str = ""
    #: ADR-0038 (P9.3): operator-gated PDF admission for the web-extraction
    #: fetcher. False (default) = §12.3(13) baseline: PDF is
    #: `unsupported_content_type`. True admits `application/pdf`; the body
    #: still obeys the §12.3(10) caps and extraction is bounded by
    #: AGORA_FETCH_PDF_MAX_PAGES.
    AGORA_FETCH_ALLOW_PDF: bool = False
    #: ADR-0038 (P9.3): §12.3(14) "bound extraction CPU/time" for the PDF
    #: path — the maximum number of pages ever passed to pypdf. Work is
    #: linear in pages parsed; the decoded body cap (§12.3(10)) bounds the
    #: memory. Documents with more pages are indexed for their first N.
    AGORA_FETCH_PDF_MAX_PAGES: int = Field(default=200, ge=1)
    #: ADR-0082: operator-gated EPUB/DOCX admission for the web-extraction
    #: fetcher (the P9.3 PDF's sibling — same SEC-4 posture). False
    #: (default) = the §12.3(13) baseline: EPUB/DOCX and the binary
    #: catch-all types are `unsupported_content_type`. True admits the
    #: EPUB/DOCX canonical content types AND the binary catch-alls
    #: (`application/octet-stream`, `application/zip`) — a body's magic
    #: bytes (`doc_extract.classify_document`) are then the dispatch
    #: authority, and any OTHER binary is a typed `unsupported` refusal, so
    #: the "not silently indexed as text" guarantee is preserved. The body
    #: still obeys the §12.3(10) caps and extraction is bounded by
    #: AGORA_FETCH_EPUB_MAX_CHAPTERS + the per-entry decompression cap.
    AGORA_FETCH_ALLOW_DOCUMENTS: bool = False
    #: ADR-0082: §12.3(14) chapter budget for EPUB extraction — the maximum
    #: number of spine items ever read (work linear in chapters; DOCX reads
    #: a single part so needs no budget). The per-entry decompression cap in
    #: `tools/doc_extract.py` independently guards against zip bombs.
    AGORA_FETCH_EPUB_MAX_CHAPTERS: int = Field(default=200, ge=1)
    #: ADR-0040 (P9.5): operator-gated isolated-browser rendering for the
    #: web-extraction fetcher. False (default) = the raw ``HardenedFetcher``
    #: path is unchanged and no Chromium is ever launched. True routes
    #: ``fetch_url`` (and the operator's inject-evidence) through
    #: ``BrowserFetcher``: a disposable Chromium renders the page and the
    #: RENDERED DOM is the body — fed through the SAME §12.4 pipeline. The
    #: §12.3 SSRF gate still runs in-process BEFORE any renderer starts, and
    #: the §12.3(10) body cap + (12) content-type admission are re-applied to
    #: the rendered output. (Same SEC-4 sibling posture as AGORA_FETCH_ALLOW_PDF.)
    AGORA_FETCH_ALLOW_BROWSER: bool = False
    #: ADR-0040 (P9.5): §12.3(11)-class total wall deadline for the RENDER
    #: (navigation + settle), in seconds. A page that does not settle in
    #: time is a typed `timeout` and its renderer is torn down. Default 20 s
    #: (JS settle headroom) within the AGORA_FETCH_TOTAL_DEADLINE_S envelope.
    AGORA_FETCH_BROWSER_DEADLINE_S: float = Field(default=20.0, gt=0)

    # --- open forum (P9.4 / ADR-0039) ---
    #: ADR-0039: the open-forum cadence — seconds between a member's open-forum
    #: activities before the cadence producer schedules their next `scheduled`
    #: wake. Bounds work per member; the run budget (max_activations, per-agent
    #: cooldown, room/global capacity) still apply unchanged. ge=5 keeps the
    #: wake-churn rate sane under the 0.5s worker tick.
    AGORA_OPEN_FORUM_WAKE_INTERVAL_S: int = Field(default=60, ge=5)

    # --- SOC (ADR-0061) ---
    #: ADR-0061 / SOC-G2 gate: the ``open_forum`` room mode is Deferred until
    #: SOC-G2 (base spec §1.4). While False, open_forum room creation and run
    #: start fail explicitly with ``mode_not_enabled``. Bounded forum sessions
    #: (``FORUM -> FORUM_CLOSING -> DONE``, ``runs.kind=forum_session``) are
    #: implemented and mode-gated; ADR-0039's unbounded ``OPEN_FORUM`` phase +
    #: cadence producer are retired (D8 Option A, operator approval
    #: 2026-11-25). **SOC-G2 ACCEPTED (operator, 2026-11-27, ADR-0066):
    #: default flipped to True** — open_forum rooms are live.
    AGORA_SOC_FORUM_ENABLED: bool = Field(default=True)
    #: SOC-G4 (base spec §1.4 row 143 / ADR-0061): the ``hybrid`` room mode —
    #: forum semantics plus the child-research LAUNCH BRIDGE (SOC 11). The
    #: launch bridge is the hybrid feature, so it gates on THIS flag (not the
    #: SOC-G2 forum flag): a forum room may exist (G2) with launches still
    #: unauthorized (pre-G4). SOC-8 shipped it mode-gated. **SOC-G4 ACCEPTED
    #: (operator, 2026-11-27, ADR-0066): default flipped to True** — hybrid
    #: launch bridge is live.
    AGORA_SOC_HYBRID_ENABLED: bool = Field(default=True)

    # --- SDX (AGORA-EXT-SDX-1.0, ADR-SDX-001…009) ---
    #: SDX §10.3: feature flag OFF means no SDX actions in the action schema,
    #: no SDX scheduler workflows, no SDX context sections. Tables may exist
    #: unused. Default false (G0 accepted → S1 builds; enabling a room's SDX
    #: surface happens per G1, not by this global flag alone).
    AGORA_FEATURE_SOCIAL_DYNAMICS: bool = Field(default=False)
    #: ADR-0093 GAL evidence appraisal layer. Off by default: tables exist
    #: but no appraisal routes/engine run until enabled.
    AGORA_FEATURE_EVIDENCE_APPRAISAL: bool = Field(default=False)
    #: ADR-0093 statistics registry. Off by default: no statistics steps
    #: run until enabled.
    AGORA_FEATURE_STATISTICS: bool = Field(default=False)
    #: SDX §7.4: capped standing ranking in dashboard construction. Off for
    #: the first release; enabled only after the G5 evaluation (ADR-SDX-007).
    AGORA_SDX_PREFER_UNEXPOSED: bool = Field(default=True)
    AGORA_SDX_STANDING_RANKING: bool = Field(default=False)
    #: SDX §5.5 (T5.3): an agent's OWN standing axes (counts + plain
    #: descriptions, never peer standing) in its dashboard context. Off for
    #: the first release; enabling shows the agent its own record only.
    AGORA_SDX_OWN_STANDING: bool = Field(default=False)
    #: ADR-SDX-038: prefix-object salvage for MID-STRING JSON breaks in the
    #: forum action batch. False (default) = the parse path is byte-identical
    #: to pre-038 (the trailing-closer salvage + Pydantic arbiter only). True
    #: adds the prefix-object salvage: on a decode failure, walk the raw
    #: string for complete top-level action objects and accept the PREFIX of
    #: them that is individually schema-valid (re-validated by the full
    #: batch model — caps, batch constraints, extra="forbid" — the Pydantic
    #: model stays the final arbiter; nothing is fabricated, nothing
    #: over-cap is dispatched). Offline A/B (ADR-SDX-038 §1.5): recovers
    #: 25/60 (42%) of the r10+r11 json-break class; the existing salvage
    #: rescued 0/60. Feature-flagged pending the :8090 end-to-end A/B
    #: (confirm-first) before any round-wide promotion.
    AGORA_FORUM_PREFIX_SALVAGE: bool = Field(default=False)

    #: ADR-SDX-039: skip-invalid salvage for CLASS (c) — a COMPLETE, valid
    #: JSON batch that ``model_validate`` rejects on ONE schema-invalid
    #: action (over-cap body, malformed action field). SIBLING flag of
    #: ``AGORA_FORUM_PREFIX_SALVAGE``: the two levers target disjoint
    #: corruption classes (class (c) = json.loads succeeds; class (b) =
    #: json.loads fails) and stay independently attributable in the round
    #: telemetry. When on: each action is validated individually with the
    #: same element TypeAdapter, the invalid ones are dropped, and the
    #: rebuilt batch re-runs the FULL ``model_validate`` (caps, batch
    #: constraints, extra="forbid") — the Pydantic model stays the final
    #: arbiter, nothing is fabricated, nothing over-cap is dispatched.
    #: Offline A/B (ADR-SDX-039, spike_json_ext.py, all 140 class-(c) raws
    #: since 2026-12-01): skip-invalid recovers 43/140 (30.7%) where
    #: stop-at-first manages 22/140 — 21/140 extra recoveries, 0
    #: over-cap survivors. Default off → byte-identical pre-039 parse
    #: path; the :8090 A/B (confirm-first) gates round-wide promotion.
    AGORA_FORUM_SCHEMA_SALVAGE: bool = Field(default=False)

    #: Attempt-15 candidate (ADR-SDX-039): TRUNCATION salvage for the
    #: over-cap floor — a COMPLETE batch whose ONLY defect is one or more
    #: string fields a few chars over their taught+enforced cap
    #: (``overcap_empty_keptset``: a single-action batch, or one whose only
    #: invalid action is the over-cap one, where skip-invalid empties the
    #: kept-set and the whole batch dies on the overshoot). Measured
    #: r12+r13+r14 (probe_truncation_reach.py, GPU-free): 56/56 residual
    #: over-cap invalids recover by truncating to cap (tight overshoot —
    #: yield.reason 517–729 vs 500, body 8006–11688 vs 8000, rationale
    #: 1251–1922 vs 1200 — and the caps are already in the taught schema
    #: text, so this is model non-compliance, not a missing notice). THIRD
    #: sibling of the two salvage flags: disjoint reach (keeps the over-cap
    #: action itself; skip-invalid keeps its VALID followers), pure over-cap
    #: class only, lossy preservation (truncate, never fabricate), Pydantic
    #: re-validates the result. Default off → byte-identical pre-039 parse
    #: path; offline A/B over the 56 raws + live confirm gates promotion.
    AGORA_FORUM_TRUNCATE_SALVAGE: bool = Field(default=False)

    # --- SDX §5/§15 standing knobs (small-community starting values) ---
    #: §5.4: standing has no EFFECT when its sample is below this (default 5
    #: substantive posts). The snapshot still records observed counts.
    AGORA_SDX_MIN_SAMPLES: int = Field(default=5, ge=1)
    #: §5.2: the standing sliding window (days).
    AGORA_SDX_STANDING_WINDOW_DAYS: int = Field(default=30, ge=1)
    #: §5.4: same-family reaction credit λ_react (default 0.25).
    AGORA_SDX_LAMBDA_REACT: float = Field(default=0.25, ge=0.0, le=1.0)
    #: §5.4: reciprocal-pair discount threshold (reactions per direction).
    AGORA_SDX_RECIPROCITY_THRESHOLD: int = Field(default=3, ge=1)
    #: §7.4: rank weight of the standing tiebreaker (applied to critique +
    #: question yield; a SMALL weight by design).
    AGORA_SDX_STANDING_RANK_WEIGHT: float = Field(default=0.1, ge=0.0, le=1.0)
    #: §7.4: maximum POSITION shift (rows) the tiebreaker may move an agent.
    AGORA_SDX_MAX_STANDING_SHIFT: int = Field(default=2, ge=0)

    # --- OTel (Phoenix, loopback) ---
    AGORA_OTLP_ENDPOINT: str = "http://127.0.0.1:4317"
    AGORA_OTEL_ENABLED: bool = True
    #: Phoenix 20+ enables API-key auth (auto-generated admin key at first
    #: boot; stored hashed). When this is set, the OTLP gRPC exporter sends it
    #: as a Bearer token; when empty, no auth header (pre-auth Phoenix).
    AGORA_OTLP_API_KEY: str = ""

    # --- GPU telemetry and thermal guard (§19.2/§19.3, T7.2) ---
    AGORA_GPU_SAMPLER: bool = True
    AGORA_GPU_SAMPLE_S: float = Field(default=2.0, gt=0)
    #: Policy defaults, not certified device limits (§19.3): hold new
    #: inference after three consecutive samples at/above the pause temp;
    #: resume below the resume temp. Missing samples never count as cool.
    AGORA_GPU_PAUSE_TEMP_C: float = 87.0
    AGORA_GPU_RESUME_TEMP_C: float = 80.0
    AGORA_GPU_RETENTION_DAYS: int = Field(default=14, ge=1)

    # --- packaged deployment (T8.2 / ADR-0035) ---
    #: Directory of the built frontend (Vite `dist`). When set and it contains
    #: index.html, the API serves the SPA from itself (§20.3: "Serve production
    #: frontend from API"). Empty (default) = no static mount; development
    #: serves the UI through the Vite dev server instead.
    AGORA_FRONTEND_DIR: str = ""
    #: Comma-separated hostnames the operator EXPLICITLY admits into the
    #: SEC-1/SEC-4 local trust domain for a container deployment: same-compose
    #: service names (e.g. `postgres`) and the validated container-to-host
    #: bridge (`host.docker.internal`, §2.3). Default empty = fail-closed
    #: (loopback only), so dev behavior and every existing check is unchanged;
    #: a packaged compose file sets this deliberately (ADR-0035).
    AGORA_TRUSTED_LOCAL_HOSTS: str = ""

    # --- operator session token (dev convenience) ---
    AGORA_OPERATOR_TOKEN: str = Field(default="", min_length=0)
    #: Dev loopback auto-login (user policy): in dev with no configured token,
    #: the browser may create a session without pasting a bearer — the
    #: generated token stays the canonical credential for API clients.
    #: Non-loopback / prod deployments must set AGORA_OPERATOR_TOKEN.
    AGORA_DEV_AUTOLOGIN: bool = True

    # --- browser session lifetime & host/origin allowlists (§16.1, T2.1) ---
    AGORA_SESSION_LIFETIME_S: int = Field(default=3600, ge=1, le=86400)
    #: Extra approved Host header values (comma-separated), e.g. test hosts.
    #: The API origin and ``localhost:<port>`` are always approved.
    AGORA_ALLOWED_HOSTS: str = ""
    #: Extra approved Origin netlocs (comma-separated, no scheme).
    AGORA_ALLOWED_ORIGINS: str = ""

    @property
    def is_dev(self) -> bool:
        return self.AGORA_ENV == "dev"

    @property
    def model_is_fake(self) -> bool:
        return self.AGORA_MODEL_FAKE

    def extra_host_entries(self) -> list[str]:
        return _split_csv(self.AGORA_ALLOWED_HOSTS)

    def extra_origin_entries(self) -> list[str]:
        return _split_csv(self.AGORA_ALLOWED_ORIGINS)

    def trusted_local_hosts(self) -> frozenset[str]:
        """Operator-explicit SEC-1/SEC-4 trust domain (ADR-0035).

        Hostnames admitted as "local" for the packaged container deployment —
        same-compose service names and the validated host bridge — beyond
        loopback. Empty (the default) means the trust domain is loopback-only
        and the packaged gate fails closed.
        """
        return frozenset(h.lower() for h in _split_csv(self.AGORA_TRUSTED_LOCAL_HOSTS))

    def search_service_pin(self) -> tuple[str, int] | None:
        """§12.2 `fixed_search_service` pin: the operator-configured SearXNG
        destination as an exact `(host, port)` pair, or None when the provider
        is not the live SearXNG (fake provider has no fetch destination).

        This is the ONLY way the fixed service's host/path enter transport
        policy — it is derived from `AGORA_SEARXNG_URL` at settings-construction
        time, never from a model-supplied argument. The fetcher admits exactly
        this destination (its non-default port) and nothing else, so the
        internal search-service permission is not a general private-network
        fetch exemption.
        """
        if self.AGORA_SEARCH_PROVIDER != "searxng":
            return None
        return self.search_service_pin_for_url(self.AGORA_SEARXNG_URL)

    def search_service_pin_for_url(self, url: str) -> tuple[str, int] | None:
        """§12.2 pin derived from an operator-configured URL (ADR-0088:
        fallback providers each carry their own pin, derived ONLY from
        their `AGORA_*_URL` setting — never from a model-supplied argument).
        """
        host = _url_host(url)
        if not host:
            return None
        parsed_port = urlparse(url).port
        if parsed_port is not None:
            return (host, parsed_port)
        scheme = urlparse(url).scheme or "http"
        return (host, 443 if scheme == "https" else 80)

    def search_fallbacks(self) -> tuple[str, ...]:
        """ADR-0088 fallback provider names in operator order (deduplicated,
        first occurrence wins). Unknown names are rejected by
        `validate_safety` and by `build_search_provider` (fail-closed)."""
        seen: list[str] = []
        for name in self.AGORA_SEARCH_FALLBACKS.split(","):
            name = name.strip()
            if name and name not in seen:
                seen.append(name)
        return tuple(seen)

    def search_fallback_url(self, name: str) -> str | None:
        """Operator-configured destination for a fallback provider name."""
        return {
            "openserp": self.AGORA_OPENSERP_URL,
            "degoog": self.AGORA_DEGOOG_URL,
        }.get(name)

    def validate_safety(self) -> None:
        """Enforce loopback-only publication (SEC-1) and live-model opt-in.

        Raises UnsafeSettingsError on any violation. Called by the app factory
        before the server binds, and directly from tests.
        """
        problems: list[str] = []
        if not _is_loopback(self.AGORA_API_HOST):
            problems.append(f"SEC-1: AGORA_API_HOST must be loopback (got {self.AGORA_API_HOST!r})")

        # SEC-1/SEC-4 local trust domain: loopback plus the operator's explicit
        # AGORA_TRUSTED_LOCAL_HOSTS (ADR-0035). The API *publication* above stays
        # loopback-only in every mode — only container-to-container and
        # container-to-host *destinations* may be admitted, and only by name.
        def _local_trust(host: str) -> bool:
            return _is_loopback(host) or host.lower() in self.trusted_local_hosts()

        for name in ("AGORA_DATABASE_URL", "DBOS_SYSTEM_DATABASE_URL"):
            host = _url_host(getattr(self, name))
            if not _local_trust(host):
                problems.append(f"SEC-1: {name} host must be loopback or explicitly trusted (got {host!r})")
        if self.AGORA_SEARCH_PROVIDER == "searxng":
            host = _url_host(self.AGORA_SEARXNG_URL)
            if not _local_trust(host):
                problems.append(f"SEC-4: SearXNG must be internal loopback or trusted (got {host!r})")
        # ADR-0088: fallback providers are internal services on the same
        # §12.2 pin discipline — unknown names and non-trusted destinations
        # fail closed at startup, never silently ignored.
        for name in self.search_fallbacks():
            url = self.search_fallback_url(name)
            if url is None:
                problems.append(f"SEC-4: unknown search fallback {name!r}")
                continue
            host = _url_host(url)
            if not _local_trust(host):
                problems.append(
                    f"SEC-4: search fallback {name!r} must be internal loopback or trusted (got {host!r})"
                )
        # ADR-0089: Forage (merged-primary browser leg) is an internal
        # service on the same §12.2 pin discipline — a non-trusted
        # destination fails closed at startup.
        if self.AGORA_FORAGE_URL and self.AGORA_SEARCH_PROVIDER == "searxng":
            host = _url_host(self.AGORA_FORAGE_URL)
            if not _local_trust(host):
                problems.append(f"SEC-4: Forage must be internal loopback or trusted (got {host!r})")
        if not self.AGORA_MODEL_FAKE:
            host = _url_host(self.AGORA_MODEL_BASE_URL)
            if not _local_trust(host):
                problems.append(
                    f"SEC-4: live model endpoint must be loopback or the operator-validated "
                    f"host route (got {host!r}; §2.3)"
                )
        # P9.1 / ADR-0036: the embedding endpoint is local-only (no cloud
        # fallback for future embeddings, §10.6). When enabled it must sit
        # inside the same trust domain as the model endpoint.
        if self.AGORA_EMBED_BASE_URL:
            host = _url_host(self.AGORA_EMBED_BASE_URL)
            if not host or not _local_trust(host):
                problems.append(
                    f"SEC-4: embedding endpoint must be loopback or explicitly trusted "
                    f"(got {host!r}; §10.6 no cloud embeddings)"
                )
            if not self.AGORA_EMBED_MODEL:
                problems.append("SEC-4: AGORA_EMBED_MODEL is required when AGORA_EMBED_BASE_URL is set")
        # ADR-0040 (P9.5): the render deadline must fit the §12.3(11)
        # fetch-deadline envelope the operator configured (defense in depth:
        # a misconfigured render budget cannot outlive the total deadline).
        if self.AGORA_FETCH_BROWSER_DEADLINE_S > self.AGORA_FETCH_TOTAL_DEADLINE_S:
            problems.append(
                "SEC-4: AGORA_FETCH_BROWSER_DEADLINE_S must be <= AGORA_FETCH_TOTAL_DEADLINE_S "
                "(the render budget fits the fetch-deadline envelope)"
            )
        # §12.3 note: the loopback fetch fixture exemption is test-only.
        if self.AGORA_FETCH_ALLOW_LOCAL_FIXTURES and self.AGORA_ENV != "dev":
            problems.append(
                "SEC-4: AGORA_FETCH_ALLOW_LOCAL_FIXTURES is a test-only exemption "
                "(production startup rejects it)"
            )
        if self.AGORA_FETCH_MAX_COMPRESSED_BYTES < self.AGORA_FETCH_MAX_BYTES:
            problems.append("SEC-4: AGORA_FETCH_MAX_COMPRESSED_BYTES must be >= AGORA_FETCH_MAX_BYTES")
        # §19.3: the thermal guard's hysteresis band must be positive.
        if self.AGORA_GPU_PAUSE_TEMP_C <= self.AGORA_GPU_RESUME_TEMP_C:
            problems.append(
                "SEC-4: AGORA_GPU_PAUSE_TEMP_C must be above AGORA_GPU_RESUME_TEMP_C "
                "(thermal hysteresis, §19.3)"
            )
        self._token_policy_ok(problems)
        if problems:
            raise UnsafeSettingsError("; ".join(problems))

    def _token_policy_ok(self, problems: list[str]) -> bool:
        """§16.1 token policy: reject placeholder tokens; prod requires a
        real >= 32-byte operator token (dev loopback auto-login is exempt)."""
        from agora.auth import is_placeholder_token

        token = self.AGORA_OPERATOR_TOKEN
        if token and is_placeholder_token(token):
            problems.append("SEC-1: placeholder/example operator token rejected (§16.1)")
            return False
        if not token and self.AGORA_ENV != "dev":
            problems.append("SEC-1: non-dev deployment requires AGORA_OPERATOR_TOKEN (>= 32 bytes)")
            return False
        if not token and self.AGORA_DEV_AUTOLOGIN and not _is_loopback(self.AGORA_API_HOST):
            problems.append("SEC-1: dev autologin requires a loopback host")
            return False
        return True


def _url_host(url: str) -> str:
    parsed = urlparse(url)
    return parsed.hostname or ""


def endpoint_in_trust_domain(settings: AgoraSettings, endpoint: str) -> bool:
    """ADR-0041 (P9.6): is a profile model endpoint inside the trust domain?

    The same SEC-4 rule the model/search/embed endpoints get in
    ``validate_safety`` — ``http(s)`` only, host loopback or in the
    operator's explicit ``AGORA_TRUSTED_LOCAL_HOSTS`` — applied at the
    profile surface (create/PATCH) and re-applied at dispatch (defense in
    depth: a row predating the gate or a mis-edit cannot egress).
    """
    parsed = urlparse(endpoint)
    host = parsed.hostname or ""
    if parsed.scheme not in ("http", "https") or not host:
        return False
    return _is_loopback(host) or host.lower() in settings.trusted_local_hosts()


def _split_csv(value: str) -> list[str]:
    """Split a comma-separated settings list; trims blanks, preserves order."""
    return [part.strip() for part in value.split(",") if part.strip()]


def load_settings(env: str | None = None) -> AgoraSettings:
    """Load and safety-validate settings. `env` is an explicit override (tests)."""
    data = {}
    if env is not None:
        data["AGORA_ENV"] = env
    try:
        s = AgoraSettings(**data) if data else AgoraSettings()  # type: ignore[arg-type]
    except ValidationError as e:
        raise UnsafeSettingsError(f"settings schema violation: {e}") from e
    s.validate_safety()
    return s


class HealthStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    env: str
    model_fake: bool
    search_provider: str
    database: str = "unknown"
