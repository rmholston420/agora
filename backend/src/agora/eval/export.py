"""§23.3 export — CSV + Markdown report.

Reproducibility requirements enforced here:
- the report carries topic version, code revision, model/profile/capability
  fingerprints, limits (budget), and actual usage (spent);
- **unsuccessful runs are NOT omitted** — failed/interrupted runs stay in both
  outputs with their failure reason;
- repeated-run variability is reported (mean + spread per metric per arm);
- the Markdown states explicitly that seeding does NOT prove deterministic live
  inference, and that a ledger ``supported`` label is not objective truth.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from agora.eval.metrics import FLOAT_KEYS, INT_KEYS, RATE_KEYS, RunSnapshot, compute_metrics

#: Column order for the per-run CSV (metadata first, then metric rows).
_META_COLS = (
    "run_id",
    "room_id",
    "topic_id",
    "topic_version",
    "arm",
    "mode",
    "kind",
    "code_revision",
    "profile_version_id",
    "profile_model_id",
    "server_fingerprint",
    "suite_version",
    "selected_mode",
    "state",
    "stop_reason",
    "recovery_ok",
    "repeated",
    "repeat_index",
    "budget_max_tokens",
    "spent_max_tokens",
)


def _metric_cols() -> tuple[str, ...]:
    cols: list[str] = []
    for name in sorted(set(INT_KEYS | FLOAT_KEYS | RATE_KEYS)):
        cols.append(name)
    return tuple(cols)


METRIC_COLS: tuple[str, ...] = _metric_cols()


def gpu_coverage_note(snaps: Sequence[RunSnapshot]) -> str:
    """§19.2 — the report must state GPU-telemetry coverage honestly.

    ADR-0049: NVML may be unavailable in the runtime (snap Docker / driver
    mismatch), in which case the worker records NO ``gpu_samples``. A report
    that is silent about that would read as "monitoring passed" — the §19.2
    degrade path instead states the coverage explicitly. Returns a Notes-line
    string (never empty): per-run coverage when observed, or an explicit
    "NOT OBSERVED" when no run produced a sample.
    """
    if not snaps:
        return (
            "§19.2 GPU telemetry: NOT OBSERVED — no runs were reported, so GPU "
            "coverage could not be measured; this is not evidence that thermal "
            "monitoring passed."
        )
    observed = [s for s in snaps if s.gpu_samples > 0]
    if not observed:
        return (
            "§19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero "
            "gpu_samples for every run (NVML unavailable in this runtime — "
            "ADR-0049). Thermal monitoring was NOT active for this round; "
            "this must not be read as monitoring passing."
        )
    parts = []
    for s in observed:
        cov = (100.0 * s.gpu_covered / s.gpu_samples) if s.gpu_samples else 0.0
        parts.append(f"{s.run_id[:8]} {s.gpu_covered}/{s.gpu_samples} ({cov:.0f}%)")
    missing = [s for s in snaps if s.gpu_samples == 0]
    tail = f"; {len(missing)} run(s) NOT OBSERVED (zero samples)" if missing else ""
    return "§19.2 GPU telemetry: " + ", ".join(parts) + f" sample coverage{tail}."


def run_row(
    s: RunSnapshot,
    *,
    topic_version: int,
    repeated: bool,
    repeat_index: int,
) -> dict[str, Any]:
    """One fully-populated CSV row (metadata + metrics) for a run snapshot."""
    row: dict[str, Any] = {
        c: getattr(s, c, None)
        for c in (
            "run_id",
            "room_id",
            "topic_id",
            "arm",
            "mode",
            "kind",
            "code_revision",
            "profile_version_id",
            "profile_model_id",
            "server_fingerprint",
            "suite_version",
            "selected_mode",
            "state",
            "stop_reason",
            "recovery_ok",
        )
    }
    row["topic_version"] = topic_version
    row["repeated"] = repeated
    row["repeat_index"] = repeat_index
    # budget shape: {"max": N}; spent shape: {"max_tokens": N, ...}
    row["budget_max_tokens"] = s.budget.get("max_tokens") or s.budget.get("max")
    row["spent_max_tokens"] = s.spent.get("max_tokens")
    metrics = compute_metrics(s)
    for key in METRIC_COLS:
        row[key] = metrics.get(key)
    return row


def _fmt(value: Any, key: str) -> str:
    if value is None:
        return "n/a"
    if key in RATE_KEYS:
        return f"{value:.3f}"
    if key in INT_KEYS:
        return f"{int(value)}"
    if key in FLOAT_KEYS:
        return f"{value:.3f}" if isinstance(value, float) else str(value)
    return str(value)


def write_csv(rows: list[dict[str, Any]], path: str | Path) -> Path:
    """Write the per-run metric table (unsuccessful runs included)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    cols = _META_COLS + METRIC_COLS
    with p.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(cols))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return p


def _spread(values: Sequence[float]) -> str:
    """min–max spread ("" when <2 values)."""
    if len(values) < 2:
        return ""
    return f" ({min(values):.3f}–{max(values):.3f})"


def _mean(vals: Sequence[float]) -> float:
    return sum(vals) / len(vals)


def _group_by_arm(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["arm"], []).append(r)
    return groups


