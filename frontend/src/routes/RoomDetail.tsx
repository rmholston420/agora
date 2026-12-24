/**
 * Room detail (T4.2) + forum (T4.3): consistent snapshot + live stream. The
 * snapshot's `snapshot_seq` seeds the stream cursor (§16.3: fetch snapshot,
 * then stream `after_seq=snapshot_seq`). Room events land in the query cache
 * via `useRoomStream`; the Forum consumes them as live invalidation signals
 * and the operator composer drives `message`/`nudge` commands (§15.6).
 */
import { useState, useCallback, useRef, useEffect } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { entityError } from "../lib/errors";
import { useRoomStream } from "../api/useRoomStream";
import { useUiStore } from "../stores/ui";
import { orderedEvents, roomEventsKey, type RoomEventCache } from "../api/room-cache";
import { EVENT_TYPES } from "../api/events";
import { Forum } from "../components/forum/Forum";
import { plainStatus, stanceTone } from "../lib/plain";
import { ForumConsole } from "../components/forum-console/ForumConsole";
import { useToastStore } from "../stores/toasts";
import { ControlRail } from "../components/ControlRail";
import { DynamicsGraph } from "../components/DynamicsGraph";
import { SdxNorms } from "../components/SdxNorms";
import { SdxModerationQueue } from "../components/SdxModerationQueue";
import { SdxStanding } from "../components/SdxStanding";
import { SdxRoles } from "../components/SdxRoles";
import { SdxDynamics } from "../components/SdxDynamics";
import { BudgetBars } from "../components/BudgetBars";
import { SynthesisNotebook } from "../components/SynthesisNotebook";
import { ClaimLedger } from "../components/ClaimLedger";
import { MemberManager, MemberRemove } from "../components/MemberManager";

