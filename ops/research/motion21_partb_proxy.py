"""Motion 21 — Part B failsafe proxy + injected-failover counterfactual.

Part B (pre-registered, ops/research/adjudications/debate-21/21-adjudication.md)
is the live counterfactual, n=1: one debate-class arm with an injected
failover. It tests the three infra components that Motion 21 ADOPTED but that
were never implemented:

  component 1 — `lane` field in the per-arm completion log
  component 2 — research failsafe chain :8090 -> <failsafe lane>
  component 3 — failover-as-evidence-event (mark affected arms for
                comparability review)

Failsafe-lane selection (named, logged override — component 2's override
mechanism in action). The spec named :8091 (Groot CPU), but a measured
speed-probe (2026-12-15) shows :8091 prefills at ~8 tok/s, so a ~30k-token
debate completion takes ~62 min EACH — a 20-completion failover half would be
~20 h, blowing the 8 h GPU rule and dominating the wall-clock metric with CPU
prefill rather than the failover mechanism. :8097 (LFM3-1.7B) prefills at
~587 tok/s (~51 s per completion, ~17 min for the failover half). The failsafe
lane is therefore :8097 BY DEFAULT, overridable via M21B_FAILOVER. Choosing
:8097 over the spec-named :8091 is itself a per-task routing override — the
exact declared-key discipline Motion 21 tests. See ADR note in the closeout.

Design (zero platform-code change, no migration, no image rebuild):
  The packaged worker's model endpoint is the settings field
  AGORA_MODEL_BASE_URL (backend/src/agora/settings.py:58). We point it at this
  loopback proxy. The proxy is OpenAI-compatible (/chat/completions,
  non-streaming — the gateway posts once and reads resp.json()). For each
  completion it:
    1. records the lane (primary :8090 vs failsafe lane) + wall + index
       (component 1) to a JSONL sidecar;
    2. implements the failsafe chain — primary :8090; after the injection
       mark it stops the primary and routes to the failsafe lane (component 2);
    3. emits ONE failover-as-evidence-event at the boundary, flagging the
       affected (post-failover) completions for comparability review
       (component 3).

Injection = a proxy-side SOFT failover at the N-th completion (inject_after).
We do NOT hard-kill :8090 — it is the agent's own model slot. A soft failover
(primary lane unavailable past the mark) is functionally identical to the arm
experiencing a real lane-down: the remaining completions recover on the
failsafe lane and the recovery time + comparability flag are what Part B
measures.

Self-test (NO GPU): --self-test points CFG["net"] at two in-process STUB lanes
and runs the REAL route() across the injection mark + a 503 fault + a clean
control, asserting the three components' invariants. A broken proxy must never
reach a live burn — the self-test is the gate.

Metrics adjudicated (pre-registered):
  primary   = wall-clock incl. failover recovery (recorded; split into
              primary-lane cost + failover-recovery cost)
  secondary = primary-lane preservation (BINARY): every completion carries a
              lane (no silent mixing / unattributed completion)
  tertiary  = evidence-comparability incident (BINARY): the failover event
              fired at the boundary AND flagged exactly the affected arms
  blinding  = to the label, not the event (the arm is scored blind to
              "had-a-failover", but the event record is retained)

Reads/writes ONLY its own JSONL sidecars + the (injected) model upstreams.
No mutation of the platform DB, no platform code change.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

# ---------------------------------------------------------------------------
# Config: ONE dict is the mutable source of truth. route() and the emitters
# read from it at call time, so the self-test can re-point it at stub lanes
# with no global-declaration dance.
# ---------------------------------------------------------------------------
CFG: dict[str, Any] = {
    "primary_url": os.environ.get("M21B_PRIMARY", "http://127.0.0.1:8090/v1"),
    "failover_url": os.environ.get("M21B_FAILOVER", "http://127.0.0.1:8097/v1"),
    "inject_after": int(os.environ.get("M21B_INJECT_AFTER", "0")),
    "lane_log": os.environ.get(
        "M21B_LANE_LOG", "/home/rmholston/.hermes/cache/scratch/m21b-lane.jsonl"
    ),
    "event_log": os.environ.get(
        "M21B_EVENT_LOG", "/home/rmholston/.hermes/cache/scratch/m21b-events.jsonl"
    ),
    "api_key": os.environ.get("M21B_API_KEY", "EMPTY"),
    "upstream_timeout_s": 600.0,  # bound the worst single completion (long debate turns)
    "net": None,  # (url, body, timeout) -> (status, bytes); None = real http
    "state": {"n_primary": 0, "n_failover": 0, "injected": False},
    "lock": threading.Lock(),
}


def _lane_name(role: str, url: str) -> str:
    """Honest lane label derived from the URL's port (role = primary/failover).
    So a :8097 failsafe lane reads 'failover:8097', never a stale :8091."""
    m = re.search(r":(\d+)(?:/|$)", url)
    port = m.group(1) if m else "unknown"
    return f"{role}:{port}"


def _real_post(url: str, body: bytes, timeout_s: float) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {CFG['api_key']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConnectionError(f"upstream unreachable: {e!r}") from e


def _post(url: str, body: bytes, timeout_s: float) -> tuple[int, bytes]:
    net: Callable[[str, bytes, float], tuple[int, bytes]] = CFG["net"] or _real_post
    return net(url, body, timeout_s)


def _is_injected() -> bool:
    st: dict[str, Any] = CFG["state"]
    return CFG["inject_after"] > 0 and st["n_primary"] >= CFG["inject_after"]


def _emit_failover_event(
    note: str, n_at_boundary: int, primary_lane: str, failover_lane: str
) -> None:
    """Component 3: the failover-as-evidence-event. Marks every completion
    AFTER the boundary (index > n_at_boundary) as affected-for-comparability."""
    event = {
        "event": "failover_as_evidence_event",
        "ts": time.time(),
        "cause": note,
        "primary_lane": primary_lane,
        "failover_lane": failover_lane,
        "n_on_primary_at_boundary": n_at_boundary,
        "affected": "all completions with index > n_on_primary_at_boundary",
        "comparability": "REVIEW — pre/post-failover arms are not directly comparable",
    }
    with open(CFG["event_log"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(event) + "\n")


def route(
    body: bytes, timeout_s: float | None = None
) -> tuple[str, int, bytes, float, str]:
    """Route one completion through the failsafe chain.

    Returns (lane, status, response_bytes, wall_s, route_note).
    On a primary failure (or post-injection) it fails over to the failsafe
    lane. A failover emits ONE event at the first boundary crossing.
    """
    to = timeout_s if timeout_s is not None else CFG["upstream_timeout_s"]
    started = time.monotonic()
    note = ""
    primary_lane = _lane_name("primary", CFG["primary_url"])
    failover_lane = _lane_name("failover", CFG["failover_url"])
    lane = failover_lane if _is_injected() else primary_lane
    if lane == failover_lane:
        note = "injected-failover: primary down past mark, routed to failsafe"
    target = CFG["failover_url"] if lane == failover_lane else CFG["primary_url"]
    try:
        status, resp = _post(f"{target}/chat/completions", body, to)
    except ConnectionError as e:
        status, resp = (
            502,
            json.dumps({"error": f"primary unreachable: {e!r}"}).encode(),
        )
    # transient primary fault (5xx/429) -> fail over for THIS completion.
    if (status >= 500 or status == 429) and lane != failover_lane:
        lane = failover_lane
        note = f"primary fault (HTTP {status}); failed over to {failover_lane}"
        try:
            status, resp = _post(f"{CFG['failover_url']}/chat/completions", body, to)
        except ConnectionError as e2:
            status, resp = (
                502,
                json.dumps({"error": f"both lanes down: {e2!r}"}).encode(),
            )
    with CFG["lock"]:
        st = CFG["state"]
        if lane == primary_lane:
            st["n_primary"] += 1
        else:
            st["n_failover"] += 1
        if (lane == failover_lane) and not st["injected"]:
            st["injected"] = True
            _emit_failover_event(note, st["n_primary"], primary_lane, failover_lane)
    return lane, status, resp, time.monotonic() - started, note


def handle(
    body: bytes, timeout_s: float | None = None
) -> tuple[str, int, bytes, float, str]:
    """route() + the per-completion lane log (component 1). This is the unit
    the self-test exercises — the HTTP handler is a thin wrapper over it, so
    the tested path IS the served path (index + usage + lane-log included)."""
    lane, status, resp, wall, note = route(body, timeout_s)
    with CFG["lock"]:
        st = CFG["state"]
        idx = st["n_primary"] + st["n_failover"]
    usage = None
    try:
        usage = (json.loads(resp.decode() or "{}").get("usage")) or None
    except (ValueError, UnicodeDecodeError):
        usage = None
    _log_lane(idx, lane, status, wall, note, usage)
    return lane, status, resp, wall, note


def _log_lane(
    index: int, lane: str, status: int, wall_s: float, note: str, usage: dict | None
) -> None:
    """Component 1: the per-completion lane field."""
    rec = {
        "completion_index": index,
        "lane": lane,
        "status": status,
        "wall_s": round(wall_s, 3),
        "note": note,
        "prompt_tokens": (usage or {}).get("prompt_tokens"),
        "completion_tokens": (usage or {}).get("completion_tokens"),
        "ts": time.time(),
    }
    with CFG["lock"], open(CFG["lane_log"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # silence access log
        pass

    def do_GET(self) -> None:
        if self.path.endswith("/health"):
            body = json.dumps(
                {
                    "ok": True,
                    "n_primary": CFG["state"]["n_primary"],
                    "n_failover": CFG["state"]["n_failover"],
                    "injected": CFG["state"]["injected"],
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        if not self.path.endswith("/chat/completions"):
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            _lane, status, resp, _wall, _note = handle(body)
        except Exception as e:  # noqa: BLE001 — proxy boundary: report, don't crash
            self.send_response(502)
            self.end_headers()
            self.wfile.write(f"proxy error: {e!r}".encode())
            return
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(resp)


def serve(host: str, port: int) -> None:
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer((host, port), _Handler).serve_forever()


# ---------------------------------------------------------------------------
# Self-test (NO GPU): prove routing + injection + lane-log + failover-event by
# re-pointing CFG["net"] at two STUB lanes and running the REAL route().
# ---------------------------------------------------------------------------
def _read_jsonl(path: str) -> list[dict]:
    out: list[dict] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                out.append(json.loads(line))
    return out


def _fresh_state() -> None:
    CFG["state"] = {"n_primary": 0, "n_failover": 0, "injected": False}


def _self_test() -> int:
    run = time.strftime("%Y%m%d-%H%M%S")
    lane_log = f"/home/rmholston/.hermes/cache/scratch/m21b-st-test-{run}-lane.jsonl"
    event_log = f"/home/rmholston/.hermes/cache/scratch/m21b-st-test-{run}-event.jsonl"
    stub = {"primary:8090": True, "failover:8091": True}
    ok_body = (
        b'{"choices":[{"message":{"content":"ok"},"finish_reason":"stop"}],'
        b'"usage":{"prompt_tokens":1,"completion_tokens":1}}'
    )

    def fake_net(url: str, body: bytes, timeout_s: float) -> tuple[int, bytes]:
        lane = "primary:8090" if "8090" in url else "failover:8091"
        if stub[lane]:
            return 200, ok_body
        return 503, b'{"error":"stub lane down"}'

    saved = {
        "net": CFG["net"],
        "primary_url": CFG["primary_url"],
        "failover_url": CFG["failover_url"],
        "inject_after": CFG["inject_after"],
        "lane_log": CFG["lane_log"],
        "event_log": CFG["event_log"],
        "state": CFG["state"],
    }
    CFG.update(
        net=fake_net,
        primary_url="http://stub:8090/v1",
        failover_url="http://stub:8091/v1",
        lane_log=lane_log,
        event_log=event_log,
    )
    try:
        # --- case 1: injection (inject_after=3, both lanes up) -> 3+3 ---
        CFG["inject_after"] = 3
        _fresh_state()
        for i in range(6):
            lane, status, _, _, _ = handle(b"{}")
            assert status == 200, (
                f"case1 draw {i}: expected 200, got {status} (lane={lane})"
            )
        lanes = [r["lane"] for r in _read_jsonl(lane_log)]
        events = _read_jsonl(event_log)
        assert lanes == ["primary:8090"] * 3 + ["failover:8091"] * 3, (
            f"case1 chain broken: {lanes}"
        )
        assert all(lanes), "case1: unattributed completion — lane preservation FAIL"
        assert len(events) == 1, f"case1: expected 1 failover event, got {len(events)}"
        assert events[0]["n_on_primary_at_boundary"] == 3, "case1: boundary count wrong"
        assert "REVIEW" in events[0]["comparability"], (
            "case1: comparability flag missing"
        )
        print(f"SELF-TEST PASS case1 (injection): {lanes}")

        # --- case 2: 503 fault (inject_after=0, primary down) -> all failover ---
        stub["primary:8090"] = False
        CFG["inject_after"] = 0
        _fresh_state()
        with open(lane_log, "w"):
            pass
        with open(event_log, "w"):
            pass
        for i in range(4):
            lane, status, _, _, _ = handle(b"{}")
            assert status == 200 and lane == "failover:8091", (
                f"case2 draw {i}: expected failover 200, got {lane} {status}"
            )
        lanes2 = [r["lane"] for r in _read_jsonl(lane_log)]
        events2 = _read_jsonl(event_log)
        assert lanes2 == ["failover:8091"] * 4, (
            f"case2: expected all-failover: {lanes2}"
        )
        assert len(events2) == 1, (
            f"case2: expected 1 failover event (503 path), got {len(events2)}"
        )
        assert events2[0]["n_on_primary_at_boundary"] == 0, (
            "case2: boundary should be 0 (fault on draw 0)"
        )
        print(
            f"SELF-TEST PASS case2 (503 fault -> failover): {lanes2}, event@n={events2[0]['n_on_primary_at_boundary']}"
        )

        # --- case 3: control (inject_after=0, both up) -> all primary, no event ---
        stub["primary:8090"] = True
        CFG["inject_after"] = 0
        _fresh_state()
        with open(lane_log, "w"):
            pass
        with open(event_log, "w"):
            pass
        for i in range(3):
            lane, status, _, _, _ = handle(b"{}")
            assert status == 200 and lane == "primary:8090", (
                f"case3 draw {i}: {lane} {status}"
            )
        lanes3 = [r["lane"] for r in _read_jsonl(lane_log)]
        events3 = _read_jsonl(event_log)
        assert lanes3 == ["primary:8090"] * 3, f"case3: expected all-primary: {lanes3}"
        assert len(events3) == 0, "case3: control must emit no failover event"
        print(f"SELF-TEST PASS case3 (control): {lanes3}, events={len(events3)}")
        return 0
    finally:
        CFG.update(saved)
        for p in (lane_log, event_log):
            try:
                os.unlink(p)
            except OSError:
                pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true", help="fake-mode gate (no GPU)")
    ap.add_argument(
        "--port", type=int, default=int(os.environ.get("M21B_PROXY_PORT", "8490"))
    )
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    if args.self_test:
        return _self_test()
    print(
        f"m21b proxy: primary={CFG['primary_url']} failover={CFG['failover_url']} "
        f"inject_after={CFG['inject_after']}"
    )
    print(f"  lane_log={CFG['lane_log']}")
    print(f"  event_log={CFG['event_log']}")
    serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
