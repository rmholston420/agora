"""SDX §5/§9.2/§9.3 (ADR-SDX-011): operator standing reads, operator
ratings and the intervention A/B evaluation report.

* ``GET /rooms/{id}/standing`` — the LATEST standing snapshot per agent
  (axes as counts + bounded rates + sample sizes; no composite score, no
  composite sort — spec §14.5). Operator-only.
* ``POST /ratings`` — the operator's 3-point content rating (spec §9.2:
  never shown to agents, never feeds standing directly; append-only log,
  the CURRENT rating per target is the latest ``rated_at``).
* ``GET /rooms/{id}/dynamics/eval-report`` — the §9.3 A/B report (Markdown)
  comparing intervention on vs off forum sessions: room-scope metrics per
  session, operator-rated usefulness and tokens per useful outcome.
  States sample sizes; never claims significance when sessions per arm <
  ``MIN_SESSIONS_PER_ARM`` (default 8).

Flag-gated in the service (``validation_error`` DomainError when the single
SDX switch is off — spec §10.3), mirroring the S4 service.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import String, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Activation,
    Agent,
    ContextBundle,
    ModelCall,
    Post,
    ResearchLaunch,
    Room,
    Run,
    SdxCalibrationMapping,
    SdxDynamicsMetric,
    SdxInterventionPolicy,
    SdxOperatorRating,
    SdxStandingSnapshot,
    Thread,
)
from agora.settings import AgoraSettings

RATING_VALUES = ("not_useful", "somewhat", "useful")
RATING_SCORE = {"not_useful": 0, "somewhat": 1, "useful": 2}
MIN_SESSIONS_PER_ARM = 8


def _flagged() -> DomainError:
    return DomainError(ErrorCode.validation_error, "SDX is not enabled on this deployment")


def _as_dt(value: Any) -> datetime | None:
    """House idiom: created_at is annotated str but stored timestamptz —
    the driver may hand back either; normalize to aware UTC."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _session_index(active_run_id: str | None) -> int:
    """Same deterministic per-forum-session index as the alert pass (the
    alternating A/B key — §9.3 "per forum session")."""
    if not active_run_id:
        return 0
    return int.from_bytes(hashlib.sha256(str(active_run_id).encode()).digest()[:4], "big") % 1000


def _alternating_active(seed: str, room_id: str, session_index: int) -> bool:
    """The same seeded on/off decision the alert pass makes (deterministic
    function of seed + room + session index)."""
    h = hashlib.sha256(f"{seed}:{room_id}:{session_index}".encode()).digest()
    return h[0] % 2 == 0


