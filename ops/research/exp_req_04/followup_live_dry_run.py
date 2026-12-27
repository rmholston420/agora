"""EXP REQ 04 follow-up live-driver dry-run (batch-8 #6, no model calls).

Drives `exp_req_04.driver.run` at the frozen live-fire shape —
24 draws x 4 arms (S0/S1/S2/S1-P) over `real_tasks()` — with the
driver's own fixture transport (no --live, no :8090). Proves the
wiring the live fire depends on: gold-id validation, per-arm
evidence selection, and `followup_verdict` consuming the results.

The fixture transport returns deterministic answers, so this checks
shape and wiring only — no verdict on arm quality.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_04 import driver  # noqa: E402
from exp_req_04.followup import (  # noqa: E402
    DEFAULT_DRAWS_PER_ARM, followup_verdict, summarize_followup,
)


def main() -> int:
    results = driver.run(draws=DEFAULT_DRAWS_PER_ARM)
    n_tasks = len(driver.real_tasks())
    assert len(results) == 4, results.keys()
    for arm, draws_ in results.items():
        assert len(draws_) == DEFAULT_DRAWS_PER_ARM * n_tasks, (arm, len(draws_))
    triples = [
        (str(arm), d.record, d.score, next(t for t in driver.real_tasks()
                                           if t.task_id == d.record.task_id))
        for draws_ in results.values() for d in draws_
    ]
    print("followup dry-run OK: 4 arms x", DEFAULT_DRAWS_PER_ARM,
          "draws x", n_tasks, "tasks =", len(triples), "draws")
    print("verdict wiring:", followup_verdict(summarize_followup(triples)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
