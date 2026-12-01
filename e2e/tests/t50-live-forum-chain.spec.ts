import { execSync } from "node:child_process";
import { expect, test } from "@playwright/test";

/**
 * SOC-12 live E2E — the full FORUM OPERATOR CHAIN through the real GUI
 * (Vite :8401 → FastAPI :8400 LIVE → dev Postgres :5435), with an ACTIVE
 * bounded forum session in the live open_forum room (01a21cda…).
 *
 * This is the end-to-end proof that the 12 wired operator actions reach the
 * server and mutate real state:
 *   createProposal → submitProposal (DRAFT→DISCUSSION) → openBallot →
 *   castBallot ×3 (each acting member, rationale-bound) → closeBallot
 *   (unanimous approve → RECOMMENDED; the ballot's voter list — my new
 *   BallotTallyView.votes — renders per-voter rows) → the RECOMMENDED
 *   proposal appears in the Research panel → createChallenge.
 *
 * All chain steps are synchronous service mutations — no model calls, no
 * :8090 — so the chain is deterministic live. The room state is intentionally
 * mutated (dev DB is disposable); a unique title suffix per run keeps the
 * evidence attributable.
 */

const LIVE_ROOM = "01a21cda-9294-7465-86b0-fbb37b296df8";
// A unique suffix PER TEST (the dev room is shared across the suite — the
// previous test's proposal must not match this test's title filter).
const runSuffix = () => `live-e2e-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;

async function openConsole(page: import("@playwright/test").Page) {
  await page.goto("/");
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  await page.goto(`/rooms/${LIVE_ROOM}`);
  await expect(page.getByTestId("forum-console")).toBeVisible({ timeout: 20_000 });
  // The live room is SHARED with the running fake-model dev worker, whose
  // budget/phase-exit passes can pause it (this spec runs 12th of 16 —
  // minutes after the worker last touched the room), and a UI status read
  // can lag a fresh server mutation. Establish the prerequisite against the
  // AUTHORITATIVE source (the loopback API the GUI itself polls) instead of
  // the rendered text: poll GET /api/rooms/{id}, and while it reads paused
  // issue the operator resume command through the same session the GUI
  // uses. The chain steps are synchronous service mutations (no model
  // calls), so the room only needs to be running while the chain executes.
  const apiStatus = () =>
    page.evaluate(async (roomId: string) => {
      const r = await fetch(`/api/rooms/${roomId}`);
      return ((await r.json()) as { status?: string }).status ?? "";
    }, LIVE_ROOM);
  const resumeOnce = () =>
    page.evaluate(async (roomId: string) => {
      const r = await fetch(`/api/rooms/${roomId}/commands/resume`, {
        method: "POST",
        headers: { "Idempotency-Key": `e2e-resume-${Date.now()}` },
      });
      const body = (await r.json()) as Record<string, unknown>;
      return { status: r.status, body };
    }, LIVE_ROOM);
  // Defensive: a system-level global kill (t45's "global kill" test, §15.5)
  // pauses EVERY active room — including this shared live room — and its
  // trailing clear-hold releases the scheduling hold but does NOT re-resume
  // the paused rooms (an operator must). Clear any hold so a resume below is
  // not fenced by `kill_in_progress` (apply_forum_resume raises on a hold).
  await page.evaluate(async () => {
    await fetch("/api/global/clear-hold", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
      body: "{}",
    });
  }).catch(() => {});
  let lastResume = "";
  for (let attempt = 0; attempt < 16; attempt++) {
    const status = await apiStatus();
    if (status === "running") break;
    if (status === "paused") {
      lastResume = JSON.stringify(await resumeOnce());
    }
    // Terminal / unexpected states (stopped, archived, stepping) do not
    // recover from a resume; bail fast with the state in the error.
    if (status !== "running" && status !== "paused") {
      throw new Error(`live room in unexpected state: ${status || "(none)"}`);
    }
    await page.waitForTimeout(1500);
  }
  if ((await apiStatus()) !== "running") {
    throw new Error(`live room did not reach running (last resume: ${lastResume})`);
  }
  // The raw room API is authoritative, but the UI's status panel is a React
  // Query cache (`api.forumSummary`) that can still hold a stale `paused`
  // value fetched before the resume (no invalidation event lands in-window).
  // Force a fresh server read by reloading, then assert on the rendered state.
  await page.reload();
  await expect(page.getByTestId("booting")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByTestId("forum-console")).toBeVisible({ timeout: 20_000 });
  // The session must be ACTIVE for this chain (a prerequisite, asserted).
  await expect(page.getByTestId("status-value")).toHaveText("running", { timeout: 15_000 });
}

test("full operator chain: proposal → ballot → 3 votes → close → RECOMMENDED → challenge", async ({ page }) => {
  test.setTimeout(180_000); // the live chain is long; the cancel test keeps the default
  const RUN_SUFFIX = runSuffix();

  await openConsole(page);
  const title = `Live E2E operator chain ${RUN_SUFFIX}`;

  // --- 1. createProposal (GUI form → POST /proposals) ------------------------
  await page.getByTestId("action-create-proposal").click();
  await expect(page.getByTestId("proposal-create-form")).toBeVisible();
  await page.getByTestId("create-title").fill(title);
  await page.getByTestId("create-question").fill("Does the live operator GUI chain hold end to end?");
  await page.getByTestId("create-motivation").fill(`GUI live E2E ${RUN_SUFFIX}`);
  await page.getByTestId("create-expected").fill("proposal recommended by live ballot");
  await page.getByTestId("create-scope").fill("single live proposal");
  await page.getByTestId("create-method").fill("playwright");
  await page.getByTestId("create-outcome").fill("recommended state");
  await page.getByTestId("action-do-create-proposal").click();

  // The created proposal lists in DRAFT state. The list API returns summary
  // rows (author/version/state, newest-first) — the title lives only in the
  // detail, so locate the new item by position (it is the newest row).
  // The list is newest-first (created_at desc) → the new proposal is row 0.
  const newItem = page.getByTestId("proposal-list").getByRole("button").first();
  await expect(newItem).toBeVisible({ timeout: 15_000 });
  await newItem.click();
  const card = page.getByTestId(/proposal-card-/);
  await expect(card).toBeVisible({ timeout: 15_000 });
  await expect(card).toHaveAttribute("data-state", "draft");

  // --- 2. submitProposal (DRAFT → DISCUSSION) --------------------------------
  // The card shows the shared member select (acting member defaults to the
  // author, which is a legitimate owner for submit).
  await card.getByTestId("action-submit").click();
  await expect(card).toHaveAttribute("data-state", "discussion", { timeout: 15_000 });

  // --- 3. openBallot ----------------------------------------------------------
  await card.getByTestId("action-open-ballot").click();
  await expect(card.getByTestId("ballot-tally")).toBeVisible({ timeout: 15_000 });

  // --- 4. castBallot ×3: each member approves (rationale-bound) ---------------
  const memberIds = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}`);
    const room = (await r.json()) as { members: { agent_id: string }[] };
    return room.members.map((m) => m.agent_id);
  }, LIVE_ROOM);
  expect(memberIds.length).toBeGreaterThanOrEqual(3);

  const ballotActions = card.getByTestId("ballot-actions");
  for (const mid of memberIds.slice(0, 3)) {
    await ballotActions.getByTestId("member-select").selectOption(mid);
    await ballotActions.getByTestId("vote-rationale").fill(`live e2e approve ${RUN_SUFFIX}`);
    await ballotActions.getByTestId("action-cast-vote").click();
    // The voter list (my new backend BallotTallyView.votes) gains a row for
    // this agent — the per-voter panel, rendered from ballot.votes[].
    await expect(card.getByTestId(`ballot-vote-${mid}`)).toBeVisible({ timeout: 15_000 });
  }
  // Tally reflects 3 approvals.
  await expect(card.getByTestId("tally-approve")).toContainText("approve 3");

  // --- 5a. closeBallot EARLY is honestly denied (§10.3: the operator may not
  // prematurely declare victory — the deadline is authoritative).
  await card.getByTestId("action-close-ballot").click();
  await expect(card.getByTestId("ballot-error")).toContainText("early closure is denied", { timeout: 15_000 });

  // --- 5b. Test setup: advance the deadline (disposable dev DB), then the
  // GUI's close performs the real at-deadline closure → RECOMMENDED.
  const ballotId = (await card.getByTestId("ballot-tally").getAttribute("data-ballot")) ?? "";
  expect(ballotId, "ballot id from the tally panel").not.toBe("");
  execSync(
    `podman exec agora-postgres psql -U agora -d agora -c "update agora.ballots set closes_at = now() - interval '1 second' where id='${ballotId}';"`,
  );
  await card.getByTestId("action-close-ballot").click();
  await expect(card).toHaveAttribute("data-state", "recommended", { timeout: 15_000 });
  // Closure moves the ballot to last_completed_ballot_id and nulls
  // active_ballot_id, so the live tally panel unmounts — the card shows the
  // terminal RECOMMENDED state without the live voting affordances.
  await expect(card.getByTestId("ballot-tally")).toHaveCount(0);

  // --- 6. RECOMMENDED proposal feeds the Research panel → createChallenge ----
  // The GUI's recommended dropdown labels options by shortened id (the list
  // API carries no titles) — so assert the panel left its empty state (a
  // recommended proposal now exists) and pick the first listed option.
  const research = page.getByTestId("research-panel");
  await expect(research).toBeVisible();
  await expect(research.getByTestId("challenge-no-recommended")).toHaveCount(0, { timeout: 15_000 });
  // Native <select> options are reported hidden (closed select) — select by
  // index. Option 0 is the empty "—" placeholder, so index 1 is the first
  // real recommended proposal.
  const select = research.getByTestId("challenge-proposal");
  const optionCount = await select.getByRole("option").count();
  expect(optionCount, "at least one recommended proposal option").toBeGreaterThanOrEqual(2);
  await select.selectOption({ index: 1 });
  // The button is disabled until a brief is supplied (min 1 char) and all
  // three launch roles are assigned (the GUI pre-assigns them per handle).
  await research.getByTestId("challenge-brief").fill(`live e2e research brief ${RUN_SUFFIX}`);
  const challengeBtn = research.getByTestId("action-create-challenge");
  await expect(challengeBtn).toBeEnabled({ timeout: 10_000 });
  await challengeBtn.click();
  // A challenge draft was registered: the authorization card appears (the
  // confirm/launch/revoke surface is wired off its authorization id).
  await expect(research.getByTestId("authorization-card")).toBeVisible({ timeout: 15_000 });
});

