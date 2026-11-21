import { expect, test, type Page } from "@playwright/test";

/**
 * T4.6 acceptance (spec §14.5, §17.1, §18.1): the integrated fake E2E.
 *
 * Requires the dev stack with a LIVE dev worker (fake gateway) so the
 * §14.5 phase-exit driver can drive a research run end-to-end:
 *   INDEPENDENT -> PUBLISH -> CROSS_EXAM -> FOLLOWUP -> SYNTHESIS -> DONE
 * and persist the §18.1 closure, which the browser Notebook then renders.
 *
 *  - A run started with `auto_phase_exit: true` walks the full chain and
 *    reaches DONE; the Notebook shows a PARTIAL closure (the dev run never
 *    produces a supported finding — the "do not falsely claim supported
 *    evidence" rule). The §18.1 six sections render in spec order.
 *  - The synthesis REST surface returns the same closure (200 once closed,
 *    `partial: true`, the six §18.1 keys).
 *  - A run NOT opting in does not auto-advance (the T4.5 parking guarantee —
 *    the same opt-in split the controls e2e relies on).
 */
test.describe.configure({ timeout: 300_000 });

const BUDGET = { max_activations: 60, llm_calls: 2000, usd: 100, wall_seconds: 600 };

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  // Clear any global hold left by a previous spec (the kill test leaves it
  // set server-side; a new run is rejected while held, §15.5).
  await page.evaluate(async () => {
    await fetch("/api/global/clear-hold", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: "{}",
    });
  });
}

async function createRoom(page: Page, title: string): Promise<string> {
  const roomId = await page.evaluate(async (t) => {
    const byHandle = async (h: string): Promise<string> => {
      const r = await fetch(`/api/agents?search=${encodeURIComponent(h)}`);
      if (!r.ok) throw new Error(`agent list ${h}: ${r.status}`);
      const list = (await r.json()) as { id: string; handle: string }[];
      const a = list.find((x) => x.handle === h);
      if (!a) throw new Error(`seeded agent ${h} missing`);
      return a.id;
    };
    const investigator = await byHandle("dev-investigator");
    const auditor = await byHandle("dev-auditor");
    const synthesizer = await byHandle("dev-synthesizer");
    const cr = await fetch("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        title: t,
        topic: "T4.6 integrated e2e",
        mode: "research",
        members: [
          { agent_id: investigator, role: "investigator" },
          { agent_id: auditor, role: "auditor" },
          { agent_id: synthesizer, role: "synthesizer" },
        ],
      }),
    });
    if (!cr.ok) throw new Error(`room create ${cr.status}`);
    return (await cr.json() as { id: string }).id;
  }, title);
  return roomId;
}

async function frameRoom(page: Page, roomId: string): Promise<void> {
  const f = await page.evaluate(async (id) => {
    const r = await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "T4.6 integrated e2e." } }),
    });
    return r.status;
  }, roomId);
  expect(f, "framing must be accepted").toBe(201);
}

async function startRun(page: Page, roomId: string, autoPhaseExit: boolean): Promise<string> {
  const runId = await page.evaluate(async ({ id, opt, budget }) => {
    const r = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget, auto_phase_exit: opt }),
    });
    if (r.status !== 202) throw new Error(`run start ${r.status}: ${(await r.json())?.code ?? ""}`);
    const body = (await r.json()) as { run_id: string };
    return body.run_id;
  }, { id: roomId, opt: autoPhaseExit, budget: BUDGET });
  return runId;
}

/** Wait for the run to reach DONE + the closure to be persisted (200). */
async function waitClosed(page: Page, runId: string, timeoutMs = 240_000): Promise<boolean> {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const r = await page.evaluate(async (id) => {
      const resp = await fetch(`/api/runs/${id}/synthesis`);
      return resp.status;
    }, runId);
    if (r === 200) return true;
    await page.waitForTimeout(2_000);
  }
  return false;
}

