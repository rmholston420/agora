/**
 * Room creation wizard (T4.2, spec §14.2): mode → title/topic → members with
 * client-side composition pre-validation → create → operator framing → run
 * budget → start. Every mutation carries a per-action idempotency key (§16.2).
 *
 * The live §14.2 check (server) is the authority; the local mirror
 * (`lib/composition.ts`) gates the UI and surfaces the exact same issue
 * strings, so an operator sees failures before round-tripping.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import {
  framingActor,
  MODES,
  ROLES,
  validateComposition,
  type MemberDraft,
  type RoomMode,
} from "../lib/composition";
import { filteredCapped } from "../lib/combobox";
import { MODE_DESCRIPTIONS, plainMode } from "../lib/plain";
import { useToastStore } from "../stores/toasts";

interface AgentRow {
  id: string;
  handle: string;
  display_name: string;
  default_role: string;
}

export function RoomWizard() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const pushToast = useToastStore((s) => s.push);

  // --- wizard state (client only, draft-persisted — U04) --------------------
  // A draft is restored from localStorage so refresh/navigation resumes the
  // exact step the operator left, including a created-but-unstarted room.
  const [draft] = useState(readWizardDraft);
  const [mode, setMode] = useState<RoomMode>(draft?.mode ?? "research");
  const [title, setTitle] = useState(draft?.title ?? "");
  const [topic, setTopic] = useState(draft?.topic ?? "");
  const [members, setMembers] = useState<MemberDraft[]>(
    draft?.members?.length ? draft.members : defaultMembers("research"),
  );
  const [frameObjective, setFrameObjective] = useState(
    draft?.frameObjective ?? "",
  );
  const [frameScope, setFrameScope] = useState(draft?.frameScope ?? "");
  const [frameDeliverable, setFrameDeliverable] = useState(
    draft?.frameDeliverable ?? "",
  );
  const [frameConstraints, setFrameConstraints] = useState(
    draft?.frameConstraints ?? "",
  );
  const [maxActivations, setMaxActivations] = useState(
    draft?.maxActivations ?? 200,
  );
  const [autoPhaseExit, setAutoPhaseExit] = useState(
    draft?.autoPhaseExit ?? true,
  );
  const [createdRoomId, setCreatedRoomId] = useState<string | null>(
    draft?.createdRoomId ?? null,
  );
  const [frameSnapshot, setFrameSnapshot] = useState<string | null>(
    draft?.frameSnapshot ?? null,
  );
  const [pendingMode, setPendingMode] = useState<RoomMode | null>(null);
  const [restoredDraft, setRestoredDraft] = useState(draft !== null);
  const [singleSeat, setSingleSeat] = useState(false);
  const [serverIssues, setServerIssues] = useState<string[] | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [frameError, setFrameError] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);

  // P9.4 / ADR-0039: an open forum has no framing phase — the wizard skips
  // the operator-framing step and the run starts directly in OPEN_FORUM.
  useEffect(() => {
    try {
      localStorage.setItem(
        WIZARD_DRAFT_KEY,
        JSON.stringify({
          mode,
          title,
          topic,
          members,
          frameObjective,
          frameScope,
          frameDeliverable,
          frameConstraints,
          maxActivations,
          autoPhaseExit,
          createdRoomId,
          frameSnapshot,
        }),
      );
    } catch {
      // Storage full/blocked: the wizard still works in-memory.
    }
  }, [
    mode,
    title,
    topic,
    members,
    frameObjective,
    frameScope,
    frameDeliverable,
    frameConstraints,
    maxActivations,
    autoPhaseExit,
    createdRoomId,
    frameSnapshot,
  ]);

  const isForum = mode === "open_forum";

  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: ({ signal }) => api.listAgents(signal),
  });
  const agentsList = useMemo<AgentRow[]>(
    () => agents.data ?? [],
    [agents.data],
  );
  // P1: the agent list is unbounded (20k+) — rendering every one as an <option>
  // per member row makes the native select janky to open. A shared search
  // field narrows each select to matches; unsearched, each shows a bounded
  // default (the full list is still reachable by typing the handle).
  const [agentQuery, setAgentQuery] = useState("");
  const agentOptions = useMemo(
    () =>
      filteredCapped(
        agentsList,
        agentQuery,
        (a) => `${a.handle} ${a.display_name}`,
      ),
    [agentsList, agentQuery],
  );

  const localIssues = validateComposition(mode, members, { singleSeat });
  const issues = serverIssues ?? localIssues;
  const valid =
    title.trim().length >= 1 &&
    members.length > 0 &&
    members.every((m) => m.agentId.length > 0) &&
    issues.length === 0;

  const setMember = (idx: number, patch: Partial<MemberDraft>): void => {
    // U03: any member edit invalidates stale server-side composition issues.
    setServerIssues(null);
    setMembers((ms) => ms.map((m, i) => (i === idx ? { ...m, ...patch } : m)));
  };

  const applyMode = (next: RoomMode): void => {
    setMode(next);
    setServerIssues(null);
    // Re-baseline the member scaffolding to the new mode's minimal roles.
    // ADR-0039: an open forum is open participation — no mandatory roles, so
    // the default scaffold is a plain three investigators (operator may mix).
    const base =
      next === "research"
        ? ["investigator", "auditor", "synthesizer"]
        : next === "open_forum"
          ? ["investigator", "investigator", "investigator"]
          : [
              "investigator",
              "investigator",
              "critic",
              "auditor",
              "synthesizer",
            ];
    setMembers(
      base.map((role) => ({
        agentId: "",
        role: role as MemberDraft["role"],
        stance: null,
      })),
    );
    setPendingMode(null);
  };

  // U04: switching mode re-baselines members, which would silently drop
  // picks — confirm explicitly when any member is already chosen.
  const changeMode = (next: RoomMode): void => {
    if (next === mode) return;
    if (members.some((m) => m.agentId.length > 0)) setPendingMode(next);
    else applyMode(next);
  };

  // --- mutations -------------------------------------------------------------
  const createMut = useMutation({
    mutationFn: () =>
      api.createRoom({
        title: title.trim(),
        topic: topic.trim() || null,
        mode,
        single_seat: singleSeat,
        members: members.map((m) => ({
          agent_id: m.agentId,
          role: m.role,
          stance: m.stance || null,
          muted: false,
        })),
      }),
    onSuccess: (room) => {
      setCreatedRoomId(room.id);
      setServerIssues(null);
      setCreateError(null);
      pushToast(`“${room.title}” created`);
      qc.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (e: Error) => {
      // U02: server composition issues show as issues; anything else (rejected
      // request, connection failure) must remain visible as a persistent
      // error beside the action instead of vanishing.
      const issues = extractIssues(e);
      setServerIssues(issues);
      setCreateError(issues ? null : describeMutationError(e));
    },
  });

  const frameMut = useMutation({
    mutationFn: () =>
      api.submitFrame(createdRoomId as string, {
        objective: frameObjective.trim(),
        scope: frameScope.trim() || undefined,
        deliverable: frameDeliverable.trim() || undefined,
        constraints: frameConstraints.trim() || undefined,
      }),
    onSuccess: () => {
      setFrameError(null);
      setFrameSnapshot(
        JSON.stringify([
          frameObjective.trim(),
          frameScope.trim(),
          frameDeliverable.trim(),
          frameConstraints.trim(),
        ]),
      );
      qc.invalidateQueries({ queryKey: ["room", createdRoomId] });
    },
    onError: (e: Error) => setFrameError(describeMutationError(e)),
  });

  const startMut = useMutation({
    mutationFn: () =>
      api.startRun(
        createdRoomId as string,
        { max_activations: maxActivations },
        {},
        undefined,
        autoPhaseExit,
      ),
    onSuccess: () => {
      setStartError(null);
      try {
        localStorage.removeItem(WIZARD_DRAFT_KEY);
      } catch {
        /* noop */
      }
      pushToast("Run started");
      qc.invalidateQueries({ queryKey: ["rooms"] });
      qc.invalidateQueries({ queryKey: ["room", createdRoomId] });
      nav(`/rooms/${createdRoomId}`);
    },
    onError: (e: Error) => setStartError(describeMutationError(e)),
  });

  const frameValid =
    createdRoomId !== null && frameObjective.trim().length >= 1;
  // U04: editing the goal after saving it must be re-saved before launch —
  // frameMut.isSuccess alone goes stale the moment a field changes.
  const goalDirty =
    frameSnapshot !== null &&
    frameSnapshot !==
      JSON.stringify([
        frameObjective.trim(),
        frameScope.trim(),
        frameDeliverable.trim(),
        frameConstraints.trim(),
      ]);
  const frameSaved = frameSnapshot !== null && !goalDirty;

  return (
    <main className="card">
      <header className="page-head">
        <div>
          <Link to="/rooms" className="room-back">
            ← discussions
          </Link>
          <h1>New discussion</h1>
          <p className="page-desc">
            Question → team → limits → review: what you're discussing, who's in
            the room, the goal, and how it runs. Your draft is saved as you go,
            so refresh or navigate away and pick up where you left off.
          </p>
        </div>
      </header>

      {restoredDraft && (
        <p role="status" data-testid="draft-restored">
          Draft restored from your last visit.
          <button
            className="btn"
            data-testid="discard-draft"
            onClick={() => {
              try {
                localStorage.removeItem(WIZARD_DRAFT_KEY);
              } catch {
                /* noop */
              }
              setRestoredDraft(false);
            }}
          >
            Discard draft
          </button>
        </p>
      )}
      {pendingMode !== null && (
        <p role="alert" data-testid="mode-change-warning">
          Switching to {plainMode(pendingMode)} resets the participant picks.
          <button
            className="btn btn-danger"
            data-testid="confirm-mode-change"
            onClick={() => applyMode(pendingMode)}
          >
            Switch and reset members
          </button>
          <button
            className="btn"
            data-testid="cancel-mode-change"
            onClick={() => setPendingMode(null)}
          >
            Keep current mode
          </button>
        </p>
      )}

      <section aria-label="mode">
        <h2>1 · What are you discussing?</h2>
        {MODES.map((m) => (
          <label key={m} className="radio mode-opt">
            <input
              type="radio"
              name="mode"
              checked={mode === m}
              disabled={createdRoomId !== null}
              onChange={() => changeMode(m)}
              data-testid={`mode-${m}`}
            />
            <span>
              <strong>{plainMode(m)}</strong>
              <span className="muted mode-desc">
                {" "}
                — {MODE_DESCRIPTIONS[m] ?? m}
              </span>
            </span>
          </label>
        ))}
        <p className="muted">
          Framing actor:{" "}
          <strong data-testid="framing-actor">
            {framingActor(mode, members)}
          </strong>
        </p>
      </section>

      <section aria-label="title">
        <h3>Give it a name</h3>
        <label>
          Title
          <input
            data-testid="room-title"
            value={title}
            disabled={createdRoomId !== null}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Does X hold under Y?"
          />
        </label>
        <label>
          Topic (optional)
          <textarea
            data-testid="room-topic"
            value={topic}
            disabled={createdRoomId !== null}
            onChange={(e) => setTopic(e.target.value)}
            rows={3}
          />
        </label>
      </section>

      <section aria-label="members">
        <h2>2 · Who's participating? ({members.length})</h2>
        {isForum && (
          <label className="row">
            <input
              type="checkbox"
              data-testid="single-seat"
              checked={singleSeat}
              onChange={(e) => {
                setSingleSeat(e.target.checked);
                setServerIssues(null);
              }}
            />
            <span>
              Single-seat room (1 member — EXP REQ 02 single-agent arm).
              Off by default; open_forum otherwise requires 3–6 members.
            </span>
          </label>
        )}
        {agents.isError && (
          <p role="alert" data-testid="agents-error">
            Failed to load agents — create agents first (Participants tab).
          </p>
        )}
        <label className="row">
          <span className="muted">Find agent</span>
          <input
            data-testid="agent-search"
            value={agentQuery}
            onChange={(e) => setAgentQuery(e.target.value)}
            placeholder="Type a handle or name to narrow the pickers…"
            aria-label="Filter agents"
            style={{ maxWidth: 320 }}
          />
        </label>
        <table className="list" data-testid="member-rows">
          <thead>
            <tr>
              <th>Participant</th>
              <th>Role</th>
              <th>Stance (investigator)</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {members.map((m, i) => {
              // U03: the row's own selection must survive a search that
              // filters it out of the shared option list.
              const selected = agentsList.find((a) => a.id === m.agentId);
              const opts =
                selected && !agentOptions.some((a) => a.id === selected.id)
                  ? [...agentOptions, selected]
                  : agentOptions;
              return (
                <tr key={i}>
                  <td>
                    <select
                      data-testid={`member-agent-${i}`}
                      aria-label={`Agent for member ${i + 1}`}
                      value={m.agentId}
                      disabled={createdRoomId !== null}
                      onChange={(e) =>
                        setMember(i, { agentId: e.target.value })
                      }
                    >
                      <option value="">— pick agent —</option>
                      {opts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.handle}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <select
                      data-testid={`member-role-${i}`}
                      aria-label={`Role for member ${i + 1}`}
                      value={m.role}
                      disabled={createdRoomId !== null}
                      onChange={(e) =>
                        setMember(i, {
                          role: e.target.value as MemberDraft["role"],
                        })
                      }
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <input
                      data-testid={`member-stance-${i}`}
                      aria-label={`Stance for member ${i + 1}`}
                      value={m.stance ?? ""}
                      disabled={
                        createdRoomId !== null || m.role !== "investigator"
                      }
                      onChange={(e) =>
                        setMember(i, { stance: e.target.value || null })
                      }
                    />
                  </td>
                  <td>
                    <button
                      className="btn btn-danger"
                      data-testid={`member-remove-${i}`}
                      aria-label={`Remove member ${i + 1}`}
                      disabled={createdRoomId !== null || members.length <= 1}
                      onClick={() => {
                        setServerIssues(null);
                        setMembers((ms) => ms.filter((_, j) => j !== i));
                      }}
                    >
                      ✕
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <button
          className="btn"
          data-testid="member-add"
          disabled={createdRoomId !== null || members.length >= 6}
          onClick={() => {
            setServerIssues(null);
            setMembers((ms) => [
              ...ms,
              { agentId: "", role: "investigator", stance: null },
            ]);
          }}
        >
          + add member
        </button>
      </section>

      {issues.length > 0 && (
        <ul className="issues" role="alert" data-testid="composition-issues">
          {issues.map((it, i) => (
            // Issue strings are display text, not identity — the same string
            // can appear twice (e.g. two un-picked agents), so key by index.
            <li key={`${i}:${it}`}>{it}</li>
          ))}
        </ul>
      )}

      <button
        className="btn btn-primary"
        data-testid="create-room"
        disabled={!valid || createMut.isPending}
        onClick={() => createMut.mutate()}
      >
        {createMut.isPending ? "creating…" : "Create discussion"}
      </button>

      {createError !== null && (
        <p role="alert" data-testid="create-error">
          Could not create the discussion: {createError} Your input is preserved
          — fix the cause and try again; no duplicate discussion will be
          created.
        </p>
      )}

      {createdRoomId && !isForum && (
        <section aria-label="frame" className="wizard-next">
          <h2>3 · Set the goal</h2>
          <label>
            Objective (required) — what should the participants work out?
            <textarea
              data-testid="frame-objective"
              value={frameObjective}
              onChange={(e) => setFrameObjective(e.target.value)}
              rows={2}
            />
          </label>
          <label>
            Scope
            <input
              data-testid="frame-scope"
              value={frameScope}
              onChange={(e) => setFrameScope(e.target.value)}
            />
          </label>
          <label>
            Deliverable
            <input
              data-testid="frame-deliverable"
              value={frameDeliverable}
              onChange={(e) => setFrameDeliverable(e.target.value)}
            />
          </label>
          <label>
            Constraints
            <input
              data-testid="frame-constraints"
              value={frameConstraints}
              onChange={(e) => setFrameConstraints(e.target.value)}
            />
          </label>
          <button
            className="btn"
            data-testid="submit-frame"
            disabled={!frameValid || frameMut.isPending}
            onClick={() => frameMut.mutate()}
          >
            {frameMut.isPending ? "saving…" : "Save goal"}
          </button>
          {frameError !== null && (
            <p role="alert" data-testid="frame-error">
              Could not save the goal: {frameError} Your goal text is preserved
              — try again.
            </p>
          )}
        </section>
      )}

      {createdRoomId && !isForum && goalDirty && (
        <p role="alert" data-testid="frame-unsaved">
          The goal changed after it was saved. Save the new goal before starting
          the run — the run will use the saved goal, not the edits.
        </p>
      )}

      {createdRoomId && (isForum || frameSaved) && (
        <section aria-label="run" className="wizard-next">
          {!isForum && <h2>4 · How it runs</h2>}
          <p className="muted" data-testid="run-review">
            Review — “{title.trim()}” · {plainMode(mode)} · {members.length}{" "}
            participants · max {maxActivations} activations ·{" "}
            {autoPhaseExit ? "auto-advance" : "manual phase advance"}
            {!isForum && frameObjective.trim()
              ? ` · goal: ${frameObjective.trim()}`
              : ""}
          </p>
          <label>
            Max activations (how much work the run may do)
            <input
              type="number"
              min={1}
              data-testid="max-activations"
              value={maxActivations}
              onChange={(e) => setMaxActivations(Number(e.target.value) || 1)}
            />
          </label>
          <label className="radio">
            <input
              type="checkbox"
              data-testid="auto-phase-exit"
              checked={autoPhaseExit}
              onChange={(e) => setAutoPhaseExit(e.target.checked)}
            />
            Advance automatically (recommended)
          </label>
          <p className="muted">
            Uncheck to keep the run in each phase until you step or pause it
            manually.
          </p>
          <button
            className="btn btn-primary"
            data-testid="start-run"
            disabled={startMut.isPending}
            onClick={() => startMut.mutate()}
          >
            {startMut.isPending ? "starting…" : "Start discussion"}
          </button>
          {startError !== null && (
            <p role="alert" data-testid="start-error">
              Could not start the discussion: {startError} The discussion itself
              was created — retry starting it.
            </p>
          )}
        </section>
      )}

      {createdRoomId && (
        <p>
          Discussion created:{" "}
          <Link to={`/rooms/${createdRoomId}`} data-testid="goto-room">
            open discussion
          </Link>
        </p>
      )}
      <p>
        <Link to="/">← back to discussions</Link>
      </p>
    </main>
  );
}

const WIZARD_DRAFT_KEY = "agora:wizard-draft:v1";

interface WizardDraft {
  mode: RoomMode;
  title: string;
  topic: string;
  members: MemberDraft[];
  frameObjective: string;
  frameScope: string;
  frameDeliverable: string;
  frameConstraints: string;
  maxActivations: number;
  autoPhaseExit: boolean;
  createdRoomId: string | null;
  frameSnapshot: string | null;
}

function defaultMembers(next: RoomMode): MemberDraft[] {
  const base =
    next === "research"
      ? ["investigator", "auditor", "synthesizer"]
      : next === "open_forum"
        ? ["investigator", "investigator", "investigator"]
        : ["investigator", "investigator", "critic", "auditor", "synthesizer"];
  return base.map((role) => ({
    agentId: "",
    role: role as MemberDraft["role"],
    stance: null,
  }));
}

function readWizardDraft(): WizardDraft | null {
  try {
    const raw = localStorage.getItem(WIZARD_DRAFT_KEY);
    if (!raw) return null;
    const d = JSON.parse(raw) as Partial<WizardDraft>;
    return typeof d.mode === "string" && Array.isArray(d.members)
      ? (d as WizardDraft)
      : null;
  } catch {
    return null;
  }
}

/** Distinguish connection failure from a server rejection for U02 copy. */
function describeMutationError(e: unknown): string {
  const status = (e as { status?: number } | null)?.status;
  if (typeof status === "number") {
    return status >= 500
      ? `the server reported an error (${status})`
      : `the request was rejected (${status})`;
  }
  return "the connection failed";
}

/** Pull §14.2 `details.issues` out of a stable error body when present. */
function extractIssues(e: unknown): string[] | null {
  const msg = e instanceof Error ? e.message : String(e);
  const m = msg.match(/\((.*)\)$/s);
  if (!m) return null;
  try {
    const detail = JSON.parse(m[1]) as { issues?: string[] };
    return Array.isArray(detail.issues) && detail.issues.length > 0
      ? detail.issues
      : null;
  } catch {
    return null;
  }
}
