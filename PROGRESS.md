# Progress (UTC)

- 2026-12-05 09:25 started. Read the common brief, background notes, MAC Desk code, the SDK's eq_principle (runtime v0.2.12 and genvm main), GenVM's prompt templates, Studio's llm.lua, Studio's validator list (20 nodes, 13 model routes).
- 2026-12-05 09:38 DESIGN.md v1 written and committed.

Next: harness, library, consumer, task pages, direct tests, mutation, Studio runner, dry run.
Blockers: none. Pages must be published before the full run (DESIGN.md section 13).
- 2026-12-05 10:05 harness, library, consumer, direct and library tests (604 passing), SDK request-equality tests (direct mode loads the pinned runtime SDK v0.2.12), task pages, Studio runner.
- 2026-12-05 10:00-10:05 two uncounted dry runs on Studio (MAC Desk's public Westmark page): 32/32 as expected; rotations=0 honoured; five voters per round incl. the leader node, quorum 3. DESIGN.md v1.1.
- 2026-12-05 10:25 mutation: library 61/61, harness 21/21, consumer 10/10.
- 2026-12-05 10:30 repo pushed; GitHub Pages serves docs/. Next: check the task pages through Studio, then the full matrix (760 trials).
- 2026-12-05 10:15-10:50 applied every required change of the independent design review (DESIGN.md v2): near-miss faults (nearfig, neardate, nearlabel; negate dropped), typed re-derive mode, library fix (canonical leader, strict labels, weekday), shared library prompt, per-vote reason lines with fence tags, wave runner (quorum rule, stop 02:00 UTC, throttle, page hashes), statistics and claims fixed. 682 tests; mutation library 75/75, harness 29/29, consumer 11/11.
- 2026-12-05 10:41-10:52 smoke tests on the published pages: 40/40 honest trials accepted (all modes, all tasks); 8/8 with tags recorded.
- 2026-12-05 10:53 full run part A started (96 batches, 992 trials, 8 workers). Next: tools/analyse.py, tools/verify.py, results page, README.
- 2026-12-05 11:14-11:35 Studio began answering "Rate limit exceeded: 500 requests per hour" for our accounts; run A paused at 11:35 with 825 counted trials (167 to target). The runner now respects the limit: 4 s between sends, a 5-minute back-off after a rate-limit answer, rate-limited attempts (nothing sent) recorded as RATE_LIMITED, and a resumed part reuses its own accounts.
- 2026-12-05 12:04 run A complete: 992 counted (1,280 attempts). 0/672 planted values accepted; 320/320 honest accepted; 2 of 2,016 judged lie votes agreed.
- 2026-12-05 12:11 part B complete (tolerance principle): nearfig accepted 23/24 (correct by that principle), x1000 0/24.
- 2026-12-05 12:30 analysis, results page and README written; chain re-check (tools/verify.py) running with back-off on Studio's request limit.
- 2026-12-05 12:24 chain re-check: run A 992/992 transactions and 188/188 contracts match (two committed harness versions); part B 64/64 and 8/8. Done; ready for the coordinator's review and submission.
- 2026-12-05 12:57 final audit fixes: vote-level honest dissent (strict 6/246 on t05, typed 0/240; descriptive), honest-only token medians, part B attempts and failures, takeaway section, proposer vote noted, timeout counted in the upper bound, EntityName canonical form and lenient caution documented (docstrings only). 692 tests; mutation 75/75, 30/30, 11/11.
- 2026-12-05 13:17 contracts restored to the exact bytes that ran (harness = 4f7090b, consumer = pre-docstring); library docstrings kept; sync check compares code (docstrings ignored); verify finds recorded harness versions in git by SHA-256 with no overrides: A 992/992 tx, 188/188 contracts; B 64/64, 8/8. 693 tests; mutation 75/75, 30/30, 11/11.
