/**
 * SDX S4 (T4.7) — the room moderation queue (spec §8.4/§13/§14.4).
 *
 * Operator-facing: the case table (target preview, norm key, signals,
 * flagger families, reviewer, same-family flag, finding, sanction and appeal
 * state) with case-detail expansion (the FULL content even when tombstoned —
 * a tombstone is a projection flag, the row stays) and one-click operator
 * actions off the sanction ladder (spec §8.4: L0 label → L4 retire/tombstone,
 * plus `reverse`). EVERY action requires a reason (spec §14.4) — the form
 * enforces it client-side and the service re-checks it.
 *
 * Gated on the feature flag: when SDX is off the endpoint returns 422
 * (`mode_not_enabled`) — the component renders a muted note (same pattern as
 * the S3 graph). Operator-only; an agent never sees this surface.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type SdxModerationCase } from "../api/client";
import { entityError } from "../lib/errors";

/** Spec §8.4: the operator sanction ladder (L2-L4 operator-only; L0/L1 also
 * reachable by stewards) + the ladder's `reverse` unwind. */
const OPERATOR_ACTIONS = [
  { value: "label", label: "L0 · label" },
  { value: "collapse", label: "L1 · collapse" },
  { value: "cooldown", label: "L2 · cooldown" },
  { value: "suspension", label: "L3 · suspension" },
  { value: "tombstone", label: "L4 · tombstone" },
  { value: "reverse", label: "reverse" },
] as const;

const CASE_STATUSES = [
  "open",
  "under_review",
  "sanctioned",
  "appealed",
  "closed",
  "reversed",
] as const;

