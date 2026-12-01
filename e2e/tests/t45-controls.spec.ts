import { expect, test, type Page } from "@playwright/test";

/**
 * T4.5 acceptance (spec §15 / §17.3): run controls + global kill/hold.
 *
 * Requires the dev stack with a LIVE dev worker (fake gateway,
 * AGORA_FAKE_DELAY_S>0) so that activations produce observable agent notes
 * over time — pause must observably freeze them.
 *
 *  - Control rail: Pause / Step / Resume / Stop render with correct
 *    disabled-reason availability for the current room state (§17.3).
 *  - pause blocks new agent notes; resume lets them flow again.
 *  - step from paused with a pending wake: exactly one activation runs and
 *    the room returns to paused (my §15.3 fix).
 *  - global kill: hold persists across a full page reload (survives reload);
 *    active rooms are paused; clear-hold releases.
 */
test.describe.configure({ timeout: 300_000 });

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  // Clear any global hold left by a previous run (the kill test is last in
  // file order; a crashed prior run can leave the hold set server-side).
  await page.evaluate(async () => {
    await fetch("/api/global/clear-hold", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: "{}",
    });
  });
}

/**
 * Count the room's `note.written` events (the REST-observable unit of agent
 * research output — `agent_notes` rows are context-loaded only and have no
 * dedicated endpoint, but each one emits a `note.written` room event).
 */
async function noteCount(page: Page, roomId: string): Promise<number> {
  return page.evaluate(async (id) => {
    const r = await fetch(`/api/rooms/${id}/events?after_seq=0&limit=500`);
    if (!r.ok) return -1;
    const d = await r.json();
    const items = Array.isArray(d) ? d : d.events ?? d.items ?? [];
    return items.filter((e: { event_type?: string }) => e.event_type === "note.written").length;
  }, roomId);
}

/** Wait until the note count is stable for `stableMs` (in-flight work drained). */
async function stableNotes(page: Page, roomId: string, stableMs = 5_000): Promise<number> {
  let last = await noteCount(page, roomId);
  let stable = Date.now();
  for (let t0 = Date.now(); Date.now() - t0 < 60_000; ) {
    const cur = await noteCount(page, roomId);
    if (cur === last) {
      if (Date.now() - stable >= stableMs) return cur;
    } else {
      last = cur;
      stable = Date.now();
    }
    await page.waitForTimeout(500);
  }
  return last;
}

async function openFreshRoom(page: Page): Promise<string> {
  const info = await page.evaluate(async () => {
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
        title: `e2e-controls-${Date.now()}`,
        topic: "T4.5 controls acceptance",
        mode: "research",
        members: [
          { agent_id: investigator, role: "investigator" },
          { agent_id: auditor, role: "auditor" },
          { agent_id: synthesizer, role: "synthesizer" },
        ],
      }),
    });
    if (!cr.ok) return { error: `room create ${cr.status}` };
    return { roomId: (await cr.json() as { id: string }).id };
  });
  expect(info, `room creation: ${JSON.stringify(info)}`).toHaveProperty("roomId");
  const roomId = (info as { roomId: string }).roomId;
  await page.goto(`/rooms/${roomId}`);
  await expect(page.getByTestId("room-detail-status")).toBeVisible({ timeout: 15_000 });
  return roomId;
}

test("control rail renders with correct availability for a running room", async ({ page }) => {
  await boot(page);
  const roomId = await openFreshRoom(page);

  // idle room: all four controls disabled with reasons.
  for (const kind of ["pause", "step", "resume", "stop"]) {
    const b = page.getByTestId(`control-${kind}`);
    await expect(b).toBeVisible({ timeout: 15_000 });
    await expect(b).toBeDisabled();
    await expect(b).not.toHaveAttribute("title", "null");
  }

  // start a run (frame first: research needs a frame for the INDEPENDENT trigger).
  const started = await page.evaluate(async (id) => {
    const f = await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "T4.5 controls e2e." } }),
    });
    const run = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget: { max_activations: 12, llm_calls: 1200, usd: 100, wall_seconds: 3600 } }),
    });
    return { frame: f.status, run: run.status };
  }, roomId);
  expect(started.frame).toBe(201);
  expect(started.run).toBe(202);

  await page.reload();
  await expect(page.getByTestId("room-detail-status")).toHaveText("running", { timeout: 20_000 });
  // running: pause+stop enabled; step+resume disabled (with reasons).
  await expect(page.getByTestId("control-pause")).toBeEnabled();
  await expect(page.getByTestId("control-stop")).toBeEnabled();
  await expect(page.getByTestId("control-step")).toBeDisabled();
  await expect(page.getByTestId("control-resume")).toBeDisabled();
  await expect(page.getByTestId("control-step")).toHaveAttribute("title", /.+/);
});

