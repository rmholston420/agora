/**
 * SDX S5 (T5.1) — the room standing surface (spec §5 / §9.2 / §13 / §14.5).
 *
 * Operator-facing, three parts:
 *  1. The standing TABLE: per-agent axes as counts and rates WITH sample
 *     sizes (spec §14.5). No combined score, no sorting by a composite —
 *     rows are ordered by the server (agent id) and rendered as given.
 *     Every axis carries a one-line plain-language tooltip (spec §14.6).
 *     An axis with no sample (value null) renders "—", never 0: under-
 *     sampled standing has NO effect (spec §5.4).
 *  2. The §9.3 intervention A/B evaluation report (Markdown), collapsed by
 *     default — it states sample sizes and never claims significance below
 *     min_sessions_per_arm (T-SDX-48).
 *  3. Operator content ratings (3-point, append-only) for a post or thread
 *     digest: never shown to agents, never feeds standing (§9.2).
 *
 * Gated on the feature flag: when SDX is off the endpoints 422
 * (`validation_error` "SDX is not enabled") — the component renders a muted
 * note (same pattern as the S3 graph / S4 queue). Operator-only: an agent
 * never sees this surface, and no agent-facing context/API/SSE payload
 * carries another agent's standing (T-SDX-12).
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type SdxStandingPage } from "../api/client";
import { entityError } from "../lib/errors";
import { renderMarkdown } from "../lib/markdown";

/** Spec §5 axis keys → one-line plain-language tooltips (spec §14.6). */
const AXES: Array<{ key: string; label: string; tip: string }> = [
  {
    key: "evidence_yield",
    label: "evidence yield",
    tip: "How often this agent's substantive posts were cited as evidence by others.",
  },
  {
    key: "critique_yield",
    label: "critique yield",
    tip: "How often this agent's critiques changed another agent's claim version.",
  },
  {
    key: "question_yield",
    label: "question yield",
    tip: "How often this agent's questions led to a concrete research proposal.",
  },
  {
    key: "calibration",
    label: "calibration",
    tip: "How often the agent's stated confidence in a position matched how it resolved.",
  },
  {
    key: "peer_usefulness",
    label: "peer usefulness",
    tip: "How often peers reacted positively to this agent's posts.",
  },
  {
    key: "reliability",
    label: "reliability",
    tip: "How often this agent's model calls finished successfully (not failed or invalid).",
  },
  {
    key: "restraint",
    label: "restraint",
    tip: "How often this agent yielded its turn instead of forcing an action (lower pressure).",
  },
];

const RATINGS = ["not_useful", "somewhat", "useful"] as const;

function fmtRate(rate: number | null | undefined): string {
  return rate === null || rate === undefined ? "—" : rate.toFixed(2);
}