class StandingService:
    """§5/§9.2/§9.3: operator standing reads + ratings + eval report."""

    def __init__(self, settings: AgoraSettings, session_factory: Any) -> None:
        self._settings = settings
        self._session_factory = session_factory

    def enabled(self) -> bool:
        return self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS

    # --- §13: GET /rooms/{id}/standing ------------------------------------

    async def standing(self, room_id: str) -> dict[str, Any] | DomainError:
        """The room's LATEST standing snapshot per agent (one row each — the
        newest id per (room, agent)), with the formula version + window.
        No composite score and no composite sort (spec §14.5); rows are
        ordered by agent id for stable rendering."""
        if not self.enabled():
            return _flagged()
        async with self._session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                return DomainError(ErrorCode.not_found, f"room not found: {room_id}")
            # UUIDv7 ids are time-ordered, so lexicographic max of the text
            # form is the newest snapshot per agent (Postgres has no max(uuid)).
            sub = (
                select(
                    SdxStandingSnapshot.agent_id,
                    func.max(func.cast(SdxStandingSnapshot.id, String)).label("max_id"),
                )
                .where(SdxStandingSnapshot.room_id == room_id)
                .group_by(SdxStandingSnapshot.agent_id)
                .subquery()
            )
            snaps = (
                (
                    await session.execute(
                        select(SdxStandingSnapshot)
                        .join(
                            sub,
                            func.cast(SdxStandingSnapshot.id, String) == sub.c.max_id,
                        )
                        .order_by(SdxStandingSnapshot.agent_id)
                    )
                )
                .scalars()
                .all()
            )
            agent_names: dict[str, str] = {}
            if snaps:
                ids = [str(s.agent_id) for s in snaps]
                agents = (await session.execute(select(Agent).where(Agent.id.in_(ids)))).scalars().all()
                agent_names = {str(a.id): a.display_name for a in agents}
            return {
                "room_id": room_id,
                "count": len(snaps),
                "agents": [
                    {
                        "agent_id": str(s.agent_id),
                        "agent_name": agent_names.get(str(s.agent_id), ""),
                        "formula_version": s.formula_version,
                        "window_start": _iso(s.window_start),
                        "window_end": _iso(s.window_end),
                        "axes": s.axes,
                        "sample_sizes": s.sample_sizes,
                    }
                    for s in snaps
                ],
            }

    # --- §13: POST /ratings ------------------------------------------------

    async def rate(
        self,
        *,
        room_id: str,
        target_kind: str,
        target_id: str,
        rating: str,
        rated_by: str = "operator",
    ) -> dict[str, Any] | DomainError:
        """§9.2: record one operator 3-point rating. Append-only: re-rating
        the same target adds a row (history is the table; the CURRENT rating
        is the latest ``rated_at``). Validates the target exists in the room.
        Never shown to agents; never feeds standing (offline evaluation only)."""
        if not self.enabled():
            return _flagged()
        if target_kind not in ("post", "thread_digest"):
            return DomainError(ErrorCode.validation_error, "target_kind must be 'post' or 'thread_digest'")
        if rating not in RATING_VALUES:
            return DomainError(
                ErrorCode.validation_error, f"rating must be one of {', '.join(RATING_VALUES)}"
            )
        async with self._session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                return DomainError(ErrorCode.not_found, f"room not found: {room_id}")
            if target_kind == "post":
                post = (
                    (await session.execute(select(Post).where(Post.id == target_id, Post.room_id == room_id)))
                    .scalars()
                    .first()
                )
                if post is None:
                    return DomainError(ErrorCode.not_found, f"post not found: {target_id}")
            else:
                thread = (
                    (
                        await session.execute(
                            select(Thread).where(Thread.id == target_id, Thread.room_id == room_id)
                        )
                    )
                    .scalars()
                    .first()
                )
                if thread is None:
                    return DomainError(ErrorCode.not_found, f"thread not found: {target_id}")
            row = SdxOperatorRating(
                room_id=room_id,
                target_kind=target_kind,
                target_id=str(target_id),
                rating=rating,
                rated_by=rated_by,
                rated_at=datetime.now(UTC),
            )
            session.add(row)
            await session.commit()
            rating_id = str(row.id)
        return {
            "accepted": True,
            "id": rating_id,
            "room_id": room_id,
            "target_kind": target_kind,
            "target_id": str(target_id),
            "rating": rating,
        }

    # --- T5.2: operator calibration mapping (spec §5.2) ----------------------

    async def set_calibration_mapping(
        self, *, launch_id: str, outcome_value: float, rule_text: str = ""
    ) -> dict[str, Any] | DomainError:
        """T5.2 / spec §5.2: the operator sets the BINARY outcome mapping for
        a research launch ("set by the operator at launch time... never
        estimated by a model"). One mapping per launch (unique ``launch_id``):
        re-setting REPLACES the row's outcome value + rule text (the mapping
        is operator state, not an append-only ledger). Without a mapping the
        calibration axis is not computed for that launch's proposals."""
        if not self.enabled():
            return _flagged()
        if outcome_value not in (0, 1, 0.0, 1.0):
            # spec §5.2: the mapping is BINARY (launch outcome 0/1), never estimated.
            return DomainError(ErrorCode.validation_error, "outcome_value must be binary (0 or 1)")
        async with self._session_factory() as session:
            launch = (
                (await session.execute(select(ResearchLaunch).where(ResearchLaunch.id == launch_id)))
                .scalars()
                .first()
            )
            if launch is None:
                return DomainError(ErrorCode.not_found, f"launch not found: {launch_id}")
            existing = (
                (
                    await session.execute(
                        select(SdxCalibrationMapping).where(SdxCalibrationMapping.launch_id == launch_id)
                    )
                )
                .scalars()
                .first()
            )
            if existing is None:
                row = SdxCalibrationMapping(
                    launch_id=str(launch_id),
                    outcome_value=round(float(outcome_value), 4),
                    rule_text=rule_text,
                    set_by_operator_at=datetime.now(UTC),
                )
                session.add(row)
                await session.commit()
                mapping_id = str(row.id)
                created = True
            else:
                existing.outcome_value = round(float(outcome_value), 4)
                existing.rule_text = rule_text
                existing.set_by_operator_at = datetime.now(UTC)
                await session.commit()
                mapping_id = str(existing.id)
                created = False
        return {
            "accepted": True,
            "id": mapping_id,
            "launch_id": str(launch_id),
            "outcome_value": round(float(outcome_value), 4),
            "created": created,
        }

    # --- §13: GET /rooms/{id}/dynamics/eval-report -------------------------

    async def eval_report(
        self, room_id: str, *, from_ts: str | None = None, to_ts: str | None = None
    ) -> dict[str, Any] | DomainError:
        """§9.3: the intervention A/B Markdown report comparing on vs off
        forum sessions. Arms come from the ALTERNATING policy's seeded
        per-session decision (the same function the alert pass applies);
        with no alternating policy there are no arms to compare. Sample
        sizes are stated; no significance claim when either arm has fewer
        than ``MIN_SESSIONS_PER_ARM`` sessions."""
        if not self.enabled():
            return _flagged()
        window_start = _parse_ts(from_ts)
        window_end = _parse_ts(to_ts)
        async with self._session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                return DomainError(ErrorCode.not_found, f"room not found: {room_id}")

            runs_q = select(Run).where(Run.room_id == room_id)
            if window_start is not None:
                runs_q = runs_q.where(Run.started_at >= window_start)
            if window_end is not None:
                runs_q = runs_q.where(Run.started_at < window_end)
            runs = list((await session.execute(runs_q)).scalars().all())
            runs = [r for r in runs if r.started_at is not None]

            policy = (
                (
                    await session.execute(
                        select(SdxInterventionPolicy)
                        .where(
                            SdxInterventionPolicy.room_id == room_id,
                            SdxInterventionPolicy.evaluation_mode == "alternating",
                        )
                        .order_by(SdxInterventionPolicy.version.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            seed = policy.seed if policy is not None else ""

            arms: dict[str, bool] = {}
            if policy is not None:
                for r in runs:
                    arms[str(r.id)] = _alternating_active(seed, room_id, _session_index(str(r.id)))
            on_ids = [s for s, a in arms.items() if a]
            off_ids = [s for s, a in arms.items() if not a]

            room_metrics = (
                (
                    await session.execute(
                        select(SdxDynamicsMetric).where(
                            SdxDynamicsMetric.room_id == room_id,
                            SdxDynamicsMetric.scope_kind == "room",
                        )
                    )
                )
                .scalars()
                .all()
            )
            on_metrics = _metrics_by_run(runs, room_metrics, on_ids)
            off_metrics = _metrics_by_run(runs, room_metrics, off_ids)

            on_ratings = await _rating_scores(session, room_id, on_ids)
            off_ratings = await _rating_scores(session, room_id, off_ids)
            on_tokens = await _run_tokens(session, room_id, on_ids)
            off_tokens = await _run_tokens(session, room_id, off_ids)

            lines: list[str] = []
            lines.append(f"# SDX intervention A/B report — room `{room_id}`")
            lines.append("")
            if from_ts or to_ts:
                lines.append(f"Window: {from_ts or '…'} → {to_ts or '…'}")
            lines.append(f"Sessions — on: {len(on_ids)}, off: {len(off_ids)}")
            lines.append("")
            if policy is None:
                lines.append(
                    "No `alternating` intervention policy for this room — there are no A/B arms to compare."
                )
                return {"room_id": room_id, "markdown": "\n".join(lines)}
            if len(on_ids) < MIN_SESSIONS_PER_ARM or len(off_ids) < MIN_SESSIONS_PER_ARM:
                lines.append(
                    f"**No significance claim**: sessions per arm "
                    f"({len(on_ids)}/{len(off_ids)}) < {MIN_SESSIONS_PER_ARM} "
                    "(min_sessions_per_arm)."
                )
                lines.append("")
            lines.append("| Metric | On (n) | Off (n) | On mean | Off mean |")
            lines.append("|---|---|---|---|---|")
            for k in sorted(set(on_metrics) | set(off_metrics)):
                a = on_metrics.get(k, [])
                b = off_metrics.get(k, [])
                lines.append(f"| {k} | {len(a)} | {len(b)} | {_f(_mean(a))} | {_f(_mean(b))} |")
            lines.append("")
            lines.append("| Operator ratings | On (n) | Off (n) | On mean | Off mean |")
            lines.append("|---|---|---|---|---|")
            lines.append(
                f"| usefulness (0-2) | {len(on_ratings)} | {len(off_ratings)} | "
                f"{_f(_mean(on_ratings))} | {_f(_mean(off_ratings))} |"
            )
            lines.append("")
            lines.append(
                f"Tokens — on: {sum(on_tokens)} across {len(on_ids)} sessions; "
                f"off: {sum(off_tokens)} across {len(off_ids)} sessions."
            )
            useful_on = sum(1 for r in on_ratings if r == 2)
            useful_off = sum(1 for r in off_ratings if r == 2)
            tpu_on = sum(on_tokens) / useful_on if useful_on else 0.0
            tpu_off = sum(off_tokens) / useful_off if useful_off else 0.0
            lines.append(
                f"Tokens per useful outcome — on: {_f(tpu_on)} "
                f"({useful_on} useful); off: {_f(tpu_off)} "
                f"({useful_off} useful)."
            )
            lines.append("")
            lines.append(
                "Sample sizes are stated per metric above. This report "
                "describes the observed arms; it makes NO significance claim "
                f"when sessions per arm < {MIN_SESSIONS_PER_ARM}."
            )
            return {"room_id": room_id, "markdown": "\n".join(lines)}


async def _rating_scores(session: AsyncSession, room_id: str, run_ids: list[str]) -> list[int]:
    """Current operator rating scores for posts authored in the runs."""
    if not run_ids:
        return []
    post_ids = [
        str(p)
        for (p,) in (
            await session.execute(select(Post.id).where(Post.room_id == room_id, Post.run_id.in_(run_ids)))
        ).all()
    ]
    if not post_ids:
        return []
    rows = (
        (
            await session.execute(
                select(SdxOperatorRating).where(
                    SdxOperatorRating.room_id == room_id,
                    SdxOperatorRating.target_kind == "post",
                    SdxOperatorRating.target_id.in_(post_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    current: dict[str, SdxOperatorRating] = {}
    for r in rows:
        cur = current.get(r.target_id)
        if cur is None or (r.rated_at or datetime.min.replace(tzinfo=UTC)) > (
            cur.rated_at or datetime.min.replace(tzinfo=UTC)
        ):
            current[r.target_id] = r
    return [RATING_SCORE.get(r.rating, 0) for r in current.values()]


async def _run_tokens(session: AsyncSession, room_id: str, run_ids: list[str]) -> list[int]:
    """Model-call tokens (prompt + completion) per run, via the house join
    ModelCall → ContextBundle → Activation → Run (usage is JSONB)."""
    if not run_ids:
        return []
    rows = (
        await session.execute(
            select(Activation.run_id, ModelCall.usage)
            .join(ContextBundle, ModelCall.context_bundle_id == ContextBundle.id)
            .join(Activation, ContextBundle.activation_id == Activation.id)
            .where(Activation.run_id.in_(run_ids))
        )
    ).all()
    totals: dict[str, int] = {rid: 0 for rid in run_ids}
    for run_id, usage in rows:
        u = usage or {}
        totals[str(run_id)] = (
            totals.get(str(run_id), 0)
            + int(u.get("prompt_tokens") or 0)
            + int(u.get("completion_tokens") or 0)
        )
    return [totals.get(rid, 0) for rid in run_ids]


def _metrics_by_run(
    runs: list[Run],
    room_metrics: list[SdxDynamicsMetric],
    run_ids: list[str],
) -> dict[str, list[float]]:
    """Per-room-scope metric samples: for each run, the newest metric row
    computed during the run's lifetime ([started_at, ended_at))."""
    by_id = {str(r.id): r for r in runs}
    out: dict[str, list[float]] = {}
    for rid in run_ids:
        run = by_id.get(rid)
        if run is None:
            continue
        start = _as_dt(run.started_at)
        end = _as_dt(run.ended_at)
        if start is None:
            continue
        picked: dict[str, float] = {}
        for m in room_metrics:
            ts = _as_dt(m.computed_at)
            if ts is None or ts < start or (end is not None and ts >= end):
                continue
            raw: Any = m.value
            if isinstance(raw, dict):
                raw = raw.get("value")
            if not isinstance(raw, (int, float)) or isinstance(raw, bool):
                continue
            picked[m.metric_key] = float(raw)
        for k, v in picked.items():
            out.setdefault(k, []).append(v)
    return out


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def _f(x: float) -> str:
    if x != x:  # NaN
        return "—"
    return f"{x:.3f}"


def _iso(value: Any) -> str | None:
    dt = _as_dt(value)
    return dt.isoformat() if dt is not None else None


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return _as_dt(value)
    except ValueError:
        return None
