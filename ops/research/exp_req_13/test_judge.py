import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_13.judge import CONDITIONS, TaskRecord, judge  # noqa: E402
from exp_req_13.navigation_log import (  # noqa: E402
    AnchorResult,
    NavEvent,
    NavKind,
    ReAnchorDepth,
)


def _ev(kind, *, known=True, stale=False, ttff=200.0, success=True):
    return NavEvent(
        kind=kind,
        identifier_known=known,
        stale=stale,
        reanchor_depth=ReAnchorDepth.DEEP if kind is NavKind.FUSED else ReAnchorDepth.NONE,
        ttff_ms=ttff,
        success=success,
    )


def _grid(stale_fused=True, stale_semantic=True):
    records = []
    for cond in CONDITIONS:
        records.append(TaskRecord("exact", cond, True, True, 0.0, (_ev(NavKind.EXACT, known=False, ttff=800.0),)))
        records.append(
            TaskRecord(
                "exact-unknown", cond, True, True, 0.0,
                (_ev(NavKind.EXACT, known=False, ttff=800.0),),
            )
        )
        records.append(
            TaskRecord("semantic", cond, True, False, 1.0, (_ev(NavKind.SEMANTIC, known=False, stale=stale_semantic, ttff=200.0),))
        )
        records.append(
            TaskRecord(
                "fused",
                cond,
                True,
                True,
                0.5,
                (_ev(NavKind.FUSED, known=False, stale=stale_fused, ttff=300.0),),
            )
        )
    return records


def test_full_grid_scores_all_five_metrics():
    report = judge(_grid(), AnchorResult(stale_rate=0.02, stale_steps=2, total_steps=100, identifiable=40, sufficient=True))
    assert report.missing_cells == []
    assert report.metrics["exact"].stale_errors == 0
    assert report.metrics["exact"].index_cost_units == 0.0
    assert report.metrics["semantic"].stale_errors == 4
    assert report.metrics["exact"].patch_success_rate == 1.0
    assert report.metrics["fused"].ttff_unknown_s == 0.3
    assert report.structural_m3.startswith("CONFIRMED")
    assert report.unknown_id_m2 == "CONFIRMED (c preferred)"


def test_missing_cell_blocks_judgement():
    report = judge(_grid()[:-1], AnchorResult(0.02, 0, 0, 0, sufficient=False))
    assert report.missing_cells == ["fused/stale-index+generated"]
    assert report.flip == "INCOMPLETE"


def test_flip_uses_frozen_g2_rule():
    # Fused patch success 1.0, TTFF unknown 300ms <= 60% of exact 800ms,
    # stale rate 0 (stale_fused=False) <= anchor -> flip.
    report = judge(_grid(stale_fused=False), AnchorResult(0.02, 0, 100, 40, sufficient=True))
    assert report.flip == "flip (a)->(c)"


def test_stale_fused_blocks_flip():
    report = judge(_grid(stale_fused=True), AnchorResult(0.02, 0, 100, 40, sufficient=True))
    assert report.flip != "flip (a)->(c)"


def test_m3_requires_semantic_stale_in_stale_condition():
    # Round-3 M3: semantic with zero stale anywhere must NOT confirm,
    # even when exact-unknown is clean and fused accrues stale.
    report = judge(_grid(stale_semantic=False), AnchorResult(0.02, 0, 100, 40, sufficient=True))
    assert report.structural_m3 == "NOT CONFIRMED"
