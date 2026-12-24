/**
 * SDX S1 (T1.5) — the room role surface: the roster (active + pending
 * assignments, spec §13), operator assign (spec §11.2 — takes effect at the
 * next session boundary), end (append + end, never delete), and the approved
 * role-rotation policies. Server-side flag-gated (422 mode_not_enabled → muted
 * note, the same pattern as SdxStanding).
 */
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { ApiError } from "../api/client";

const ROLE_KEYS = ["member", "steward", "dissenter", "scout", "summarizer", "newcomer"];

/** A muted 422 note instead of an error when SDX is off on this deployment. */
function FlagNote({ testId, err }: { testId: string; err: Error }) {
  const disabled = err instanceof ApiError && err.status === 422;
  return (
    <p className="muted" data-testid={testId}>
      {disabled ? err.message : `Failed to load: ${err.message}`}
    </p>
  );
}

function RoleRow({
  roomId,
  a,
  onChanged,
}: {
  roomId: string;
  a: { id: string; agent_id: string; role_key: string; role_version: number; starts_at: string; ends_at: string | null; assigned_by_kind: string; ended_reason: string | null; state: string };
  onChanged: () => void;
}) {
  const qc = useQueryClient();
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const end = async () => {
    // U22: re-entry guard against duplicate end actions on double-click.
    if (busy) return;
    setBusy(true);
    try {
      setErr(null);
      await api.endSdxRole(roomId, a.id, { reason: reason.trim() });
      setReason("");
      qc.invalidateQueries({ queryKey: ["social", roomId, "roles"] });
      onChanged();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <li data-testid={`sdx-role-${a.id}`} data-state={a.state}>
      <span data-testid={`sdx-role-${a.id}-key`}>
        {a.role_key} <span className="muted">v{a.role_version}</span>
      </span>{" "}
      · <span data-testid={`sdx-role-${a.id}-agent`}>{a.agent_id}</span>{" "}
      · <span className="muted">{a.assigned_by_kind}</span>{" "}
      {a.state === "active" ? (
        <>
          ·{" "}
          <input
            data-testid={`sdx-role-end-reason-${a.id}`}
            placeholder="end reason (min 1 char)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />{" "}
          <button
            type="button"
            data-testid={`action-end-role-${a.id}`}
            disabled={reason.trim().length < 1 || busy}
            onClick={end}
          >
            end
          </button>
        </>
      ) : (
        <span className="muted">· pending ({a.starts_at})</span>
      )}
      {a.ended_reason && <span className="muted"> · ended: {a.ended_reason}</span>}
      {err && (
        <p role="alert" data-testid={`sdx-role-end-error-${a.id}`}>
          {err}
        </p>
      )}
    </li>
  );
}

export function SdxRoles({ roomId, members }: { roomId: string; members?: { agent_id: string; handle?: string | null }[] }) {
  const qc = useQueryClient();
  const roster = useQuery({
    queryKey: ["social", roomId, "roles"],
    queryFn: ({ signal }) => api.getSdxRoles(roomId, signal),
  });
  const policies = useQuery({
    queryKey: ["social", roomId, "rotation-policies"],
    queryFn: ({ signal }) => api.getSdxRotationPolicies(roomId, signal),
  });
  const [agentId, setAgentId] = useState("");
  const [roleKey, setRoleKey] = useState("dissenter");
  const [err, setErr] = useState<string | null>(null);
  const [polRole, setPolRole] = useState("dissenter");
  const [polSelector, setPolSelector] = useState("least_represented");
  const [polSeed, setPolSeed] = useState("");
  const [polErr, setPolErr] = useState<string | null>(null);
  const [assignBusy, setAssignBusy] = useState(false);
  const [polBusy, setPolBusy] = useState(false);

  const onChanged = () => qc.invalidateQueries({ queryKey: ["social", roomId, "roles"] });

  const assign = async () => {
    // U22: re-entry guard against duplicate assignments on double-click.
    if (assignBusy) return;
    setAssignBusy(true);
    try {
      setErr(null);
      await api.assignSdxRole(roomId, { agent_id: agentId.trim(), role_key: roleKey });
      setAgentId("");
      onChanged();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setAssignBusy(false);
    }
  };

  const approvePolicy = async () => {
    // U22: re-entry guard against duplicate approvals on double-click.
    if (polBusy) return;
    setPolBusy(true);
    try {
      setPolErr(null);
      const rule: Record<string, unknown> = { selector: polSelector };
      if (polSeed.trim()) rule.seed = polSeed.trim();
      await api.approveSdxRotationPolicy(roomId, { role_key: polRole, rule });
      qc.invalidateQueries({ queryKey: ["social", roomId, "rotation-policies"] });
    } catch (e) {
      setPolErr(e instanceof Error ? e.message : String(e));
    } finally {
      setPolBusy(false);
    }
  };

  if (roster.isLoading && policies.isLoading) return null;
  if (roster.error) return <FlagNote testId="sdx-roles-note" err={roster.error} />;
  if (!roster.data) return null; // race: roster settled between checks

  const data = roster.data;
  return (
    <section aria-label="roles" className="card sdx-roles">
      <h2>
        Roles <span className="muted">spec §11.2 / §13</span>
      </h2>

      <div className="row">
        <h3>
          Roster{" "}
          <span className="muted" data-testid="sdx-role-count">
            {data.active.length} active · {data.pending.length} pending
          </span>
        </h3>
      </div>
      {data.active.length === 0 && data.pending.length === 0 ? (
        <p className="muted" data-testid="sdx-roles-empty">
          No role assignments yet.
        </p>
      ) : (
        <ul data-testid="sdx-roles-list">
          {data.active.map((a) => (
            <RoleRow key={a.id} roomId={roomId} a={a} onChanged={onChanged} />
          ))}
          {data.pending.map((a) => (
            <RoleRow key={a.id} roomId={roomId} a={a} onChanged={onChanged} />
          ))}
        </ul>
      )}

      <div className="row sdx-role-assign" data-testid="sdx-role-assign">
        <span className="muted">
          assign (effect at next session boundary) — recorded as an operator intervention on behalf of the chosen
          agent, not as that agent's own action:
        </span>
        {members && members.length > 0 ? (
          <select
            data-testid="sdx-role-agent"
            aria-label="Agent to assign"
            value={agentId}
            onChange={(e) => setAgentId(e.target.value)}
          >
            <option value="">Choose an agent…</option>
            {members.map((m) => (
              <option key={m.agent_id} value={m.agent_id}>
                {m.handle ?? m.agent_id}
              </option>
            ))}
          </select>
        ) : (
          <input
            data-testid="sdx-role-agent"
            aria-label="Agent id"
            placeholder="agent_id"
            value={agentId}
            onChange={(e) => setAgentId(e.target.value)}
          />
        )}
        <select data-testid="sdx-role-key" value={roleKey} onChange={(e) => setRoleKey(e.target.value)}>
          {ROLE_KEYS.map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
        <button
          type="button"
          data-testid="action-assign-role"
          disabled={agentId.trim().length < 1 || assignBusy}
          onClick={assign}
        >
          assign role
        </button>
      </div>
      {err && (
        <p role="alert" data-testid="sdx-role-assign-error">
          {err}
        </p>
      )}

      <div className="row">
        <h3>Rotation policies</h3>
      </div>
      {policies.error ? (
        <FlagNote testId="sdx-roles-pol-note" err={policies.error} />
      ) : policies.isLoading ? (
        <p className="muted">Loading rotation policies…</p>
      ) : policies.data?.policies.length === 0 ? (
        <p className="muted" data-testid="sdx-roles-pol-empty">
          No rotation policies approved.
        </p>
      ) : (
        <ul data-testid="sdx-rotation-policies">
          {(policies.data?.policies ?? []).map((p) => (
            <li key={p.id} data-testid={`sdx-rotation-policy-${p.id}`} data-role={p.role_key}>
              {p.role_key} <span className="muted">v{p.version}</span>{" "}
              <code data-testid={`sdx-rotation-policy-${p.id}-rule`}>{JSON.stringify(p.rule)}</code>{" "}
              <span className="muted">· {p.approved_by_operator_at}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="row sdx-role-policy-approve" data-testid="sdx-role-policy-approve">
        <span className="muted">approve new version:</span>
        <select data-testid="sdx-pol-role" value={polRole} onChange={(e) => setPolRole(e.target.value)}>
          {ROLE_KEYS.map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
        <select
          data-testid="sdx-pol-selector"
          value={polSelector}
          onChange={(e) => setPolSelector(e.target.value)}
        >
          <option value="least_represented">least_represented</option>
          <option value="round_robin">round_robin</option>
        </select>
        <input
          data-testid="sdx-pol-seed"
          placeholder="seed (optional)"
          value={polSeed}
          onChange={(e) => setPolSeed(e.target.value)}
        />
        <button type="button" data-testid="action-approve-rotation-policy" disabled={polBusy} onClick={approvePolicy}>
          approve rotation policy
        </button>
      </div>
      {polErr && (
        <p role="alert" data-testid="sdx-role-policy-error">
          {polErr}
        </p>
      )}
    </section>
  );
}
