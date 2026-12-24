"""EXP REQ 08 Leg 2 pre-stage — dry-run payload builder (no burn).

Builds the exact payloads Leg 2 will POST when the pre-flight goes
green: a single-seat ``open_forum`` room (EXP REQ 02 single_agent arm)
and policy versions for the P0/P1/P2 arms with the frozen burn1
ceiling (5,000,000 tokens — no burn1 cell hit it; the trigger is
post_count >= 12 or total_tokens >= 600,000).

Deliberately does NOT call the API: Leg 2 firing is gated on
``leg2_preflight.py`` going green (retry5 banked + :8092 up). This
stage exists so the fire is one shot, not a debugging session.
"""

from __future__ import annotations

import argparse
import json

CEILING_TOKENS = 5_000_000  # frozen from burn1 telemetry (never hit)
TRIGGER_POST_COUNT = 12  # frozen trigger, leg1-trigger-freeze-2026-12-24.md
TRIGGER_TOKENS = 600_000
ARMS = ("P0", "P1", "P2")


def single_seat_room_payload(agent: str) -> dict:
    """One investigator, single_seat opt-in — the only composition the
    backend accepts for a 1-member open_forum."""
    return {
        "name": "leg2-single-seat",
        "mode": "open_forum",
        "single_seat": True,
        "members": [{"agent": agent, "role": "investigator"}],
    }


def policy_version_payload(arm: str) -> dict:
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r} (expected one of {ARMS})")
    return {
        "name": f"leg2-{arm}",
        "budget": {"ceiling_tokens": CEILING_TOKENS},
        "trigger": {"post_count_gte": TRIGGER_POST_COUNT, "total_tokens_gte": TRIGGER_TOKENS},
        "arm": arm,
    }


def build_prestage(agent: str = "mu_d") -> dict:
    return {
        "room": single_seat_room_payload(agent),
        "policy_versions": [policy_version_payload(arm) for arm in ARMS],
        "fire_gate": "ops/research/exp_req_08/leg2_preflight.py must exit 0",
    }


def validate(payload: dict) -> list[str]:
    """Local validation of the payload shapes (no API call)."""
    problems: list[str] = []
    room = payload.get("room", {})
    if room.get("mode") != "open_forum" or room.get("single_seat") is not True:
        problems.append("room must be open_forum with single_seat=true")
    if len(room.get("members", [])) != 1 or room["members"][0].get("role") != "investigator":
        problems.append("single-seat room must have exactly one investigator")
    for pv in payload.get("policy_versions", []):
        if pv.get("budget", {}).get("ceiling_tokens") != CEILING_TOKENS:
            problems.append(f"{pv.get('name')}: ceiling_tokens must be {CEILING_TOKENS}")
    if len(payload.get("policy_versions", [])) != 3:
        problems.append("expected policy versions for P0, P1, P2")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default="mu_d")
    parser.add_argument("--check", action="store_true", help="validate only, print problems")
    args = parser.parse_args()
    payload = build_prestage(args.agent)
    problems = validate(payload)
    if args.check:
        for p in problems:
            print(f"PROBLEM: {p}")
        print("PRESTAGE OK" if not problems else "PRESTAGE INVALID")
        return 0 if not problems else 1
    print(json.dumps(payload, indent=2))
    print(f"validation: {'OK' if not problems else problems}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
