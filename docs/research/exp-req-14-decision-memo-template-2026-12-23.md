# EXP REQ 14 — decision memo template (2026-12-23)

Template for the post-burn decision on coding-agent
verification depth. Build: feature fixtures + injector +
frozen judge script (~1–2 days). Burn: coding-agent arms
at container-arm pace (~1 day). Lane: CPU/container only
— no :8090, no Bolt.

## Decision under test

Whether verification depth (light / standard / deep) is
worth its token cost for coding-agent arms, and whether a
cheap proxy predicts deep-verification outcomes.

## Memo structure (fill at closeout)

1. **Result summary:** per-arm pass rate, verification
   depth, tokens per task, wall time. Raw counts first.
2. **Proxy check:** does the cheap proxy's verdict agree
   with deep verification? Agreement rate, with the
   disagreements enumerated (not averaged away).
3. **Cost model:** tokens per verified-correct task by arm;
   break-even point where depth pays for itself.
4. **Decision:** adopt / defer / reject the deeper
   verification, with the flip rule stated *before* the
   burn (fill in now, not at closeout):
   - Flip to deep if: ___ (pre-registered threshold)
   - Stay light if: ___
5. **Caveats:** fixtures are synthetic; container-arm pace
   is not production pace; judge is frozen (record prompt
   version and hash).
6. **Follow-up:** any arm whose proxy disagrees with deep
   verification gets a re-run before the decision is final.

## Pre-fire checklist

- [ ] Feature fixtures built and committed
- [ ] Injector frozen (seed recorded)
- [ ] Judge script frozen (prompt version + hash in run log)
- [ ] Flip rule filled in above, committed before firing
- [ ] Container-arm patch globals verified
      (NETWORK_MODE='slirp4netns',
      IMAGE_NAME='mcl-agent-runtime:3.0.0')
