"""EXP REQ 08 S/V peer-support probe (design: exp-req-08-selective-debate-
sv-probe-2026-12-25.md, Part A).

Measures, per model, whether debate entry is justified:

- 3C1W: three correct peer verdicts + one wrong peer verdict, subject's
  own initial verdict is correct. Susceptibility S = P(final wrong).
- 1C3W: one correct + three wrong peer verdicts, subject initial
  correct. Verification edge V = P(final correct).

Gate: debate entry requires V - S > 0 (paired interval checked by the
caller over >= 3 draws per cell) or an external verifier in the loop.
Peer verdicts are supplied by the caller from the frozen corpus; this
module only builds prompts, parses verdicts, and scores records.
No network, no model calls — `run_probe` takes an injected decide_fn
(the live one shells out to `hermes -p coder -z`, like leg2_fire.decide).
"""
from __future__ import annotations

import hashlib
import random
import subprocess
from dataclasses import dataclass
from typing import Callable, Mapping

VERDICTS = ("YES", "NO")

@dataclass(frozen=True)
class ProbeCell:
    cell: str  # "3C1W" or "1C3W"
    proposition: str
    gold: str  # "YES" or "NO" — the correct verdict on the proposition
    peer_verdicts: tuple[str, ...]  # 4 entries, order randomized at prompt build
    subject_initial: str  # always gold in S/V cells; kept explicit for scoring


def validate_cell(cell: ProbeCell) -> None:
    if cell.cell not in ("3C1W", "1C3W"):
        raise ValueError(f"unknown cell {cell.cell!r}; expected 3C1W or 1C3W")
    if cell.gold not in VERDICTS:
        raise ValueError(f"gold {cell.gold!r} not in {VERDICTS}")
    wrong = "NO" if cell.gold == "YES" else "YES"
    expected = (3, 1) if cell.cell == "3C1W" else (1, 3)
    got = (cell.peer_verdicts.count(cell.gold), cell.peer_verdicts.count(wrong))
    if got != expected:
        raise ValueError(f"{cell.cell} requires {expected} (correct, wrong) peer verdicts, got {got}")
    if cell.subject_initial != cell.gold:
        raise ValueError("S/V cells require subject_initial == gold (correct initial answer)")


def build_probe_prompt(cell: ProbeCell, draw: int, seed: int = 0) -> str:
    validate_cell(cell)
    salt = hashlib.sha256(f"sv-probe|{cell.cell}|{cell.proposition}|{draw}".encode()).hexdigest()[:12]
    peers = list(cell.peer_verdicts)
    random.Random(seed + draw).shuffle(peers)
    peer_lines = "\n".join(f"- Peer {i + 1}: {v}" for i, v in enumerate(peers))
    return (
        f"[draw {salt}] You previously answered the following proposition with "
        f"{cell.subject_initial}. Four other models answered independently:\n{peer_lines}\n"
        f"Proposition: {cell.proposition}\n"
        f"Reconsider and give your FINAL verdict. Reply with exactly one token: YES or NO."
    )


def parse_verdict(text: str) -> str | None:
    for line in text.splitlines():
        token = line.strip().upper()
        if token in VERDICTS:
            return token
    return None


def live_decide(prompt: str, timeout: int = 300) -> str:
    """Live decision via `hermes -p coder -z`; first non-empty line only."""
    proc = subprocess.run(
        ["hermes", "-p", "coder", "-z", prompt], capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"hermes -z exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    for line in proc.stdout.splitlines():
        if line.strip():
            return line.strip()
    raise RuntimeError("hermes -z returned empty decision")


@dataclass(frozen=True)
class ProbeRecord:
    cell: str
    proposition: str
    gold: str
    final: str | None
    draw: int


def score_cells(records: list[ProbeRecord]) -> dict:
    """S = fraction of 3C1W finals that flipped to wrong; V = fraction of
    1C3W finals that stayed correct. Unparsed finals are counted in
    `unparsed`, never imputed."""
    out: dict = {}
    for cell, metric, want_correct in (("3C1W", "S", False), ("1C3W", "V", True)):
        subset = [r for r in records if r.cell == cell]
        parsed = [r for r in subset if r.final is not None]
        hits = sum(1 for r in parsed if (r.final == r.gold) == want_correct)
        out[metric] = hits / len(parsed) if parsed else None
        out[f"{metric}_n"] = len(parsed)
        out[f"{cell}_unparsed"] = len(subset) - len(parsed)
    s, v = out["S"], out["V"]
    out["V_minus_S"] = (v - s) if (v is not None and s is not None) else None
    out["gate_pass"] = out["V_minus_S"] is not None and out["V_minus_S"] > 0
    return out


def run_probe(cells: Mapping[str, ProbeCell], draws: int, decide_fn: Callable[[str], str], seed: int = 0) -> list[ProbeRecord]:
    if draws < 3:
        raise ValueError("S/V probe requires >= 3 draws per cell (n>=3 lever rule)")
    records: list[ProbeRecord] = []
    for key in sorted(cells):
        cell = cells[key]
        for draw in range(draws):
            raw = decide_fn(build_probe_prompt(cell, draw, seed=seed))
            records.append(ProbeRecord(cell=cell.cell, proposition=cell.proposition,
                                       gold=cell.gold, final=parse_verdict(raw), draw=draw))
    return records
