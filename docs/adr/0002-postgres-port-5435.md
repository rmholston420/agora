# ADR 0002: Local port amendments (PostgreSQL 5433 -> 5435, SearXNG 8888 -> 8889)

**Date:** 2026-11-20
**Status:** Accepted (operator-approved during T0.2)
**Deciders:** operator

## Context
Spec §2.5 assigns Agora's PostgreSQL the loopback host port 5433. On this workstation
127.0.0.1:5433 is occupied by the Hindsight memory postgres instance
(`~/.pg0/instances/hindsight-embed-hermes`, live since 2026-11-09), a running service
of the agent stack that must not be stopped. `rootlessport` therefore cannot bind 5433.

## Decision
Agora's PostgreSQL is published at **127.0.0.1:5435** (container 5432 unchanged) and
the optional SearXNG debug port at **127.0.0.1:8889** (container 8080 unchanged) on
this workstation. All configuration, scripts, tests, and documentation use 5434.
The spec's 5433 remains the canonical default for workstations where it is free; this
ADR records the local amendment.

## Requirement amendments
| Original requirement | Replacement | Rationale |
|---|---|---|
| §2.5 ports table: PostgreSQL `127.0.0.1:5433` | `127.0.0.1:5435` on this host | 5433 AND 5434 occupied by Hindsight memory services (hindsight-embed-hermes, hindsight) |
| §20.1 env template: `AGORA_DATABASE_URL` / `DBOS_SYSTEM_DATABASE_URL` port 5433 | port 5435 | same |
| §2.5 ports table: SearXNG debug `127.0.0.1:8888` | `127.0.0.1:8889` on this host | 8888 occupied by an unidentifiable listener |

## Migration implications
None — first deployment, no existing Agora data.

## Acceptance tests
- `scripts/dev-up.sh` verifies both databases queryable on 127.0.0.1:5435 (loopback-only).
- No Agora container binds 5433 (verified: Hindsight remains untouched and healthy).

## Operator approval
2026-11-20: operator selected "next free" via clarification (5434 proposed); 5434 was in fact also
occupied by the Hindsight `hindsight` instance, so 5435 (first actually-free port) was used.
