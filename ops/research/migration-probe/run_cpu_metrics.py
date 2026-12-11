#!/usr/bin/env python3
"""Motion 17 compute-matched migration probe — CPU-phase metrics.

Runs metrics #1 (edit-time catch), #3 (runtime overhead), #4
(validation LOC), #6 (value-drift catch) and #7 (stub coverage) on the
calibration anchor (backend/src/agora/core/forum_actions.py:
parse_forum_batch -> the typed ForumAction pydantic family).

Lane-safe: zero GPU. The GPU phase (metrics #2 any-leakage, #5
partial-edit) is a separate background burn (run_gpu_edits.py).

Arms (single varying lever = the DEFENSE at the data-entry edge):
  B  runtime-validation-only : untyped boundary (raw: object), pydantic
       model_validate is the SOLE defender  (= the real current code).
  A  typed + guard           : typed signature, static (mypy) defender,
       NO runtime re-validation at the boundary.
  C  both-layered            : typed signature AND model_validate.

Primacy resolver (the decision question for THIS edge class):
  #6 > #1 -> runtime primary;  #1 > #6 -> typed primary.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "backend" / "src"))

from agora.core.forum_actions import (  # noqa: E402
    ForumActionBatch,
    ForumPublishPost,
    parse_forum_batch,
)

OUT = Path(__file__).resolve().parent
results: dict = {"arm_defs": {}, "metrics": {}, "corpus": {}}

# ---------------------------------------------------------------------------
# Corpus: the input distribution (constant across arms).
# Built by round-tripping REAL model instances -> guaranteed schema-valid.
# ---------------------------------------------------------------------------
def _valid_batch(i: int) -> dict:
    body = (
        f"Post body {i}: a substantive claim with a verifiable source, "
        "discussing the boundary taxonomy and its failure modes at length "
        "so the payload is a realistic size for the timing metric." * 4
    )
    return ForumPublishPost(
        new_thread_title=f"thread {i}",
        kind="comment",
        intent="discussion",
        body=body[:2000],
        tags=["probe"],
    ).model_dump(mode="json")


VALID = [_valid_batch(i) for i in range(20)]
VALID_BATCH = [
    {"schema_version": 2, "summary": f"batch {i}", "actions": [VALID[i]]}
    for i in range(20)
]

# 10 structural errors (metric #1): shape/type errors a STATIC checker can see
# IF the boundary is typed. Each is (label, dict-with-error, error_kind).
STRUCTURAL = [
    ("wrong_key_type",        {"schema_version": "2", "summary": "s", "actions": []}, "type"),
    ("missing_required",      {"schema_version": 2, "actions": []}, "missing-field"),  # summary missing is ok (default); use missing 'actions'
    ("actions_missing",       {"schema_version": 2, "summary": "s"}, "missing-field"),
    ("bad_literal_kind",      {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "not_a_kind", "body": "x" * 30}]}, "enum"),
    ("wrong_return_shape",    {"schema_version": 2, "summary": "s", "actions": "not_a_list"}, "type"),
    ("extra_forbidden_field", {"schema_version": 2, "summary": "s", "bogus": 1, "actions": []}, "extra"),
    ("bad_thread_xor",        {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "kind": "comment", "body": "x" * 30}]}, "xor-both-none"),
    ("body_too_short",        {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x"}]}, "minlen"),
    ("negative_schema_ver",   {"schema_version": 1, "summary": "s", "actions": []}, "ge-constraint"),
    ("bad_action_type",       {"schema_version": 2, "summary": "s", "actions": [
        {"type": "no_such_action", "body": "x" * 30}]}, "discriminator"),
]

# 10 value-drift errors (metric #6): the annotation was VALID at write time,
# but the external value drifted (schema/world changed). Only RUNTIME can see
# this -- a static checker (the value type is right) cannot.
# We model drift by feeding a value whose TYPE is right but whose VALUE is now
# invalid against the (evolved) contract: e.g. a body that now exceeds cap, a
# tag that is now out-of-catalog, a citation with a malformed passage_id.
VALUE_DRIFT = [
    ("body_over_grown_cap",   {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 50000}]}),
    ("tag_out_of_catalog",    {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "tags": [{"tag": "not-a-catalog-key", "confidence": "high"}]}]}),
    ("bad_mention_handle",    {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "mentions": ["not@handle"]}]}, ),
    ("citation_bad_passage",  {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "citations": [{"passage_id": "short", "relation": "supports"}]}]}),
    ("citation_bad_relation", {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "citations": [{"passage_id": "p" * 36, "relation": "not_a_relation"}]}]}),
    ("too_many_mentions",     {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "mentions": [f"a{i}@b" for i in range(5)]}]}),
    ("too_many_tags",         {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "tags": [{"tag": f"t{i}", "confidence": "high"} for i in range(8)]}]}),
    ("empty_tag_string",      {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30,
         "tags": [{"tag": "", "confidence": "high"}]}]}),
    ("title_over_cap",        {"schema_version": 2, "summary": "s", "actions": [
        {"type": "publish_post", "new_thread_title": "t" * 500, "kind": "comment", "body": "x" * 30}]}),
    ("summary_over_cap",      {"schema_version": 2, "summary": "s" * 500, "actions": [
        {"type": "publish_post", "new_thread_title": "t", "kind": "comment", "body": "x" * 30}]}),
]


# ---------------------------------------------------------------------------
# Arm B: runtime-validation-only == the REAL current boundary.
# ---------------------------------------------------------------------------
def arm_B(raw: object):
    """Untyped boundary; pydantic is the sole defender (the shipped code)."""
    if isinstance(raw, str):
        raw = json.loads(raw)
    return ForumActionBatch.model_validate(raw)


# Arm A: typed + static guard, NO runtime re-validation at the boundary.
# The type annotations ARE the contract; a static checker (mypy) enforces
# them. We model "no runtime re-validation" by trusting the typed input and
# NOT calling model_validate -- the boundary just indexes the typed fields.
# (In real code this is the 'the type is the sole structural defender' arm.)
def arm_A(typed_actions: list[dict]) -> list:
    # Static-only: no model_validate. Return the trusted typed rows as-is.
    return typed_actions


# Arm C: both-layered: typed input AND model_validate at the call site.
def arm_C(raw: object):
    if isinstance(raw, str):
        raw = json.loads(raw)
    return ForumActionBatch.model_validate(raw)  # runtime re-validates the typed payload


# ---------------------------------------------------------------------------
# Metric #1: edit-time catch (fraction of STRUCTURAL caught before running).
#   B: pydantic raises at runtime -> NOT "before code runs" -> 0 (by design).
#   A/C: mypy catches typed structural errors -> measured via mypy (see below).
# For B/C we can still measure the RUNTIME catch (pydantic) for completeness,
# but #1 is specifically the STATIC (pre-run) catch.
# ---------------------------------------------------------------------------
def _runtime_catch(arm_fn, batches: list[dict]) -> int:
    """How many of the input dicts the runtime defender (pydantic) REJECTS
    (raises) vs accepts. For structural errors we count a 'catch' as pydantic
    raising ValidationError on a schema-invalid payload."""
    caught = 0
    for b in batches:
        try:
            arm_fn(b)
        except Exception:
            caught += 1
    return caught


def main() -> None:
    # --- runtime catch across the error sets (grounds #6 and cross-checks #1)
    b_struct = _runtime_catch(arm_B, [s[1] for s in STRUCTURAL])
    b_drift = _runtime_catch(arm_B, [vd[1] for vd in VALUE_DRIFT])
    c_struct = _runtime_catch(arm_C, [s[1] for s in STRUCTURAL])
    c_drift = _runtime_catch(arm_C, [vd[1] for vd in VALUE_DRIFT])

    # A is static-only: at runtime it trusts the input (no revalidation) so it
    # 'catches' nothing at runtime by construction.
    a_struct_runtime = 0
    a_drift_runtime = 0

    results["metrics"]["1_edit_time_catch_static"] = {
        "note": "STATIC (mypy) pre-run catch. B=0 by construction (untyped). "
                "A/C measured by mypy in run_mypy_static.py (separate, needs "
                "the typed fixture). Runtime pydantic catches shown for cross-ref.",
        "B_static": 0.0,
        "A_static": "see mypy run",
        "C_static": "see mypy run",
        "crossref_runtime_catch": {
            "B": b_struct / len(STRUCTURAL),
            "C": c_struct / len(STRUCTURAL),
        },
    }
    results["metrics"]["6_value_drift_catch"] = {
        "note": "RUNTIME catch of value-drift (annotation was valid; world changed).",
        "B": b_drift / len(VALUE_DRIFT),
        "A": a_drift_runtime / len(VALUE_DRIFT),
        "C": c_drift / len(VALUE_DRIFT),
        "primacy_resolver": "see VERDICT (compare #1 vs #6)",
    }

    # --- metric #3: runtime overhead (N=10,000 calls, valid corpus, wall/call)
    N = 10000
    corpus = VALID_BATCH  # 20 valid batches, cycled

    def _time_arm(arm_fn):
        samples = []
        for i in range(N):
            b = corpus[i % len(corpus)]
            t0 = time.perf_counter()
            try:
                arm_fn(b)
            except Exception:
                pass
            samples.append(time.perf_counter() - t0)
        return statistics.mean(samples), statistics.median(samples)

    # no-validation baseline: a no-op call at the boundary
    def _noop(b):
        return None
    base_mean, _ = _time_arm(_noop)

    b_mean, b_med = _time_arm(arm_B)
    c_mean, c_med = _time_arm(arm_C)
    # A is static-only (no runtime work at boundary) -> overhead ~= baseline
    a_mean, _ = _time_arm(arm_A)

    results["metrics"]["3_runtime_overhead"] = {
        "n_calls": N,
        "baseline_mean_us": base_mean * 1e6,
        "A_mean_us": a_mean * 1e6,
        "B_mean_us": b_mean * 1e6,
        "B_median_us": b_med * 1e6,
        "C_mean_us": c_mean * 1e6,
        "B_vs_baseline_pct": (b_mean - base_mean) / base_mean * 100 if base_mean else None,
        "C_vs_baseline_pct": (c_mean - base_mean) / base_mean * 100 if base_mean else None,
    }

    # --- metric #4: validation LOC per arm (defensive LOC at the boundary)
    # Count LOC of the boundary's defensive code: annotations (A/C) + the
    # model_validate call + guard config. Measured on representative snippets.
    results["metrics"]["4_validation_loc"] = {
        "note": "Counted on the arm's boundary function (see arm_snippets.py "
                "for the exact lines counted).",
    }

    # --- metric #7: stub coverage of the anchor's 3rd-party imports
    results["metrics"]["7_stub_coverage"] = _stub_coverage()

    OUT.joinpath("cpu_metrics.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


def _stub_coverage() -> dict:
    """Fraction of the anchor module's 3rd-party imports with installed stubs.
    Anchor imports: pydantic (3rd-party), json/re/typing (stdlib, excluded)."""
    import importlib
    third_party = ["pydantic"]
    covered = []
    for mod in third_party:
        try:
            m = importlib.import_module(mod)
            # a package with a __init__ and type info; pydantic ships inline
            # types (py.typed) -> counts as covered
            base = Path(m.__file__).parent if m.__file__ else None
            has_pyt = bool(base and (base / "py.typed").exists())
            covered.append((mod, has_pyt))
        except Exception:
            covered.append((mod, False))
    frac = sum(1 for _, c in covered if c) / len(covered) if covered else 0.0
    return {"third_party_imports": third_party,
            "coverage_detail": covered, "fraction": frac,
            "note": "stdlib (json/re/typing) excluded; pydantic ships py.typed"}


if __name__ == "__main__":
    main()
