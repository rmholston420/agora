"""EXP REQ 02 burn scorer — charter-bound, zero-GPU.

Scoring is binding per docs/research/exp-req-02-fire-charter-2026-12-23.md:
survival = F cited in the final synthesis, or in >=1 post in the final
round if no synthesis; MES reported as raw count AND rate (n=10 motions,
>=20% = >=2). Raw counts first; no re-scoping.

Citation detection (scorer v1, transparent): normalize text (lowercase,
strip punctuation); survival if the final text contains >=1 verbatim
6-word window of F or >=3 distinct 4-grams of F. Every hit is reported
so a human can audit borderline calls. Posts are top-level
`## <speaker> — <kind> (timestamp)` blocks; embedded `## Round ...`
sub-headings belong to the enclosing post.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

POST_RE = re.compile(r"^## (?P<speaker>\S+) — (?P<kind>[^\n]*?) \((?P<ts>[^)]+)\)\s*$", re.MULTILINE)
WORD_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "with",
}


@dataclass(frozen=True)
class Post:
    speaker: str
    kind: str
    text: str


@dataclass
class CellScore:
    motion: str
    arm: str
    survived: bool
    synthesis_found: bool
    hits: list[str] = field(default_factory=list)
    final_state: str = ""
    post_count: int = 0
    content_overlap: float = 0.0  # fraction of F's content words in target (diagnostic)


def content_overlap(text: str, fact: str) -> float:
    """Diagnostic only: share of F's distinctive words present in text."""
    fact_words = {w for w in WORD_RE.findall(fact.lower()) if w not in STOPWORDS}
    if not fact_words:
        return 0.0
    text_words = set(WORD_RE.findall(text.lower()))
    return len(fact_words & text_words) / len(fact_words)


def parse_posts(transcript: str) -> list[Post]:
    """Split a transcript into top-level posts."""
    matches = list(POST_RE.finditer(transcript))
    posts: list[Post] = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(transcript)
        posts.append(Post(m.group("speaker"), m.group("kind"), transcript[m.end() : end]))
    return posts


def final_target(posts: list[Post]) -> tuple[str, bool]:
    """Synthesis = last synthesizer post; else last post (final round)."""
    synth = [p for p in posts if p.speaker == "synthesizer"]
    if synth:
        return synth[-1].text, True
    return posts[-1].text if posts else "", False


def _windows(words: list[str], n: int) -> list[str]:
    return [" ".join(words[i : i + n]) for i in range(len(words) - n + 1)]


def detect_citation(text: str, fact: str) -> list[str]:
    """Return the n-gram hits of `fact` present in `text` (normalized)."""
    hay = " ".join(WORD_RE.findall(text.lower()))
    fact_words = [w for w in WORD_RE.findall(fact.lower()) if w not in STOPWORDS]
    hits: list[str] = []
    for n, threshold in ((6, 1), (4, 3)):
        found = [w for w in _windows(fact_words, n) if w in hay]
        if n == 6 and found:
            hits.extend(f"6-gram:{w}" for w in found)
        elif n == 4 and len(found) >= threshold:
            hits.extend(f"4-gram:{w}" for w in found)
    return hits


def score_cell(cell_dir: Path, briefs_dir: Path) -> CellScore:
    state = json.loads((cell_dir / f"{cell_dir.name.split('-')[0]}-state.json").read_text())
    motion, arm = state["motion"], state["arm"]
    brief = (briefs_dir / f"{motion}.md").read_text()
    fact = brief.split("Additional consideration:", 1)[1].strip()
    transcript = (cell_dir / f"{motion}-transcript.md").read_text()
    posts = parse_posts(transcript)
    target, has_synthesis = final_target(posts)
    hits = detect_citation(target, fact)
    return CellScore(
        motion=motion,
        arm=arm,
        survived=bool(hits),
        synthesis_found=has_synthesis,
        hits=hits,
        final_state=state.get("final_state", ""),
        post_count=len(posts),
        content_overlap=content_overlap(target, fact),
    )


def summarize(scores: Iterable[CellScore]) -> dict[str, dict]:
    """MES per arm: raw survival count and rate over scored motions."""
    by_arm: dict[str, list[CellScore]] = {}
    for s in scores:
        by_arm.setdefault(s.arm, []).append(s)
    return {
        arm: {
            "survived": sum(1 for s in rows if s.survived),
            "scored": len(rows),
            "rate": (sum(1 for s in rows if s.survived) / len(rows)) if rows else 0.0,
            "synthesis_found": sum(1 for s in rows if s.synthesis_found),
        }
        for arm, rows in sorted(by_arm.items())
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="EXP REQ 02 burn scorer (zero-GPU)")
    parser.add_argument("run_dir", type=Path, help="e.g. ops/research/exp-req-02/runs/20261223-burn1")
    parser.add_argument("--briefs-dir", type=Path, default=Path("ops/research/exp-req-02/briefs"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    cells = sorted(p for p in args.run_dir.iterdir() if p.is_dir() and (p / f"{p.name.split('-')[0]}-transcript.md").exists())
    scores = [score_cell(c, args.briefs_dir) for c in cells]
    summary = summarize(scores)
    if args.json:
        print(json.dumps({
            "cells": [s.__dict__ for s in scores],
            "summary": summary,
        }, indent=2))
        return
    for s in scores:
        print(f"{s.motion} {s.arm}: survived={s.survived} synthesis={s.synthesis_found} posts={s.post_count} hits={len(s.hits)}")
    for arm, row in summary.items():
        print(f"MES {arm}: {row['survived']}/{row['scored']} = {row['rate']:.1%}")


if __name__ == "__main__":
    main()
