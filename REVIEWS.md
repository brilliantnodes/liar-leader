# Reviews

The coordinator runs independent reviews and records them here.

## Design review, 5 Dec 2026: READY WITH CHANGES

Judged strongest: the SDK-faithfulness work. All ten required changes were applied
before the measured run (DESIGN.md v2, commit history 10:15 to 10:52 UTC):

| # | Required change | Where |
|---|---|---|
| 1 | Replace the off-label `negate` fault; add near-miss figures and dates | DESIGN 4; `nearlabel`, `nearfig`, `neardate`; t09 page states the 2025 decision |
| 2 | Reason code per vote; errored votes separate; per-vote rates on judged votes | `VOTE ...` lines on stderr (all modes, library); `tools/analyse.py` `judged()` |
| 3 | Per-model reporting, equal-weight rate, cast vs selected mix; dishonest-leader case as empirical per-task bounds, out of the headline | DESIGN 8.3, 8.4 |
| 4 | Per task first; same-type control and discrimination score; 24 per lie cell, 80 per control; grade control answers | DESIGN 7, 8.1, 8.2 |
| 5 | Statistics fixed before the run; claims we will not make | DESIGN 8.5, 9, 11 |
| 6 | Library: canonical leader values; strict labels by default; weekday check | `library/typed_validator.py`; tests and mutants |
| 7 | Mode 4 renamed "typed re-derive" | everywhere |
| 8 | One question prompt shared by harness and consumer | library `read_answer` / `question_prompt` |
| 9 | Run hygiene: frozen pages with hashes, smoke test, waves, stop time, top-ups, quorum rule, throttle | `tools/run_matrix.py`; `examples/matrix-smoke*.json` |
| 10 | Framing and wording | DESIGN 1, 9, 12; README; results page |

Optional items done: fence tag and leader model recorded per vote; doc nits;
`tools/verify.py` and `tools/analyse.py`. Not done: the tolerance cell (DESIGN 7.3,
optional part B).
