/**
 * Room membership (spec §16.2: POST/DELETE /api/rooms/{id}/members —
 * idle-room membership changes only). Add an existing agent with a protocol
 * role + stance; per-member removal lives on the member <li>. The server
 * re-validates composition on create + run start (§14.2); we surface its
 * error message rather than trust a client mirror.
 */
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Schemas } from "../api/client";

type Agent = Schemas["AgentOut"];
const ROLES = ["chair", "investigator", "critic", "auditor", "synthesizer"] as const;

export function MemberManager({ roomId, status }: { roomId: string; status: string }) {
  const idle = status === "idle";
  const [adding, setAdding] = useState(false);
  const [agentId, setAgentId] = useState("");
  const [role, setRole] = useState<string>("investigator");
  const [stance, setStance] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const qc = useQueryClient();
  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: ({ signal }) => api.listAgents(signal),
    enabled: adding,
  });

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentId) return;
    setBusy(true);
    setError(null);
    try {
      await api.addMember(roomId, {
        agent_id: agentId,
        role,
        stance: stance.trim() || null,
        muted: false,
      });
      await qc.invalidateQueries({ queryKey: ["room", roomId] });
      setAdding(false);
      setAgentId("");
      setStance("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="member-tools" data-testid="member-tools" data-idle={idle ? "1" : "0"}>
      {error !== null && (
        <p role="alert" data-testid="member-error" className="muted">
          {error}
        </p>
      )}
      {idle && !adding && (
        <button type="button" data-testid="member-add-open" onClick={() => setAdding(true)}>
          + add member
        </button>
      )}
      {!idle && (
        <span
          className="muted"
          data-testid="member-locked"
          title="membership changes are allowed only while the room is idle"
        >
          (membership locked while running)
        </span>
      )}
      {idle && adding && (
        <form className="member-add" onSubmit={(e) => void add(e)} data-testid="member-add-form">
          <label>
            Agent
            <select
              data-testid="member-agent-select"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              required
            >
              <option value="" disabled>
                {agents.isLoading ? "loading agents…" : "choose an agent"}
              </option>
              {agents.data?.map((a: Agent) => (
                <option key={a.id} value={a.id}>
                  {a.handle} ({a.display_name})
                </option>
              ))}
            </select>
          </label>
          <label>
            Role
            <select data-testid="member-role-select" value={role} onChange={(e) => setRole(e.target.value)}>
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </label>
          <label>
            Stance
            <input
              data-testid="member-stance-input"
              value={stance}
              onChange={(e) => setStance(e.target.value)}
              placeholder="optional initial stance"
            />
          </label>
          <button type="submit" data-testid="member-add-submit" disabled={busy || !agentId}>
            Add
          </button>
          <button type="button" data-testid="member-add-cancel" onClick={() => setAdding(false)}>
            Cancel
          </button>
        </form>
      )}
    </div>
  );
}

/** Per-member removal (idle rooms only). Rendered inside the member <li>. */
export function MemberRemove({ roomId, agentId, idle }: { roomId: string; agentId: string; idle: boolean }) {
  const [error, setError] = useState<string | null>(null);
  const qc = useQueryClient();
  if (!idle) return null;
  return (
    <span className="member-remove">
      {error !== null && (
        <span role="alert" className="muted">
          {error}
        </span>
      )}
      <button
        type="button"
        data-testid={`member-remove-${agentId}`}
        onClick={() =>
          api
            .removeMember(roomId, agentId)
            .then(() => qc.invalidateQueries({ queryKey: ["room", roomId] }))
            .catch((err) => setError(err instanceof Error ? err.message : String(err)))
        }
      >
        remove
      </button>
    </span>
  );
}
