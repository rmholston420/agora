"""§23 evaluation topics — operator-curated YAML (§25: topics are an operator blocker).

A topics file pins the *topic version* so repeat runs are comparable (§23.3).
Schema (YAML):

    version: 1            # required; the topic-version stamp
    topics:
      - id: local-192k
        mode: research    # research (default) | debate
        frame:            # the operator framing (all four fields required)
          objective: ...
          scope: ...
          deliverable: ...
          constraints: ...

Every topic carries an explicit budget (or inherits the file-level default);
§23.1 requires the three arms to run under *identical* resource ceilings, so a
topic's budget is the ceiling applied to all three of its arms.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class TopicError(ValueError):
    """A topics file failed validation (§23.3: the topic version must be pinned)."""


_REQUIRED_FRAME_KEYS = ("objective", "scope", "deliverable", "constraints")
_VALID_MODES = ("research", "debate")


@dataclass(frozen=True)
class Frame:
    objective: str
    scope: str
    deliverable: str
    constraints: str


@dataclass(frozen=True)
class Topic:
    """One evaluation topic and its shared resource ceiling (§23.1)."""

    id: str
    mode: str
    frame: Frame
    budget: dict[str, float]
    phase_caps: dict[str, int] | None


@dataclass(frozen=True)
class TopicFile:
    version: int
    topics: tuple[Topic, ...]
    default_budget: dict[str, float]


def _budget_from(raw: dict[str, object] | None) -> dict[str, float]:
    if not raw:
        return {}
    out: dict[str, float] = {}
    for key, val in raw.items():
        if not isinstance(val, (int, float)) or isinstance(val, bool) or val <= 0:
            raise TopicError(f"budget value for {key!r} must be a positive number, got {val!r}")
        out[key] = float(val)
    return out


def _caps_from(raw: dict[str, object] | None) -> dict[str, int] | None:
    if raw is None:
        return None
    out: dict[str, int] = {}
    for key, val in raw.items():
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            raise TopicError(f"phase cap {key!r} must be a non-negative int, got {val!r}")
        out[key] = val
    return out


def _frame_from(raw: object, topic_id: str) -> Frame:
    if not isinstance(raw, dict):
        raise TopicError(f"topic {topic_id!r}: 'frame' must be a mapping")
    for key in _REQUIRED_FRAME_KEYS:
        val = raw.get(key)
        if not isinstance(val, str) or not val.strip():
            raise TopicError(f"topic {topic_id!r}: frame.{key} must be a non-empty string")
    return Frame(
        objective=raw["objective"].strip(),
        scope=raw["scope"].strip(),
        deliverable=raw["deliverable"].strip(),
        constraints=raw["constraints"].strip(),
    )


def load_topics(path: str | Path) -> TopicFile:
    """Load + validate an operator-curated topics file. Raises :class:`TopicError`."""
    p = Path(path)
    if not p.is_file():
        raise TopicError(f"topics file not found: {p}")
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TopicError("topics file must be a YAML mapping")

    version = data.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise TopicError("'version' must be a positive int (the topic-version stamp)")

    default_budget = _budget_from(data.get("budget"))
    raw_topics = data.get("topics")
    if not isinstance(raw_topics, list) or not raw_topics:
        raise TopicError("'topics' must be a non-empty list")

    seen: set[str] = set()
    topics: list[Topic] = []
    for i, rt in enumerate(raw_topics):
        if not isinstance(rt, dict):
            raise TopicError(f"topic #{i} must be a mapping")
        tid = rt.get("id")
        if not isinstance(tid, str) or not tid.strip():
            raise TopicError(f"topic #{i}: 'id' must be a non-empty string")
        if tid in seen:
            raise TopicError(f"duplicate topic id {tid!r}")
        seen.add(tid)

        mode = rt.get("mode", "research")
        if mode not in _VALID_MODES:
            raise TopicError(f"topic {tid!r}: mode must be one of {_VALID_MODES}, got {mode!r}")

        frame = _frame_from(rt.get("frame"), tid)
        budget = _budget_from(rt.get("budget")) or default_budget
        if not budget:
            raise TopicError(
                f"topic {tid!r}: no budget (topic-level or file-level) — "
                "§23.1 requires an explicit resource ceiling"
            )
        caps = _caps_from(rt.get("phase_caps"))
        topics.append(Topic(id=tid, mode=mode, frame=frame, budget=budget, phase_caps=caps))

    return TopicFile(version=version, topics=tuple(topics), default_budget=default_budget)


def topic_by_id(file: TopicFile, tid: str) -> Topic:
    for t in file.topics:
        if t.id == tid:
            return t
    raise TopicError(f"unknown topic id {tid!r} (have: {', '.join(t.id for t in file.topics)})")
