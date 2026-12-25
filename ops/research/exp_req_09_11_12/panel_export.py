"""EXP REQ 09/11/12 panel export: pilot packs -> JSON + handout.

Parses the frozen task sets out of
`docs/research/exp-req-09-11-12-pilot-packs-2026-12-24.md` (the
source of truth; no task text is duplicated here) and emits:

- a machine-readable JSON pack (arms, tasks, metrics, flip rule,
  panel gate) for the scorer in `pilot.py`;
- a Markdown participant handout (what the panel sees).

The export refuses to emit if a task set does not match the
pre-registered counts (09: 4, 11: 4, 12: 3) — a drifted pilot
pack must be re-frozen, not exported silently. Panels stay
human-gated (09/11 n≥8, 12 n≥6/arm); this only makes the packs
handable.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKS = ROOT / "docs/research/exp-req-09-11-12-pilot-packs-2026-12-24.md"

# Pre-registered structure: (task count, panel gate description)
EXPECTED = {
    "09": {"tasks": 4, "panel_gate": "n>=8"},
    "11": {"tasks": 4, "panel_gate": "n>=8"},
    "12": {"tasks": 3, "panel_gate": "n>=6/arm"},
}
_SECTION = re.compile(r"^## EXP REQ (\d+) — (.+)$", re.M)
_TASK = re.compile(r"^\s*(\d+)\.\s+(.+)$", re.M)
_METRICS = re.compile(r"^- Primary metrics(?: \([^)]*\))?: (.+)$", re.M)
_FLIP = re.compile(r"^- Flip rule(?: \([^)]*\))?: (.+)$", re.M)


def parse_packs(path: Path = PACKS) -> dict:
    text = path.read_text(encoding="utf-8")
    sections = list(_SECTION.finditer(text))
    packs: dict[str, dict] = {}
    for i, match in enumerate(sections):
        key = match.group(1)
        body = text[match.end():sections[i + 1].start() if i + 1 < len(sections) else len(text)]
        # Tasks may wrap onto indented continuation lines; join them so the
        # handout shows the full task text, not the first line only.
        tasks: list[str] = []
        for line in body.splitlines():
            m = _TASK.match(line)
            if m:
                tasks.append(m.group(2).strip())
            elif tasks and line.startswith(" ") and line.strip():
                tasks[-1] = f"{tasks[-1]} {line.strip()}"
        metrics = _METRICS.search(body)
        flip = _FLIP.search(body)
        if not metrics or not flip:
            raise ValueError(f"EXP REQ {key}: missing Primary metrics or Flip rule")
        packs[key] = {
            "title": match.group(2).strip(),
            "tasks": tasks,
            "metrics": metrics.group(1).strip(),
            "flip_rule": flip.group(1).strip(),
        }
    for key, spec in EXPECTED.items():
        if key not in packs:
            raise ValueError(f"EXP REQ {key} section missing from pilot packs")
        if len(packs[key]["tasks"]) != spec["tasks"]:
            raise ValueError(
                f"EXP REQ {key}: expected {spec['tasks']} tasks, found {len(packs[key]['tasks'])} — "
                "re-freeze the pack before exporting"
            )
        packs[key]["panel_gate"] = spec["panel_gate"]
    return packs


def export_json(packs: dict | None = None, out: Path | None = None) -> dict:
    packs = packs if packs is not None else parse_packs()
    if out is not None:
        out.write_text(json.dumps(packs, indent=2), encoding="utf-8")
    return packs


def render_handout(packs: dict | None = None) -> str:
    packs = packs if packs is not None else parse_packs()
    lines = [
        "# EXP REQ 09/11/12 — participant handout",
        "",
        "You will complete the tasks below in each arm. Order is",
        "counterbalanced. Think aloud. The facilitator records",
        "timing and outcomes; you never see the scoring rubric.",
        "",
    ]
    for key in ("09", "11", "12"):
        pack = packs[key]
        lines.append(f"## EXP REQ {key} — {pack['title']}")
        lines.append(f"Panel gate: {pack['panel_gate']}.")
        lines.append("")
        for i, task in enumerate(pack["tasks"], 1):
            lines.append(f"{i}. {task}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ops/research/exp_req_09_11_12/panel_export"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_json(out=out_dir / "packs.json")
    (out_dir / "handout.md").write_text(render_handout(), encoding="utf-8")
    print(f"exported {len(parse_packs())} packs to {out_dir}")
