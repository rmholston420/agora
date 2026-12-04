/**
 * Activation inspector (spec §17.2 / T4.4) at `/activations/:id`.
 *
 * Shows the EXACT persisted context (rendered messages, request settings,
 * selection/truncation manifest, content hash, renderer version, token
 * counts — stored content, never a reconstruction, §10.2), every physical
 * model attempt with its outcome and RAW OUTPUT (the invalid-output repair:
 * `invalid_output → invalid_output → ok` is visible), tool calls, action
 * outcomes, and the room events the activation produced.
 *
 * §17.3: raw JSON/model text is ESCAPED — every payload renders through
 * `<pre>` as plain text (React escapes text nodes); no `dangerouslySetInnerHTML`.
 * No credentials: the inspector shows stored context/outputs only.
 */
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { entityError } from "../lib/errors";
import { VirtualList } from "../components/VirtualList";

const ROW = 24;
const HEIGHT = 360;

export function ActivationDetail() {
  const { activationId = "" } = useParams();
  const q = useQuery({
    queryKey: ["activation", activationId],
    queryFn: ({ signal }) => api.getActivation(activationId, signal),
  });

  if (q.isError) {
    return (
      <main className="card">
        <h1>Activation</h1>
        <p role="alert">{entityError(q.error, "Activation")}</p>
        <Link to="/" data-testid="back-to-rooms">
          ← rooms
        </Link>
      </main>
    );
  }
  if (!q.data) {
    return (
      <main className="card">
        <h1>Activation</h1>
        <p className="muted">loading…</p>
      </main>
    );
  }

  const { activation, run, context_bundles, model_calls, tool_calls, action_outcomes, events } = q.data;

  return (
    <main className="card">
      <header className="row">
        <h1>Activation</h1>
        <span data-testid="act-handle">{activation.handle ?? activation.agent_id}</span>
        <strong data-testid="act-state">{activation.state}</strong>
        <span className="muted">
          epoch {activation.epoch} · gen {activation.phase_generation} · d{activation.decision_counter}
        </span>
        {activation.error && (
          <span role="alert" data-testid="act-error">
            {activation.error}
          </span>
        )}
      </header>
      <p className="muted">
        room <Link to={`/rooms/${encodeURIComponent(activation.room_id)}`}>{activation.room_id}</Link>
        {run ? ` · run ${run.id} (${run.state}, phase ${run.phase ?? "—"}, gen ${run.phase_generation ?? "—"})` : ""}
        {activation.started_at ? ` · ${activation.started_at} → ${activation.ended_at ?? "…"}` : ""}
      </p>

      <section aria-label="context">
        <h2>
          Context <span className="muted">({context_bundles.length} bundle{context_bundles.length === 1 ? "" : "s"})</span>
        </h2>
        {context_bundles.length === 0 && <p className="muted" data-testid="ctx-empty">no exact context persisted</p>}
        {context_bundles.map((b) => (
          <div key={b.id} className="ctx-bundle" data-testid={`ctx-${b.decision_number}-${b.repair_number}`}>
            <div className="row muted">
              <strong>
                d{b.decision_number}
                {b.repair_number > 0 ? ` · repair r${b.repair_number}` : ""}
              </strong>
              <span>renderer {b.renderer_version ?? "—"}</span>
              <span>tokens {b.token_count ?? b.token_estimate ?? "—"}</span>
              {b.content_hash ? <span>hash {b.content_hash.slice(0, 12)}…</span> : null}
            </div>
            <div className="row">
              <span className="muted">request settings</span>
              <pre data-testid="ctx-settings">{JSON.stringify(b.request_settings, null, 2)}</pre>
            </div>
            <div>
              <span className="muted">exact rendered request (stored)</span>
              <pre data-testid="ctx-messages">{JSON.stringify(b.messages, null, 2)}</pre>
            </div>
            <div>
              <span className="muted">selection/truncation manifest</span>
              <pre data-testid="ctx-manifest">{JSON.stringify(b.manifest, null, 2)}</pre>
            </div>
          </div>
        ))}
      </section>

      <section aria-label="attempts">
        <h2>
          Model attempts{" "}
          <span className="muted">
            ({model_calls.length} physical · repair: {model_calls.filter((c) => c.outcome === "invalid_output").length}{" "}
            invalid → {model_calls.filter((c) => c.outcome === "ok").length} ok)
          </span>
        </h2>
        {model_calls.length === 0 && <p className="muted" data-testid="attempts-empty">no model calls recorded</p>}
        {model_calls.map((c) => (
          <div key={c.id} className="model-call" data-testid={`call-${c.attempt}`} data-outcome={c.outcome}>
            <div className="row">
              <strong data-testid={`call-${c.attempt}-outcome`}>{c.outcome}</strong>
              <span className="muted">attempt {c.attempt}</span>
              <span className="muted">{c.logical_key}</span>
              <span className="muted">{c.request_id}</span>
              {c.finish_reason ? <span className="muted">{c.finish_reason}</span> : null}
              {c.usage ? <span className="muted">{JSON.stringify(c.usage)}</span> : null}
            </div>
            {c.effective_settings != null && Object.keys(c.effective_settings).length > 0 && (
              <div>
                <span className="muted">effective settings (CFG-001)</span>
                <pre data-testid={`call-${c.attempt}-settings`}>{JSON.stringify(c.effective_settings, null, 2)}</pre>
              </div>
            )}
            {c.raw_response != null && (
              <div>
                <span className="muted">raw output (escaped)</span>
                <pre data-testid={`call-${c.attempt}-raw`}>{c.raw_response}</pre>
              </div>
            )}
          </div>
        ))}
      </section>

      <section aria-label="tools">
        <h2>
          Tools <span className="muted">({tool_calls.length})</span>
        </h2>
        {tool_calls.length === 0 && <p className="muted" data-testid="tools-empty">no tool calls</p>}
        {tool_calls.map((t) => (
          <div key={t.id} className="tool-call" data-testid={`tool-${t.decision_number}-${t.attempt}`} data-outcome={t.outcome}>
            <div className="row">
              <code>{t.tool_name}</code>
              <strong data-testid={`tool-${t.decision_number}-${t.attempt}-outcome`}>{t.outcome}</strong>
              <span className="muted">
                d{t.decision_number} · attempt {t.attempt}
              </span>
              {t.denial_reason ? <span role="alert">{t.denial_reason}</span> : null}
            </div>
            <div>
              <span className="muted">args</span>
              <pre data-testid={`tool-${t.decision_number}-${t.attempt}-args`}>{JSON.stringify(t.args, null, 2)}</pre>
            </div>
            <div>
              <span className="muted">result</span>
              <pre data-testid={`tool-${t.decision_number}-${t.attempt}-result`}>{JSON.stringify(t.result, null, 2)}</pre>
            </div>
          </div>
        ))}
      </section>

      <section aria-label="actions">
        <h2>
          Action outcomes <span className="muted">({action_outcomes.length})</span>
        </h2>
        {action_outcomes.length === 0 && <p className="muted" data-testid="actions-empty">no action outcomes</p>}
        {action_outcomes.map((o) => (
          <div key={o.id} className="row" data-testid={`action-${o.action_key}`} data-state={o.state}>
            <code>{o.action_key}</code>
            <strong>{o.state}</strong>
            <span className="muted">
              d{o.decision_number}
              {o.machine_reason ? ` · ${o.machine_reason}` : ""}
            </span>
            {o.result_ref ? <span className="muted">{o.result_ref}</span> : null}
          </div>
        ))}
      </section>

      <section aria-label="events">
        <h2>
          Events <span className="muted">({events.length})</span>
        </h2>
        {events.length === 0 && <p className="muted" data-testid="events-empty">no events for this activation</p>}
        <VirtualList
          items={events}
          rowHeight={ROW}
          height={HEIGHT}
          testId="act-events"
          keyFor={(e) => e.id}
          renderRow={(e) => (
            <div className="row" data-testid={`act-event-${e.event_type}`}>
              <span className="muted">#{e.room_seq}</span>
              <code>{e.event_type}</code>
              <span className="muted">{e.actor_type ?? ""}</span>
            </div>
          )}
        />
      </section>

      <p>
        <Link to={`/rooms/${encodeURIComponent(activation.room_id)}/activity`} data-testid="back-to-activity">
          ← activity
        </Link>
      </p>
    </main>
  );
}
