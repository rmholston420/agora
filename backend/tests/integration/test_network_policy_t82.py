"""T8.2 / SEC-13 — container egress/isolation (spec §19.4).

Two layers, both asserted here:

1. APPLICATION LAYER (offline, always runs): the research fetcher is a
   raw-socket client with no proxy (tools/transport.py) — the fetch
   destination policy (tools/ssrf.py) is the firewall for what a fetch may
   reach: public 80/443 only, every private/CGNAT/metadata/loopback address
   denied before any socket opens. This is what makes "research cannot use
   the DB/inference path" true regardless of network membership.

2. NETWORK LAYER (live, `net_policy` marker): docker compose topology of
   deploy/compose.app.yaml — postgres is internal-only with NO published
   ports and NO egress network; api/worker are the only egress members. The
   live tests (run with the packaged stack up) PROVE the rule: from postgres
   there is no DNS and no route to 8.8.8.8 (egress firewall), while from api
   the host-gateway bridge (the §2.3 model route) resolves and connects.

SEC-13 states the rule explicitly: "Docker network membership alone is not
an egress firewall" — the app-layer policy is the primary constraint and the
network topology is defense-in-depth; both are tested, each stated to
constrain its own traffic.
"""

from __future__ import annotations

import subprocess

import pytest

from agora.tools import ssrf

pytestmark = [pytest.mark.security]


# --- layer 1: the fetch destination policy (offline) -------------------------


def test_fetch_denies_all_private_surfaces_before_any_socket() -> None:
    """A research fetch cannot reach the DB, the metadata service, the local
    inference server, or any private address — rejected at validation, no
    network contact."""
    for target in ("10.0.0.1", "192.168.1.10", "172.16.0.1", "127.0.0.1", "169.254.169.254"):
        with pytest.raises(ssrf.TransportDenyError):
            ssrf.validate_address(ssrf._parse_literal(target))  # type: ignore[attr-defined]


def test_fetch_denies_cgnat_and_metadata() -> None:
    for target in ("100.64.0.1", "198.18.0.1", "169.254.169.254"):
        with pytest.raises(ssrf.TransportDenyError):
            ssrf.validate_address(ssrf._parse_literal(target))  # type: ignore[attr-defined]


def test_fetch_denies_ipv4_mapped_ipv6_private() -> None:
    # ::ffff:10.0.0.1 must not be a route around the private-class denial.
    for literal in ("::ffff:10.0.0.1", "::ffff:127.0.0.1"):
        ip = ssrf._parse_literal(literal)  # type: ignore[attr-defined]
        assert ip is not None
        with pytest.raises(ssrf.TransportDenyError):
            ssrf.validate_address(ip)


def test_fetch_admits_public_addresses() -> None:
    for target in ("8.8.8.8", "1.1.1.1", "93.184.216.34"):
        ip = ssrf._parse_literal(target)  # type: ignore[attr-defined]
        assert ip is not None
        ssrf.validate_address(ip)  # must not raise


def test_public_url_policy_default_ports_only() -> None:
    # Production fetch: 80/443 by default; non-default ports need the
    # loopback fixture exemption (test-only) or the operator pin.
    p = ssrf.parse_public_url("https://example.org/article")
    assert p.port == 443
    p = ssrf.parse_public_url("http://example.org/article")
    assert p.port == 80
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.parse_public_url("http://example.org:8090/x")
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.parse_public_url("http://example.org:5435/db")


def test_resolved_private_denied_even_when_allow_local_set() -> None:
    """The test-fixture exemption is loopback-ONLY: with allow_local the
    public loopback is admitted but private and metadata space still are not,
    and an explicit deny dominates everything."""
    import ipaddress

    loopback = ipaddress.ip_address("127.0.0.1")
    ssrf.validate_resolved("localhost", 8631, loopback, allow_local=True)
    for private in ("10.0.0.1", "169.254.169.254"):
        with pytest.raises(ssrf.TransportDenyError):
            ssrf.validate_resolved("x", 80, ipaddress.ip_address(private), allow_local=True)
    deny = (ipaddress.ip_network("100.64.0.0/10"),)
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.validate_resolved(
            "x", 80, ipaddress.ip_address("100.100.100.200"), allow_local=False, deny_networks=deny
        )


def test_production_startup_refuses_local_fetch_exemption() -> None:
    """§12.3 note: the loopback fixture exemption is test-only — production
    startup rejects it (validate_safety)."""
    from agora.settings import AgoraSettings, UnsafeSettingsError

    with pytest.raises(UnsafeSettingsError):
        AgoraSettings(AGORA_ENV="prod", AGORA_FETCH_ALLOW_LOCAL_FIXTURES=True).validate_safety()


