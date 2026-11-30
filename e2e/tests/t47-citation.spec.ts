import { expect, test, type Page } from "@playwright/test";

/**
 * P6 §1.2 check 4 (functional MVP, fake inference): "Open a citation and
 * inspect its exact stored passage and verification mode."
 *
 * Full operator flow through the REAL stack:
 *  1. Create + frame a research room (the §1.2 check 1 surface).
 *  2. Operator injects evidence: the §16.6 dev fixture document served by
 *     the fake-mode worker on loopback. The worker drives the REAL
 *     inject-evidence pipeline (hardened fetch -> extract -> normalize ->
 *     passages -> room grant) and emits operator.evidence_injected.
 *  3. A fake run starts (auto phase exit). The deterministic dev model
 *     CITES a passage resolved from its own authorized context (§21.2) —
 *     the evidence section of its rendered request — and the controller
 *     verifies the quote against the FULL stored passage (§13.1).
 *  4. The forum renders the citation; clicking it opens the passage panel:
 *     the EXACT stored passage text (byte-identical to GET
 *     /api/passages/{id}) and its recorded verification mode (exact_match).
 */
test.describe.configure({ timeout: 300_000 });

const BUDGET = { max_activations: 60, llm_calls: 2000, usd: 100, wall_seconds: 600 };
const FIXTURE_PORT = process.env.AGORA_DEV_FIXTURE_PORT ?? "8631";
// §12.3 note: the parse-time non-default-port exemption admits ONLY the literal
// hostname `localhost` (fixtures can't bind privileged ports); a numeric
// loopback like 127.0.0.1 is rejected at parse (non_default_port) before the
// resolve-time loopback admission. The fixture binds 127.0.0.1; `localhost`
// resolves to it. (T-SSRF pins this contract.)
const FIXTURE_URL = `http://localhost:${FIXTURE_PORT}/dev-evidence.html`;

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
  return await page.evaluate(async (t) => {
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
        topic: "P6 check 4 citation e2e",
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
}

async function frameRoom(page: Page, roomId: string): Promise<void> {
  const f = await page.evaluate(async (id) => {
    const r = await fetch(`/api/rooms/${id}/frame`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ frame: { objective: "P6 check 4 citation e2e." } }),
    });
    return r.status;
  }, roomId);
  expect(f, "framing must be accepted").toBe(201);
}

/** Operator injects the dev fixture; resolve when the worker's REAL pipeline
 * persists it (the completion event carries source_version_id + grant_id). */
async function injectFixture(page: Page, roomId: string): Promise<{ sourceVersionId: string; grantId: string }> {
  const job = await page.evaluate(async ({ id, url }) => {
    const r = await fetch(`/api/rooms/${id}/commands/inject-evidence`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ source: url }),
    });
    return { status: r.status, body: (await r.json().catch(() => ({}))) as Record<string, unknown> };
  }, { id: roomId, url: FIXTURE_URL });
  expect(job.status, `inject-evidence must be 202: ${JSON.stringify(job.body)}`).toBe(202);
  // Poll the room event stream for the worker's completion event. Capture
  // the value via closure — `expect.poll(...)` resolves to the matcher, not
  // the polled value.
  let ev: { sourceVersionId: string; grantId: string } | null = null;
  await expect
    .poll(
      async () => {
        ev = await page.evaluate(async (id) => {
          const r = await fetch(`/api/rooms/${id}/events?limit=500`);
          if (!r.ok) return null;
          const body = (await r.json()) as {
            events: { event_type: string; payload: Record<string, unknown> }[];
          };
          const e = body.events.find(
            (x) => x.event_type === "operator.evidence_injected" && x.payload.source_version_id,
          );
          return e
            ? { sourceVersionId: e.payload.source_version_id as string, grantId: e.payload.grant_id as string }
            : null;
        }, roomId);
        return ev !== null;
      },
      { timeout: 90_000, message: "worker must persist the injected fixture (real fetch pipeline)" },
    )
    .toBeTruthy();
  expect(ev).not.toBeNull();
  if (ev === null) throw new Error("poll resolved true but ev is null");
  return ev;
}

