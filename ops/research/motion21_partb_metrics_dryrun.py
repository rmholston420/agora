"""Part B metrics-phase dry-run (no GPU, no DB).

Validates the binary-component math in motion21_partb_live.metrics() against
synthetic lane/event logs that match the proxy's real field names exactly
(n_on_primary_at_boundary, affected, lane, wall_s, completion_index).

Cases:
  A clean           -> secondary PASS, tertiary PASS (20+20, event @20)
  B unattributed    -> secondary FAIL (1 completion missing a lane)
  C boundary drift  -> tertiary FAIL (event fired at 22, mark 20)
  D no-event        -> tertiary FAIL (failover happened, no event emitted)

Run: backend/.venv/bin/python ops/research/motion21_partb_metrics_dryrun.py
Exit 0 = all 4 cases behave (positive + 3 discriminating negatives).
"""

import importlib.util
import json
import os
import tempfile

AGORA = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "m21b", f"{AGORA}/ops/research/motion21_partb_live.py"
    )
    assert spec is not None and spec.loader is not None  # file path is known-good
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def scenario(
    mark: int,
    n: int = 40,
    drop_lane_at: int | None = None,
    event_boundary: int | None = None,
    no_event: bool = False,
) -> dict:
    lanes = []
    for i in range(n):
        lane = "primary:8090" if i < mark else "failover:8097"
        if drop_lane_at is not None and i == drop_lane_at:
            lane = ""
        lanes.append(
            {
                "completion_index": i + 1,
                "lane": lane,
                "status": 200,
                "wall_s": 11.0 if i < mark else 52.0,
                "note": "",
            }
        )
    events = []
    if not no_event:
        b = event_boundary if event_boundary is not None else mark
        events.append(
            {
                "event": "failover_as_evidence_event",
                "cause": "test",
                "primary_lane": "primary:8090",
                "failover_lane": "failover:8097",
                "n_on_primary_at_boundary": b,
                "affected": "all completions with index > n_on_primary_at_boundary",
                "comparability": "REVIEW",
            }
        )
    return {
        "run_id": "test",
        "room_id": "test",
        "final_state": "completed",
        "model_calls": n,
        "inject_after": mark,
        "lanes": lanes,
        "events": events,
    }


def run(m, name: str, sc: dict) -> dict:
    tmp = tempfile.mkdtemp(prefix="m21b-dry-")
    m.SC = tmp
    with open(f"{tmp}/m21b-capture.json", "w") as fh:
        json.dump(sc, fh)
    m.metrics()
    with open(f"{tmp}/m21b-metrics.json") as fh:
        return json.load(fh)


def main() -> int:
    m = _load_module()
    a = run(m, "A", scenario(20))
    assert a["secondary_lane_preservation"] == "PASS"
    assert a["tertiary_comparability_flag"] == "PASS"
    assert a["n_primary"] == 20 and a["n_failover"] == 20
    assert a["cost_split"]["primary_lane_s"] == 220
    assert a["cost_split"]["failover_recovery_s"] == 1040
    assert a["in_calibration_band"] is True

    b = run(m, "B", scenario(20, drop_lane_at=25))
    assert b["secondary_lane_preservation"] == "FAIL"

    c = run(m, "C", scenario(20, event_boundary=22))
    assert c["tertiary_comparability_flag"] == "FAIL"

    d = run(m, "D", scenario(20, no_event=True))
    assert d["tertiary_comparability_flag"] == "FAIL"
    assert d["secondary_lane_preservation"] == "PASS"

    print("ALL 4 DRY-RUN CASES PASS — metrics math validated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