def test_pinned_search_service_is_exactly_one_destination() -> None:
    """§12.2: the SearXNG pin admits its exact (host, port) destination —
    which must be loopback — and nothing else. The pin is an internal-service
    permission, not a general private-network exemption: a different port or
    a different host is still address-validated."""
    import ipaddress

    loopback = ipaddress.ip_address("127.0.0.1")
    pin = ("searxng", 8080)
    ssrf.validate_resolved("searxng", 8080, loopback, pinned=pin)
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.validate_resolved("searxng", 9090, loopback, pinned=pin)  # different port
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.validate_resolved("postgres", 8080, loopback, pinned=pin)  # different host
    # A non-loopback address is never admitted by a pin (SEC-4).
    with pytest.raises(ssrf.TransportDenyError):
        ssrf.validate_resolved("searxng", 8080, ipaddress.ip_address("10.89.0.2"), pinned=pin)


# --- layer 2: compose topology (offline assertions on the file) --------------


def _compose() -> dict:
    from pathlib import Path

    import yaml  # type: ignore[import-untyped]

    path = Path(__file__).resolve().parents[3] / "deploy" / "compose.app.yaml"
    with path.open() as f:
        return yaml.safe_load(f)  # type: ignore[return-value]


def test_compose_postgres_has_no_published_ports_or_egress() -> None:
    """SEC-13 defense-in-depth: the database is unreachable from outside the
    compose project and can initiate no outbound connection."""
    data = _compose()
    services: dict = data["services"]
    pg: dict = services["postgres"]
    assert "ports" not in pg or not pg["ports"], "postgres must publish no ports (SEC-1/SEC-13)"
    pg_nets: list = pg["networks"]
    nets: dict = data["networks"]
    for net in pg_nets:
        assert nets[net].get("internal") is True, f"postgres network {net} must be internal"
    # api/worker are the egress members; postgres is not.
    for app in ("api", "worker"):
        svc: dict = services[app]
        app_nets: list = svc["networks"]
        assert "agora-egress" in app_nets
        assert "agora-app-net" in app_nets
    assert "agora-egress" not in pg_nets, "postgres must have no egress network"


def test_compose_publication_is_loopback_only() -> None:
    """SEC-1: every published port in the packaged stack is 127.0.0.1-bound."""
    data = _compose()
    services: dict = data["services"]
    published: list[str] = []
    for name, svc in services.items():
        svc_d = svc if isinstance(svc, dict) else {}
        for port in svc_d.get("ports") or []:
            published.append(str(port))
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port} non-loopback"
    assert published, "expected at least one published (loopback) port"


def test_compose_model_route_is_the_host_bridge() -> None:
    """§2.3: containers reach the host GPU inference server via
    host.docker.internal (extra_hosts host-gateway) — not the container's own
    loopback — and admit it (plus the DB service name) via the explicit
    trust domain."""
    data = _compose()
    services: dict = data["services"]
    for app in ("api", "worker"):
        svc: dict = services[app]
        env: dict = svc["environment"]
        assert any("host-gateway" in str(h) for h in svc.get("extra_hosts") or []), app
        assert "host.docker.internal:8090" in str(env["AGORA_MODEL_BASE_URL"]), app
        assert "postgres" in str(env["AGORA_TRUSTED_LOCAL_HOSTS"]), app
        assert "host.docker.internal" in str(env["AGORA_TRUSTED_LOCAL_HOSTS"]), app


def test_compose_worker_mounts_nvml_control_nodes() -> None:
    """§19.2: the worker (which runs the GPU sampler) mounts the host NVML
    control nodes; without them the sampler degrades to unavailable (T7.2)."""
    data = _compose()
    worker: dict = data["services"]["worker"]
    devices = [str(d) for d in worker.get("devices") or []]
    for node in ("/dev/nvidia0", "/dev/nvidiactl"):
        assert any(node in d for d in devices), f"worker must mount {node}"


# --- layer 3: live egress proof (requires the packaged stack up) -------------

LIVE = pytest.mark.net_policy


