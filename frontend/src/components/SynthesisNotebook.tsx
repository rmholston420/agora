/**
 * Synthesis Notebook (T4.6, §17.1 / §18.1): the run's persisted closure —
 * final or explicitly partial — rendered from `GET /api/runs/{id}/synthesis`.
 * 503 while the run has no closure yet (it hasn't reached a terminal phase);
 * the §18.1 six sections render in spec order (JSONB round-trips the stored
 * keys sorted, so the fixed order list is the display authority).
 */
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

/** §18.1 section order (the wire carries them sorted — re-order for display). */
const SECTIONS = [
  "Question",
  "Supported findings",
  "Contested or unresolved",
  "Open questions",
  "Evidence gaps",
  "Method notes",
] as const;

export function SynthesisNotebook({ runId }: { runId: string | null }) {
  const synth = useQuery({
    queryKey: ["synthesis", runId],
    queryFn: ({ signal }) => api.getRunSynthesis(runId as string, signal),
    enabled: runId !== null,
    // The closure is written once by the phase-exit driver; poll until it
    // lands (503 -> 200), then stop (the run is terminal — data is stable).
    refetchInterval: (query) =>
      query.state.data === undefined ? 4000 : false,
  });

  if (runId === null) return null;

  if (synth.data === undefined) {
    // 503 is the expected pre-closure state (poll until the closure lands),
    // not a load failure — only non-503 errors take the error path (U06).
    const isPending = (synth.error as { status?: number } | null)?.status === 503;
    if (synth.isError && !isPending) {
      return (
        <section aria-label="notebook" className="card" data-testid="notebook-error">
          <h2>Notebook</h2>
          <p role="alert" data-testid="notebook-status">
            The result could not be loaded. This is a load failure, not a
            pending run — the run may have completed normally.
          </p>
          <button className="btn" onClick={() => void synth.refetch()} data-testid="notebook-retry">
            Retry loading result
          </button>
        </section>
      );
    }
    return (
      <section aria-label="notebook" className="card" data-testid="notebook-pending">
        <h2>Notebook</h2>
        <p className="muted" data-testid="notebook-status">
          no synthesis yet — the run has not reached a terminal phase
        </p>
      </section>
    );
  }

  const d = synth.data;
  return (
    <section aria-label="notebook" className="card" data-testid="notebook">
      <h2 className="row">
        Notebook
        <strong data-testid="notebook-badge">{d.partial ? "partial" : "complete"}</strong>
        <span className="muted" data-testid="notebook-phase">
          phase {d.phase} · stop {d.stop_reason ?? "—"}
        </span>
      </h2>
      {SECTIONS.map((title) => {
        const items = d.report[title] ?? [];
        return (
          <div key={title}>
            <h3 data-testid={`notebook-section-${title.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
              {title} <span className="muted">({items.length})</span>
            </h3>
            {items.length === 0 ? (
              <p className="muted">none</p>
            ) : (
              <ul data-testid={`notebook-items-${title.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
                {items.map((it, i) => (
                  // Key by index, not the item text: the backend can emit two
                  // identical gap/finding strings, and `key={it}` then collides
                  // (React "two children with the same key" warning). The list
                  // is static (written once at terminal phase; the query stops
                  // polling once it lands), so an index key is stable.
                  <li key={i}>{it}</li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
    </section>
  );
}