export function RoomDetail() {
  const { roomId = "" } = useParams();
  // U25: the view is derived from the URL suffix (forum/evidence/notebook/
  // dynamics), so deep links select their promised content and the browser
  // back button restores the prior view — no local view state to drift.
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const view = location.pathname.split("/").filter(Boolean).at(-1) ?? "";
  const namedView = ["forum", "evidence", "notebook", "dynamics"].includes(view) ? view : null;
  const qc = useQueryClient();
  const room = useQuery({ queryKey: ["room", roomId], queryFn: ({ signal }) => api.getRoom(roomId, signal) });

  // Seed the stream at the snapshot's consistent seq (§16.3).
  const snapshotSeq = room.data?.snapshot_seq ?? 0;
  // T4.5: worker-driven lifecycle transitions (step→paused, pause, resume,
  // activation complete/fail) change the room status WITHOUT a client command,
  // so the REST room query must be invalidated from the stream event — the
  // event is the invalidation signal, REST remains authoritative (T4.3 rule).
  const onLifecycle = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ["room", roomId] });
    void qc.invalidateQueries({ queryKey: ["run"] });
    void qc.invalidateQueries({ queryKey: ["run-summary"] });
  }, [qc, roomId]);
  // Claim ledger: claim/objection events are the live invalidation signal
  // (same pattern as the forum — event triggers, REST stays authoritative).
  const onClaim = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ["claims", roomId] });
    void qc.invalidateQueries({ queryKey: ["claim"] });
  }, [qc, roomId]);
  const handlers = useCallback(
    () => ({
      [EVENT_TYPES.RUN_PAUSED]: onLifecycle,
      [EVENT_TYPES.RUN_RESUMED]: onLifecycle,
      [EVENT_TYPES.RUN_STEP_REQUESTED]: onLifecycle,
      [EVENT_TYPES.RUN_STEP_FINISHED]: onLifecycle,
      [EVENT_TYPES.RUN_COMPLETED]: onLifecycle,
      [EVENT_TYPES.RUN_FAILED]: onLifecycle,
      [EVENT_TYPES.RUN_AWAITING_OPERATOR]: onLifecycle,
      [EVENT_TYPES.RUN_CLOSURE]: onLifecycle,
      [EVENT_TYPES.ACTIVATION_COMPLETED]: onLifecycle,
      [EVENT_TYPES.ACTIVATION_FAILED]: onLifecycle,
      [EVENT_TYPES.ACTIVATION_CANCELLED]: onLifecycle,
      [EVENT_TYPES.CLAIM_PROPOSED]: onClaim,
      [EVENT_TYPES.CLAIM_REVISED]: onClaim,
      [EVENT_TYPES.CLAIM_WITHDRAWN]: onClaim,
      [EVENT_TYPES.CLAIM_STATUS_CHANGED]: onClaim,
      [EVENT_TYPES.OBJECTION_RAISED]: onClaim,
      [EVENT_TYPES.OBJECTION_RESOLVED]: onClaim,
      [EVENT_TYPES.OBJECTION_RESOLUTION_REQUESTED]: onClaim,
    }),
    [onLifecycle, onClaim],
  );
  const stream = useRoomStream(roomId, {
    enabled: room.data !== undefined,
    initialAfterSeq: snapshotSeq,
    handlers: handlers(),
  });

  const cache = qc.getQueryData<RoomEventCache>(roomEventsKey(roomId));
  const latest = cache ? orderedEvents(cache).slice(-20) : [];
  // GUI redesign P4: expert mode — the operator-jargon surfaces (budgets,
  // run summary, frame JSON, claim ledger, raw event stream) are hidden in
  // the plain (default) view; the forum, members and composer stay.
  const expertMode = useUiStore((s) => s.expertMode);

  // T4.5: the active run (budgets/phase/round) + global hold state feed the
  // control rail. The rail is acknowledged-state: it disables per
  // controlAvailability and never flips status optimistically.
  const runId = room.data?.active_run_id ?? null;
  // T4.6: remember the most recent run id — when the run reaches a terminal
  // phase the transition NULLS room.active_run_id, but the closure belongs to
  // that run, so the Notebook must keep pointing at it.
  const lastRunIdRef = useRef<string | null>(null);
  if (runId !== null) lastRunIdRef.current = runId;
  useEffect(() => {
    lastRunIdRef.current = null;
  }, [roomId]);
  const notebookRunId = runId ?? lastRunIdRef.current;
  // U05: authoritative run history — recovers completed results after reload
  // when active_run_id has been cleared. Selection: ?run= deep link, then the
  // live run, then the newest historical run.
  const history = useQuery({
    queryKey: ["room-runs", roomId],
    queryFn: ({ signal }) => api.listRoomRuns(roomId, signal),
  });
  const historyRuns = history.data ?? [];
  const requestedRun = searchParams.get("run");
  const notebookRun =
    (requestedRun && historyRuns.some((r) => r.id === requestedRun) ? requestedRun : null) ??
    notebookRunId ??
    historyRuns[0]?.id ??
    null;
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: ({ signal }) => api.getRun(runId as string, signal),
    enabled: runId !== null,
    refetchInterval: 3000,
  });
  // G6: live run-summary (§16.2/§19.2) — acknowledged resources/failures/GPU
  // for the active run, or the most recent closed one (the room NULLS
  // active_run_id at a terminal phase, but the summary stays addressable).
  const summary = useQuery({
    queryKey: ["run-summary", notebookRunId],
    queryFn: ({ signal }) => api.getRunSummary(notebookRunId as string, signal),
    enabled: notebookRunId !== null,
    refetchInterval: 5000,
  });
  const gs = useQuery({
    queryKey: ["global-state"],
    queryFn: ({ signal }) => api.getGlobalState(signal),
    refetchInterval: 5000,
  });

  if (room.isError) {
    return (
      <main className="card">
        <h1>Discussion</h1>
        <p role="alert">{entityError(room.error, "Discussion")}</p>
      </main>
    );
  }

  return (
    <main className="card" data-testid="room-view" data-view={namedView ?? "overview"}>
      <nav className="row" aria-label="room views" data-testid="room-view-nav">
        {(
          [
            ["overview", "Overview", `/rooms/${encodeURIComponent(roomId)}`],
            ["forum", "Discussion", `/rooms/${encodeURIComponent(roomId)}/forum`],
            ["evidence", "Evidence", `/rooms/${encodeURIComponent(roomId)}/evidence`],
            ["notebook", "Results", `/rooms/${encodeURIComponent(roomId)}/notebook`],
            ["dynamics", "Dynamics", `/rooms/${encodeURIComponent(roomId)}/dynamics`],
          ] as const
        ).map(([key, label, to]) => (
          <Link key={key} to={to} data-testid={`room-view-link-${key}`} aria-current={namedView === key || (key === "overview" && namedView === null) ? "page" : undefined}>
            {label}
          </Link>
        ))}
      </nav>
      <header className="page-head">
        <div style={{ minWidth: 0 }}>
          <Link to="/rooms" data-testid="room-back" className="room-back">
            ← discussions
          </Link>
          <h1 style={{ overflowWrap: "anywhere" }}>{room.data?.title ?? "…"}</h1>
          <div className="row" style={{ marginTop: 4 }}>
            {room.data && (
              <span
                className={`chip chip-${room.data.status}`}
                data-testid="room-status-plain"
                title={room.data.status}
              >
                {plainStatus(room.data.status)}
              </span>
            )}
            <span className="muted" data-testid="room-mode">
              {room.data?.mode}
            </span>
            <strong className="muted" data-testid="room-detail-status">
              {room.data?.status}
            </strong>
          </div>
        </div>
        <div className="page-tools">
          {run.data && (
            <span className="muted" data-testid="room-phase">
              phase {run.data.phase} · round {run.data.round}
            </span>
          )}
          <span className="muted">
            run: <span data-testid="room-run-id">{room.data?.active_run_id ?? "none"}</span>
          </span>
          {room.data !== undefined && (
            <ControlRail
              roomId={roomId}
              status={room.data.status}
              hasRun={room.data.active_run_id !== null}
              held={gs.data?.scheduling_hold ?? false}
            />
          )}
          <Link to={`/rooms/${encodeURIComponent(roomId)}/activity`} data-testid="room-activity-link">
            activity
          </Link>
        </div>
      </header>
      {expertMode && run.data && <BudgetBars run={run.data} />}
      {expertMode && summary.data && <RunSummaryCard summary={summary.data} />}
      {expertMode && summary.isError && (
        <p role="alert" data-testid="run-summary-error">
          Failed to load run summary.
        </p>
      )}
      {room.data?.topic && <p className="muted">{room.data.topic}</p>}

      <section aria-label="members" className="row">
        <h2>Members</h2>
        <ul data-testid="room-members">
          {(room.data?.members ?? []).map((m) => (
            <li key={m.id} data-testid={`member-${m.protocol_role}`}>
              {m.handle ?? m.agent_id} <span className="muted">· {m.protocol_role}</span>
              {m.initial_stance ? (
                <span className={`stance-chip stance-${stanceTone(m.initial_stance)}`}>
                  {m.initial_stance}
                </span>
              ) : null}{" "}
              <MemberRemove roomId={roomId} agentId={m.agent_id} idle={room.data?.status === "idle"} />
            </li>
          ))}
        </ul>
        <MemberManager roomId={roomId} status={room.data?.status ?? "idle"} />
      </section>

      {expertMode && room.data?.frame && (
        <section aria-label="frame">
          <h2>Frame</h2>
          <pre data-testid="room-frame">{JSON.stringify(room.data.frame, null, 2)}</pre>
          <p className="muted">by {room.data.frame_by}</p>
        </section>
      )}

      {(notebookRun !== null || namedView === "notebook") && (
        <>
          {historyRuns.length > 1 && (
            <label>
              Result run
              <select
                data-testid="notebook-run-select"
                aria-label="Result run"
                value={notebookRun ?? ""}
                onChange={(e) => setSearchParams({ run: e.target.value })}
              >
                {historyRuns.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id.slice(0, 8)} · {r.state} · round {r.round}
                  </option>
                ))}
              </select>
            </label>
          )}
          {notebookRun !== null ? (
            <SynthesisNotebook runId={notebookRun} />
          ) : (
            <section aria-label="notebook" className="card" data-testid="notebook-empty">
              <h2>Results</h2>
              <p className="muted">No run has produced a result yet.</p>
            </section>
          )}
        </>
      )}

      {(expertMode || namedView === "evidence") && <ClaimLedger roomId={roomId} />}

      {/* U07: reading/posting surfaces (forum + console + composer) live on
       * Overview and Discussion only — governance panels are Dynamics/expert. */}
      {(namedView === null || namedView === "forum") && (
        <>
          <Forum roomId={roomId} feed={{ events: latest }} />
          {room.data?.mode === "open_forum" && (
            <ForumConsole
              roomId={roomId}
              feed={{ events: latest }}
              members={(room.data?.members ?? []).map((m) => ({ agent_id: m.agent_id, handle: m.handle ?? null }))}
            />
          )}
        </>
      )}

      {room.data?.mode === "open_forum" && (namedView === "dynamics" || expertMode) && (
        <>
          <DynamicsGraph roomId={roomId} />

      {/* SDX S4 (T4.1/T4.7): norms + moderation queue. Server-side flag-gated
       * (422 mode_not_enabled → muted note, same pattern as the S3 graph). */}
      {room.data?.mode === "open_forum" && <SdxNorms roomId={roomId} />}
      {room.data?.mode === "open_forum" && <SdxModerationQueue roomId={roomId} />}
      {/* SDX S5 (T5.1): standing table + A/B eval report + operator ratings.
       * Same server-side flag-gating pattern (422 → muted note). */}
      {room.data?.mode === "open_forum" && <SdxStanding roomId={roomId} />}
      {/* SDX S1/S3: role roster + rotation policies, dynamics alerts + intervention policy.
       * Same server-side flag-gating pattern (422 → muted note). */}
      {room.data?.mode === "open_forum" && (
        <SdxRoles
          roomId={roomId}
          members={(room.data?.members ?? []).map((m) => ({ agent_id: m.agent_id, handle: m.handle ?? null }))}
        />
      )}
          <SdxDynamics roomId={roomId} />
        </>
      )}

      {(namedView === null || namedView === "forum") && (
        <OperatorComposer
          roomId={roomId}
          hasRun={room.data?.active_run_id !== null && room.data?.active_run_id !== undefined}
        />
      )}

      {expertMode && (
        <section aria-label="stream">
          <h2>
            Stream <span className="muted" data-testid="stream-status">{stream.status}</span>
            <span className="muted"> · cursor {stream.lastSeq} · resyncs {stream.resyncs}</span>
          </h2>
          <ol className="event-log" data-testid="event-log">
            {latest.length === 0 && <li className="muted">waiting for events…</li>}
            {latest.map((e) => (
              <li key={e.id} data-testid={`event-${e.event_type}`} data-seq={e.room_seq}>
                <span className="muted">#{e.room_seq}</span> {e.event_type}
                {e.event_type === EVENT_TYPES.NOTE_WRITTEN ? ` — ${JSON.stringify(e.payload)}` : ""}
              </li>
            ))}
          </ol>
        </section>
      )}
    </main>
  );
}

