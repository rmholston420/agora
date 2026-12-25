"""T2.2 OpenAPI contract test (spec §16.2).

The spec defines the full endpoint table. T2.2 ships the P2 scope (session,
profiles, agents, rooms, runs, health). The remaining rows are deferred to
later tasks (T2.3 stream/SSE, T2.4 commands, T3+ threads/claims/activations,
T5+ passages/sources, T7+ telemetry/gpu, T7.x capability runtime).

This test pins the contract:
  1. every implemented path+method is in the §16.2 table (no off-table routes
     except the documented unauthenticated ops endpoints /api/version and docs);
  2. every §16.2 row is either implemented now (P2 scope) or listed as
     deferred with its owning task — so nothing in the table is silently
     dropped;
  3. the P2-scope rows are all present.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=os.environ.get(
            "AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
        ),
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


# (method, path) pairs from spec §16.2 — the full contract.
SPEC_TABLE: set[tuple[str, str]] = {
    ("POST", "/api/session"),
    ("GET", "/api/session"),
    ("DELETE", "/api/session"),
    ("GET", "/api/model-profiles"),
    ("POST", "/api/model-profiles"),
    ("GET", "/api/model-profiles/{id}"),
    ("PATCH", "/api/model-profiles/{id}"),
    ("POST", "/api/model-profiles/{id}/capability-test"),
    ("GET", "/api/capability-reports/{id}"),
    # ADR-0079: sampling-control verification records (gate open path).
    ("POST", "/api/model-profiles/{id}/verify-control"),
    ("GET", "/api/model-profiles/{id}/verifications"),
    ("GET", "/api/agents"),
    ("POST", "/api/agents"),
    ("GET", "/api/agents/{id}"),
    ("PATCH", "/api/agents/{id}"),
    ("GET", "/api/rooms"),
    ("POST", "/api/rooms"),
    ("GET", "/api/rooms/{id}"),
    ("POST", "/api/rooms/{id}/members"),
    ("DELETE", "/api/rooms/{id}/members"),
    ("POST", "/api/rooms/{id}/frame"),
    ("POST", "/api/rooms/{id}/runs"),
    ("GET", "/api/rooms/{id}/runs"),  # U05: completed-run reload after room goes idle
    ("GET", "/api/runs/{id}"),
    ("GET", "/api/runs/{id}/summary"),
    ("GET", "/api/runs/{id}/synthesis"),
    ("GET", "/api/rooms/{id}/threads"),  # T4.3
    ("GET", "/api/threads/{id}/posts"),  # T4.3
    # --- deferred rows (owning task in comment) ---
    ("GET", "/api/rooms/{id}/claims"),  # T5.6 (implemented)
    ("GET", "/api/claims/{id}"),  # T5.6 (implemented)
    ("GET", "/api/passages/{id}"),  # T5.6 (implemented)
    ("GET", "/api/sources/{id}"),  # T5.6 (implemented)
    ("GET", "/api/activations"),  # T4.4 (implemented)
    ("GET", "/api/activations/{id}"),  # T4.4 (implemented)
    ("GET", "/api/rooms/{id}/events"),  # T2.3 (implemented)
    ("GET", "/api/rooms/{id}/stream"),  # T2.3 (implemented)
    ("POST", "/api/rooms/{id}/commands/{id}"),  # T2.4 (implemented)
    ("GET", "/api/commands/{id}"),  # T2.4 (implemented)
    ("POST", "/api/global/kill"),  # T2.4 (implemented)
    ("GET", "/api/global/state"),  # T2.4 (implemented)
    ("POST", "/api/global/clear-hold"),  # T2.4 (implemented)
    ("GET", "/api/telemetry/gpu"),  # T7.2
    ("GET", "/api/health/live"),  # T2.1 (done)
    ("GET", "/api/health"),  # T2.1 (done)
    # --- SOC-10 social API (ADR-0064): 26 routes / 25 paths ---
    # forum reads
    ("GET", "/api/rooms/{id}/forum"),  # SOC-10 10a
    ("GET", "/api/rooms/{id}/forum/renewal"),  # SOC-10 10a
    ("GET", "/api/rooms/{id}/scope-report"),  # SOC-10 10a
    ("POST", "/api/rooms/{id}/policy-versions"),  # SOC 5.3 (ADR-0076)
    # proposals + ballots
    ("GET", "/api/rooms/{id}/proposals"),  # SOC-10 10b
    ("GET", "/api/rooms/{id}/proposals/{id}"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/submit"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/revise"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/withdraw"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/ballots"),  # SOC-10 10b
    ("GET", "/api/rooms/{id}/ballots/{id}"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/votes"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/votes/{id}/withdraw"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/close"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/cancel"),  # SOC-10 10b
    # research authorization + launch (SOC-G4 / SOC-G2 gated)
    ("POST", "/api/rooms/{id}/research/challenges"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/challenges/{id}/confirm"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/authorizations/{id}"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/authorizations/{id}/launch"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/authorizations/{id}/revoke"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches/{id}"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches/{id}/publications"),  # SOC-10 10d
    # publication (SOC-G4 gated)
    ("POST", "/api/rooms/{id}/research/launches/{id}/publications/approve"),  # SOC-10 10d
    ("POST", "/api/rooms/{id}/research/publications/{id}/publish"),  # SOC-10 10d
    ("GET", "/api/rooms/{id}/research/publications/{id}"),  # SOC-10 10d
    # --- SDX (AGORA-EXT-SDX-1.0 §13): S1 lineage + roles (ADR-SDX-001/002) ---
    ("GET", "/api/model-lineages"),  # SDX §13
    ("PUT", "/api/model-profiles/{id}/lineage"),  # SDX §13 (operator correction)
    ("GET", "/api/rooms/{id}/roles"),  # SDX §13
    ("POST", "/api/rooms/{id}/roles"),  # SDX §13
    ("POST", "/api/rooms/{id}/roles/{id}/end"),  # SDX §13
    ("GET", "/api/rooms/{id}/role-rotation-policies"),  # SDX §13
    ("POST", "/api/rooms/{id}/role-rotation-policies"),  # SDX §13
    # SDX S2 (ADR-SDX-005/006): stances + sealed ballots (§13).
    ("GET", "/api/targets/{id}/{id}/stances"),  # SDX §13
    ("GET", "/api/rooms/{id}/ballots/{id}/seal-status"),  # SDX §13
    # SDX S3 (ADR-SDX-007): dynamics overview + intervention policy (§13).
    ("GET", "/api/rooms/{id}/dynamics/metrics"),  # SDX §13
    ("GET", "/api/rooms/{id}/dynamics/alerts"),  # SDX §13
    ("GET", "/api/rooms/{id}/dynamics/summary"),  # SDX §13
    ("GET", "/api/rooms/{id}/dynamics/graph"),  # SDX §13
    ("POST", "/api/rooms/{id}/dynamics/alerts/{id}/ack"),  # SDX §13
    ("GET", "/api/rooms/{id}/intervention-policy"),  # SDX §13
    ("POST", "/api/rooms/{id}/intervention-policy"),  # SDX §13
    # SDX S4 (ADR-SDX-008): moderation norms + queue (§13).
    ("GET", "/api/rooms/{id}/norms"),  # SDX §13
    ("POST", "/api/rooms/{id}/norms"),  # SDX §13
    ("GET", "/api/rooms/{id}/moderation/cases"),  # SDX §13
    ("POST", "/api/moderation/cases/{id}/actions"),  # SDX §13
    ("POST", "/api/moderation/appeals/{id}:decide"),  # SDX §13
    # SDX S5 (ADR-SDX-011): standing + operator ratings (§13).
    ("GET", "/api/rooms/{id}/standing"),  # SDX §13
    ("POST", "/api/ratings"),  # SDX §13
    ("GET", "/api/rooms/{id}/dynamics/eval-report"),  # SDX §13
}

# P2 scope: what T2.2 implements today.
P2_SCOPE: set[tuple[str, str]] = {
    ("POST", "/api/session"),
    ("GET", "/api/session"),
    ("DELETE", "/api/session"),
    ("GET", "/api/model-profiles"),
    ("POST", "/api/model-profiles"),
    ("GET", "/api/model-profiles/{id}"),
    ("PATCH", "/api/model-profiles/{id}"),
    ("POST", "/api/model-profiles/{id}/capability-test"),
    ("GET", "/api/capability-reports/{id}"),
    # ADR-0079: sampling-control verification records (gate open path).
    ("POST", "/api/model-profiles/{id}/verify-control"),
    ("GET", "/api/model-profiles/{id}/verifications"),
    ("GET", "/api/agents"),
    ("POST", "/api/agents"),
    ("GET", "/api/agents/{id}"),
    ("PATCH", "/api/agents/{id}"),
    ("GET", "/api/rooms"),
    ("POST", "/api/rooms"),
    ("GET", "/api/rooms/{id}"),
    ("POST", "/api/rooms/{id}/members"),
    ("DELETE", "/api/rooms/{id}/members"),
    ("POST", "/api/rooms/{id}/frame"),
    ("POST", "/api/rooms/{id}/runs"),
    ("GET", "/api/rooms/{id}/runs"),  # U05: completed-run reload after room goes idle
    ("GET", "/api/runs/{id}"),
    ("GET", "/api/runs/{id}/summary"),
    ("GET", "/api/runs/{id}/synthesis"),
    ("GET", "/api/rooms/{id}/threads"),  # T4.3
    ("GET", "/api/threads/{id}/posts"),  # T4.3
    ("GET", "/api/rooms/{id}/claims"),  # T5.6
    ("GET", "/api/claims/{id}"),  # T5.6
    ("GET", "/api/passages/{id}"),  # T5.6
    ("GET", "/api/sources/{id}"),  # T5.6
    ("GET", "/api/activations"),  # T4.4
    ("GET", "/api/activations/{id}"),  # T4.4
    ("GET", "/api/rooms/{id}/events"),  # T2.3
    ("GET", "/api/rooms/{id}/stream"),  # T2.3
    ("POST", "/api/rooms/{id}/commands/{id}"),  # T2.4
    ("GET", "/api/commands/{id}"),  # T2.4
    ("POST", "/api/global/kill"),  # T2.4
    ("GET", "/api/global/state"),  # T2.4
    ("POST", "/api/global/clear-hold"),  # T2.4
    ("GET", "/api/telemetry/gpu"),  # T7.2
    ("GET", "/api/health/live"),
    ("GET", "/api/health"),
    # --- SOC-10 social API (ADR-0064): 26 routes / 25 paths (implemented) ---
    ("GET", "/api/rooms/{id}/forum"),  # SOC-10 10a
    ("GET", "/api/rooms/{id}/forum/renewal"),  # SOC-10 10a
    ("GET", "/api/rooms/{id}/scope-report"),  # SOC-10 10a
    ("POST", "/api/rooms/{id}/policy-versions"),  # SOC 5.3 (ADR-0076, implemented)
    ("GET", "/api/rooms/{id}/proposals"),  # SOC-10 10b
    ("GET", "/api/rooms/{id}/proposals/{id}"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/submit"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/revise"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/withdraw"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/proposals/{id}/ballots"),  # SOC-10 10b
    ("GET", "/api/rooms/{id}/ballots/{id}"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/votes"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/votes/{id}/withdraw"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/close"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/ballots/{id}/cancel"),  # SOC-10 10b
    ("POST", "/api/rooms/{id}/research/challenges"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/challenges/{id}/confirm"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/authorizations/{id}"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/authorizations/{id}/launch"),  # SOC-10 10c
    ("POST", "/api/rooms/{id}/research/authorizations/{id}/revoke"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches/{id}"),  # SOC-10 10c
    ("GET", "/api/rooms/{id}/research/launches/{id}/publications"),  # SOC-10 10d
    ("POST", "/api/rooms/{id}/research/launches/{id}/publications/approve"),  # SOC-10 10d
    ("POST", "/api/rooms/{id}/research/publications/{id}/publish"),  # SOC-10 10d
    ("GET", "/api/rooms/{id}/research/publications/{id}"),  # SOC-10 10d
    # SDX S1 (implemented): lineage + roles (§13).
    ("GET", "/api/model-lineages"),
    ("PUT", "/api/model-profiles/{id}/lineage"),
    ("GET", "/api/rooms/{id}/roles"),
    ("POST", "/api/rooms/{id}/roles"),
    ("POST", "/api/rooms/{id}/roles/{id}/end"),
    ("GET", "/api/rooms/{id}/role-rotation-policies"),
    ("POST", "/api/rooms/{id}/role-rotation-policies"),
    # SDX S2 (implemented): stances + sealed ballots (§13).
    ("GET", "/api/targets/{id}/{id}/stances"),
    ("GET", "/api/rooms/{id}/ballots/{id}/seal-status"),
    # SDX S3 (implemented): dynamics overview + intervention policy (§13).
    ("GET", "/api/rooms/{id}/dynamics/metrics"),
    ("GET", "/api/rooms/{id}/dynamics/alerts"),
    ("GET", "/api/rooms/{id}/dynamics/summary"),
    ("GET", "/api/rooms/{id}/dynamics/graph"),
    ("POST", "/api/rooms/{id}/dynamics/alerts/{id}/ack"),
    ("GET", "/api/rooms/{id}/intervention-policy"),
    ("POST", "/api/rooms/{id}/intervention-policy"),
    # SDX S4 (implemented): moderation norms + queue (§13).
    ("GET", "/api/rooms/{id}/norms"),
    ("POST", "/api/rooms/{id}/norms"),
    ("GET", "/api/rooms/{id}/moderation/cases"),
    ("POST", "/api/moderation/cases/{id}/actions"),
    ("POST", "/api/moderation/appeals/{id}:decide"),
    # SDX S5 (ADR-SDX-011): standing + operator ratings (§13).
    ("GET", "/api/rooms/{id}/standing"),
    ("POST", "/api/ratings"),
    ("GET", "/api/rooms/{id}/dynamics/eval-report"),
}

# Unauthenticated ops endpoints that are not in the §16.2 table but are
# documented as minimal ops routes (§16.1 notes /api/version, docs).
ALLOWED_EXTRA: set[tuple[str, str]] = {
    ("GET", "/api/version"),
    # Operator-only self-management surface (native preflight / backlog /
    # debate launch+stop / drain), intentionally off the §16.2 public table.
    ("GET", "/api/operator/preflight"),
    ("GET", "/api/operator/backlog"),
    ("POST", "/api/operator/debate"),
    ("GET", "/api/operator/debate/{id}"),
    ("POST", "/api/operator/debate/{id}/stop"),
    ("POST", "/api/operator/drain"),
    # ADR-0093 GAL evidence layer (flag-gated operator surface).
    ("POST", "/api/appraisals"),
    ("GET", "/api/appraisals"),
    ("POST", "/api/dependency-edges"),
    ("GET", "/api/dependency-edges"),
    ("POST", "/api/model-definitions"),
    ("POST", "/api/model-runs"),
    ("GET", "/api/model-runs"),
    # ADR-0090/0091/0092 operator surfaces landed without allowlist entries.
    ("POST", "/api/evidence-gather"),
    ("GET", "/api/evidence-gather/{id}"),
    ("POST", "/api/evidence-watch"),
    ("GET", "/api/evidence-watch"),
    ("POST", "/api/evidence-watch/{id}/scan"),
    ("GET", "/api/evidence-watch/{id}/alerts"),
    ("GET", "/api/experiments"),
    ("GET", "/api/experiments/{id}"),
    ("POST", "/api/experiments/{id}/approve"),
    ("POST", "/api/experiments/{id}/launch"),
    ("POST", "/api/experiments/{id}/result"),
    ("GET", "/api/experiments/{id}/runs"),
}


def _normalize(path: str) -> str:
    """Collapse concrete param names to {id} so the spec's generic {id}
    matches the implementation's descriptive names ({room_id} etc.)."""
    import re

    return re.sub(r"\{[^}]+\}", "{id}", path)


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": "127.0.0.1:8400", "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


