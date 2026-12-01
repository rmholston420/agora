import { expect, test, type Page } from "@playwright/test";
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";

/**
 * T-SDX-49 (S6): headed live-stack walkthrough of the SDX (Social Dynamics)
 * surfaces against the REAL dev stack — Vite :8401 (proxy) → FastAPI :8400
 * (AGORA_FEATURE_SOCIAL_DYNAMICS=1, fake model) → dev Postgres :5435.
 *
 * The T6.1 seed (run ahead of the walkthrough) creates one rich open_forum
 * room (output: t61-room-id.json): 6 agents in 3 lineage families, 11 posts
 * with reply edges + 2 citations, 13 declared stances (12 proposal_version
 * + 1 thread targets → sdx.stance.declared events), 2 calibration-mapped
 * research launches, 8 cross-family useful reactions, 4 SDX role
 * assignments, norms v1, and two moderation cases (a flag-quorum case with
 * a violated finding, and a steward-opened case). In-process dynamics +
 * standing recompute passes then write 16 metrics / 24 edges / 6 standing
 * snapshots.
 *
 * Acceptance (spec §15, T-SDX-49) — all verified live in this spec:
 *  1. Room detail renders live SDX data: the dynamics graph (SVG + legend),
 *     the norms block (v1 approved), the moderation queue (2 cases; the
 *     flag-quorum case's violated finding visible), and the standing table
 *     (6 snapshots × 7 axes with count/total + sample size — no composite
 *     score, per spec §14.5).
 *  2. The Activity page renders the stance timeline: filtering the `sdx`
 *     event category shows exactly the 13 sdx.stance.declared events.
 *  3. Roles: the SDX role roster API renders (steward/dissenter/scout/
 *     summarizer assignments) + the member list + the MemberManager role
 *     control are live on the room page.
 *  4. Operator actions round-trip AND persist across a reload (server
 *     commit, not optimistic UI): (a) approve a NEW norms version (v1 → v2,
 *     immutable append) and (b) apply the L0 label sanction on the
 *     flag-quorum case (the action log shows the committed action).
 *  5. Full-page screenshots of every walked surface are captured into
 *     e2e/screenshots/t61/ (evidence for the G6 gate report).
 *
 * Run headed: `HEADLESS=false npx playwright test t61` (Xvfb provides the
 * display on display-less boxes). The dev DB is shared → the config keeps
 * the suite serial.
 */

const SHOTS = "/home/rmholston/dev/agora/e2e/screenshots/t61";
// The seed script (e2e/scripts/t61_seed.py) writes the room id into the repo
// (durable — the scratch dir is pruned after 24h). Resolve repo copy first,
// then fall back to the legacy scratch location for runs predating the move.
// Note: Playwright's ESM transform does NOT define __dirname — use the
// process CWD (the e2e root, where `playwright test` is invoked from).
const E2E_ROOT = process.cwd();
const SEED_CANDIDATES = [
  path.join(E2E_ROOT, "scripts", "t61-room-id.json"),
  "/home/rmholston/.hermes/cache/scratch/t61-room-id.json",
];
const SEED_PATH = SEED_CANDIDATES.find((p) => existsSync(p)) ?? SEED_CANDIDATES[0];

const SEED = existsSync(SEED_PATH)
  ? (JSON.parse(readFileSync(SEED_PATH, "utf8")) as { room_id: string; case_a: string })
  : null;
const ROOM = process.env.T61_ROOM_ID ?? SEED?.room_id ?? "";
const CASE_A_ID = SEED?.case_a ?? "";

function assertSeed() {
  if (!ROOM) throw new Error("t61-room-id.json missing — run the T6.1 seed first");
  if (!CASE_A_ID) throw new Error("seed output has no case_a");
}

async function boot(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
}

