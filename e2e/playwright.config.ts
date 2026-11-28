import { defineConfig } from "@playwright/test";

/**
 * Fake-only browser suite (spec §20.4 `make e2e`, §21.1 E2E row).
 *
 * The browser exercises the REAL dev stack exactly as an operator would:
 * Vite on 127.0.0.1:8401 (proxying /api) against the FastAPI backend on
 * 127.0.0.1:8400, which in dev uses the deterministic fake model
 * (AGORA_MODEL_FAKE=true) and loopback auto-login — no live model or
 * network endpoint is ever contacted. The test process does NOT start or
 * stop the stack: `scripts/dev-up.sh` owns it, matching the spec's "the dev
 * stack up" precondition for every frontend acceptance.
 */
const FRONTEND = process.env.AGORA_E2E_FRONTEND ?? "http://127.0.0.1:8401";

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false, // the dev DB is shared; keep operator flows serial
  workers: 1,
  reporter: [["list"]],
  // Before the run: snapshot pre-existing visible room IDs so the teardown
  // can archive exactly the rooms the run created (ID-based; no title
  // heuristics). After the run: archive that delta in the shared dev DB
  // (§3.3 archive state). Both non-fatal.
  globalSetup: "./global-setup.ts",
  globalTeardown: "./global-teardown.ts",
  use: {
    baseURL: FRONTEND,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
