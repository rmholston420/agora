# ADR-0026: Dev evidence fixture on loopback + repair probe via framing objective

**Date:** 2026-11-22
**Status:** Accepted
**Phase:** P6 (Functional MVP) — §1.2 check 4

## Context

§1.2 check 4 requires the operator-visible loop: an agent post cites a passage, and the UI opens the citation to the exact stored passage with its verification mode. In fake mode the platform must still exercise the REAL injection pipeline (fetch → extract → segment → grant → passage), and §16.6 sanctions "Fake search and HTTP fixtures cover normal documents … Seed controls fake behavior."

The T4.4 repair-visibility e2e also depended on the shared dev DB happening to hold an `invalid_output` activation inside the activation list endpoint's newest-500 window (§16.2 caps the list at 500, no offset) — a discovery strategy that silently breaks as the dev DB grows.

## Decision

1. **`DevEvidenceFixtureServer`** (`tools/dev_fixture.py`): a loopback-only HTTP server started by the dev worker in fake mode, serving the §16.6 evidence document on `AGORA_DEV_FIXTURE_PORT` (default 8631). It binds BOTH loopback families (`127.0.0.1` and `::1`) because the transport connects to the FIRST `getaddrinfo` result and hosts differ on IPv6 preference; a non-loopback bind literal is a startup failure. A busy port is a startup failure, never a silent fallback.

2. **Citation source is the request's own context** (§21.2): the dev fake's `INDEPENDENT`/`FOLLOWUP` batch cites the passage it can see in its own rendered evidence section (`PassageItem.id` is now rendered as the row key) — a verbatim ≤60-char ASCII run of the stored passage text, so it always verifies `exact_match` (§13.1). No global state.

3. **Repair probe** (§16.6 "Seed controls fake behavior"): when the framing objective contains the sentinel `AGORA_E2E_REPAIR_PROBE`, the dev fake returns malformed batch JSON for the first two physical attempts of each logical key and a valid batch on the third, driving the REAL `AttemptRunner` repair loop (`invalid_output, invalid_output, ok`) into a fresh activation the T4.4 e2e finds via the room-scoped activation list — the e2e no longer depends on drifted shared-DB state.

4. **SSRF port exemption unchanged**: the parse-time non-default-port exemption admits only the literal hostname `localhost` (T-SSRF pins); the e2e fixture URL therefore uses `localhost:<port>`, not `127.0.0.1:<port>` — the latter is rejected `non_default_port` by design before the resolve-time loopback exemption runs.

## Consequences

- Fake mode is network-hermetic except for the loopback fixture the operator explicitly injects; the `HardenedFetcher` is wired to the injection processor by the worker and `AGORA_FETCH_ALLOW_LOCAL_FIXTURES=true` is a `.env.local` dev setting only (unit tests pin the default `False`).
- Two `evidence_injected` events exist by design: the API accept-receipt (`{result, command}`) and the worker completion (`{source_version_id, grant_id}`); clients polling for completion must filter on `source_version_id`.