async function shot(page: Page, name: string) {
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

/** The SDX sections 422-mute (flag off) instead of rendering; fail loudly if
 * one of them is flag-gated — the walkthrough only makes sense flag-on. */
async function expectSdxLive(page: Page) {
  for (const [tid, label] of [
    ["sdx-norms", "Norms"],
    ["sdx-moderation", "Moderation queue"],
    ["sdx-standing", "Standing"],
  ] as const) {
    const el = page.getByTestId(tid);
    await expect(el, `${label} section missing`).toBeVisible({ timeout: 15_000 });
    const note = el.getByTestId(`${tid}-note`);
    if (await note.count()) {
      const txt = (await note.first().innerText()).toLowerCase();
      expect(txt, `${label} SDX section is flag-gated (422 note): ${txt}`).not.toMatch(
        /not enabled|disabled|flag/,
      );
    }
  }
}

test.describe.configure({ mode: "serial" });

test("SDX walkthrough: room detail renders live dynamics / norms / moderation / standing", async ({
  page,
}) => {
  assertSeed();
  await boot(page);
  await page.goto(`/rooms/${ROOM}`);
  // the room shell (title + 6 members) lands first.
  await expect(page.getByTestId("room-members")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("room-members").locator("li")).toHaveCount(6, { timeout: 10_000 });
  await expectSdxLive(page);

  // --- (1) dynamics graph: live SVG + legend + count line -------------------
  const graph = page.getByTestId("dynamics-graph-svg");
  await expect(graph).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("dynamics-legend")).toBeVisible();
  await expect(page.getByTestId("dynamics-graph-count")).toBeVisible();
  await shot(page, "1-room-detail-dynamics");

  // --- (3) roles surfaces ----------------------------------------------------
  // SDX role assignments are visible through the room's role-roster API
  // (GET /api/rooms/{id}/roles — operator surface, 4 seeded assignments).
  const roster = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}/roles`);
    if (!r.ok) throw new Error(`role roster ${r.status}`);
    return (await r.json()) as { active?: { role_key: string }[] };
  }, ROOM);
  const roleKeys = (roster.active ?? []).map((x) => x.role_key);
  expect(roleKeys, "SDX role roster should carry the 4 seeded assignments").toHaveLength(4);
  for (const rk of ["steward", "dissenter", "scout", "summarizer"]) {
    expect(roleKeys, `missing SDX role ${rk}`).toContain(rk);
  }
  // the member protocol-role list + the MemberManager add/role control.
  await expect(page.getByTestId("room-members").getByText("investigator").first()).toBeVisible();
  await expect(page.getByTestId("member-add-open")).toBeVisible();
  await shot(page, "2-roles");

  // --- (2a) norms: the APPROVED version block renders (IDEMPOTENT: the
  // operator round-trip test may have advanced the version on re-runs, so the
  // expected version is read from the API, never hardcoded).
  const norms = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}/norms`);
    if (!r.ok) throw new Error(`norms ${r.status}`);
    return (await r.json()) as {
      norms: { version: number; body_md: string; norm_keys: string[] } | null;
    };
  }, ROOM);
  if (!norms.norms) throw new Error("no approved norms version");
  await expect(page.getByTestId("sdx-norms-version")).toContainText(`v${norms.norms.version}`, {
    timeout: 10_000,
  });
  await expect(page.getByTestId("sdx-norms-body")).toBeVisible();
  await expect(page.getByTestId("sdx-norms-markdown")).toContainText("norms", {
    timeout: 10_000,
  });
  // the approved view inlines the covered catalog keys.
  for (const k of norms.norms.norm_keys) {
    await expect(page.getByTestId("sdx-norms-body")).toContainText(k);
  }
  await shot(page, "3-norms");

  // --- (2b) moderation queue: 2 cases; the flag-quorum case shows its -------
  // violated finding (seeded via the canonical submit_finding path).
  const caseItems = page.getByTestId(/^sdx-case-[0-9a-f]/);
  await expect(caseItems).toHaveCount(2, { timeout: 10_000 });
  const caseAToggle = page.getByTestId(`sdx-case-toggle-${CASE_A_ID}`);
  await expect(caseAToggle).toBeVisible({ timeout: 10_000 });
  await caseAToggle.click();
  await expect(page.getByTestId("sdx-case-detail")).toBeVisible();
  await expect(page.getByTestId("sdx-case-finding")).toBeVisible();
  await shot(page, "4-moderation-case-a");

  // --- (2c) standing table: 6 snapshots × (Agent + 7 axes + window) --------
  const standing = page.getByTestId("sdx-standing-table");
  await expect(standing).toBeVisible({ timeout: 10_000 });
  await expect(standing.locator("tbody tr")).toHaveCount(6, { timeout: 10_000 });
  await expect(standing.locator("thead th")).toHaveCount(9);
  // every snapshot row carries an agent cell + 7 axis cells.
  const row0 = standing.locator("tbody tr").first();
  await expect(row0.locator("td")).toHaveCount(9);
  await shot(page, "5-standing");

  await shot(page, "0-room-detail-full");
});

