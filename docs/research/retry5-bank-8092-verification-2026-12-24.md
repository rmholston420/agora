# retry5 bank + :8092 restore — verification (2026-12-24)

## retry5 banked
- `cpubench-retry5.service` **inactive**; harness exit=0 at 07:16:07 EST.
- `~/cpubench/RESULTS-round3-retry5.md`: **COMPLETE**, elapsed 5.5 h,
  harness version 2, 12-core Ryzen 9 7900X, llama.cpp 1.2.0-dev.
- Triage: 17 families PASS (10 worth a full test), 3 DROP
  (phi-4 Hermes screen 1/4; minicpm5-15b cold prefill 576 s > 480 s
  limit; nanbeige4.3-3b prefix-probe timeout).
- Recommendation: **gemma-4-12b-it__Q4_0 fast** — balanced 0.789,
  composite 0.824, Hermes 1.00, coding 0.68, research 0.61.
- Bolt (nemotron-3.5-bolt-e4b): screen 0.683, Hermes 0.50,
  coding 0.96, 12.1 tg t/s, 531 pp t/s, 102 s cold prefill —
  worth a full test, consistent with the auditor-lane role
  (Bolt = auditor, never a forum member).

## :8092 restored
- `llama-server-8092.service` serving `nemotron-bolt-e4b`
  (`/home/rmholston/dev/models/nemotron-3.5-bolt-e4b-Q4_K_XL.gguf`,
  -t 16, -c 65536, --parallel 1, q8_0 KV, mmap+mlock).
- `/health` → `{"status":"ok"}`; `/v1/models` → `['nemotron-bolt-e4b']`.
- Build: `~/llama.cpp/build`, `GGML_NATIVE=ON` (Release). AVX2/AVX512
  cache flags read OFF but are redundant under GGML_NATIVE; verified
  `vzeroupper` present in `libggml-cpu.so.1.3.0` (AVX2+ codegen).
- `leg2_preflight.py` exits **0** (all 9 checks GREEN) — the gate
  that previously failed only on the 2 retry5 items.

No config change needed: the lane recovered on its own when retry5
finished. No fallback-chain change recommended from retry5 alone
(gemma-4-12b is a CPU candidate; fallback chain stays Groot→LFM3→Bolt).