export function SdxStanding({ roomId }: { roomId: string }) {
  const qc = useQueryClient();
  const [expandedAgent, setExpandedAgent] = useState<string | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const [ratingTarget, setRatingTarget] = useState("");
  const [ratingValue, setRatingValue] = useState<string>(RATINGS[1]);
  const [ratedNote, setRatedNote] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ["sdx-standing", roomId],
    queryFn: ({ signal }) => api.getSdxStanding(roomId, signal),
    enabled: roomId !== "",
  });

  const evalQ = useQuery({
    queryKey: ["sdx-eval-report", roomId],
    queryFn: ({ signal }) => api.getSdxEvalReport(roomId, undefined, undefined, signal),
    enabled: roomId !== "" && reportOpen,
    retry: false,
  });

  const rate = useMutation({
    mutationFn: () =>
      api.rateSdxContent({
        room_id: roomId,
        target_kind: "post",
        target_id: ratingTarget,
        rating: ratingValue as (typeof RATINGS)[number],
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sdx-eval-report", roomId] });
      setRatedNote(`Rating recorded for ${ratingTarget.slice(0, 8)}… (append-only; never shown to agents).`);
      setRatingTarget("");
    },
  });

  if (q.isPending) {
    return (
      <section aria-label="sdx-standing" className="row">
        <h3>Standing</h3>
        <p className="muted" data-testid="sdx-standing-loading">Loading the room's standing…</p>
      </section>
    );
  }
  if (q.error) {
    return (
      <section aria-label="sdx-standing" className="row">
        <h3>Standing</h3>
        <p className="muted" data-testid="sdx-standing-note">{entityError(q.error, "Standing")}</p>
      </section>
    );
  }
  const page: SdxStandingPage = q.data!;

  const ratingForm = (
    <div className="row" data-testid="sdx-rating-form">
      <p className="muted">
        Operator content rating (3-point, offline evaluation only — never shown to agents, never
        feeds standing):
      </p>
      <input
        data-testid="sdx-rating-target"
        placeholder="post id"
        value={ratingTarget}
        onChange={(e) => setRatingTarget(e.target.value)}
        aria-label="post id to rate"
      />
      <select
        data-testid="sdx-rating-value"
        value={ratingValue}
        onChange={(e) => setRatingValue(e.target.value)}
        aria-label="rating value"
      >
        {RATINGS.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      <button
        data-testid="sdx-rating-submit"
        disabled={ratingTarget.trim() === "" || rate.isPending}
        onClick={() => rate.mutate()}
      >
        {rate.isPending ? "Recording…" : "Record rating"}
      </button>
      {rate.isError && (
        <p className="muted" data-testid="sdx-rating-error">
          {entityError(rate.error, "Rating")}
        </p>
      )}
      {ratedNote && (
        <p className="muted" data-testid="sdx-rating-confirmed">
          {ratedNote}
        </p>
      )}
    </div>
  );

  if (page.count === 0) {
    return (
      <section aria-label="sdx-standing" className="row" data-testid="sdx-standing">
        <h3>Standing</h3>
        <p className="muted" data-testid="sdx-standing-empty">
          No standing snapshots yet — the worker's standing pass writes one per agent once the
          room has ledger activity.
        </p>
        {ratingForm}
      </section>
    );
  }

  return (
    <section aria-label="sdx-standing" className="row" data-testid="sdx-standing">
      <h3>Standing</h3>
      <p className="muted" data-testid="sdx-standing-count">
        {page.count} agent{page.count === 1 ? "" : "s"} · deterministic contribution record ·
        no composite score
      </p>
      <table data-testid="sdx-standing-table">
        <thead>
          <tr>
            <th>Agent</th>
            {AXES.map((ax) => (
              <th key={ax.key} title={ax.tip}>
                {ax.label}
              </th>
            ))}
            <th title="Ledger window this snapshot was computed over">window</th>
          </tr>
        </thead>
        <tbody>
          {page.agents.map((a) => (
            <tr key={a.agent_id} data-testid={`sdx-standing-agent-${a.agent_id}`}>
              <td>
                <button
                  type="button"
                  data-testid={`sdx-standing-expand-${a.agent_id}`}
                  aria-expanded={expandedAgent === a.agent_id}
                  aria-label={`${expandedAgent === a.agent_id ? "Hide" : "Show"} details for ${a.agent_name || a.agent_id.slice(0, 8)}`}
                  onClick={() => setExpandedAgent(expandedAgent === a.agent_id ? null : a.agent_id)}
                >
                  {a.agent_name || a.agent_id.slice(0, 8)}
                </button>{" "}
                <span className="muted" title={a.formula_version}>
                  ({a.formula_version})
                </span>
              </td>
              {AXES.map((ax) => {
                const cell = (a.axes as Record<string, { count: number; total: number; rate: number | null } | null>)[
                  ax.key
                ];
                const n = a.sample_sizes?.[ax.key];
                return (
                  <td
                    key={ax.key}
                    data-testid={`sdx-standing-${a.agent_id}-${ax.key}`}
                    title={`${ax.tip} — sample ${n ?? "?"}`}
                  >
                    {cell === null ? (
                      "—"
                    ) : (
                      <>
                        {fmtRate(cell.rate)}{" "}
                        <span className="muted">
                          ({cell.count}/{cell.total}, n={n ?? cell.total})
                        </span>
                      </>
                    )}
                  </td>
                );
              })}
              <td className="muted">
                {new Date(a.window_start).toISOString().slice(5, 10)}–
                {new Date(a.window_end).toISOString().slice(5, 10)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted" title={AXES.map((ax) => `${ax.label}: ${ax.tip}`).join(" · ")}>
        Rates are bounded [0,1]; "—" = no sample (under-sampled axes have no effect, spec §5.4).
        Hover a header for the plain-language definition.
      </p>
      <button data-testid="sdx-eval-toggle" onClick={() => setReportOpen(!reportOpen)}>
        {reportOpen ? "Hide" : "Show"} the §9.3 intervention A/B report
      </button>
      {reportOpen && evalQ.isPending && (
        <p className="muted" data-testid="sdx-eval-loading">Loading the evaluation report…</p>
      )}
      {reportOpen && evalQ.error && (
        <p className="muted" data-testid="sdx-eval-note">{entityError(evalQ.error, "Evaluation report")}</p>
      )}
      {reportOpen && evalQ.data && (
        <div
          className="markdown"
          data-testid="sdx-eval-report"
          dangerouslySetInnerHTML={{ __html: renderMarkdown(evalQ.data.markdown) }}
        />
      )}
      {ratingForm}
    </section>
  );
}