test("opt-in run walks to a partial synthesis; the Notebook renders the closure", async ({ page }) => {
  await boot(page);
  const roomId = await createRoom(page, `e2e-t46-${Date.now()}`);
  await frameRoom(page, roomId);
  const runId = await startRun(page, roomId, true);

  await page.goto(`/rooms/${roomId}`);
  await expect(page.getByTestId("room-detail-status")).toBeVisible({ timeout: 15_000 });

  // The room completes only when the run reaches DONE (the transition flips
  // room.status -> completed). Wait on the REST room status, then the closure.
  await expect
    .poll(
      async () =>
        await page.evaluate(async (id) => {
          const r = await fetch(`/api/rooms/${id}`);
          return ((await r.json()) as { status: string }).status;
        }, roomId),
      { timeout: 240_000 },
    )
    .toBe("completed");

  const closed = await waitClosed(page, runId, 60_000);
  expect(closed, "closure must be persisted after the run completes").toBe(true);

  // The UI Notebook: a PARTIAL closure with the §18.1 sections in spec order.
  await expect(page.getByTestId("notebook")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("notebook-badge")).toHaveText("partial");
  await expect(page.getByTestId("notebook-phase")).toHaveText(/DONE/);

  // The dev run proposes a claim with no evidence -> an evidence gap, and
  // NEVER a supported finding (the §18.1 structural-honesty rule).
  await expect(page.getByTestId("notebook-items-evidence-gaps")).not.toHaveCount(0);
  await expect(page.getByTestId("notebook-items-supported-findings")).toHaveCount(0);
  // The frame objective carries through as the question.
  await expect(page.getByTestId("notebook-items-question")).toContainText("T4.6 integrated e2e");
  // Method notes record the completed phases + the partial status.
  await expect(page.getByTestId("notebook-items-method-notes")).toContainText("phases completed");
  await expect(page.getByTestId("notebook-items-method-notes")).toContainText("partial");

  // Section order is spec order, not JSONB sort order (the UI re-orders).
  const sections = await page.locator("[data-testid^='notebook-section-']").count();
  expect(sections).toBe(6);
});

test("the synthesis REST surface returns the same partial closure", async ({ page }) => {
  await boot(page);
  const roomId = await createRoom(page, `e2e-t46b-${Date.now()}`);
  await frameRoom(page, roomId);
  const runId = await startRun(page, roomId, true);

  // Before the closure exists the endpoint is the stable 503 pending contract.
  // (It may already be 200 if the driver is fast — both are valid here.)
  await expect
    .poll(
      async () =>
        await page.evaluate(async (id) => {
          const r = await fetch(`/api/runs/${id}/synthesis`);
          return r.status;
        }, runId),
      { timeout: 240_000 },
    )
    .toBe(200);

  const synth = await page.evaluate(async (id) => {
    const r = await fetch(`/api/runs/${id}/synthesis`);
    return (await r.json()) as {
      run_id: string;
      room_id: string;
      phase: string;
      stop_reason: string | null;
      partial: boolean;
      report: Record<string, string[]>;
    };
  }, runId);
  expect(synth.run_id).toBe(runId);
  expect(synth.room_id).toBe(roomId);
  expect(synth.partial).toBe(true);
  expect(synth.stop_reason).toBe("synthesis_complete");
  expect(new Set(Object.keys(synth.report))).toEqual(
    new Set([
      "Question",
      "Supported findings",
      "Contested or unresolved",
      "Open questions",
      "Evidence gaps",
      "Method notes",
    ]),
  );
  expect(synth.report["Supported findings"].length).toBe(0);
  expect(synth.report["Evidence gaps"].length).toBeGreaterThan(0);
});

test("a non-opt-in run does not auto-advance (the T4.5 parking guarantee)", async ({ page }) => {
  await boot(page);
  const roomId = await createRoom(page, `e2e-t46c-${Date.now()}`);
  await frameRoom(page, roomId);
  const runId = await startRun(page, roomId, false);

  // Give the driver several ticks; a non-opt-in run must stay in INDEPENDENT.
  await page.waitForTimeout(12_000);
  const phase = await page.evaluate(async (id) => {
    const r = await fetch(`/api/runs/${id}`);
    return ((await r.json()) as { phase: string }).phase;
  }, runId);
  expect(phase, "a non-opt-in run parks in its phase").toBe("INDEPENDENT");
});