/** G6 (§16.2/§19.2): the live run-summary card — acknowledged resources,
 * failures and GPU coverage for the current/most-recent run. `final: false`
 * means the run is still accruing numbers. */
function RunSummaryCard({ summary }: { summary: import("../api/client").RunSummary }) {
  const outcomes = summary.attempts.outcomes;
  return (
    <section aria-label="run-summary" className="row" data-testid="run-summary">
      <h2>
        Run summary <span className="muted">· {summary.final ? "final" : "live"}</span>
      </h2>
      <ul className="muted" data-testid="run-summary-facts">
        <li>
          state <strong data-testid="run-summary-state">{summary.state}</strong> · phase{" "}
          {summary.phase}
          {summary.stop_reason ? ` · ${summary.stop_reason}` : ""}
        </li>
        <li>
          model calls {summary.attempts.total}
          {outcomes.invalid_output ? ` · ${outcomes.invalid_output} invalid` : ""}
        </li>
        <li>
          tools {summary.tools.accepted} accepted · {summary.tools.rejected} rejected
        </li>
        <li>
          GPU {summary.gpu.available ? `peak ${summary.gpu.peak_temp_c}°C` : "not sampled"}
          {summary.thermal_hold_active ? " · thermal hold" : ""}
        </li>
      </ul>
    </section>
  );
}

