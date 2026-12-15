/**
 * SDX S3 (T3.x) — dynamics triage: the room's alert queue (open/acknowledged/
 * resolved/expired) with operator triage (acknowledge keeps it open; resolve
 * clears the condition + deactivates any live effect it owns), and the
 * append-only intervention-policy versions (highest = current). Server-side
 * flag-gated (422 mode_not_enabled → muted note, the SdxStanding pattern).
 */
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";

function FlagNote({ testId, err }: { testId: string; err: Error }) {
  const disabled = err instanceof ApiError && err.status === 422;
  return (
    <p className="muted" data-testid={testId}>
      {disabled ? err.message : `Failed to load: ${err.message}`}
    </p>
  );
}

function AlertRow({
  roomId,
  a,
  onChanged,
}: {
  roomId: string;
  a: {
    id: string;
    alert_type: string;
    scope_kind: string;
    scope_id: string;
    status: string;
    recommendation: string | null;
    opened_at: string;
    closed_at: string | null;
  };
  onChanged: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);
  const act = (action: "acknowledge" | "resolve") => async () => {
    try {
      setErr(null);
      await api.ackSdxAlert(roomId, a.id, action);
      onChanged();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <li data-testid={`sdx-alert-${a.id}`} data-status={a.status}>
      <span data-testid={`sdx-alert-${a.id}-type`}>{a.alert_type}</span>{" "}
      <span className="muted">
        {a.scope_kind} · {a.scope_id}
      </span>{" "}
      · <span data-testid={`sdx-alert-${a.id}-status`}>{a.status}</span>
      {a.recommendation && <span> · {a.recommendation}</span>}{" "}
      <span className="muted">· opened {a.opened_at}</span>
      {a.closed_at && <span className="muted"> · closed {a.closed_at}</span>}
      {a.status === "open" && (
        <span className="row">
          <button type="button" data-testid={`action-ack-alert-${a.id}`} onClick={act("acknowledge")}>
            acknowledge
          </button>
          <button type="button" data-testid={`action-resolve-alert-${a.id}`} onClick={act("resolve")}>
            resolve
          </button>
        </span>
      )}
      {err && (
        <p role="alert" data-testid={`sdx-alert-error-${a.id}`}>
          {err}
        </p>
      )}
    </li>
  );
}

export function SdxDynamics({ roomId }: { roomId: string }) {
  const qc = useQueryClient();
  const alerts = useQuery({
    queryKey: ["social", roomId, "dynamics", "alerts"],
    queryFn: ({ signal }) => api.getSdxAlerts(roomId, undefined, signal),
  });
  const policy = useQuery({
    queryKey: ["social", roomId, "intervention-policy"],
    queryFn: ({ signal }) => api.getSdxInterventionPolicy(roomId, signal),
  });
  const [filter, setFilter] = useState<"" | "open">("");
  const [err, setErr] = useState<string | null>(null);
  const [mode, setMode] = useState("shadow");
  const [seed, setSeed] = useState("");

  const onChanged = () => qc.invalidateQueries({ queryKey: ["social", roomId, "dynamics"] });

  const approve = async () => {
    try {
      setErr(null);
      await api.approveSdxInterventionPolicy(roomId, {
        rules: {},
        evaluation_mode: mode,
        seed: mode === "alternating" ? seed.trim() : "",
      });
      qc.invalidateQueries({ queryKey: ["social", roomId, "intervention-policy"] });
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  if (alerts.isLoading && policy.isLoading) return null;
  if (alerts.error) return <FlagNote testId="sdx-dynamics-note" err={alerts.error} />;
  if (!alerts.data) return null; // race: alerts settled between checks

  const items = alerts.data.items ?? [];
  return (
    <section aria-label="dynamics" className="card sdx-dynamics">
      <h2>
        Dynamics{" "}
        <span className="muted" data-testid="sdx-dynamics-count">
          {items.filter((a) => a.status === "open").length} open alerts
        </span>
      </h2>

      <div className="row">
        <label>
          <input
            type="checkbox"
            data-testid="sdx-alerts-open-only"
            checked={filter === "open"}
            onChange={(e) => setFilter(e.target.checked ? "open" : "")}
          />{" "}
          <span className="muted">open only</span>
        </label>
      </div>

      {items.length === 0 ? (
        <p className="muted" data-testid="sdx-dynamics-empty">
          No alerts.
        </p>
      ) : (
        <ul data-testid="sdx-alerts">
          {(filter ? items.filter((a) => a.status === filter) : items).map((a) => (
            <AlertRow key={a.id} roomId={roomId} a={a} onChanged={onChanged} />
          ))}
        </ul>
      )}

      <div className="row">
        <h3>
          Intervention policy{" "}
          <span className="muted" data-testid="sdx-dynamics-policy-version">
            {policy.data ? `current v${policy.data.current_version ?? "—"}` : ""}
          </span>
        </h3>
      </div>
      {policy.error ? (
        <FlagNote testId="sdx-dynamics-pol-note" err={policy.error} />
      ) : policy.data && policy.data.policies.length === 0 ? (
        <p className="muted" data-testid="sdx-dynamics-pol-empty">
          No intervention policy approved yet.
        </p>
      ) : (
        <ul data-testid="sdx-intervention-policies">
          {policy.data?.policies.map((p) => (
            <li key={p.version} data-testid={`sdx-intervention-policy-v${p.version}`} data-mode={p.evaluation_mode}>
              v{p.version} · {p.evaluation_mode}
              {p.seed && <span className="muted"> · seed {p.seed}</span>}{" "}
              <code>{JSON.stringify(p.rules)}</code>{" "}
              <span className="muted">
                · {p.approved_by_operator_at ? `approved ${p.approved_by_operator_at}` : "approved —"}
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className="row sdx-policy-approve" data-testid="sdx-policy-approve">
        <span className="muted">approve new version (append-only):</span>
        <select data-testid="sdx-policy-mode" value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="off">off</option>
          <option value="shadow">shadow</option>
          <option value="alternating">alternating</option>
        </select>
        {mode === "alternating" && (
          <input
            data-testid="sdx-policy-seed"
            placeholder="seed (required for alternating)"
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
          />
        )}
        <button
          type="button"
          data-testid="action-approve-intervention-policy"
          disabled={mode === "alternating" && seed.trim().length < 1}
          onClick={approve}
        >
          approve policy
        </button>
      </div>
      {err && (
        <p role="alert" data-testid="sdx-policy-error">
          {err}
        </p>
      )}
    </section>
  );
}
