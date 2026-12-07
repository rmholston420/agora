"""ADR-0078/§7 profile-lattice behavioral probe (spec v2 §7).

Sends ONE identical prompt to all seven inference profiles — the six spec
v2 §7 lattice presets + the :8090 current-server-settings baseline — and
records for each: content, reasoning_content, finish_reason, wall time, and
token usage. The point is DIVERGENCE + QUALITY: (1) do the profiles actually
produce measurably different responses (not just different reasoning lengths),
and (2) is each response a coherent, on-task answer.

Spec v2 §7 lattice (experimental presets):

    profile                thinking    temp   top-k  top-p   out cap
    reflex_executor         off        0.0     1     1.0     4096
    spontaneous_improviser  off        1.1    40     0.98    4096
    careful_analyst        xhigh       0.3    20     0.90   16384
    exploratory_strategist xhigh       1.1    40     0.98   32768
    routine_specialist      low        0.6    20     0.95    4096
    reflective_specialist   medium     0.8    20     0.95    8192
    baseline (:8090 current) medium   1.0    20     0.95   32768

Baseline = the llama-server-8090 unit's current flags (temp 1.0, top-p 0.95,
top-k 20, min-p 0.0, penalties off, chat-template-kwargs
reasoning_effort=medium, thinking ON) — the server's own defaults, i.e. the
request omits sampling overrides except the output cap.

Other controls held neutral per the spec: min_p 0.0, repeat_penalty 1.0,
presence/frequency 0.0 — explicit on every arm so the profile table is the
only variable (the baseline arm's server flags are already exactly those).

Thinking-model lessons (P9-1 artifact class, recurred in the ADR-0079
battery): :8090 is a THINKING model — reasoning_content can consume the
entire max_tokens budget leaving content empty (finish=length +
completion_tokens==max). We therefore CAPTURE BOTH fields and classify a
profile as "reasoning-budget-truncated" rather than "empty" when that
signature appears. Per-request ``enable_thinking: false`` is verified
working (ADR-0079 battery 7/7); ``reasoning_effort`` per-request override is
NOT yet verified — the run reports whether xhigh/low arms actually diverge
in reasoning length from the medium baseline; if not, the per-request
effort override is a no-op and the lattice collapses onto the server default
(recorded, not papered over).

Runs SEQUENTIALLY (the single :8090 slot) and only when the lane is FREE —
the launcher's pre-flight asserts 0 active runs / 0 queued activations
before firing. No other GPU work may be in flight.

Output: ops/capability/out/profile-lattice-<stamp>.json — one record per
profile with the full raw fields, ready for the divergence + quality review.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
import uuid

# --- the §7 lattice + baseline -------------------------------------------------
#: (profile, enable_thinking, reasoning_effort, temperature, top_k, top_p, max_tokens)
#: None for a field = omit it (the server default applies) — the baseline arm
#: omits ALL sampling overrides so it is byte-exactly :8090's current settings.
PROFILES: list[dict] = [
    {"profile": "reflex_executor", "enable_thinking": False, "reasoning_effort": None,
     "temperature": 0.0, "top_k": 1, "top_p": 1.0, "max_tokens": 4096, "seed": 42},
    {"profile": "spontaneous_improviser", "enable_thinking": False, "reasoning_effort": None,
     "temperature": 1.1, "top_k": 40, "top_p": 0.98, "max_tokens": 4096, "seed": 7},
    {"profile": "careful_analyst", "enable_thinking": True, "reasoning_effort": "xhigh",
     "temperature": 0.3, "top_k": 20, "top_p": 0.90, "max_tokens": 16384, "seed": 42},
    {"profile": "exploratory_strategist", "enable_thinking": True, "reasoning_effort": "xhigh",
     "temperature": 1.1, "top_k": 40, "top_p": 0.98, "max_tokens": 32768, "seed": 7},
    {"profile": "routine_specialist", "enable_thinking": True, "reasoning_effort": "low",
     "temperature": 0.6, "top_k": 20, "top_p": 0.95, "max_tokens": 4096, "seed": 42},
    {"profile": "reflective_specialist", "enable_thinking": True, "reasoning_effort": "medium",
     "temperature": 0.8, "top_k": 20, "top_p": 0.95, "max_tokens": 8192, "seed": 42},
    # baseline: NO sampling overrides at all (server flags = temp 1.0 / top-p
    # 0.95 / top-k 20 / min-p 0.0 / penalties off / reasoning_effort medium /
    # thinking ON). Only the output cap is set, and to the server's own
    # --n-predict (32768) so it cannot truncate.
    {"profile": "baseline_8090_current", "sampling": None, "max_tokens": 32768},
]

#: The identical prompt for every profile. Bounded task (thinking-model
#: lesson: open-ended prompts trigger reasoning loops); quality-judgeable
#: (a coherent multi-step answer is distinguishable from a degenerate one).
PROMPT = (
    "A production Postgres 16 database lost its primary table (orders, ~40M "
    "rows) to an accidental DROP TABLE, discovered 2 hours later. There is a "
    "nightly base backup (pg_basebackup, 18 hours old) and continuous WAL "
    "archiving to a local directory, but no replication target and no logical "
    "replication slot. Write a recovery plan: the exact ordered steps, which "
    "tools/commands for each step, the data-loss window you expect and why, "
    "and the two biggest risks in your plan with their mitigations. Be "
    "concrete — commands over prose."
)

#: Neutral controls, explicit on every non-baseline arm (the spec's "hold
#: other controls neutral"). The baseline's server flags already are these.
NEUTRAL = {"min_p": 0.0, "repeat_penalty": 1.0, "presence_penalty": 0.0, "frequency_penalty": 0.0}


def _chat(base_url: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    r = urllib.request.Request(base_url + "/chat/completions", data=data, method="POST")
    r.add_header("Content-Type", "application/json")
    r.add_header("Idempotency-Key", str(uuid.uuid4()))
    with urllib.request.urlopen(r, timeout=3600) as resp:
        return json.loads(resp.read().decode())


def _request_body(p: dict) -> dict:
    body = {"model": "qwen3.8-27b-code", "stream": False,
            "messages": [{"role": "user", "content": PROMPT}]}
    # The explicit arms are exactly those carrying `enable_thinking` (the
    # baseline carries only max_tokens + server defaults). Discriminate on
    # that, not on a `sampling` key the explicit arms don't have — the old
    # `p.get("sampling") is not None` test was None for EVERY arm (explicit
    # arms had no such key), silently sending all seven on server-default
    # sampling. That first run was a max_tokens sweep, not the lattice.
    if "enable_thinking" in p:
        # the explicit arm: profile table + neutral controls
        body["max_tokens"] = p["max_tokens"]
        body["temperature"] = p["temperature"]
        body["top_k"] = p["top_k"]
        body["top_p"] = p["top_p"]
        body.update(NEUTRAL)
        body["seed"] = p["seed"]
        kwargs: dict = {"enable_thinking": p["enable_thinking"]}
        if p.get("reasoning_effort"):
            kwargs["reasoning_effort"] = p["reasoning_effort"]
        body["chat_template_kwargs"] = kwargs
    else:
        # the baseline arm: server defaults only (the current :8090 flags)
        body["max_tokens"] = p["max_tokens"]
    return body


def main() -> int:
    base = os.environ.get("AGORA_LLM_BASE_URL", "http://127.0.0.1:8090/v1")
    out_path = sys.argv[1] if len(sys.argv) > 1 else (
        "ops/capability/out/profile-lattice-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + ".json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    print(f"[lattice] {base} | {len(PROFILES)} profiles | 1 shared prompt", flush=True)
    records = []
    for i, p in enumerate(PROFILES):
        body = _request_body(p)
        t0 = time.time()
        print(f"[lattice] ({i + 1}/{len(PROFILES)}) {p['profile']} ...", flush=True)
        try:
            resp = _chat(base, body)
            msg = resp["choices"][0]["message"]
            fin = resp["choices"][0].get("finish_reason")
            usage = resp.get("usage", {})
            wall = round(time.time() - t0, 1)
            content = msg.get("content") or ""
            reasoning = msg.get("reasoning_content") or ""
            # P9-1 artifact class: budget burned by reasoning -> empty content.
            truncated = (fin == "length" and not content.strip() and bool(reasoning.strip())
                         and usage.get("completion_tokens", 0) >= p["max_tokens"] - 4)
            rec = {
                "profile": p["profile"],
                "request_sampling": {k: body.get(k) for k in
                                     ("temperature", "top_k", "top_p", "min_p", "seed", "max_tokens", "chat_template_kwargs")},
                "wall_seconds": wall,
                "finish_reason": fin,
                "reasoning_chars": len(reasoning),
                "content_chars": len(content),
                "reasoning_budget_truncated": truncated,
                "completion_tokens": usage.get("completion_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "content": content,
                "reasoning_content": reasoning,
            }
            records.append(rec)
            print(f"  [{p['profile']}] finish={fin} wall={wall}s "
                  f"reasoning={len(reasoning)}ch content={len(content)}ch "
                  f"{'[TRUNCATED-BY-REASONING]' if truncated else ''}", flush=True)
        except Exception as e:  # noqa: BLE001 — one profile's blip must not sink the run
            rec = {"profile": p["profile"], "error": f"{type(e).__name__}: {e}",
                   "wall_seconds": round(time.time() - t0, 1)}
            records.append(rec)
            print(f"  [{p['profile']}] ERROR: {e}", flush=True)
        time.sleep(2.0)  # let the single slot fully release between arms

    with open(out_path, "w") as f:
        json.dump({"spec_section": "v2 §7 inference-profile lattice",
                   "base_url": base, "model": "qwen3.8-27b-code",
                   "prompt": PROMPT,
                   "run_utc": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
                   "profiles": records}, f, indent=2)
    ok = sum(1 for r in records if "error" not in r)
    print(f"=== lattice done: {ok}/{len(PROFILES)} profiles -> {out_path} ===", flush=True)
    return 0 if ok == len(PROFILES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