def test_p2_scope_all_implemented(client: TestClient) -> None:
    spec = client.get("/api/openapi.json").json()
    implemented: set[tuple[str, str]] = set()
    for path, ops in spec["paths"].items():
        for method in ops:
            if method in ("get", "post", "patch", "delete", "put"):
                implemented.add((method.upper(), _normalize(path)))

    missing = P2_SCOPE - implemented
    assert not missing, f"P2 scope routes missing from OpenAPI: {sorted(missing)}"


def test_no_off_table_routes(client: TestClient) -> None:
    spec = client.get("/api/openapi.json").json()
    implemented: set[tuple[str, str]] = set()
    for path, ops in spec["paths"].items():
        for method in ops:
            if method in ("get", "post", "patch", "delete", "put"):
                implemented.add((method.upper(), _normalize(path)))

    off_table = implemented - SPEC_TABLE - ALLOWED_EXTRA
    assert not off_table, f"Implemented routes not in the §16.2 table: {sorted(off_table)}"


def test_every_spec_row_accounted_for(client: TestClient) -> None:
    """Every §16.2 row is either implemented (P2) or a known deferred row."""
    spec = client.get("/api/openapi.json").json()
    implemented: set[tuple[str, str]] = set()
    for path, ops in spec["paths"].items():
        for method in ops:
            if method in ("get", "post", "patch", "delete", "put"):
                implemented.add((method.upper(), _normalize(path)))

    # The table minus the P2 scope is the deferred set — all must be present
    # in the table (trivially) and NOT yet implemented (guards against an
    # accidental early implementation that the P2 scope list doesn't cover).
    deferred = SPEC_TABLE - P2_SCOPE - ALLOWED_EXTRA
    early = implemented & deferred
    assert not early, f"Deferred §16.2 rows unexpectedly implemented: {sorted(early)}"


def test_openapi_export_reachable(client: TestClient) -> None:
    r = client.get("/api/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    assert "paths" in spec
    assert spec["openapi"].startswith("3.")
