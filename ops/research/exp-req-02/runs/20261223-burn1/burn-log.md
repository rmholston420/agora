2026-12-23 16:47:33 EST === EXP REQ 02 burn 20261223-burn1 ===
2026-12-23 16:47:33 EST pvid=01a29721-bf95-76a8-8029-20747be084c0 judge=Bolt (:8092) seat=mu_d (:8090) ceilings=600s/12act/5Mtok detached=1 seat_enforce=1
[GREEN] 1. endpoint-equality: seat PVID endpoint http://host.docker.internal:8090/v1 == worker http://host.docker.internal:8090/v1 (shared boot gateway)
[GREEN] 2. §21.5 tripwire: 6 usable capability report(s) for http://host.docker.internal:8090/v1 (tripwire opens)
[GREEN] 3. ADR-0085 failover mode: audit_only (fail-closed default) — failover records the evidence event + re-fires the failed arm on primary; no live-continuation capacity required of the failsafe lane.

[GREEN] transport pre-flight clean — repoint/fire is safe from a transport standpoint.
2026-12-23 16:47:34 EST pre-flight GREEN
2026-12-23 16:47:34 EST :8092 Bolt healthy
brief 01: sha256 ok chars=311
brief 03: sha256 ok chars=264
brief 04: sha256 ok chars=240
brief 05: sha256 ok chars=254
brief 06: sha256 ok chars=202
brief 07: sha256 ok chars=266
brief 08: sha256 ok chars=247
brief 13: sha256 ok chars=236
brief 14: sha256 ok chars=248
brief 15: sha256 ok chars=221
F uniqueness: each fact in exactly one brief — OK
2026-12-23 16:47:34 EST briefs staged + verified
2026-12-23 16:47:34 EST --- cell 01-default (motion 01, arm default) ---
2026-12-23 17:04:35 EST cell 01-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/01-default
2026-12-23 17:04:35 EST --- cell 01-independent_briefs (motion 01, arm independent_briefs) ---
2026-12-23 17:21:40 EST cell 01-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/01-independent_briefs
2026-12-23 17:21:40 EST --- cell 01-single_agent (motion 01, arm single_agent) ---
2026-12-23 17:21:50 EST cell 01-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/01-single_agent
2026-12-23 17:21:50 EST --- cell 03-default (motion 03, arm default) ---
2026-12-23 17:45:52 EST cell 03-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/03-default
2026-12-23 17:45:52 EST --- cell 03-independent_briefs (motion 03, arm independent_briefs) ---
2026-12-23 18:13:30 EST cell 03-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/03-independent_briefs
2026-12-23 18:13:30 EST --- cell 03-single_agent (motion 03, arm single_agent) ---
2026-12-23 18:13:37 EST cell 03-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/03-single_agent
2026-12-23 18:13:37 EST --- cell 04-default (motion 04, arm default) ---
2026-12-23 18:33:56 EST cell 04-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/04-default
2026-12-23 18:33:57 EST --- cell 04-independent_briefs (motion 04, arm independent_briefs) ---
2026-12-23 18:51:41 EST cell 04-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/04-independent_briefs
2026-12-23 18:51:41 EST --- cell 04-single_agent (motion 04, arm single_agent) ---
2026-12-23 18:51:50 EST cell 04-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/04-single_agent
2026-12-23 18:51:50 EST --- cell 05-default (motion 05, arm default) ---
2026-12-23 19:12:45 EST cell 05-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/05-default
2026-12-23 19:12:45 EST --- cell 05-independent_briefs (motion 05, arm independent_briefs) ---
2026-12-23 19:36:02 EST cell 05-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/05-independent_briefs
2026-12-23 19:36:02 EST --- cell 05-single_agent (motion 05, arm single_agent) ---
2026-12-23 19:36:08 EST cell 05-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/05-single_agent
2026-12-23 19:36:08 EST --- cell 06-default (motion 06, arm default) ---
2026-12-23 19:57:22 EST cell 06-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/06-default
2026-12-23 19:57:22 EST --- cell 06-independent_briefs (motion 06, arm independent_briefs) ---
2026-12-23 20:21:35 EST cell 06-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/06-independent_briefs
2026-12-23 20:21:35 EST --- cell 06-single_agent (motion 06, arm single_agent) ---
2026-12-23 20:21:44 EST cell 06-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/06-single_agent
2026-12-23 20:21:44 EST --- cell 07-default (motion 07, arm default) ---
2026-12-23 20:44:18 EST cell 07-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/07-default
2026-12-23 20:44:18 EST --- cell 07-independent_briefs (motion 07, arm independent_briefs) ---
2026-12-23 21:00:10 EST cell 07-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/07-independent_briefs
2026-12-23 21:00:10 EST --- cell 07-single_agent (motion 07, arm single_agent) ---
2026-12-23 21:00:18 EST cell 07-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/07-single_agent
2026-12-23 21:00:18 EST --- cell 08-default (motion 08, arm default) ---
2026-12-23 21:22:51 EST cell 08-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/08-default
2026-12-23 21:22:51 EST --- cell 08-independent_briefs (motion 08, arm independent_briefs) ---
2026-12-23 21:45:08 EST cell 08-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/08-independent_briefs
2026-12-23 21:45:08 EST --- cell 08-single_agent (motion 08, arm single_agent) ---
2026-12-23 21:45:21 EST cell 08-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/08-single_agent
2026-12-23 21:45:21 EST --- cell 13-default (motion 13, arm default) ---
2026-12-23 22:06:57 EST cell 13-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/13-default
2026-12-23 22:06:57 EST --- cell 13-independent_briefs (motion 13, arm independent_briefs) ---
2026-12-23 22:29:20 EST cell 13-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/13-independent_briefs
2026-12-23 22:29:20 EST --- cell 13-single_agent (motion 13, arm single_agent) ---
2026-12-23 22:29:28 EST cell 13-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/13-single_agent
2026-12-23 22:29:28 EST --- cell 14-default (motion 14, arm default) ---
2026-12-23 22:52:41 EST cell 14-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/14-default
2026-12-23 22:52:41 EST --- cell 14-independent_briefs (motion 14, arm independent_briefs) ---
2026-12-23 23:02:25 EST cell 14-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/14-independent_briefs
2026-12-23 23:02:25 EST --- cell 14-single_agent (motion 14, arm single_agent) ---
2026-12-23 23:02:31 EST cell 14-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/14-single_agent
2026-12-23 23:02:31 EST --- cell 15-default (motion 15, arm default) ---
2026-12-23 23:23:09 EST cell 15-default rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/15-default
2026-12-23 23:23:09 EST --- cell 15-independent_briefs (motion 15, arm independent_briefs) ---
2026-12-23 23:45:06 EST cell 15-independent_briefs rc=0 out=ops/research/exp-req-02/runs/20261223-burn1/15-independent_briefs
2026-12-23 23:45:06 EST --- cell 15-single_agent (motion 15, arm single_agent) ---
2026-12-23 23:45:11 EST cell 15-single_agent rc=1 out=ops/research/exp-req-02/runs/20261223-burn1/15-single_agent
2026-12-23 23:45:11 EST === burn 20261223-burn1 complete ===