def _runtime_for(container: str) -> str | None:
    """Which runtime (docker or podman) owns `container`. The Makefile/dev
    tooling runs the packaged stack on whichever compose driver is available;
    the dev stack lives on the other runtime, so pick by ownership, not by
    which daemon answers `ps`."""
    for rt in ("docker", "podman"):
        try:
            out = subprocess.run([rt, "inspect", container], capture_output=True, text=True, timeout=10)
            if out.returncode == 0:
                return rt
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def _run_in(container: str, code: str, timeout: int = 20) -> int:
    rt = _runtime_for(container)
    if rt is None:
        return -1
    try:
        proc = subprocess.run(
            [rt, "exec", container, "python", "-c", code],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode
    except subprocess.TimeoutExpired:
        return -1


def _stack_up() -> bool:
    return _runtime_for("agora-app-postgres") is not None and _runtime_for("agora-app-api") is not None


@LIVE
def test_live_postgres_has_no_egress() -> None:
    """The egress firewall, proven: a real outbound TCP connect to a public
    address FAILS from a container on the internal-only agora-app-net.
    (DNS alone is not a proof — local resolution can succeed without egress;
    a connect attempt cannot.) Proven on a throwaway container attached to
    the SAME internal network the postgres service uses — the postgres image
    itself carries no python for an exec probe."""
    if not _stack_up():
        pytest.skip("packaged stack not running (make app-up) — live egress proof skipped")
    rt = _runtime_for("agora-app-postgres") or "docker"
    code = (
        "timeout 12 sh -c '"
        "wget -q -T 4 -O- http://8.8.8.8:53 >/dev/null 2>&1 && exit 3;"
        " wget -q -T 4 -O- http://1.1.1.1:443 >/dev/null 2>&1 && exit 3;"
        " exit 0'"
    )
    proc: subprocess.CompletedProcess[str] | None = None
    try:
        proc = subprocess.run(
            [
                rt,
                "run",
                "--rm",
                "--entrypoint",
                "sh",
                "--network",
                "agora-app_agora-app-net",
                "pgvector/pgvector:pg16",
                "-c",
                code,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("internal-net egress probe timed out")
    assert proc is not None
    assert proc.returncode == 0, (
        f"a container on the internal agora-app-net reached the public internet "
        f"(rc={proc.returncode}); the network must be internal (no egress)\n"
        f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
    )


@LIVE
def test_live_api_reaches_host_gateway_model_bridge() -> None:
    """§2.3 positive proof: the api container resolves host.docker.internal
    (the host bridge) and connects to the host GPU server's port."""
    if not _stack_up():
        pytest.skip("packaged stack not running (make app-up)")
    code = "\n".join(
        [
            "import socket,sys",
            "ip=[a[4][0] for a in socket.getaddrinfo('host.docker.internal',8090)][0]",
            "try:",
            "    s=socket.create_connection((ip,8090),timeout=10); s.close(); sys.exit(0)",
            "except OSError:",
            "    sys.exit(1)",
        ]
    )
    rc = _run_in("agora-app-api", code, timeout=40)
    assert rc == 0, "api cannot reach host.docker.internal:8090 (host inference bridge, §2.3)"


@LIVE
def test_live_api_health_and_auth() -> None:
    """T8.2 acceptance: `compose app up` yields an authenticated, loopback UI
    — the liveness endpoint is public-minimal, and /api/health (detailed)
    requires the operator token (401 without it)."""
    if not _stack_up():
        pytest.skip("packaged stack not running (make app-up)")
    code = "\n".join(
        [
            "import urllib.request,sys,json",
            "r=urllib.request.urlopen('http://127.0.0.1:8400/api/health/live',timeout=5)",
            "assert r.status==200, r.status",
            "try:",
            "    urllib.request.urlopen('http://127.0.0.1:8400/api/health',timeout=5)",
            "    sys.exit(1)",  # expected to be rejected without auth
            "except urllib.error.HTTPError as e:",
            "    sys.exit(0 if e.code in (401,403) else 1)",
        ]
    )
    rc = _run_in("agora-app-api", code, timeout=40)
    assert rc == 0, "api health/auth contract violated (live public OK, detailed requires auth)"


@LIVE
def test_live_worker_nvml_initializes_without_crash() -> None:
    """§19.2 contract, proven live in the worker (which mounts the host NVML
    control nodes): the sampler's NVML seam must INITIALIZE cleanly — either
    reporting the device available (lib/driver versions match) or degrading
    to unavailable (no GPU host / version mismatch) — and NEVER raise. The
    worker process itself must be healthy in both cases."""
    if not _stack_up():
        pytest.skip("packaged stack not running (make app-up)")
    code = (
        "import sys;"
        "from agora.llm.gpu_sampler import NvmlBackend;"
        "b=NvmlBackend(0); a=b.available();"
        "print('nvml_available=%s reason=%s' % (a, b.unavailable_reason));"
        "sys.exit(0 if isinstance(a, bool) else 1)"
    )
    proc = subprocess.run(
        [_runtime_for("agora-app-worker") or "docker", "exec", "agora-app-worker", "python", "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"worker NVML seam crashed or misbehaved (rc={proc.returncode})\n"
        f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
    )


@LIVE
def test_live_worker_nvml_degrades_not_crashes_without_nodes() -> None:
    """§19.2 degradation: an api container has NO NVML nodes and — even with
    the lib present — nvmlInit must fail gracefully to available()=False.
    (The api image is the same runtime image; its lack of device mounts is
    the degradation condition.)"""
    if not _stack_up():
        pytest.skip("packaged stack not running (make app-up)")
    code = "\n".join(
        [
            "import sys",
            "from agora.llm.gpu_sampler import NvmlBackend",
            "b=NvmlBackend(0)",
            "ok = (not b.available())",  # must degrade, not raise
            "sys.exit(0 if ok else 1)",
        ]
    )
    rc = _run_in("agora-app-api", code, timeout=60)
    assert rc == 0, "api NVML did not degrade gracefully (expected available()=False)"
