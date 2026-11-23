# ADR-0041: External-agent adapters (P9.6)

**Status:** ACCEPTED (operator blanket pre-approval for P9, 2026-11-22)
**Date:** 2026-11-22
**Extends spec §25 ("external-agent adapters" deferred-extension boundary),
§10.6/§10.7 (local inference, no cloud fallback; live adapter), §6.2 (frozen
per-agent run snapshot), §21.5 (per-profile capability gate), §16.2 (profile
commands). Lifts the §25 boundary — approved P9 tasks may extend it (§1.4
non-goals).**

## Context

Every run member is bound at run start to a **frozen**
`model_profile_versions` row (P9.2: `profile_overrides` can bind a member to
any version, spanning multiple profile families). That row carries an
`endpoint` column — the URL that row's capability suite was tested against
(`services/capability_test.py` builds `LiveCapabilityProbe(profile.endpoint,
…)`).

**But dispatch never reads it.** `worker._make_gateway` builds ONE
`LiveGateway(settings.AGORA_MODEL_BASE_URL, settings.AGORA_MODEL_API_KEY, …)`
at boot, and `workflow` dispatches every activation through that single
client with `profile_model = context.profile_model`. The profile's own
endpoint is dead weight at dispatch time: P9.2 "multiple profile families"
could vary model name, sampling, limits, and capability-gate identity — but
every request physically went to the one boot-time URL.

"External-agent adapters" is therefore spec-faithfully read as: **a run
member bound to a profile version whose endpoint is a *different*
OpenAI-compatible local endpoint (another llama.cpp / vLLM / agent runtime
served inside the trust domain) dispatches its model calls to that frozen
endpoint** — under the existing per-version §21.5 capability gate and the
existing live-authorization tripwire. An "external agent" is an
externally-served model runtime, not a foreign process Agora spawns (spawning
agents is a §1.4 non-goal; the adapter is HTTP only, like every other model
call).

### The latent hole this must close first

`ModelProfileCreate.endpoint` is `Field(min_length=1, max_length=512)` with
**no trust-domain validation**. ADR-0037 states the endpoint is
"constrained to the trust domain by the SEC-4 check at profile *creation*
time" — that check does not exist in `api/model_profiles.py` (verified: no
`_is_loopback`/`trusted_local` reference in the profile create/patch paths).
Today this is latent only because dispatch ignores the endpoint. The moment
this ADR routes requests to `profile.endpoint`, an unvalidated operator-input
URL is an SSRF/egress hole. **The trust gate and the dispatch path land in
the same task; neither ships without the other.**

## Decision

### 1. Trust-domain validation at profile create + PATCH (the gate ADR-0037
promised)

`api/schemas`/`api/model_profiles`: on `POST /api/model-profiles` (create)
and `PATCH …/versions` (new version), the `endpoint` MUST be an
`http(s)://` URL whose host is loopback or in the operator's
`AGORA_TRUSTED_LOCAL_HOSTS` (the same `_is_loopback` +
`trusted_local_hosts()` helpers `settings.validate_safety` uses for the
model/search/embed endpoints). Violation → `validation_error` (422), the
same stable top-level error contract. This is the SEC-4 sibling of the
existing `AGORA_MODEL_BASE_URL` check, applied at the operator surface where
the URL is actually chosen.

### 2. Dispatch routes to the frozen profile endpoint

`workflow` model step: resolve the dispatch target from the frozen profile
version's `endpoint`:

- **Default endpoint** (equals `AGORA_MODEL_BASE_URL`, rtrims `/`): the
  existing shared boot-time gateway — the hot path, unchanged.
- **External endpoint** (anything else in the trust domain): an
  on-demand `LiveGateway(endpoint, AGORA_MODEL_API_KEY, capability_ok=<the
  existing per-version gate>)` constructed for this dispatch. The per-call
  httpx client is short-lived (one `complete` per request), matching the
  existing `LiveGateway` design; no long-lived pool is introduced.