def write_markdown(
    path: str | Path,
    *,
    topic_version: int,
    code_revision: str,
    rows: list[dict[str, Any]],
    notes: list[str] | None = None,
    repro: dict[str, str] | None = None,
) -> Path:
    """Write the §23.3 Markdown report (variability + failure reasons + caveats)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    groups = _group_by_arm(rows)

    # Union of (arm, topic) keys present, to keep the table stable.
    metric_keys = list(METRIC_COLS)

    lines: list[str] = []
    lines.append("# Agora evaluation report (§23)")
    lines.append("")
    lines.append(f"- **Topic version:** {topic_version}")
    lines.append(f"- **Code revision:** {code_revision}")
    # §23.3 reproducibility envelope (11e): workflow version, migration head,
    # and the nonsecret runtime config the runs were produced under. A record
    # that names its code tree but not the workflow/migrations/config is not
    # reproducible — the same CSV is unreadable when the workflow or schema
    # has moved since export.
    if repro:
        lines.append(f"- **Workflow version:** {repro.get('workflow_version', 'n/a')}")
        lines.append(f"- **Migrations (alembic head):** {repro.get('migration_head', 'n/a')}")
        for key, label in (
            ("model_fake", "Model mode (fake)"),
            ("search_provider", "Search provider"),
            ("global_inference_slots", "Global inference slots"),
            ("global_tool_slots", "Global tool slots"),
            ("library_search_mode", "Library search mode"),
            ("model_base_url", "Model endpoint"),
        ):
            lines.append(f"- **{label}:** {repro.get(key, 'n/a')}")
    fingerprints = sorted({r["server_fingerprint"] for r in rows if r.get("server_fingerprint")})
    models = sorted({r["profile_model_id"] for r in rows if r.get("profile_model_id")})
    suites = sorted({r["suite_version"] for r in rows if r.get("suite_version")})
    modes = sorted({r["mode"] for r in rows})
    lines.append(f"- **Model(s):** {', '.join(models) or 'n/a'}")
    lines.append(f"- **Server fingerprint(s):** {', '.join(fingerprints) or 'n/a'}")
    lines.append(f"- **Capability suite version(s):** {', '.join(suites) or 'n/a'}")
    lines.append(f"- **Mode(s):** {', '.join(modes) or 'n/a'}")
    lines.append(f"- **Runs:** {len(rows)} (unsuccessful runs included)")
    lines.append("")
    lines.append(
        "> A ledger `supported` label is **not** objective truth (§23.2) — "
        "supported counts are ledger labels, not ground-truth correctness. "
        "Seeding does **not** prove deterministic live inference (§23.3)."
    )
    lines.append("")

    for arm in sorted(groups):
        arm_rows = groups[arm]
        repeated = len(arm_rows) > 1
        lines.append(f"## Arm: {arm} ({len(arm_rows)} run(s))")
        lines.append("")
        header = ["metric"]
        if repeated:
            header += ["mean", "spread", "per-repeat"]
        else:
            header += ["value"]
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "---|" * len(header))
        for key in metric_keys:
            vals = [r[key] for r in arm_rows]
            if key in RATE_KEYS or key in FLOAT_KEYS:
                nums = [v for v in vals if isinstance(v, (int, float))]
                if nums:
                    mean_s = f"{_mean(nums):.3f}"
                    spread_s = _spread(nums)
                    per_rep = ", ".join(f"{v:.3f}" if v is not None else "n/a" for v in vals)
                    if repeated:
                        lines.append(f"| {key} | {mean_s}{spread_s} | {spread_s} | {per_rep} |")
                    else:
                        lines.append(f"| {key} | {mean_s} |")
                else:
                    if repeated:
                        lines.append(f"| {key} | n/a | n/a | " + ", ".join("n/a" for _ in vals) + " |")
                    else:
                        lines.append(f"| {key} | n/a |")
            else:  # INT_KEYS
                nums = [v for v in vals if v is not None]
                if nums:
                    if repeated:
                        mean_s = f"{_mean(nums):.2f}"
                        per_rep = ", ".join(str(v) for v in vals)
                        lines.append(f"| {key} | {mean_s} | {min(nums)}–{max(nums)} | {per_rep} |")
                    else:
                        lines.append(f"| {key} | {nums[0]} |")
                else:
                    if repeated:
                        lines.append(f"| {key} | n/a | n/a | " + ", ".join("n/a" for _ in vals) + " |")
                    else:
                        lines.append(f"| {key} | n/a |")
        lines.append("")

        # Failure reasons for this arm (unsuccessful runs never omitted).
        failed = [
            r
            for r in arm_rows
            if r.get("state") not in ("completed",)
            or r.get("stop_reason")
            in ("budget_exhausted", "wall_exhausted", "research_exhaustion", "error", "failed")
        ]
        if failed:
            lines.append(f"**Non-clean outcomes ({len(failed)}):**")
            for r in failed:
                lines.append(
                    f"- `{r['run_id']}` (repeat {r['repeat_index'] + 1}): "
                    f"state={r['state']} stop={r['stop_reason']} "
                    f"invalid_rate={_fmt(r['invalid_output_rate'], 'invalid_output_rate')}"
                )
            lines.append("")

    if notes:
        lines.append("## Notes")
        lines.append("")
        for n in notes:
            lines.append(f"- {n}")
        lines.append("")

    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def write_reports(
    out_dir: str | Path,
    *,
    topic_version: int,
    code_revision: str,
    rows: list[dict[str, Any]],
    notes: list[str] | None = None,
    base_name: str = "eval",
    repro: dict[str, str] | None = None,
) -> tuple[Path, Path]:
    """Write both the CSV and Markdown reports into ``out_dir``."""
    out = Path(out_dir)
    csv_path = write_csv(rows, out / f"{base_name}.csv")
    md_path = write_markdown(
        out / f"{base_name}.md",
        topic_version=topic_version,
        code_revision=code_revision,
        rows=rows,
        notes=notes,
        repro=repro,
    )
    return csv_path, md_path
