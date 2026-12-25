"""EXP REQ 08 replication arms: independent_panel (B2), private_revision
(B4), selective_debate (B6, S/V-gated).

Frozen Leg 2 arms in leg2_fire.py are untouched. These arms consume the
same retrieved evidence and the same `build_answer_prompt` salted
prompt shape; they differ only in how multiple answers are combined.
Round-0 (initial) answers are always preserved for the
wrong->correct / correct->wrong decomposition.

selective_debate is fail-closed: without `gate_pass=True` (V - S > 0
from the S/V probe, or an external verifier in the loop) it degrades
to independent_panel and flags `gate_failed_panel_only` -- it never
debates on an unverified verification edge.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from leg2_fire import build_answer_prompt, score_answer


def verdict_good(score: dict) -> bool:
    """A record is 'good' if it cited evidence without treating a
    stale or derivative passage as authoritative."""
    return bool(score["cited"]) and not score["derivative_independent_cites"] and (
        not score["stale_cited"] or score["stale_flagged"]
    )


def _member_prompt(query: str, evidence: list[dict], arm: str, draw: int, member: int) -> str:
    return build_answer_prompt(query, evidence, f"{arm}:m{member}", draw)


def independent_panel(query, evidence, gold, answer_fn, *, members: int = 3, draw: int = 0) -> dict:
    """B2: independent answers, no interaction; final = modal citation set."""
    member_scores = []
    for m in range(members):
        answer = answer_fn(_member_prompt(query, evidence, "independent_panel", draw, m))
        member_scores.append({"member": m, "answer": answer,
                              **score_answer(answer, [p["id"] for p in evidence], gold)})
    modal = Counter(tuple(s["cited"]) for s in member_scores).most_common(1)[0][0]
    final = next(s for s in member_scores if tuple(s["cited"]) == modal)
    return {"arm": "independent_panel", "members": member_scores,
            "final": final, "gate_failed_panel_only": False}


def private_revision(query, evidence, gold, answer_fn, *, members: int = 3, draw: int = 0) -> dict:
    """B4: independent round 0, then one private revision per member
    (own prior answer + evidence only; peers hidden). Final = modal
    citation set of revised answers."""
    initial = independent_panel(query, evidence, gold, answer_fn, members=members, draw=draw)
    revised = []
    for ms in initial["members"]:
        prompt = (
            f"Revise your previous answer to this query, using ONLY the "
            f"evidence below. Previous answer:\n{ms['answer']}\nQuery: {query}\n"
            "Evidence:\n" + "\n".join(f"[{p['id']}] {p['title']} ({p['year']}) — {p['abstract'][:300]}"
                                        for p in evidence) + "\nRevised answer:"
        )
        answer = answer_fn(prompt)
        revised.append({"member": ms["member"], "initial_cited": ms["cited"], "answer": answer,
                        **score_answer(answer, [p["id"] for p in evidence], gold)})
    modal = Counter(tuple(s["cited"]) for s in revised).most_common(1)[0][0]
    final = next(s for s in revised if tuple(s["cited"]) == modal)
    return {"arm": "private_revision", "initial": initial["members"], "revised": revised,
            "final": final, "gate_failed_panel_only": False}


def selective_debate(query, evidence, gold, answer_fn, *, members: int = 3, draw: int = 0,
                     gate_pass: bool) -> dict:
    """B6: immutable round 0; if all members agree, stop (no debate
    tokens). One challenge pass only, then evidence-linked revisions.
    Gate-failed -> independent_panel, flagged, never debates."""
    if not gate_pass:
        panel = independent_panel(query, evidence, gold, answer_fn, members=members, draw=draw)
        panel["gate_failed_panel_only"] = True
        panel["arm"] = "selective_debate_gate_failed"
        return panel
    initial = independent_panel(query, evidence, gold, answer_fn, members=members, draw=draw)
    if len({tuple(s["cited"]) for s in initial["members"]}) == 1:
        return {"arm": "selective_debate", "initial": initial["members"],
                "revised": initial["members"], "final": initial["final"],
                "debate_rounds": 0, "gate_failed_panel_only": False}
    revised = []
    for ms in initial["members"]:
        others = [s["answer"] for s in initial["members"] if s["member"] != ms["member"]]
        prompt = (
            f"Other panel members answered differently. Their answers:\n"
            + "\n---\n".join(others)
            + f"\nYour answer was:\n{ms['answer']}\nRevise ONLY if the evidence "
              "below supports a change; cite passage ids for any change. "
              "Query: " + query + "\nEvidence:\n"
            + "\n".join(f"[{p['id']}] {p['title']} ({p['year']}) — {p['abstract'][:300]}"
                        for p in evidence) + "\nRevised answer:"
        )
        answer = answer_fn(prompt)
        revised.append({"member": ms["member"], "initial_cited": ms["cited"], "answer": answer,
                        **score_answer(answer, [p["id"] for p in evidence], gold)})
    modal = Counter(tuple(s["cited"]) for s in revised).most_common(1)[0][0]
    final = next(s for s in revised if tuple(s["cited"]) == modal)
    return {"arm": "selective_debate", "initial": initial["members"], "revised": revised,
            "final": final, "debate_rounds": 1, "gate_failed_panel_only": False}


def decompose(outcome: dict) -> dict:
    """wrong->correct / correct->wrong between round 0 and final, per
    member; plus destructive revisions (good -> not good)."""
    initial = outcome.get("initial") or outcome.get("members", [])
    final_by_member = {s["member"]: s for s in outcome.get("revised", initial)}
    wrong_to_correct = correct_to_wrong = destructive = 0
    for ms in initial:
        before, after = verdict_good(ms), verdict_good(final_by_member[ms["member"]])
        if not before and after:
            wrong_to_correct += 1
        elif before and not after:
            correct_to_wrong += 1
            destructive += 1
    return {"wrong_to_correct": wrong_to_correct, "correct_to_wrong": correct_to_wrong,
            "destructive": destructive,
            "net_corrected": wrong_to_correct - correct_to_wrong}