/** Operator composer (§17.1): message / nudge — the operator's forum voice. */
function OperatorComposer({ roomId, hasRun }: { roomId: string; hasRun: boolean }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<{ status: "idle" | "sending" | "ok" | "error"; detail?: string }>({ status: "idle" });
  const sendingRef = useRef(false);
  const pushToast = useToastStore((s) => s.push);

  const send = async (kind: "message" | "nudge") => {
    const body = text.trim();
    // U22: re-entry guard — a second click while a send is in flight must
    // not issue a duplicate command.
    if (!body || sendingRef.current) return;
    sendingRef.current = true;
    setState({ status: "sending" });
    try {
      await api.roomCommand(roomId, kind, { message: body });
      setText("");
      setState({ status: "ok", detail: `${kind} acknowledged` });
      pushToast(kind === "nudge" ? "Nudge sent" : "Message sent");
    } catch (err) {
      setState({ status: "error", detail: err instanceof Error ? err.message : String(err) });
    } finally {
      sendingRef.current = false;
    }
  };

  return (
    <section aria-label="composer" className="composer">
      <h2>Composer</h2>
      <textarea
        data-testid="composer-text"
        aria-label="Message the room (operator note)"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Message the room (operator note)…"
        rows={2}
      />
      <div className="row">
        <button type="button" data-testid="composer-send" disabled={state.status === "sending"} onClick={() => void send("message")}>
          Message
        </button>
        <button type="button" data-testid="composer-nudge" onClick={() => void send("nudge")} disabled={!hasRun || state.status === "sending"}>
          Nudge
        </button>
        {state.status === "ok" && <span className="muted" data-testid="composer-state">{state.detail}</span>}
        {state.status === "error" && (
          <span role="alert" data-testid="composer-error">
            {state.detail}
          </span>
        )}
      </div>
    </section>
  );
}