Resolution is a PURE function (`dispatch_target`) so it is unit-test
without HTTP: given (profile endpoint, settings, live capability ok) it
returns ``(gateway, dispatch_endpoint, untrusted)`` — the shared gateway
(``None`` = keep the caller's) or a fresh per-call gateway, the recorded
endpoint, and an untrusted flag the caller turns into a typed
`model_error`. Defense in depth: the endpoint is re-validated against the
trust domain at dispatch (not only at profile creation) — a profile row
predating this ADR, or a mis-edit, cannot egress.

### 3. Gates unchanged and still authoritative

- **§21.5 per-version capability gate** (`_profile_capability_ok`): an
  external endpoint's profile version is dispatchable only with a USABLE
  `capability_reports` row for *exactly that version* — same as the built-in
  endpoint. The external runtime must earn its report the hard way (the
  fingerprinted live suite against its own URL).
- **Live authorization**: external dispatch is live dispatch. It proceeds
  only when the worker runs live-authorized (`AGORA_LIVE_DISPATCH` / the
  capability tripwire), identical to today's live path.
- **No new egress**: endpoints are confined to loopback + the operator's
  explicit trust list (§10.6 "never cloud fallback" preserved — a public
  host is rejected at profile create and re-rejected at dispatch).

### 4. Secrets

No per-endpoint key. All trust-domain endpoints share the single
operator-configured `AGORA_MODEL_API_KEY` (they are the operator's own local
servers; the key is the trust-domain credential, never stored per row).

### 5. Fake mode

`FakeGateway` is unchanged — fake mode has no real endpoints, so an
external-profile run in fake mode dispatches to the fake like every other
run (fake mode is a development path; it makes no HTTP calls by definition).

### 6. Audit: record the dispatch endpoint

`model_responses` gains a nullable `endpoint` column recording the URL the
request was physically sent to (the default endpoint is recorded too — the
column is uniform). This is the audit referent for "which agent/endpoint did
this decision": §9.3 reuse and the inspector can show provenance without
re-deriving it. (Nullable + `server_default`-free: pre-P9.6 rows are NULL =
boot-time endpoint; the column is additive, no data backfill.)

## Consequences / permission analysis

| Concern | Change | Mitigation |
|---|---|---|
| SSRF / egress | profile `endpoint` becomes a dispatch target | trust-domain validation at create+PATCH **and** re-validated at dispatch; non-loopback non-trusted host → `validation_error` |
| Cloud fallback (§10.6) | a remote URL could now be reached | same trust gate — public hosts are rejected; "never cloud fallback" holds |
| Capability gaming (§21.5) | a weak external model could be bound | per-version USABLE report required for that exact version, earned by the live suite against its own URL |
| Live-authorization drift | external = live | identical `AGORA_LIVE`/`AGORA_LIVE_AUTH` tripwire; no separate switch |
| Credential exposure | more URLs receive the API key | one operator key for the local trust domain only; never per-row |
| At-most-once effects (§4) | no change | dispatch is the same step; `model_responses` reuse + logical-key dedup untouched |
| Concurrency / budget (§11) | no change | external dispatch acquires the same inference slot + token reservation |

## Migration plan

One additive Alembic revision (head after `p94of`): `ADD COLUMN
model_responses.endpoint TEXT NULL` (nullable, no default, no backfill) + the
ORM column in lockstep. Additive-only; existing rows are NULL. The
add/drop are guarded (idempotent) so the disposable `create_all` test path —
where the initial migration already materializes the column — does not
hard-fail (the standing migration rule, same guards as ADR-0036's p91emb).
Downgrade drops the column (dev schema is disposable).
No enum change, no data change.

## Acceptance

1. Profile create/PATCH rejects a non-loopback, non-trusted endpoint with
   `validation_error` (unit + integration, TestClient against dev DB).
2. `dispatch_target` (pure): default endpoint → shared gateway (`None`);
   external trust-domain endpoint → on-demand gateway; non-trusted endpoint
   → untrusted flag (→ typed `model_error`); live capability not ok →
   blocked. Unit.
3. Integration: a profile version pointing at a *second* local endpoint
   (dev fixture) routes its dispatch to that endpoint (asserted via the
   recorded `model_responses.endpoint` + a stub server), and a version with
   no USABLE capability report is blocked before any dispatch.
4. Full unit regression green; ruff + mypy clean.

## Notes

- Corrects ADR-0037's "constrained … at profile creation time" claim: that
  check now actually exists (Decision 1).
- The adapter is HTTP only. Agora does not spawn, sandbox, or supervise the
  external runtime (a §1.4 non-goal); it treats it exactly as it treats its
  own `:8090` — a capability-gated local inference endpoint.
