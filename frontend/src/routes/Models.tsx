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
import { ModelLineages } from "../components/ModelLineages";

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
        {unsupported
          ? `unsupported (${value.slice("unsupported:".length)})`
          : value}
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
        <p
          className="cap-block"
          data-testid="capability-block-reason"
          role="note"
        >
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
          <summary>
            Acceptance tests ({TEST_ORDER.filter((t) => tests[t]).length})
          </summary>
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
                <tr
                  key={t}
                  className={tests[t].passed ? "cap-row-ok" : "cap-row-bad"}
                >
                  <td>{t}</td>
                  <td data-testid={`cap-test-${t}`}>
                    {tests[t].passed ? "pass" : "FAIL"}
                  </td>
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
          {String(fp.endpoint ?? "—")} · model {String(fp.model_id ?? "—")} ·
          server {String(fp.server_fingerprint ?? "unknown")}
        </p>
        <p className="muted cap-fp">
          context_window={String(runtime.context_window ?? "unknown")} ·
          chat_template=
          {String(runtime.chat_template ?? "unknown")} · parser=
          {String(runtime.parser ?? "unknown")}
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
          v{profile.current_version ?? "?"} ·{" "}
          {String(profile.current_config?.model_id ?? "—")}
        </span>
        {report ? (
          <span className={report.usable ? "cap-badge-ok" : "cap-badge-bad"}>
            {report.usable ? "usable" : "blocked"} ·{" "}
            {report.selected_mode ?? "no mode"}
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
        <p
          className="cap-accepted"
          data-testid="capability-accepted"
          role="status"
        >
          Accepted (202) — durable job {runMut.data.job_ref} · command{" "}
          {runMut.data.command_id}. The run executes only from an
          operator-authorized live worker.
        </p>
      )}
      {runMut.error && (
        <p role="alert" className="cap-error">
          {runMut.error instanceof Error
            ? runMut.error.message
            : String(runMut.error)}
        </p>
      )}
      {report && "id" in report && (
        <ReportView report={report as CapabilityReport} />
      )}
      <Verifications profile={profile} />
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
  if (isError)
    return (
      <p role="alert" data-testid="report-by-id-error">
        Failed to load report {reportId}.
      </p>
    );
  if (!data)
    return (
      <p className="muted" data-testid="report-by-id-loading">
        Loading report…
      </p>
    );
  return (
    <div data-testid="report-by-id">
      <p className="muted">
        report <code>{data.id}</code> · profile version{" "}
        <code>{data.profile_version_id}</code> · tested{" "}
        {fmtWhen(data.tested_at)}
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
        Fetch any fingerprinted capability report (not just a profile's latest)
        — the id appears on each report below.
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

/** ADR-0079: sampling-control verification records for one profile — the
 *  operator surface that opens (or documents the absence of) the ADR-0078
 *  fail-closed sampling gate. A record OPENS a control only when verdict is
 *  `verified` AND it was measured on this version's dispatch lane (`lane_match`
 *  is a relevance flag the backend recomputes on every read). */
function Verifications({ profile }: { profile: ProfileOut }) {
  const qc = useQueryClient();
  const cfg = profile.current_config ?? {};
  const records = useQuery({
    queryKey: ["verifications", profile.id],
    queryFn: ({ signal }) => api.listVerifications(profile.id, signal),
    staleTime: 30_000,
  });

  const [control, setControl] = useState("");
  const [verdict, setVerdict] = useState<"verified" | "not_verified">(
    "verified",
  );
  const [lane, setLane] = useState(String(cfg.endpoint ?? ""));
  const [model, setModel] = useState(String(cfg.model_id ?? ""));
  const [reason, setReason] = useState("");
  const [runUtc, setRunUtc] = useState("");
  const [lastId, setLastId] = useState<string | null>(null);

  const recMut = useMutation({
    mutationFn: () =>
      api.recordVerification(profile.id, {
        control: control.trim(),
        verdict,
        reason: reason.trim(),
        evidence: {},
        lane: lane.trim(),
        model: model.trim(),
        run_utc:
          runUtc || new Date().toISOString().slice(0, 10).replace(/-/g, ""),
      }),
    onSuccess: (rec) => {
      void qc.invalidateQueries({ queryKey: ["verifications", profile.id] });
      setControl("");
      setReason("");
      setLastId(rec.id);
    },
  });

  const rows = records.data ?? [];
  const canSubmit =
    control.trim() && lane.trim() && model.trim() && reason.trim();

  return (
    <details
      className="cap-section"
      data-testid={`verifications-${profile.id}`}
    >
      <summary>
        Sampling-control verifications ({rows.length})
        {rows.some((r) => r.lane_match && r.verdict === "verified") && (
          <span className="cap-badge-ok">gate open</span>
        )}
      </summary>
      <p className="muted">
        A record opens the ADR-0078 sampling gate only when its verdict is
        <strong> verified</strong> AND it was measured on this version's
        dispatch lane (right endpoint + model). Records on other lanes are shown
        for audit with
        <strong> lane ✗</strong>.
      </p>
      {records.isError ? (
        <p role="alert" data-testid={`verifications-error-${profile.id}`}>
          Couldn't load verification records for this profile. The gate state
          below is unknown — not "no records".
        </p>
      ) : records.isLoading ? (
        <p className="muted">loading…</p>
      ) : (
        rows.length > 0 && (
          <table
            className="list"
            data-testid={`verification-rows-${profile.id}`}
          >
            <thead>
              <tr>
                <th>control</th>
                <th>verdict</th>
                <th>lane</th>
                <th>model</th>
                <th>run</th>
                <th>reason</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} data-testid={`verification-${r.id}`}>
                  <td>{r.control}</td>
                  <td>
                    <span
                      className={
                        r.verdict === "verified"
                          ? "cap-badge-ok"
                          : "cap-badge-bad"
                      }
                    >
                      {r.verdict}
                    </span>
                  </td>
                  <td>
                    {r.lane_match ? (
                      "✓"
                    ) : (
                      <span className="cap-badge-none">✗ {r.lane}</span>
                    )}
                  </td>
                  <td>{r.model}</td>
                  <td>{r.run_utc}</td>
                  <td className="muted">{r.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      )}
      {rows.length === 0 && !records.isLoading && !records.isError && (
        <p className="muted" data-testid={`verifications-empty-${profile.id}`}>
          No verification records — the ADR-0078 gate stays fail-closed for
          required controls.
        </p>
      )}
      <div className="cap-lookup-row">
        <input
          data-testid={`verification-control-${profile.id}`}
          placeholder="control name"
          value={control}
          onChange={(e) => setControl(e.target.value)}
          aria-label="control name"
        />
        <select
          data-testid={`verification-verdict-${profile.id}`}
          value={verdict}
          onChange={(e) =>
            setVerdict(e.target.value as "verified" | "not_verified")
          }
          aria-label="verdict"
        >
          <option value="verified">verified</option>
          <option value="not_verified">not_verified</option>
        </select>
        <input
          data-testid={`verification-lane-${profile.id}`}
          placeholder="lane (endpoint)"
          value={lane}
          onChange={(e) => setLane(e.target.value)}
          aria-label="lane"
        />
        <input
          data-testid={`verification-model-${profile.id}`}
          placeholder="model id"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          aria-label="model"
        />
        <input
          data-testid={`verification-reason-${profile.id}`}
          placeholder="reason (A/B evidence summary)"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          aria-label="reason"
        />
        <input
          data-testid={`verification-run-${profile.id}`}
          type="date"
          value={runUtc}
          onChange={(e) => setRunUtc(e.target.value)}
          aria-label="run date"
        />
        <button
          type="button"
          className="btn"
          data-testid={`verification-record-${profile.id}`}
          disabled={!canSubmit || recMut.isPending}
          onClick={() => recMut.mutate()}
        >
          {recMut.isPending ? "recording…" : "Record"}
        </button>
      </div>
      {recMut.data && lastId && (
        <p
          className="cap-accepted"
          role="status"
          data-testid={`verification-done-${profile.id}`}
        >
          Recorded <code>{lastId}</code> —{" "}
          {recMut.data.lane_match ? "lane matches" : "lane ✗ (audit only)"} ·{" "}
          {recMut.data.verdict}.
        </p>
      )}
      {recMut.error && (
        <p role="alert" className="cap-error">
          {recMut.error instanceof Error
            ? recMut.error.message
            : String(recMut.error)}
        </p>
      )}
    </details>
  );
}

function CreateProfileForm() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [endpoint, setEndpoint] = useState("http://127.0.0.1:8090/v1");
  const [modelId, setModelId] = useState("");
  const [inputLimit, setInputLimit] = useState("32000");
  const [outputLimit, setOutputLimit] = useState("4096");
  const [outputMode, setOutputMode] = useState<"chat" | "completion">("chat");
  const [created, setCreated] = useState<string | null>(null);

  const valid =
    name.trim().length > 0 &&
    endpoint.trim().length > 0 &&
    modelId.trim().length > 0 &&
    Number.isFinite(Number(inputLimit)) &&
    Number(inputLimit) > 0 &&
    Number.isFinite(Number(outputLimit)) &&
    Number(outputLimit) > 0;

  const createMut = useMutation({
    mutationFn: () =>
      api.createModelProfile({
        name: name.trim(),
        endpoint: endpoint.trim(),
        model_id: modelId.trim(),
        temperature: 1.0,
        top_p: 1.0,
        input_limit: Number(inputLimit),
        output_limit: Number(outputLimit),
        output_mode: outputMode,
      }),
    onSuccess: (profile) => {
      setCreated(profile.name ?? name.trim());
      setName("");
      setModelId("");
      qc.invalidateQueries({ queryKey: ["model-profiles"] });
    },
  });

  return (
    <form
      className="card"
      data-testid="create-profile-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) createMut.mutate();
      }}
    >
      <h2>New model profile</h2>
      <p className="muted">
        Create the first profile in the browser — no API call needed. A
        capability test is still required before live use.
      </p>
      <label>
        Name
        <input
          data-testid="profile-name"
          aria-label="Profile name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <label>
        Endpoint (OpenAI-compatible)
        <input
          data-testid="profile-endpoint"
          aria-label="Profile endpoint"
          value={endpoint}
          onChange={(e) => setEndpoint(e.target.value)}
        />
      </label>
      <label>
        Model id
        <input
          data-testid="profile-model-id"
          aria-label="Profile model id"
          value={modelId}
          onChange={(e) => setModelId(e.target.value)}
        />
      </label>
      <label>
        Input limit
        <input
          data-testid="profile-input-limit"
          aria-label="Profile input limit"
          inputMode="numeric"
          value={inputLimit}
          onChange={(e) => setInputLimit(e.target.value)}
        />
      </label>
      <label>
        Output limit
        <input
          data-testid="profile-output-limit"
          aria-label="Profile output limit"
          inputMode="numeric"
          value={outputLimit}
          onChange={(e) => setOutputLimit(e.target.value)}
        />
      </label>
      <label>
        Output mode
        <select
          data-testid="profile-output-mode"
          aria-label="Profile output mode"
          value={outputMode}
          onChange={(e) =>
            setOutputMode(e.target.value as "chat" | "completion")
          }
        >
          <option value="chat">chat</option>
          <option value="completion">completion</option>
        </select>
      </label>
      <button
        className="btn btn-primary"
        data-testid="create-profile"
        disabled={!valid || createMut.isPending}
        type="submit"
      >
        {createMut.isPending ? "creating…" : "Create profile"}
      </button>
      {createMut.isError && (
        <p role="alert" data-testid="create-profile-error">
          Could not create the profile: {createMut.error.message}. Your input is
          preserved — try again.
        </p>
      )}
      {created && (
        <p role="status" data-testid="create-profile-success">
          Profile “{created}” created. Next: add an agent on the Participants
          page.
        </p>
      )}
    </form>
  );
}

export function Models() {
  const profiles = useQuery({
    queryKey: ["model-profiles"],
    queryFn: ({ signal }) => api.listProfiles(signal),
  });
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(PAGE);

  const all = useMemo<ProfileOut[]>(
    () => (profiles.data ?? []) as ProfileOut[],
    [profiles.data],
  );
  // Client-side search (mirrors Rooms.tsx): the full list is already cached, so
  // filtering here costs nothing and lets an operator jump to a known model.
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((p) =>
      `${p.name} ${String(p.current_config?.model_id ?? "")}`
        .toLowerCase()
        .includes(q),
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
      <CreateProfileForm />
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
      {/* ADR-SDX-002: declared model lineage (DECLARED, not verified). */}
      <ModelLineages />
    </main>
  );
}
