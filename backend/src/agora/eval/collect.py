"""§23.1/§23.2 collector — async DB snapshot builder (authoritative reads).

The ONLY DB-bound layer of the eval harness. It fills a :class:`RunSnapshot`
from the ledger so the pure :func:`metrics.compute_metrics` can run over it.
Every value is read from authoritative state — nothing is estimated or
fabricated; unavailable fields stay ``None`` (reported as not observed).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.eval.metrics import ModelCallRow, RunSnapshot, ToolCallRow


def _jv(x: Any) -> Any:
    """JSONB may arrive as dict already (asyncpg) or str (some drivers)."""
    if x is None or isinstance(x, dict):
        return x
    return json.loads(x)


async def collect_run(
    session: async_sessionmaker[AsyncSession],
    run_id: str,
    *,
    topic_id: str,
    arm: str,
    code_revision: str | None = None,
) -> RunSnapshot:
    """Build a :class:`RunSnapshot` for one run from the ledger (authoritative)."""
    async with session() as c:
        run = (
            await c.execute(
                text(
                    "SELECT id, room_id, state, stop_reason, budget, spent, uncertain, "
                    "started_at, ended_at, paused_seconds_total, wall_elapsed_seconds, kind "
                    "FROM runs WHERE id=:r"
                ),
                {"r": run_id},
            )
        ).fetchone()
        if run is None:
            raise ValueError(f"run not found: {run_id}")
        room_id = str(run[1])  # asyncpg returns a uuid object; normalize to str

        # membership -> profile version + model id (mode from config_snapshot)
        csnap = (
            await c.execute(text("SELECT config_snapshot FROM runs WHERE id=:r"), {"r": run_id})
        ).fetchone()
        mode = (_jv(csnap[0]) or {}).get("mode", "") if csnap else ""
        member = (
            await c.execute(
                text("SELECT profile_version_id FROM run_members WHERE run_id=:r LIMIT 1"), {"r": run_id}
            )
        ).fetchone()
        profile_version_id = str(member[0]) if member else None

        profile_model_id = None
        server_fingerprint = None
        suite_version = None
        selected_mode = None
        if profile_version_id:
            pver = (
                await c.execute(
                    text("SELECT model_id, fingerprint FROM model_profile_versions WHERE id=:p"),
                    {"p": profile_version_id},
                )
            ).fetchone()
            if pver:
                profile_model_id = pver[0]
            rep = (
                await c.execute(
                    text(
                        "SELECT server_fingerprint, suite_version, selected_mode, tested_at "
                        "FROM capability_reports WHERE profile_version_id=:p "
                        "ORDER BY tested_at DESC LIMIT 1"
                    ),
                    {"p": profile_version_id},
                )
            ).fetchone()
            if rep:
                server_fingerprint, suite_version, selected_mode = rep[0], rep[1], rep[2]

        # model calls (repair-aware) joined via logical_key -> activation
        act_sub = f"SELECT id::text FROM activations WHERE room_id='{room_id}'"
        mc_rows = (
            await c.execute(
                text(
                    "SELECT outcome, attempt, "
                    "(usage->>'prompt_tokens')::bigint, (usage->>'completion_tokens')::bigint, "
                    "finish_reason, (usage IS NULL OR usage->>'prompt_tokens' IS NULL) "
                    "FROM model_calls m WHERE substr(m.logical_key,5,36) IN (" + act_sub + ")"
                )
            )
        ).fetchall()
        model_calls = tuple(
            ModelCallRow(
                outcome=r[0], attempt=r[1], prompt_tokens=r[2], completion_tokens=r[3], finish_reason=r[4]
            )
            for r in mc_rows
        )
        unknown_usage = sum(1 for r in mc_rows if r[5])

        tl_rows = (
            await c.execute(
                text(
                    "SELECT tool_name, outcome, denial_reason FROM tool_calls t "
                    "WHERE t.activation_id::text IN (" + act_sub + ")"
                )
            )
        ).fetchall()
        tool_calls = tuple(ToolCallRow(tool=r[0], outcome=r[1], denial_reason=r[2]) for r in tl_rows)

        # §23 citations — BOTH evidence surfaces (ADR-0054). Solo runs cite
        # via publish_post -> post_citations; multi-member runs cite via
        # claims -> evidence_links (a verified quote on a passage, same
        # exact/normalized/not_found vocabulary). Counting only posts made
        # panel/full read as 0-citation even when their claims carried 15+
        # verified evidence links (v1 full, v2 panel/full).
        cit_rows = (
            await c.execute(
                text(
                    "SELECT pc.verification_mode FROM post_citations pc "
                    "JOIN posts p ON p.id = pc.post_id WHERE p.run_id=:r "
                    "UNION ALL "
                    "SELECT el.verification->>'mode' FROM evidence_links el "
                    "JOIN claims cm ON cm.id = el.claim_id "
                    "WHERE cm.run_id=:r AND cm.withdrawn = false "
                    "AND el.claim_version = cm.current_version"
                ),
                {"r": run_id},
            )
        ).fetchall()
        citation_modes = tuple(r[0] for r in cit_rows if r[0] is not None)

        # synthesis findings (latest complete artifact)
        supported = contested = supported_with_refs = 0
        art = (
            await c.execute(
                text(
                    "SELECT payload FROM synthesis_artifacts WHERE run_id=:r AND state='complete' "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"r": run_id},
            )
        ).fetchone()
        if art:
            payload = _jv(art[0]) or {}
            supported = len(payload.get("supported_findings") or [])
            contested = len(payload.get("contested_or_unresolved") or [])
            for f in payload.get("supported_findings") or []:
                if f.get("claim_refs") or f.get("evidence_link_ids"):
                    supported_with_refs += 1

        # source diversity: distinct domains of cited passages (posts AND
        # claim evidence links — same surfaces as the citation count);
        # max citations/source (shared-origin dependence)
        dom_rows = (
            await c.execute(
                text(
                    "SELECT DISTINCT s.domain FROM ("
                    "  SELECT pc.passage_id FROM post_citations pc "
                    "    JOIN posts p ON p.id = pc.post_id WHERE p.run_id=:r "
                    "  UNION ALL "
                    "  SELECT el.passage_id FROM evidence_links el "
                    "    JOIN claims cm ON cm.id = el.claim_id "
                    "    WHERE cm.run_id=:r AND cm.withdrawn = false "
                    "    AND el.claim_version = cm.current_version"
                    ") cited JOIN passages pg ON pg.id = cited.passage_id "
                    "JOIN source_versions sv ON sv.id = pg.source_version_id "
                    "JOIN sources s ON s.id = sv.source_id"
                ),
                {"r": run_id},
            )
        ).fetchall()
        unique_domains = len([d for d in (r[0] for r in dom_rows) if d])
        per_src = (
            await c.execute(
                text(
                    "SELECT sv.source_id, count(*) FROM ("
                    "  SELECT pc.passage_id FROM post_citations pc "
                    "    JOIN posts p ON p.id = pc.post_id WHERE p.run_id=:r "
                    "  UNION ALL "
                    "  SELECT el.passage_id FROM evidence_links el "
                    "    JOIN claims cm ON cm.id = el.claim_id "
                    "    WHERE cm.run_id=:r AND cm.withdrawn = false "
                    "    AND el.claim_version = cm.current_version"
                    ") cited JOIN passages pg ON pg.id = cited.passage_id "
                    "JOIN source_versions sv ON sv.id = pg.source_version_id "
                    "GROUP BY sv.source_id"
                ),
                {"r": run_id},
            )
        ).fetchall()
        max_cit_per_source = max((r[1] for r in per_src), default=0)

        # --- forum quality (§SDX) — forum_session runs only ---
        # The §23.2 research metrics above are all-zero BY DESIGN for a
        # forum_session (it produces posts/stances/edges, not citations or
        # synthesis findings). A forum round's quality lives in the SDX forum
        # structure (posts/stances/interaction edges) and the S3 dynamics
        # snapshots (attention_hhi, modularity, ...). Surface both so a forum
        # eval report is not blank. Gated on kind: a research run gets None
        # (not observed for this run kind) rather than a misleading 0 — posts
        # exist for research runs too, so an unconditional count would read as
        # "forum activity." Everything degrades to None on zero denominators
        # and is never fabricated (§23.2 contract).
        is_forum = str(run[11] or "") == "forum_session"
        forum_post_count: int | None = None
        forum_author_count: int | None = None
        forum_stance_count: int | None = None
        forum_stance_positions: int | None = None
        forum_stance_oppose: int | None = None
        forum_stance_distribution: tuple[int, ...] | None = None
        forum_interaction_edges: int | None = None
        forum_dynamics: dict[str, float] = {}
        if is_forum:
            f_posts = (
                await c.execute(
                    text("SELECT count(*), count(DISTINCT author) FROM posts WHERE room_id=:r"),
                    {"r": room_id},
                )
            ).fetchone()
            if f_posts is not None:
                forum_post_count = int(f_posts[0])
                forum_author_count = int(f_posts[1])
            f_st = (
                await c.execute(
                    text(
                        "SELECT count(*), count(DISTINCT position), "
                        "count(*) FILTER (WHERE position = 'oppose') "
                        "FROM sdx_stances WHERE room_id=:r"
                    ),
                    {"r": room_id},
                )
            ).fetchone()
            if f_st is not None:
                forum_stance_count = int(f_st[0])
                forum_stance_positions = int(f_st[1])
                forum_stance_oppose = int(f_st[2])
            dist_rows = (
                await c.execute(
                    text(
                        "SELECT count(*) FROM sdx_stances "
                        "WHERE room_id=:r GROUP BY position ORDER BY 1 DESC"
                    ),
                    {"r": room_id},
                )
            ).fetchall()
            forum_stance_distribution = tuple(int(r[0]) for r in dist_rows) or None
            forum_interaction_edges = int(
                (
                    await c.execute(
                        text("SELECT count(*) FROM sdx_interaction_edges WHERE room_id=:r"),
                        {"r": room_id},
                    )
                ).scalar()
                or 0
            )
            # S3 dynamics: the LATEST room-scoped snapshot per metric_key.
            # value is JSONB: scalar metrics are {"value": <number>},
            # composition metrics (lineage_composition) carry structure —
            # take their scalar when present, else skip (stays unreported).
            dyn_rows = (
                await c.execute(
                    text(
                        "SELECT metric_key, value FROM sdx_dynamics_metrics m "
                        "WHERE room_id=:r AND scope_kind='room' AND scope_id='' "
                        "AND computed_at = ("
                        "  SELECT max(computed_at) FROM sdx_dynamics_metrics d "
                        "  WHERE d.room_id=:r AND d.metric_key=m.metric_key "
                        "    AND d.scope_kind='room' AND d.scope_id='')"
                    ),
                    {"r": room_id},
                )
            ).fetchall()
            for key, raw in dyn_rows:
                v = _jv(raw)
                if isinstance(v, dict) and isinstance(v.get("value"), (int, float)):
                    forum_dynamics[str(key)] = float(v["value"])

        # GPU window (bounded to run lifetime; coverage = samples with readings,
        # i.e. ``available`` — the sampler marks a reading unavailable when the
        # device dropped, in which case every metric column is NULL).
        started, ended = run[7], run[8] or run[7]
        gpu_row = (
            await c.execute(
                text(
                    "SELECT count(*), count(*) FILTER (WHERE available), "
                    "max(temperature), max(used_memory), max(power) "
                    "FROM gpu_samples WHERE timestamp>=:s AND timestamp<=:e"
                ),
                {"s": started, "e": ended},
            )
        ).fetchone()
        # count(*) always yields exactly one row; guard for the type-checker.
        gpu = gpu_row if gpu_row is not None else (0, 0, None, None, None)
        holds = (
            await c.execute(
                text(
                    "SELECT count(*) FROM global_audit_events "
                    "WHERE event_type='gpu.thermal_hold' AND created_at>=:s AND created_at<=:e"
                ),
                {"s": started, "e": ended},
            )
        ).scalar()

        # auditor-assessed support: assessments on claims authored in this run.
        # assessments.target_id is VARCHAR (polymorphic target) — cast to uuid to
        # join against claims.id.
        a_rows = (
            await c.execute(
                text(
                    "SELECT a.verdict FROM assessments a "
                    "JOIN claims cl ON cl.id = a.target_id::uuid "
                    "WHERE a.target_type='claim' AND a.superseded_by IS NULL AND cl.run_id=:r"
                ),
                {"r": run_id},
            )
        ).fetchall()
        assess = {
            "assess_claim_total": len(a_rows),
            "assess_supported": sum(1 for r in a_rows if r[0] == "supported"),
            "assess_partially_supported": sum(1 for r in a_rows if r[0] == "partially_supported"),
            "assess_not_supported": sum(1 for r in a_rows if r[0] == "not_supported"),
        }

        wall = run[10]
        paused = run[9]
        # Fallback for runs that closed via the natural-completion path before
        # ADR-0049: wall_elapsed_seconds was left at 0 (the §11.6 close hook
        # only ran on operator stop). When the column is empty but the run has
        # closed, derive wall from the authoritative timestamps instead of
        # reporting a fabricated 0. ``wall_elapsed_seconds`` is the TOTAL wall
        # clock (pause-included) — the collector's contract is
        # ``active = wall - paused`` — so this is ended_at - started_at with NO
        # paused subtraction (the collector subtracts paused for active).
        if (wall is None or float(wall) <= 0) and run[7] is not None and run[8] is not None:
            wall = max(0.0, (run[8] - run[7]).total_seconds())
        active = None
        if wall is not None and paused is not None:
            active = max(0.0, float(wall) - float(paused))

        return RunSnapshot(
            run_id=run_id,
            room_id=room_id,
            topic_id=topic_id,
            arm=arm,
            mode=mode,
            kind=str(run[11] or "research_protocol"),
            state=run[2],
            stop_reason=run[3],
            profile_version_id=profile_version_id,
            profile_model_id=profile_model_id,
            server_fingerprint=server_fingerprint,
            suite_version=suite_version,
            selected_mode=selected_mode,
            code_revision=code_revision,
            budget=_jv(run[4]) or {},
            spent=_jv(run[5]) or {},
            uncertain=_jv(run[6]) or {},
            wall_s=float(wall) if wall is not None else None,
            paused_s=float(paused) if paused is not None else None,
            active_s=active,
            model_calls=model_calls,
            tool_calls=tool_calls,
            citation_modes=citation_modes,
            supported_findings=supported,
            contested_findings=contested,
            supported_with_refs=supported_with_refs,
            unique_domains=unique_domains,
            max_citations_per_source=max_cit_per_source,
            gpu_samples=gpu[0],
            gpu_covered=gpu[1],
            gpu_max_temp=float(gpu[2]) if gpu[2] is not None else None,
            gpu_max_vram=gpu[3],
            gpu_max_power=gpu[4],
            gpu_thermal_holds=holds or 0,
            unknown_usage_calls=unknown_usage,
            assess_claim_total=assess["assess_claim_total"],
            assess_supported=assess["assess_supported"],
            assess_partially_supported=assess["assess_partially_supported"],
            assess_not_supported=assess["assess_not_supported"],
            forum_post_count=forum_post_count,
            forum_author_count=forum_author_count,
            forum_stance_count=forum_stance_count,
            forum_stance_positions=forum_stance_positions,
            forum_stance_oppose=forum_stance_oppose,
            forum_stance_distribution=forum_stance_distribution,
            forum_interaction_edges=forum_interaction_edges,
            forum_dynamics=forum_dynamics,
        )