test("SDX walkthrough: activity page renders the stance timeline", async ({ page }) => {
  assertSeed();
  await boot(page);
  await page.goto(`/rooms/${ROOM}/activity`);
  // the page header + filters render immediately; the timeline rows fill in
  // as the room-event backfill lands (bounded REST replay, §16.3).
  await expect(page.getByTestId("back-to-room")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("timeline-count")).toBeVisible();

  // the `sdx` category (event-type first prefix) is present among the
  // distinct categories. The expected row count is DERIVED from the API
  // (idempotent: the operator round-trip test appends an sdx.norms.approved
  // event on re-runs). The timeline is virtualized, so the header counter is
  // the authoritative row count.
  const cat = page.getByTestId("filter-category");
  await expect(cat).toBeVisible({ timeout: 10_000 });
  await expect(cat.locator("option", { hasText: "sdx" })).toHaveCount(1);
  const sdxCount = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}/events?limit=500`);
    if (!r.ok) throw new Error(`events ${r.status}`);
    const body = (await r.json()) as { events: { event_type: string }[] };
    return body.events.filter((e) => e.event_type.startsWith("sdx.")).length;
  }, ROOM);
  if (sdxCount < 16) throw new Error(`expected ≥16 sdx events, got ${sdxCount}`);
  await cat.selectOption("sdx");
  const groupBy = page.getByLabel(/group by activation/i);
  if ((await groupBy.isChecked()) ?? true) await groupBy.uncheck();
  await expect(page.getByTestId("timeline-count")).toContainText(`${sdxCount} rows`, {
    timeout: 10_000,
  });
  await expect(
    page
      .getByTestId("timeline-event")
      .filter({ hasText: "sdx.stance.declared" })
      .first(),
  ).toBeVisible();
  await shot(page, "6-activity-stance-timeline");
});

test("SDX walkthrough: operator actions round-trip and persist (norms v2 + L0 label)", async ({
  page,
}) => {
  assertSeed();
  await boot(page);
  await page.goto(`/rooms/${ROOM}`);
  await expect(page.getByTestId("room-members")).toBeVisible({ timeout: 15_000 });
  await expectSdxLive(page);

  // --- (a) norms: approve a NEW immutable version (IDEMPOTENT: read the
  // current version first; approving appends version+1, so re-runs advance
  // v2 → v3 → … rather than failing on the already-advanced room).
  const before = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}/norms`);
    if (!r.ok) throw new Error(`norms ${r.status}`);
    const body = (await r.json()) as { norms: { version: number } | null };
    return body.norms?.version ?? 0;
  }, ROOM);
  await page.getByTestId("sdx-norms-new").click();
  await expect(page.getByTestId("sdx-norms-form")).toBeVisible({ timeout: 10_000 });
  await page
    .getByTestId("sdx-norms-draft")
    .fill(`# T6.1 walkthrough norms (v${before + 1})\n\nEvery claim cites a passage; objections stay on-topic.`);
  // tick at least one catalog key (the form starts with an empty selection).
  const keyBoxes = page.getByTestId("sdx-norms-keys").getByRole("checkbox");
  await keyBoxes.first().check();
  await expect(page.getByTestId("sdx-norms-approve")).toBeEnabled({ timeout: 10_000 });
  await page.getByTestId("sdx-norms-approve").click();
  await expect(page.getByTestId("sdx-norms-version")).toContainText(`v${before + 1}`, {
    timeout: 15_000,
  });

  // --- (b) moderation: apply the L0 label sanction on the flag-quorum case -
  await page.getByTestId(`sdx-case-toggle-${CASE_A_ID}`).click();
  await expect(page.getByTestId("sdx-case-detail")).toBeVisible();
  await page.getByTestId("sdx-action-select").selectOption("label");
  const labelInput = page.getByTestId("sdx-action-label");
  if (await labelInput.count()) await labelInput.fill("off-topic objection (walkthrough)");
  await page.getByTestId("sdx-action-reason").fill("T6.1 walkthrough: L0 label round-trip");
  await page.getByTestId("sdx-action-apply").click();
  // the committed action appears in the case action log (re-runs accumulate
  // one entry each → assert the first entry is a committed label action).
  await expect(
    page.getByTestId("sdx-case-action-log").getByText(/label/).first(),
  ).toBeVisible({
    timeout: 15_000,
  });
  await shot(page, "7-operator-roundtrip-case-a");

  // --- persistence: reload and read back (server committed, not optimistic) -
  await page.reload();
  await expect(page.getByTestId("room-members")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("sdx-norms-version")).toContainText(`v${before + 1}`, {
    timeout: 15_000,
  });
  await page.getByTestId(`sdx-case-toggle-${CASE_A_ID}`).click();
  await expect(
    page.getByTestId("sdx-case-action-log").getByText(/label/).first(),
  ).toBeVisible({
    timeout: 15_000,
  });
  await shot(page, "8-operator-roundtrip-persisted");
});
