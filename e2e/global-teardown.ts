import { execFile } from "node:child_process";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

/**
 * Global teardown: after the whole run, archive the fixture rooms the suite
 * left in the SHARED dev DB.
 *
 * Why archive and not delete: rooms sit in a cyclic RESTRICT FK web
 * (rooms↔runs, activations↔rooms, ballots↔proposals, posts→threads,
 * effect_receipts→events), so a delete is a 54-table cascade — not worth
 * it for test residue. The product's own §3.3 archive state
 * (`archived_at` + `renewal_hold_reason='archived'`) is reversible, and
 * `GET /api/rooms` hides archived rooms by default, which is exactly the
 * visible cleanup the operator wants.
 *
 * The regex matches only machine-generated fixture titles (e2e-*, tNN*,
 * pNN*, forumN*, room-<hex>, …) — human rooms ("ADR-0066 live forum",
 * "dev-research-room") never match, so no exclusion list is needed.
 *
 * NEVER fails the suite: if the DB is unreachable (stack down, running
 * against a non-podman deployment) the teardown just warns. Override the
 * psql transport with AGORA_E2E_PG or disable entirely with
 * AGORA_E2E_ARCHIVE=0.
 */
const ARCHIVE_SQL = [
  "UPDATE agora.rooms SET archived_at = now(), renewal_hold_reason = 'archived'",
  "WHERE title ~ '^(e2e-|t[0-9]|p[0-9]|forum|soc|vis-|fx-|idem-|cf-|room-|child investigation|rollback|outbox|lib-|eval|11[abf]-|t-seq|t-epoch|t-idem)'",
  "AND archived_at IS NULL;",
  "SELECT count(*) FROM agora.rooms WHERE archived_at IS NULL;",
].join("\n  ");

export default async function globalTeardown(): Promise<void> {
  if (process.env.AGORA_E2E_ARCHIVE === "0") return;
  const pg = process.env.AGORA_E2E_PG ?? "podman exec agora-postgres psql -U agora -d agora -tA";
  const [cmd, ...args] = pg.split(/\s+/);
  try {
    const { stdout } = await execFileAsync(cmd, [...args, "-c", ARCHIVE_SQL], { timeout: 30_000 });
    const visible = stdout
      .trim()
      .split("\n")
      .pop();
    console.log(`[e2e teardown] fixture rooms archived; visible rooms: ${visible ?? "?"}`);
  } catch (err) {
    console.warn(
      `[e2e teardown] could not archive fixture rooms (continuing): ${
        err instanceof Error ? err.message : String(err)
      }`,
    );
  }
}
