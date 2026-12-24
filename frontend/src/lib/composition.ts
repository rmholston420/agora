/**
 * Client-side room composition validation (spec §14.2) — a faithful mirror of
 * `backend/src/agora/services/composition.py::validate_composition` so the
 * wizard can pre-validate BEFORE hitting the API. The server remains the
 * authority (it re-validates on create and on run start); this module only
 * drives the UI. Keep the two in lockstep (T4.2).
 *
 * Role vocabulary (ADR-0003): `auditor` and `critic` are distinct roles.
 *
 * | Mode        | Valid compositions                                   |
 * |-------------|------------------------------------------------------|
 * | research    | 3-6: investigators 1-4, exactly 1 auditor, exactly 1 |
 * |             | synthesizer, no critic, no chair                     |
 * | debate      | 5-6: exactly 2 investigators, 1 critic, 1 auditor,   |
 * |             | 1 synthesizer, at most 1 chair                       |
 * | open_forum  | 3-6, ANY role mix, no mandatory roles (ADR-0039)     |
 * | independent | NOT a valid room mode (§14 has no such composition)  |
 */

export const ROLES = ["chair", "investigator", "critic", "auditor", "synthesizer", "operator"] as const;
export type ProtocolRole = (typeof ROLES)[number];

export const MODES = ["research", "debate", "open_forum"] as const;
export type RoomMode = (typeof MODES)[number];

export interface MemberDraft {
  agentId: string;
  role: ProtocolRole;
  stance?: string | null;
}

export function validateComposition(
  mode: RoomMode,
  members: readonly MemberDraft[],
  opts: { singleSeat?: boolean } = {},
): string[] {
  const counts = new Map<ProtocolRole, number>();
  for (const m of members) counts.set(m.role, (counts.get(m.role) ?? 0) + 1);

  const issues: string[] = [];
  const total = members.length;

  if (mode === "research") {
    if (total < 3 || total > 6) issues.push(`research requires 3-6 members (got ${total})`);
    if ((counts.get("investigator") ?? 0) < 1) issues.push("research requires at least one investigator");
    if ((counts.get("investigator") ?? 0) > 4) issues.push("research supports at most 4 investigators (6 members)");
    if (counts.get("auditor") !== 1) issues.push("research requires exactly one auditor (review role)");
    if (counts.get("synthesizer") !== 1) issues.push("research requires exactly one synthesizer");
    if ((counts.get("critic") ?? 0) > 0) issues.push("research has no critic role (critic is debate-only)");
    if ((counts.get("chair") ?? 0) > 0) issues.push("research has no moderator role (framing is the operator's)");
  } else if (mode === "open_forum") {
    // ADR-0039: an open forum is open participation — 3-6 members, any role
    // mix, no mandatory roles (no framing obligation, no required
    // auditor/synthesizer). EXP REQ 02 `single_agent` arm: the explicit
    // singleSeat opt-in allows exactly 1 member (server: RoomCreate.single_seat).
    if (opts.singleSeat && total === 1) {
      // allowed
    } else if (total < 3 || total > 6) {
      issues.push(`open_forum requires 3-6 members (got ${total})`);
    }
  } else {
    // debate
    if (total < 5 || total > 6) issues.push(`debate requires 5-6 members (got ${total})`);
    if (counts.get("investigator") !== 2) issues.push("debate requires exactly two investigators");
    if (counts.get("critic") !== 1) issues.push("debate requires exactly one critic");
    if (counts.get("auditor") !== 1) issues.push("debate requires exactly one auditor");
    if (counts.get("synthesizer") !== 1) issues.push("debate requires exactly one synthesizer");
    if ((counts.get("chair") ?? 0) > 1) issues.push("debate supports at most one moderator");
  }

  // Duplicate agents in a single room membership. An empty agentId means the
  // operator hasn't picked an agent for that member yet (the wizard gates on
  // `agentId.length > 0` separately) — treat empty ids as "unassigned", not as
  // one shared agent, or every un-picked member would report "agent  is listed
  // twice" before anything is selected.
  const seen = new Set<string>();
  for (const m of members) {
    if (!m.agentId) continue;
    if (seen.has(m.agentId)) issues.push(`agent ${m.agentId} is listed twice`);
    seen.add(m.agentId);
  }

  // Stances are investigator-only (and only when explicitly supplied).
  for (const m of members) {
    if (m.stance && m.role !== "investigator") {
      issues.push(`stance may only be assigned to investigators (got ${m.role})`);
    }
  }

  return issues;
}

/** §14.2 Framing column: research -> operator; debate -> moderator if a chair
 *  is present, else operator. */
export function framingActor(mode: RoomMode, members: readonly MemberDraft[]): string {
  if (mode === "open_forum") return "none (no framing phase)";
  if (mode === "research") return "operator";
  if (members.some((m) => m.role === "chair")) return "moderator";
  return "operator";
}

/** Minimal member count the wizard should pre-fill per mode. */
export const MIN_MEMBERS: Record<RoomMode, number> = { research: 3, debate: 5, open_forum: 3 };