export function SdxModerationQueue({ roomId }: { roomId: string }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<string>("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [action, setAction] = useState("");
  const [reason, setReason] = useState("");
  const [labelText, setLabelText] = useState("");

  const q = useQuery({
    queryKey: ["sdx-cases", roomId, status],
    queryFn: ({ signal }) => api.getSdxCases(roomId, status || undefined, signal),
    enabled: roomId !== "",
  });

  const applyAction = useMutation({
    mutationFn: () => {
      const c = q.data?.cases.find((k) => k.case_id === expanded);
      if (!c) throw new Error("case not selected");
      return api.applySdxCaseAction(c.case_id, {
        sanction: action,
        reason: reason.trim(),
        label_text: action === "label" && labelText.trim() ? labelText.trim() : null,
        norm_key: c.norm_key,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sdx-cases", roomId] });
      setReason("");
      setLabelText("");
      setAction("");
    },
  });

  const decideAppeal = useMutation({
    mutationFn: (outcome: "upheld" | "reversed") => {
      const c = q.data?.cases.find((k) => k.case_id === expanded);
      const appealId = c?.appeal?.appeal_id;
      if (!appealId) throw new Error("no appeal on the selected case");
      return api.decideSdxAppeal(appealId, { outcome });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sdx-cases", roomId] }),
  });

  if (q.isPending) {
    return (
      <section aria-label="sdx-moderation" className="row">
        <h2>Moderation</h2>
        <p className="muted" data-testid="sdx-cases-loading">Loading the moderation queue…</p>
      </section>
    );
  }

  if (q.isError) {
    return (
      <section aria-label="sdx-moderation" className="row">
        <h2>Moderation</h2>
        <p className="muted" data-testid="sdx-cases-note">{entityError(q.error, "Moderation queue")}</p>
      </section>
    );
  }

  const cases = q.data?.cases ?? [];
  const selected = expanded ? cases.find((c) => c.case_id === expanded) ?? null : null;

  return (
    <section aria-label="sdx-moderation" className="row" data-testid="sdx-moderation">
      <h2>Moderation</h2>
      <p className="muted" data-testid="sdx-cases-count">
        {cases.length} case{cases.length === 1 ? "" : "s"}
        {status ? ` · status ${status}` : ""}
      </p>
      <label className="muted">
        Status{" "}
        <select
          data-testid="sdx-cases-status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">all</option>
          {CASE_STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      {cases.length === 0 ? (
        <p className="muted" data-testid="sdx-cases-empty">
          No moderation cases for this room.
        </p>
      ) : (
        <ul data-testid="sdx-cases">
          {cases.map((c) => (
            <CaseRow
              key={c.case_id}
              c={c}
              expanded={expanded === c.case_id}
              onToggle={() => setExpanded(expanded === c.case_id ? null : c.case_id)}
            />
          ))}
        </ul>
      )}
      {selected && (
        <div data-testid="sdx-case-detail">
          <h3>Case detail · {selected.case_id}</h3>
          <CaseDetail c={selected} />
          <div data-testid="sdx-case-actions">
            <label>
              Operator action{" "}
              <select
                data-testid="sdx-action-select"
                value={action}
                onChange={(e) => setAction(e.target.value)}
              >
                <option value="">—</option>
                {OPERATOR_ACTIONS.map((a) => (
                  <option key={a.value} value={a.value}>
                    {a.label}
                  </option>
                ))}
              </select>
            </label>
            {action === "label" && (
              <label>
                Label text
                <input
                  data-testid="sdx-action-label"
                  value={labelText}
                  onChange={(e) => setLabelText(e.target.value)}
                  placeholder="the label rendered by the server"
                />
              </label>
            )}
            <label>
              Reason (required — spec §14.4)
              <textarea
                data-testid="sdx-action-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                rows={2}
              />
            </label>
            {applyAction.isError && (
              <p role="alert" data-testid="sdx-action-error">
                {entityError(applyAction.error, "Operator action")}
              </p>
            )}
            <button
              type="button"
              data-testid="sdx-action-apply"
              disabled={!action || reason.trim().length === 0 || applyAction.isPending}
              onClick={() => applyAction.mutate()}
            >
              {applyAction.isPending ? "Applying…" : "Apply action"}
            </button>
          </div>
          {selected.appeal && (
            <div data-testid="sdx-case-appeal">
              <p>
                Appeal by {selected.appeal.agent_id} · {selected.appeal.status}:{" "}
                {selected.appeal.rationale}
              </p>
              <button
                type="button"
                onClick={() => decideAppeal.mutate("upheld")}
                disabled={decideAppeal.isPending}
              >
                Uphold sanction
              </button>{" "}
              <button
                type="button"
                onClick={() => decideAppeal.mutate("reversed")}
                disabled={decideAppeal.isPending}
              >
                Reverse sanction
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function CaseRow({
  c,
  expanded,
  onToggle,
}: {
  c: SdxModerationCase;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <li data-testid={`sdx-case-${c.case_id}`}>
      <button type="button" onClick={onToggle} data-testid={`sdx-case-toggle-${c.case_id}`}>
        [{c.status}] {c.norm_key ?? "no-norm"} · {c.target.kind} {c.target.id.slice(0, 8)}
        {c.sanction_level ? ` · ${c.sanction_level}` : ""}
        {c.same_family_review ? " · same-family" : ""}
        {c.appeal_id ? " · appealed" : ""}
      </button>
      {expanded && <p className="muted">expand for the full detail below</p>}
    </li>
  );
}

function CaseDetail({ c }: { c: SdxModerationCase }) {
  const state = c.content_state;
  return (
    <div>
      <p className="muted">
        opened by {c.opened_by_rule}
        {c.reviewer_agent_id ? ` · reviewer ${c.reviewer_agent_id}` : ""}
        {c.norms_version ? ` · norms v${c.norms_version}` : ""}
        {c.flagger_families.length > 0 ? ` · flagger families: ${c.flagger_families.join(", ")}` : ""}
      </p>
      <p className="muted" data-testid="sdx-target-preview">
        target {c.target_preview.kind} {c.target_preview.id}
        {c.target_preview.author ? ` by ${c.target_preview.author}` : ""}
      </p>
      <pre data-testid="sdx-target-body">{c.target_preview.body ?? ""}</pre>
      {state && (
        <p className="muted" data-testid="sdx-content-state">
          content state: {state.collapsed ? "collapsed · " : ""}
          {state.quarantined ? "quarantined · " : ""}
          {state.tombstoned_for_agents ? "tombstoned for agents" : "visible"}
          {state.labels.length > 0 ? ` · labels: ${state.labels.length}` : ""}
        </p>
      )}
      {c.finding && (
        <p className="muted" data-testid="sdx-case-finding">
          finding: {JSON.stringify(c.finding)}
        </p>
      )}
      {c.signals.length > 0 && (
        <ul data-testid="sdx-case-signals">
          {c.signals.map((s) => (
            <li key={s.signal_id} className="muted">
              {s.source_kind} {s.severity} · {s.norm_key}
              {s.details && Object.keys(s.details).length > 0 ? ` · ${JSON.stringify(s.details)}` : ""}
            </li>
          ))}
        </ul>
      )}
      {c.actions.length > 0 && (
        <ul data-testid="sdx-case-action-log">
          {c.actions.map((a) => (
            <li key={a.action_id} className="muted">
              {a.action} by {a.actor_kind}/{a.actor_ref}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
