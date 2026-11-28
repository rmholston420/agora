import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const execFileAsync = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
const SNAPSHOT_PATH = join(here, ".e2e-pre-run-rooms.json");

/**
 * Global teardown: after the whole run, archive the fixture rooms the
 * suite left in the SHARED dev DB.
 *
 * ID-based, not title-based: global-setup snapshots the visible room
 * IDs BEFORE the run; the teardown archives every visible room that was
 * NOT in the snapshot — i.e. exactly the rooms the run created. No
 * title heuristics, so new fixture title patterns are handled
 * automatically and a human room created between setup and teardown
 * (by the operator, or a seed) is never caught.
 *
 * Why archive and not delete: rooms sit in a cyclic RESTRICT FK web
 * (rooms↔runs, activations↔rooms, ballots↔proposals, posts→threads,
 * effect_receipts→events), so a delete is a 54-table cascade — not worth
 * it for test residue. The product's own §3.3 archive state
 * (`archived_at` + `renewal_hold_reason='archived'`) is reversible, and
 * `GET /api/rooms` hides archived rooms by default, which is exactly the
 * visible cleanup the operator wants.
 *
 * NEVER fails the suite: if the DB is unreachable (stack down, running
 * against a non-podman deployment) the teardown just warns. Override the
 * psql transport with AGORA_E2E_PG or disable entirely with
 * AGORA_E2E_ARCHIVE=0.
 */
export default async function globalTeardown(): Promise<void> {
  if (process.env.AGORA_E2E_ARCHIVE === "0") return;
  const pg = process.env.AGORA_E2E_PG ?? "podman exec agora-postgres psql -U agora -d agora -tA";
  const [cmd, ...args] = pg.split(/\s+/);

  let preRun: string[] = [];
  if (existsSync(SNAPSHOT_PATH)) {
    try {
      preRun = JSON.parse(readFileSync(SNAPSHOT_PATH, "utf8")) as string[];
    } catch {
      preRun = [];
    }
  }

  try {
    // Query the currently visible rooms, diff against the pre-run
    // snapshot, archive exactly the delta.
    const { stdout } = await execFileAsync(
      cmd,
      [...args, "-c", "SELECT id::text FROM agora.rooms WHERE archived_at IS NULL;"],
      { timeout: 30_000 },
    );
    const nowVisible = new Set(
      stdout
        .trim()
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
    );
    const created = [...nowVisible].filter((id) => !preRun.includes(id));
    if (created.length === 0) {
      console.log(`[e2e teardown] no fixture rooms to archive (${nowVisible.size} visible, all pre-existing)`);
      return;
    }
    // IN-list is safe: IDs come straight back from the same table.
    const idList = created.map((id) => `'${id}'`).join(",");
    const { stdout: archived } = await execFileAsync(
      cmd,
      [
        ...args,
        "-c",
        [
          "UPDATE agora.rooms SET archived_at = now(), renewal_hold_reason = 'archived'",
          `WHERE id::text IN (${idList});`,
          "SELECT count(*) FROM agora.rooms WHERE archived_at IS NULL;",
        ].join("\n"),
      ],
      { timeout: 30_000 },
    );
    const visible = archived.trim().split("\n").pop();
    console.log(
      `[e2e teardown] archived ${created.length} fixture room(s); visible rooms: ${visible ?? "?"}`,
    );
  } catch (err) {
    console.warn(
      `[e2e teardown] could not archive fixture rooms (continuing): ${
        err instanceof Error ? err.message : String(err)
      }`,
    );
  }
}
