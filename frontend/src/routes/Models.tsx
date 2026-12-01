/**
 * Models (T7.1 UI, spec §21.5): model profiles with their capability state.
 *
 * The §21.5 acceptance requires failing/unknown states to be VISIBLE to the
 * operator — this page surfaces the fingerprinted capability report on each
 * profile: selected output mode, per-test pass/fail (with metrics + honest
 * unknowns), the per-mode selection outcome (unsupported modes are reported
 * as unsupported, not failed), the usability verdict, and the block reason.
 *
 * A capability run is an authorized-ASYNC command (202 + durable job
 * reference): the operator's worker picks it up only when it is authorized
 * to run live (AGORA_LIVE=1 + matching AGORA_LIVE_AUTH). The page polls the
 * profile so the new report appears when the run completes.
 */
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CapabilityReport } from "../api/client";
import type { components } from "../api/generated/openapi";

type ProfileOut = components["schemas"]["ModelProfileOut"];

/** §21.5 cards are variable-height, so we paginate rather than virtualize —
 *  capping the per-row `useQuery`/`useMutation` hook pairs to one page at a
 *  time (was: every profile's hook pair mounted simultaneously). */
const PAGE = 25;

/** The report rides the profile as an untyped dict on the wire. */
type ReportOnProfile = Partial<CapabilityReport> | null | undefined;

const TEST_ORDER = [
  "structural_compliance",
  "repair_recovery",
  "tool_selection",
  "argument_validity",
  "discriminators",
  "long_context",
  "truncation",
  "cancellation",
  "timeout",
  "injection_policy",
];