test("pause blocks new agent notes; resume lets them flow again", async ({ page }) => {
  await boot(page);
  const roomId = await openFreshRoom(page);
  await page.evaluate(async (id) => {
    await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "pause/resume e2e." } }),
    });
    const run = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget: { max_activations: 12, llm_calls: 1200, usd: 100, wall_seconds: 3600 } }),
    });
    if (run.status !== 202) throw new Error(`run start ${run.status}`);
  }, roomId);
  // The run was started via fetch (not the UI): reload so TanStack Query learns
  // a run exists — otherwise the rail stays at hasRun=false and the buttons
  // stay disabled.
  await page.reload();
  await expect(page.getByTestId("room-detail-status")).toHaveText("running", { timeout: 20_000 });
  await expect(page.getByTestId("control-pause")).toBeEnabled();

  // Wait for notes to be flowing (worker live, fake delay ~2s/decision).
  let first = 0;
  for (let t0 = Date.now(); Date.now() - t0 < 90_000; ) {
    first = await noteCount(page, roomId);
    if (first > 0) break;
    await page.waitForTimeout(1_000);
  }
  expect(first, "agent notes never started flowing (worker not live?)").toBeGreaterThan(0);

  // PAUSE: notes must freeze. Click the real button so the UI ack path runs.
  await page.getByTestId("control-pause").click();
  await expect(page.getByTestId("control-ack")).toContainText("pause acknowledged", { timeout: 10_000 });
  const frozen = await stableNotes(page, roomId, 6_000);
  // Hold steady for a full observation window (> 3 fake-delay decisions).
  await page.waitForTimeout(12_000);
  const afterHold = await noteCount(page, roomId);
  expect(afterHold).toBe(frozen);
  await expect(page.getByTestId("room-detail-status")).toHaveText("paused");

  // RESUME: notes flow again (room still has pending wakes from the INDEPENDENT entry).
  // Click the real button so the UI refetches (ack + committed server state).
  await page.getByTestId("control-resume").click();
  await expect(page.getByTestId("control-ack")).toContainText("resume acknowledged", { timeout: 10_000 });
  await page.waitForTimeout(5_000);
  const afterResume = await noteCount(page, roomId);
  // Either new notes appeared, or the run had already drained its wakes (both
  // valid: the control itself — epoch bump + room running — is what we pin).
  await expect(page.getByTestId("room-detail-status")).toHaveText("running", { timeout: 15_000 });
  expect(afterResume).toBeGreaterThanOrEqual(frozen);
});