async function startRun(page: Page, roomId: string): Promise<string> {
  return await page.evaluate(async ({ id, budget }) => {
    const r = await fetch(`/api/rooms/${id}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({ budget, auto_phase_exit: true }),
    });
    if (r.status !== 202) throw new Error(`run start ${r.status}: ${(await r.json())?.code ?? ""}`);
    return (await r.json() as { run_id: string }).run_id;
  }, { id: roomId, budget: BUDGET });
}

test("open a citation → exact stored passage + verification mode", async ({ page }) => {
  await boot(page);
  const roomId = await createRoom(page, `e2e-t47-${Date.now()}`);
  await frameRoom(page, roomId);
  const inj = await injectFixture(page, roomId);
  expect(inj.sourceVersionId).toBeTruthy();
  expect(inj.grantId).toBeTruthy();
  await startRun(page, roomId);

  // The run walks to DONE (the fake cites during INDEPENDENT/FOLLOWUP).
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

  await page.goto(`/rooms/${roomId}`);
  await expect(page.getByTestId("forum")).toBeVisible({ timeout: 30_000 });

  // The fake's cited post lives in its own thread: open it.
  const threadBtn = page
    .locator("[data-testid^='thread-title-']")
    .filter({ hasText: "Dev evidence finding" })
    .first();
  await expect(threadBtn).toBeVisible({ timeout: 30_000 });
  await threadBtn.click();

  // The post's citation line renders.
  const citLine = page.locator("[data-testid^='citation-']").first();
  await expect(citLine).toBeVisible({ timeout: 30_000 });
  const citTestId = (await citLine.getAttribute("data-testid")) as string;

  // Open the passage panel: DOM text vs API text must be IDENTICAL (the
  // exact stored passage, §1.2 check 4) and the recorded mode is shown.
  const opened = await page.evaluate(async (citationTestId) => {
    // line = `citation-<id>`; open button = `citation-open-<id>`.
    const citId = citationTestId.slice("citation-".length);
    const btn = document.querySelector(`[data-testid="citation-open-${citId}"]`);
    if (!btn) return { error: "open button missing", domText: "" };
    (btn as HTMLButtonElement).click();
    await new Promise((r) => setTimeout(r, 1_500)); // panel fetch + render
    const li = document.querySelector(`[data-testid="${citationTestId}"]`);
    const textEl = li?.querySelector("[data-testid^='passage-text-']") as HTMLElement | null;
    if (!textEl) return { error: "no passage panel", domText: "" };
    const passageId = textEl.getAttribute("data-testid")?.replace("passage-text-", "");
    if (!passageId) return { error: "no passage id", domText: "" };
    const domText = textEl.textContent ?? "";
    const api = await fetch(`/api/passages/${passageId}`);
    if (!api.ok) return { error: `passage api ${api.status}`, passageId, domText };
    const body = (await api.json()) as { text: string };
    const modeEl = document.querySelector(`[data-testid="passage-verification-mode-${passageId}"]`);
    return {
      passageId,
      domText,
      apiText: body.text,
      identical: domText === body.text,
      mode: modeEl?.textContent ?? null,
    };
  }, citTestId);
  expect(opened.error, opened.error ?? "").toBeUndefined();
  expect(opened.passageId).toBeTruthy();
  // Exact stored passage: the panel text is byte-identical to the API row.
  expect(opened.identical).toBe(true);
  expect(opened.domText.length).toBeGreaterThan(50);
  // The quoted run came from the injected fixture document.
  expect(opened.domText).toContain("fixture document");
  // §13.1 recorded verification mode: verbatim substring → exact_match.
  expect(opened.mode).toBe("exact_match");

  // The citation badge on the line agrees (the T5.6 status surface).
  await expect(citLine).toHaveAttribute("data-status", "verified");
});