function fmtWhen(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function ModeOutcome({ mode, value }: { mode: string; value: string }) {
  const unsupported = value.startsWith("unsupported:");
  return (
    <tr>
      <td>{mode}</td>
      <td className={unsupported ? "cap-unsupported" : "cap-ok"}>
        {unsupported ? `unsupported (${value.slice("unsupported:".length)})` : value}
      </td>
    </tr>
  );
}

function ReportView({ report }: { report: CapabilityReport }) {
  const tr = report.test_results ?? ({} as CapabilityReport["test_results"]);
  const tests = tr.tests ?? {};
  const modes = tr.mode_selection ?? {};
  const fp = (tr.fingerprint ?? {}) as Record<string, unknown>;
  const runtime = (fp.runtime_settings ?? {}) as Record<string, unknown>;

  return (
    <div className="cap-report" data-testid="capability-report">
      <p>
        <span className={report.usable ? "cap-badge-ok" : "cap-badge-bad"}>
          {report.usable ? "USABLE" : "BLOCKED"}
        </span>{" "}
        selected mode: <strong>{report.selected_mode ?? "none"}</strong> · suite{" "}
        {report.suite_version} · {fmtWhen(report.tested_at)}
      </p>
      {tr.block_reason && (
        <p className="cap-block" data-testid="capability-block-reason" role="note">
          {tr.block_reason}
        </p>
      )}
      {Object.keys(modes).length > 0 && (
        <details className="cap-section" open>
          <summary>Mode selection</summary>
          <table className="list">
            <thead>
              <tr>
                <th>mode</th>
                <th>outcome</th>
              </tr>
            </thead>
            <tbody>
              {(["json_schema", "tool_call", "prompted"] as const)
                .filter((m) => modes[m] !== undefined)
                .map((m) => (
                  <ModeOutcome key={m} mode={m} value={modes[m]} />
                ))}
            </tbody>
          </table>
        </details>
      )}
      {Object.keys(tests).length > 0 && (
        <details className="cap-section" open>
          <summary>Acceptance tests ({TEST_ORDER.filter((t) => tests[t]).length})</summary>
          <table className="list" data-testid="capability-tests">
            <thead>
              <tr>
                <th>test</th>
                <th>result</th>
                <th>metric</th>
              </tr>
            </thead>
            <tbody>
              {TEST_ORDER.filter((t) => tests[t]).map((t) => (
                <tr key={t} className={tests[t].passed ? "cap-row-ok" : "cap-row-bad"}>
                  <td>{t}</td>
                  <td data-testid={`cap-test-${t}`}>{tests[t].passed ? "pass" : "FAIL"}</td>
                  <td>{tests[t].metric ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      <details className="cap-section">
        <summary>Fingerprint</summary>
        <p className="cap-fp">
          {String(fp.endpoint ?? "—")} · model {String(fp.model_id ?? "—")} · server{" "}
          {String(fp.server_fingerprint ?? "unknown")}
        </p>
        <p className="muted cap-fp">
          context_window={String(runtime.context_window ?? "unknown")} · chat_template=
          {String(runtime.chat_template ?? "unknown")} · parser={String(runtime.parser ?? "unknown")}
        </p>
      </details>
    </div>
  );
}

function ProfileRow({ profile }: { profile: ProfileOut }) {
  const qc = useQueryClient();
  const report = profile.latest_capability_report as ReportOnProfile;
  const [jobRef, setJobRef] = useState<string | null>(null);

  const runMut = useMutation({
    mutationFn: () => api.runCapabilityTest(profile.id),
    onSuccess: (res) => {
      setJobRef(res.job_ref);
      // The run is durable + async: poll the profile list for the report.
      void qc.invalidateQueries({ queryKey: ["model-profiles"] });
    },
  });

  // While a job is in flight, refresh the list periodically so the completed
  // report surfaces without a manual reload.
  useQuery({
    queryKey: ["model-profiles"],
    queryFn: ({ signal }) => api.listProfiles(signal),
    enabled: jobRef !== null,
    refetchInterval: 5000,
  });

  return (
    <div className="cap-profile" data-testid={`profile-${profile.id}`}>
      <div className="cap-profile-head">
        <strong>{profile.name}</strong>{" "}
        <span className="muted">
          v{profile.current_version ?? "?"} · {String(profile.current_config?.model_id ?? "—")}
        </span>
        {report ? (
          <span className={report.usable ? "cap-badge-ok" : "cap-badge-bad"}>
            {report.usable ? "usable" : "blocked"} · {report.selected_mode ?? "no mode"}
          </span>
        ) : (
          <span className="cap-badge-none" data-testid="no-report">
            no capability report
          </span>
        )}
        <button
          type="button"
          className="cap-run"
          data-testid={`run-cap-${profile.id}`}
          onClick={() => runMut.mutate()}
          disabled={runMut.isPending}
        >
          {runMut.isPending ? "submitting…" : "Run capability test"}
        </button>
      </div>
      {runMut.data && (
        <p className="cap-accepted" data-testid="capability-accepted" role="status">
          Accepted (202) — durable job {runMut.data.job_ref} · command {runMut.data.command_id}.
          The run executes only from an operator-authorized live worker.
        </p>
      )}
      {runMut.error && (
        <p role="alert" className="cap-error">
          {runMut.error instanceof Error ? runMut.error.message : String(runMut.error)}
        </p>
      )}
      {report && "id" in report && <ReportView report={report as CapabilityReport} />}
    </div>
  );
}

/** §21.5 by-id report fetch: an operator can inspect ANY capability report
 *  (not just a profile's latest) by its id. */
function ReportById({ reportId }: { reportId: string }) {
  const { data, isError } = useQuery({
    queryKey: ["capability-report", reportId],
    queryFn: ({ signal }) => api.getCapabilityReport(reportId, signal),
    staleTime: 60_000,
  });
  if (isError) return <p role="alert" data-testid="report-by-id-error">Failed to load report {reportId}.</p>;
  if (!data) return <p className="muted" data-testid="report-by-id-loading">Loading report…</p>;
  return (
    <div data-testid="report-by-id">
      <p className="muted">
        report <code>{data.id}</code> · profile version <code>{data.profile_version_id}</code> · tested {fmtWhen(data.tested_at)}
      </p>
      <ReportView report={data} />
    </div>
  );
}

/** §21.5 by-id lookup form: fetch any report by its id. */
function ReportLookup() {
  const [id, setId] = useState("");
  const [viewing, setViewing] = useState<string | null>(null);
  return (
    <div className="cap-lookup" data-testid="report-lookup">
      <h3>Inspect a capability report by id</h3>
      <p className="muted">
        Fetch any fingerprinted capability report (not just a profile's latest) — the id appears on
        each report below.
      </p>
      <div className="cap-lookup-row">
        <input
          data-testid="report-lookup-id"
          placeholder="capability report id"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
        <button
          type="button"
          data-testid="report-lookup-go"
          disabled={id.trim().length === 0}
          onClick={() => setViewing(id.trim())}
        >
          view report
        </button>
      </div>
      {viewing !== null && <ReportById reportId={viewing} />}
    </div>
  );
}

export function Models() {
  const profiles = useQuery({
    queryKey: ["model-profiles"],
    queryFn: ({ signal }) => api.listProfiles(signal),
  });
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(PAGE);

  const all = useMemo<ProfileOut[]>(() => (profiles.data ?? []) as ProfileOut[], [profiles.data]);
  // Client-side search (mirrors Rooms.tsx): the full list is already cached, so
  // filtering here costs nothing and lets an operator jump to a known model.
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((p) =>
      `${p.name} ${String(p.current_config?.model_id ?? "")}`.toLowerCase().includes(q),
    );
  }, [all, query]);
  // Reset the window when the filter changes so we start at page one.
  const visible = filtered.slice(0, limit);

  return (
    <main className="card cap-page" data-testid="models-page">
      <header className="page-head">
        <div>
          <h1>Models</h1>
          <p className="page-desc">
            Capability state per model profile (spec §21.5). A capability run is
            operator-authorized and asynchronous; unsupported output modes are
            reported as unsupported, and a profile without a usable report is
            blocked from live runs.
          </p>
        </div>
      </header>
      {all.length > 0 && (
        <div className="row models-toolbar">
          <input
            data-testid="model-search"
            placeholder="Filter by name or model id…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setLimit(PAGE);
            }}
            aria-label="Filter models"
          />
          <span className="muted" data-testid="models-count">
            showing {Math.min(limit, filtered.length)} of {filtered.length}
          </span>
        </div>
      )}
      {profiles.isError ? (
        <p role="alert">Failed to load model profiles.</p>
      ) : profiles.isLoading ? (
        <p className="muted" data-testid="models-loading">
          loading…
        </p>
      ) : all.length === 0 ? (
        <p className="muted" data-testid="models-empty">
          No model profiles yet.
        </p>
      ) : (
        <>
          {visible.map((p) => (
            <ProfileRow key={p.id} profile={p} />
          ))}
          {filtered.length > limit && (
            <button
              type="button"
              className="btn"
              data-testid="models-load-more"
              onClick={() => setLimit((n) => n + PAGE)}
            >
              Load more ({filtered.length - limit} remaining)
            </button>
          )}
          {filtered.length === 0 && (
            <p className="muted">No profiles match “{query}”.</p>
          )}
        </>
      )}
      <ReportLookup />
    </main>
  );
}