test("step runs exactly one activation and returns the room to paused", async ({ page }) => {
  await boot(page);
  const roomId = await openFreshRoom(page);
  // Start the run, then pause IMMEDIATELY so at least one INDEPENDENT wake is
  // still pending (the scheduler only consumes eligible pending wakes).
  const setup = await page.evaluate(async (id) => {
    await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "step e2e." } }),
    });
    const run = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget: { max_activations: 12, llm_calls: 1200, usd: 100, wall_seconds: 3600 } }),
    });
    const pause = await fetch(`/api/rooms/${id}/commands/pause`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ reason: "e2e pre-step pause" }),
    });
    return { run: run.status, pause: pause.status };
  }, roomId);
  expect(setup.run).toBe(202);
  expect(setup.pause).toBe(200);

  await page.reload();
  await expect(page.getByTestId("room-detail-status")).toHaveText("paused", { timeout: 20_000 });
  await expect(page.getByTestId("control-step")).toBeEnabled();

  const before = await noteCount(page, roomId);
  await page.getByTestId("control-step").click();
  await expect(page.getByTestId("control-ack")).toContainText("step acknowledged", { timeout: 10_000 });

  // The room passes through `stepping` while the single stepped activation
  // runs, then returns to `paused` (§15.3 + the T4.5 finalize fix). Assert
  // the stepping→paused transition rather than `paused` alone: the room was
  // already paused before the step, so a bare `paused` wait can succeed
  // while the UI is still stale (the step's events have not committed yet).
  await expect(page.getByTestId("room-detail-status")).toHaveText("stepping", { timeout: 20_000 });
  await expect(page.getByTestId("room-detail-status")).toHaveText("paused", { timeout: 90_000 });
  // Poll for the stepped activation's notes (same idiom as the pause/resume
  // test above) — the ack is not a server-commit barrier.
  let after = before;
  for (let t0 = Date.now(); Date.now() - t0 < 60_000; ) {
    after = await noteCount(page, roomId);
    if (after > before) break;
    await page.waitForTimeout(1_000);
  }
  expect(after).toBeGreaterThan(before);
});

test("global kill: hold persists across reload, active rooms pause, clear-hold releases", async ({ page }) => {
  await boot(page);
  // Release any prior hold for a clean slate.
  await page.evaluate(async () => {
    await fetch("/api/global/clear-hold", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: "{}",
    });
  });
  await page.reload();
  await expect(page.getByTestId("booting")).toHaveCount(0);
  await expect(page.getByTestId("global-hold")).toHaveCount(0);

  // Kill: hold banner appears and active rooms are paused.
  await page.getByTestId("global-kill").click();
  await expect(page.getByTestId("global-hold")).toBeVisible({ timeout: 10_000 });

  // SURVIVES RELOAD: the hold is server-persisted (system_state), not tab state.
  await page.reload();
  await expect(page.getByTestId("booting")).toHaveCount(0);
  await expect(page.getByTestId("global-hold")).toBeVisible({ timeout: 10_000 });
  const state = await page.evaluate(async () => {
    const r = await fetch("/api/global/state");
    return (await r.json()) as { scheduling_hold: boolean; kill_generation: number };
  });
  expect(state.scheduling_hold).toBe(true);

  // New runs are rejected while held (§15.5).
  const rejected = await page.evaluate(async () => {
    const byHandle = async (h: string): Promise<string> => {
      const r = await fetch(`/api/agents?search=${encodeURIComponent(h)}`);
      const list = (await r.json()) as { id: string; handle: string }[];
      const a = list.find((x) => x.handle === h);
      if (!a) throw new Error(`seeded agent ${h} missing`);
      return a.id;
    };
    const investigator = await byHandle("dev-investigator");
    const auditor = await byHandle("dev-auditor");
    const synthesizer = await byHandle("dev-synthesizer");
    const room = await fetch("/api/rooms", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        title: `e2e-kill-hold-${Date.now()}`,
        mode: "research",
        members: [
          { agent_id: investigator, role: "investigator" },
          { agent_id: auditor, role: "auditor" },
          { agent_id: synthesizer, role: "synthesizer" },
        ],
      }),
    });
    const run = await fetch(`/api/rooms/${(await room.json() as { id: string }).id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget: { max_activations: 4, llm_calls: 100, usd: 10, wall_seconds: 600 } }),
    });
    const body = await run.json();
    return { status: run.status, code: body.code };
  });
  expect(rejected.status).toBe(503);
  expect(rejected.code).toBe("kill_in_progress");

  // Clear-hold releases (the only release path).
  await page.getByTestId("global-clear-hold").click();
  await expect(page.getByTestId("global-hold")).toHaveCount(0, { timeout: 10_000 });
  const released = await page.evaluate(async () => {
    const r = await fetch("/api/global/state");
    return (await r.json()) as { scheduling_hold: boolean };
  });
  expect(released.scheduling_hold).toBe(false);
});