test("ballot cancel path: a fresh proposal's ballot can be cancelled with rationale", async ({ page }) => {
  const RUN_SUFFIX = runSuffix();

  await openConsole(page);
  const title = `Live E2E cancel ballot ${RUN_SUFFIX}`;

  await page.getByTestId("action-create-proposal").click();
  await expect(page.getByTestId("proposal-create-form")).toBeVisible();
  await page.getByTestId("create-title").fill(title);
  await page.getByTestId("create-question").fill("Does the live cancel-ballot GUI path hold?");
  await page.getByTestId("create-motivation").fill(`cancel path ${RUN_SUFFIX}`);
  await page.getByTestId("create-expected").fill("ballot cancelled");
  await page.getByTestId("create-scope").fill("single proposal");
  await page.getByTestId("create-method").fill("playwright");
  await page.getByTestId("create-outcome").fill("cancelled ballot");
  await page.getByTestId("action-do-create-proposal").click();

  const newItem2 = page.getByTestId("proposal-list").getByRole("button").first();
  await expect(newItem2).toBeVisible({ timeout: 15_000 });
  await newItem2.click();
  const card = page.getByTestId(/proposal-card-/);
  await expect(card).toBeVisible({ timeout: 15_000 });

  await card.getByTestId("action-submit").click();
  await expect(card).toHaveAttribute("data-state", "discussion", { timeout: 15_000 });
  await card.getByTestId("action-open-ballot").click();
  await expect(card.getByTestId("ballot-tally")).toBeVisible({ timeout: 15_000 });

  // One vote cast, then cancel the ballot for everyone (rationale-bound).
  const memberId = await page.evaluate(async (roomId: string) => {
    const r = await fetch(`/api/rooms/${roomId}`);
    const room = (await r.json()) as { members: { agent_id: string }[] };
    return room.members[0].agent_id;
  }, LIVE_ROOM);
  const ballotActions = card.getByTestId("ballot-actions");
  await ballotActions.getByTestId("member-select").selectOption(memberId);
  await ballotActions.getByTestId("vote-rationale").fill(`live e2e pre-cancel vote ${RUN_SUFFIX}`);
  await ballotActions.getByTestId("action-cast-vote").click();
  await expect(card.getByTestId(`ballot-vote-${memberId}`)).toBeVisible({ timeout: 15_000 });

  await card.getByTestId("cancel-ballot-rationale").fill(`live e2e cancel ${RUN_SUFFIX}`);
  await card.getByTestId("action-cancel-ballot").click();
  // Cancelled ballot: the card no longer shows the live ballot tally.
  await expect(card.getByTestId("ballot-tally")).toHaveCount(0, { timeout: 15_000 });
});
