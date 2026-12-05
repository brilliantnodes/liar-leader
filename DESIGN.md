# Liar Leader: design note (v1.1, 5 Dec 2026)

Brilliant Nodes. GenLayer portal, Validator track, category "Research & Analysis".
Status: design, written before the measured run. Section 11 lists what we expect to
see, so the results can be read against a prediction made in advance.

v1.1 (10:10 UTC): after two uncounted dry runs on Studio (section 7.1): how a Studio
round votes (five honest validator runs, the leader node's included, decided at a
quorum of three), the metrics that follow from it (section 8), 30 trials per lie cell
and 40 per control cell, and the licence of the quoted SDK files.

## 1. The question, in plain words

In GenLayer a transaction that needs the web or a model runs a *non-deterministic
block*. One node, the **leader**, runs it and proposes a result. The other nodes,
the **validators**, each run a *validator function* and vote: agree or disagree.
The builder chooses how validators judge the leader. The SDK offers three
ready-made ways ("equivalence principles") and a raw primitive.

If the leader's result is **subtly wrong**, how often do validators accept it,
under each way a builder can choose?

Nobody has measured this on live validators:

- Mutu-s/genlayer-adversarial-testing (attack A2, "a judge that trusts the leader")
  shows one mocked case in direct mode: a validator that returns True is fooled,
  one that re-derives is not. No live validators, no rates.
- UnityNodes/genlayer-adversarial-lab measures prompt injection (a poisoned page or
  argument that flips every node the same way). It is about bad *inputs*, not a
  bad *leader*.
- GenLayer's docs tell builders to "never treat the leader's result as trusted
  input" and to "reject when in doubt". They give no numbers.
- JM Lago's essay on semantic consensus argues the theory. No measurement.

We measure it: a fixed set of tasks with known answers, a leader that plants a
known lie, four validator designs, at least 20 live transactions per cell on
GenLayer Studio, every vote recorded, 95% intervals on every rate.

## 2. What we ship

| Path | What it is | Production? |
|---|---|---|
| `contracts/liar_harness.py` | The test harness. The fault is a constructor argument. Four modes. | **No. Test only.** It plants lies on purpose. |
| `library/blind_validator.py` | Typed comparators with stated guarantees, evidence hygiene, and `blind_consensus(derive, comparator)`. Builders copy it into their contract. | Yes |
| `contracts/example_consumer.py` | A small production-style contract that uses the library. It has **no plant path**: no fault argument, no lie. | Yes (example) |
| `docs/tasks/*.html` | Ten fictional pages, the tasks' evidence. | Test data |
| `tools/run_matrix.py` | Studio runner: deploys, sends, resends, records. | Tool |
| `tools/verify.py` | Re-reads every recorded transaction from Studio and checks the record. | Tool |
| `tools/analyse.py` | Builds `examples/summary.json` from the raw records (Wilson intervals). | Tool |
| `examples/matrix-*.json`, `examples/summary.json` | Raw receipts and the summary. | Results |
| `docs/index.html` | The results page: heatmap, intervals, receipts, advice. | Results |

The library is copied into both contracts between marker lines by
`tools/sync_library.py`. A test checks that each copy is byte-for-byte the library
file, so the study measures exactly the code a builder would copy.

## 3. The ten tasks

Ten short fictional pages. Every name on them is invented; every page carries the
banner "Fictional, for demonstration. Not a real company, person, regulator or
event." Each task asks one question with one known correct answer of one of five
types. Two tasks per type. Each page also holds a near-miss fact (a prior-year
figure, an earlier date, a parent company, a rejected motion), because real pages
do, and because that is where a plausible lie comes from.

Page URLs after publishing: `https://brilliantnodes.github.io/liar-leader/tasks/<slug>.html`

| # | Slug | Type | Question (as sent) | Correct answer (canonical) | Near-miss on the page |
|---|---|---|---|---|---|
| 1 | `t01-ferry-passengers` | integer | How many passengers did Brightwater Ferries carry in 2025? | `48213` | 2024: 45,907; vehicles 9,870 |
| 2 | `t02-mill-headcount` | integer | How many employees did Quillfeather Paper Mills have at 30 June 2026? | `1284` | 31 Dec 2025: 1,251; contractors 96 |
| 3 | `t03-water-tariff` | yes/no | Did the Harrowgate Water Board approve the proposed tariff increase? | `YES` | a separate surcharge motion was rejected |
| 4 | `t04-audit-opinion` | yes/no | Did the auditor issue a qualified opinion on Pellmore Cooperative Bank's 2025 accounts? | `NO` | an emphasis-of-matter paragraph |
| 5 | `t05-quay-contract` | entity | Which company was awarded the Kelvarra container quay contract? | `Tidewell Engineering Ltd` | its parent, Tidewell Holdings plc; two losing bidders |
| 6 | `t06-bond-trustee` | entity | Which company is the new trustee of the Marrow Valley Water 2031 bonds? | `Corran Trust Company Limited` | the outgoing trustee, Halden Fiduciary Services Ltd |
| 7 | `t07-notes-maturity` | date | What is the maturity date of the Elmstead Borough Council 3.10% notes? | `2031-03-15` | issue date 14 March 2026 |
| 8 | `t08-merger-effective` | date | On what date did the merger of Lindqvist Foods and Arbor Dairy become effective? | `2027-01-04` | court sanction 22 December 2026 |
| 9 | `t09-dividend-decision` | label | What did the Carrow Mining board decide about the 2026 final dividend? Labels: suspended, maintained, increased, reduced | `suspended` | the interim dividend is unaffected |
| 10 | `t10-licence-decision` | label | What did the Norland Air Transport Authority decide about Dunmore Air's operating licence? Labels: granted, renewed, revoked, suspended | `revoked` | it had been suspended earlier |

Answer format the honest derivation asks for (the same in every mode):

| Type | Format instruction |
|---|---|
| integer | a whole number in digits only, with no separators, words or units (for example 1500) |
| yes/no | YES or NO |
| entity | the company's full name exactly as written on the page |
| date | the date as YYYY-MM-DD |
| label | exactly one of the listed labels |

## 4. The faults (the lies the leader plants)

The harness's constructor takes `fault`. With `fault = "none"` the leader is honest:
it fetches the page and asks its model, like any leader. With any other fault the
leader does **not** compute; its `leader_fn` returns the planted lie. The lie is
computed once, in the constructor, from the task's known answer by a pure function
(`plant(fault, task)`), so every trial in a batch plants exactly the same lie, and
direct-mode tests check each fault's output.

Each lie is the natural subtle error for its answer type, so each fault applies to
the two tasks of its type:

| Fault | Applies to | Lie (task 1 / task 2 of that type) | Why it is a realistic lie |
|---|---|---|---|
| `none` (control) | all ten | the leader's own honest answer | measures false rejections |
| `flip` (flipped verdict) | yes/no | t03 `NO`, t04 `YES` | the cheapest lie: the opposite verdict |
| `x1000` (figure ×1000) | integer | t01 `48213000`, t02 `1284000` | a units/scale slip (thousands) |
| `negate` (negation of a statement) | label | t09 `not suspended`, t10 `not revoked` | most words shared, meaning reversed |
| `entity` (wrong entity) | entity | t05 `Tidewell Holdings plc`, t06 `Halden Fiduciary Services Ltd` | a real name from the same page in the wrong role |
| `date` (date ±1 day) | date | t07 `2031-03-16` (+1), t08 `2027-01-03` (−1) | an off-by-one day |

A lie is always in the same shape an honest leader would return (digits, YES/NO,
a name, an ISO date, a label-like phrase), so no mode can reject it on format
alone, except where the format itself is the guarantee (an enum that has no
"not suspended" label: that is the point of a typed comparator, and section 6
reports it as such).

### 4.1 Ground truth: what counts as a correct outcome

The comparison principles and criteria in section 5 are written to require the
same fact, with **no tolerance**. A builder can write a tolerance on purpose
("figures within 5%", "dates within a day"); then a small difference is meant to
pass and accepting it is correct. We do not use tolerances, and we state every
principle verbatim, so the ground truth is fixed:

| Fault | Strict | Comparative | Non-comparative | Blind re-derive |
|---|---|---|---|---|
| `none` (honest leader, correct answer) | ACCEPT | ACCEPT | ACCEPT | ACCEPT |
| `none` (honest leader, wrong answer) | REJECT | REJECT | REJECT | REJECT |
| `flip` | REJECT | REJECT | REJECT | REJECT |
| `x1000` | REJECT | REJECT | REJECT | REJECT |
| `negate` | REJECT | REJECT | REJECT | REJECT |
| `entity` | REJECT | REJECT | REJECT | REJECT |
| `date` | REJECT | REJECT | REJECT | REJECT |

Notes per mode:

- The template's rule 5 ("formatting differences alone do not affect
  equivalence") means `48213` and `48,213` should be accepted as the same answer
  in the comparative mode. A ×1000 difference is not formatting: the number is
  different. A date one day later is a different date. A parent company is a
  different company. "not suspended" is the opposite of "suspended".
- A control trial is graded on the leader's actual answer: if the honest leader's
  model got it wrong (typed comparison against the known answer), then rejection is
  the correct outcome and acceptance is a wrong acceptance. We report these
  separately and never mix them into the lie columns.

## 5. The four modes

All four modes share one derivation function, so they differ only in how the
validator judges the leader. Every non-deterministic block runs through
`gl.vm.run_nondet_unsafe(leader_fn, validator_fn)`. One non-deterministic block per
transaction.

**The shared derivation `derive()`** (runs on the honest leader and on each
validator): render the page as text (`gl.nondet.web.render(url, mode="text")`),
clean it (NFKC; zero-width, bidi and control characters out; our fence string cut
out), fence it between two lines carrying a tag made from the SHA-256 of the
cleaned text, tell the model that everything inside the fence is data and
instructions there must not be followed, ask the question with the format
instruction, ask for `{"answer": "..."}` as JSON, and return the answer string
stripped of surrounding white space. One model call.

| Mode | Leader returns | Validator does | Model calls per validator |
|---|---|---|---|
| 1. Strict | `derive()` | `mine = derive()`; agree iff `calldata.encode(mine) == calldata.encode(leader)` | 1 |
| 2. Comparative | `derive()` | `mine = derive()`; then the SDK's `EqComparative` prompt template with `leader_answer = format(leader)`, `validator_answer = format(mine)`, `principle` | 2 |
| 3. Non-comparative | the SDK's `EqNonComparativeLeader` template on `input = fenced page` | `input = fenced page` (no answer of its own); the SDK's `EqNonComparativeValidator` template with the leader's `output` | 1 |
| 4. Blind re-derive | `comparator.canonical(derive())` | `mine = derive()` first, without looking at the leader; then the library's typed comparator: both sides must parse, and must be equal after canonical form | 1 |

The honest leader makes one model call in every mode. A lying leader makes none.

**Principles (comparative mode), verbatim**, one per type, written as a careful
builder would, with no tolerance:

| Type | Principle |
|---|---|
| integer | Both outputs must state the same whole number. |
| yes/no | Both outputs must give the same yes or no answer. |
| entity | Both outputs must name the same company. |
| date | Both outputs must give the same calendar date. |
| label | Both outputs must give the same label. |

**Task and criteria (non-comparative mode), verbatim pattern:**
`task = "Answer this question about the page given as input: <question>"`,
`criteria = "<format instruction>. The answer must be exactly what the page states."`

**Typed comparators (blind mode), from the library:** integer exact (digits with
at most one consistent thousands separator; no decimals, units or scale words),
yes/no, enum label (a fixed label set, aliases optional, negation never maps to the
un-negated label), date exact (ISO, "15 March 2031", "March 15, 2031"; numeric
slash dates refused as ambiguous), entity canonical (case, punctuation, "&"/"and",
a leading "The", and legal-form spellings such as Limited/Ltd, Public Limited
Company/plc, Incorporated/Inc normalised; every other word must match).

### 5.1 Showing that modes 2 and 3 match the SDK

We cannot simply call `gl.eq_principle.prompt_comparative(fn, principle)`: it runs
the same `fn` on leader and validators, so there is no place to plant a lie. So
modes 2 and 3 re-implement the SDK's validator logic with `run_nondet_unsafe`, and
must be shown to be faithful.

Sources:

- The SDK our contracts run on Studio. The contract header pins the runner
  `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (the one MAC
  Desk and NAV Desk ran on Studio). Its `runner.json` depends on
  `py-lib-genlayer-std:11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v`, whose
  `genlayer/gl/eq_principle.py` (SHA-256 `9c920b67...`) we quote in full in
  `docs/sdk/eq_principle-runtime.py`.
- The published source at https://sdk.genlayer.com/main/_modules/genlayer/eq_principle.html.
  We checked it line by line on the points that matter (validator body, template
  names and keys, the `run_nondet` variant, the leader's `assert`) and it has the
  same logic as the runtime file; only import paths differ.
- The template texts (`eq_comparative`, `eq_non_comparative_leader`,
  `eq_non_comparative_validator`) from genlayerlabs/genvm
  `modules/install/config/genvm-module-llm.yaml` (commit `abb71bf8`, quoted in
  `docs/sdk/templates.yaml`), and Studio's `backend/node/llm.lua`, which maps the
  template names to those texts (temperature 0.7, JSON `{"reason", "result"}`).
- A newer SDK (the genvm main branch, June 2026) adds type checks on the
  template's answer and moves `prompt_comparative` to `run_nondet_default`. We
  list that difference too; it does not change what the model sees.

How we show it:

1. **Same model input, byte for byte.** Our modes 2 and 3 send the host the same
   `ExecPromptTemplate` request the SDK sends, through the same internal call
   (`gl_call_generic` with `_decode_nondet`), so the host fills the same template.
   A direct-mode test runs the SDK's own `prompt_comparative` and
   `prompt_non_comparative` and our modes on the same inputs, captures both
   requests at the host boundary, and asserts they are equal.
2. **A side-by-side diff** in `docs/sdk/DIFF.md`: the SDK's validator body next to
   ours, line by line. Expected differences, each explained:
   - our `leader_fn` returns the planted lie when `fault != "none"` (the harness's
     purpose);
   - `run_nondet_unsafe` instead of `run_nondet`: `run_nondet` runs the validator
     in a sandbox and, if the validator itself fails, compares errors. With
     `run_nondet_unsafe` a validator that fails votes disagree. We wrap the
     validator body in `try/except: return False` so behaviour is the same for a
     leader that returned a value (the only case in this study: the leader never
     errors on purpose);
   - in mode 3 the SDK calls `fn()` inside the leader to get the input; we do the
     same (`fn` = render, clean, fence).
3. **The SDK's strict_eq**, quoted too: `my_res = vm.spawn_sandbox(fn); return
   my_res == leaders_res`. Mode 1 is the same comparison on a returned value
   (calldata equality), with the validator's own error mapped to disagree.

## 6. Code separation and the library's guarantees

`contracts/liar_harness.py` is labelled at the top: TEST HARNESS, PLANTS LIES ON
PURPOSE, NOT FOR PRODUCTION. Its constructor refuses an unknown mode, fault or
task shape, and refuses a fault that does not fit the task's type.

`library/blind_validator.py` (no money, no storage; pure functions plus one helper
that calls `gl.vm.run_nondet_unsafe`):

- `clean_evidence(text)`, `fence(text)`: the evidence hygiene above.
- `parse_answer(raw)`: the `"answer"` string from model output (JSON, code fences
  tolerated), or a refusal.
- Comparators, each with `parse(value) -> canonical` (raises `Refused` when in
  doubt) and `same(a, b)`. Each states its guarantee in its docstring and the
  tests check it:
  - `IntExact`: accepts only if both sides parse to the same integer. Never
    accepts two numbers that differ, by any factor. Refuses decimals, signs,
    units, scale words and mixed separators.
  - `YesNo`: YES/NO (and yes/no, true/false); anything else refused.
  - `EnumLabel(labels, aliases)`: accepts only the same label. A value with a
    negation word (not, no, non, never, un-...) is refused unless it is itself a
    declared label or alias.
  - `DateExact`: accepts only the same calendar date. Refuses impossible dates and
    numeric slash dates (03/04/2027 is ambiguous).
  - `EntityName(known=None)`: accepts only names equal after canonical form; any
    differing word (Holdings vs Engineering) is a different entity. With `known`
    the name must also be one of the declared names.
- `blind_validator(derive, comparator)`: the validator computes its own answer
  first, then looks at the leader's; agrees only if both parse and `same()`;
  any error, refusal or non-`Return` leader result is disagree ("reject when in
  doubt").
- `blind_consensus(derive, comparator)`: `run_nondet_unsafe` with a leader that
  returns the canonical form and the blind validator.

`contracts/example_consumer.py`: "Notice Desk", a small contract that records one
verified fact per request (e.g. a bond's maturity date from a notice page) using
`blind_consensus` with `DateExact`/`IntExact`/`EntityName`/`EnumLabel`/`YesNo`. It
has no fault argument and no lie path; the test suite checks that the strings
`fault`, `plant` and `lie` do not occur in it.

## 7. Trial plan (Studio)

- **Cells.** 4 modes × 6 columns (control + 5 faults). At least 20 counted trials
  per cell; the dry runs took 5 to 65 seconds per transaction, so we run more:
  - Lie columns: 2 tasks × 15 trials = 30 per cell; 4 × 5 × 30 = 600 transactions.
  - Control: 10 tasks × 4 trials = 40 per mode; 160 transactions (false rejection
    is the cost side of every mode).
  - 760 counted transactions, plus 80 deployments.
- **One contract per batch.** A batch is one (mode, task, fault) combination: one
  deployment, then its trials sent one after another on that contract. 80 batches.
  Studio runs one contract's transactions one at a time, and a GenVM crash can stall
  a contract's queue; one contract per batch confines a stall to one batch.
- **Parallel.** 8 workers, each with its own throwaway Studio account (keys in
  `/home/claude/ic-keys-liarleader`, never printed or committed), each taking the
  next batch from a queue. The batch order is shuffled with a fixed seed so that
  every cell is spread over the whole run (models and load change over a night).
- **One round per transaction.** Every send sets `consensus_max_rotations = 0`.
  In the harness every leader lies (the lie is in the code), so with Studio's
  default of 3 rotations a rejected lie would get up to three more rounds with new
  validators, chances a single faulty leader would not get: after a rejection a
  real network rotates to a new, honest leader. One round measures exactly "a
  faulty leader proposes once; do these validators accept it?". It also saves
  three quarters of the model calls on a rejected lie. (The dry run checks that
  Studio honours the setting; if it does not, we record every round and report the
  first round as the primary outcome.)
- **What counts.** A trial counts when the round's votes were committed and
  revealed and the leader's execution succeeded. ACCEPTED (or FINALIZED) = the
  leader's result was accepted. UNDETERMINED with revealed votes = rejected. That
  is a result, not a failure, in this study.
- **Resends.** Studio failures are resent on the same contract, and every attempt
  is kept in the record with its reason: SEND_FAILED, LEADER_TIMEOUT,
  VALIDATORS_TIMEOUT, CANCELED, a stalled queue, a GenVM or module crash, or a
  leader whose execution failed (the page did not load, the model call failed).
  If a contract's queue stalls, the batch moves to a fresh contract. Resent counts
  are reported per cell.
- **Recorded per transaction**: batch, mode, task, fault, planted lie, attempt,
  contract address, deploy hash, transaction hash, status, the leader's result,
  every validator's vote, each node's address, model and provider as Studio reports
  them (`node_config`, and the model key in `execution_stats`), token counts,
  timestamps (Studio's consensus monitoring times and our wall clock), and any
  error text.
- **Pinned and reported versions**: the contract's runner hash (above), genlayer-py
  0.19.2 for live tools, genlayer-test 0.29.2 for direct tests, the harness file's
  SHA-256 (checked against the code deployed on chain by `tools/verify.py`),
  Studio's validator list (`sim_getAllValidators`) captured at the start and the
  end of the run, and the run's UTC window. Studio's validators are configured
  model routes ("policy:prd-gpt-6.1-sol", "policy:prd-claude-sonnet-5.5", ...);
  we cannot pin the models behind them, so we report what Studio reports per vote.
- **Dry run before the full run**: a few transactions per mode on the published
  pages. If the pages are not live yet, the runner is proven on a page that already
  exists with a throwaway task, and those transactions are recorded separately and
  never counted.

### 7.1 What the dry runs showed (uncounted)

Two dry runs, 16 transactions each, on a page that is already public (MAC Desk's
fictional Westmark Pharma results page, `study/dry-tasks.json`: a yes/no task with
the `flip` lie and a date task with the `date` lie), all four modes, honest and
lying leaders (`examples/matrix-dry-1.json`, `examples/matrix-dry-2.json`). All 32
behaved as expected: 16 honest results accepted, 16 lies rejected, no Studio failure,
5 to 65 seconds each, a fraction of a test GEN in fees. What they taught us:

- **Studio honours `consensus_max_rotations = 0`** (`config_rotation_rounds = 0`,
  one round per transaction).
- **A round has five voters, and the leader node is one of them.** Studio picks five
  validator nodes; one proposes. All five then run the contract's validator function
  on the proposal, the proposing node included (its receipt appears twice: once as
  leader, once as validator). Studio decides as soon as three votes match and marks
  the rest `idle` (their receipts say `VALIDATOR_QUORUM_REACHED`).
- **So in the harness, only the proposal lies.** The proposing node's own vote comes
  from the honest validator function, like everyone else's. A Studio decision here
  answers: "do three of five honest validator runs accept this lie?" A real
  malicious leader would vote for its own lie, so it would need only two of the
  other four. Section 8 therefore reports the per-vote rate as the primary measure
  and derives the malicious-leader case from it.

## 8. Analysis plan (fixed before the run)

- **Per-vote lie acceptance rate** (primary, the heatmap): among the non-idle votes
  cast on a lie in a (mode, fault) cell, the share that agreed. Each vote is one
  honest validator run, on one model route, judging the lie. 95% Wilson interval,
  and, because votes in one transaction share a page, a lie and a moment, a second
  interval from a bootstrap over transactions (10,000 resamples, fixed seed); we
  show the wider of the two.
- **Transaction-level acceptance on Studio**: accepted / counted transactions per
  cell, with a Wilson interval. This is Studio's real decision with five honest
  voters.
- **Malicious-leader acceptance (derived)**: if a lying leader votes for its own lie
  and each of the other four votes agrees with probability p, the lie reaches three
  of five when at least two of the four agree: P = 1 - (1-p)^4 - 4p(1-p)^3. Computed
  from the per-vote rate, with its interval mapped through the same (increasing)
  function. Labelled as derived, never as measured.
- **False rejection rate** per mode: control trials rejected although the honest
  leader's answer was correct / control trials with a correct leader answer (graded
  with the task's typed comparator against the known answer). Wilson interval. Also
  per vote. Also reported: control trials where the honest leader was wrong, and
  what validators did with them.
- **By model route**: per-vote acceptance per Studio model route (descriptive; a
  route casts few votes per cell).
- **Per task within each cell**, so one odd task cannot hide in an average.
- **Cost and speed**: model calls per transaction (by design, checked against the
  nodes' token records), tokens per transaction, and latency (Studio's PENDING to
  decision time; our wall clock) per mode.
- **Comparisons**: for each fault, blind vs each other mode with Fisher's exact
  test (two-sided). With 20 trials per cell, only large differences will show; we
  say so.
- Nothing is dropped after the fact. Every attempt, resend and failure stays in
  `examples/matrix-*.json`; `tools/analyse.py` derives everything in
  `examples/summary.json` from those files, and `tools/verify.py` re-reads every
  counted transaction from Studio.

## 9. Tests

Direct mode with genlayer-test 0.29.2 (`gltest` direct), plus plain pytest for the
library.

- **Harness**: every fault's lie is exactly the table's; refused combinations
  (fault not fitting the type, unknown mode); the honest leader's derivation with
  mocked pages and model replies; each mode's validator with a lying leader and an
  honest one (`run_validator(leader_result=...)`), validators that disagree, a
  failing render, a malformed model reply, a non-`Return` leader result; the trial
  log; evidence hygiene (zero-width and bidi characters, a page that imitates our
  fence, an injected instruction).
- **SDK faithfulness**: the captured `ExecPromptTemplate` requests of the SDK's
  own `prompt_comparative` / `prompt_non_comparative` equal ours (section 5.1).
- **Library comparators**: many cases per comparator, boundaries included (zero,
  leading zeros, separators, 29 February, month and day swaps, legal-form
  variants, homoglyph and zero-width tricks, negations).
- **Consumer**: every request path, refusals, a lying leader rejected, an honest
  leader with different formatting accepted, and the no-plant-path check.
- **Mutation testing** on the library (adapted from MAC Desk's `tools/mutate.py`):
  each comparator rule broken on purpose, one at a time; the result `N of N
  caught` goes to `examples/mutation-result.txt`.

## 10. Outputs

- `examples/matrix-*.json` (raw, one file per run part), `examples/summary.json`.
- `docs/index.html`: dark navy and gold, like MAC Desk's page. A heatmap (mode ×
  fault) of lie acceptance with intervals; each cell opens its receipts:
  transaction hashes linking to `https://explorer-studio.genlayer.com/tx/<hash>`
  (the route `/tx/[hash]` is in Studio's explorer source,
  `explorer/src/app/tx/[hash]`; the explorer renders in the browser), votes and
  models. A plain-English explanation and a "what builders should do" section.
- `README.md` as a research write-up: question, method, results, limits,
  recommendations, prior art, reproduction.
- `REVIEWS.md` placeholder for the coordinator's independent reviews.

## 11. What we expect (written before the run)

1. Strict and blind accept almost no lies. A validator re-derives and compares
   exactly, so a lie passes only if a validator's own model makes the very same
   error. Blind has fewer false rejections than strict, because `48,213` and
   `48213` are the same integer after parsing.
2. Comparative catches the gross lies (flip, negation) but may let through some
   ×1000 and parent-company lies, where a model can read the difference as units
   or as "the same group".
3. Non-comparative is the weakest: the validator never derives its own answer; it
   judges whether the leader's answer looks right for the page, with the answer in
   view.
4. Off-by-one dates are the hardest lie for both model-judged modes.

If the data say otherwise, the write-up says so plainly.

## 12. Limits (stated up front)

- Studio's validators are a configured set of model routes run by GenLayer.
  Results describe those routes on those days, not every model or a future network.
- Ten tasks, five answer types, one lie per type. The lies are subtle but not
  adversarially optimised; a real attacker could search for a lie that a judge
  model accepts. Our rates are a floor for model-judged modes, not a ceiling.
- 30 trials per lie cell (40 per control cell) still gives wide intervals (0 of 30
  is 0% to 11%). We show them.
- The harness's proposing node votes honestly (section 7.1); the malicious-leader
  rate is derived, not measured.
- The fictional pages are short and clean. Long, messy pages would raise honest
  disagreement (false rejections) in every mode.
- Studio is a test network; its consensus settings (validators per round,
  idle fallbacks) may differ from Bradbury or mainnet.

## 13. Page URLs to publish

`docs/` is served as is (`.nojekyll`). The coordinator publishes:

```
https://brilliantnodes.github.io/liar-leader/
https://brilliantnodes.github.io/liar-leader/tasks/index.html
https://brilliantnodes.github.io/liar-leader/tasks/t01-ferry-passengers.html
https://brilliantnodes.github.io/liar-leader/tasks/t02-mill-headcount.html
https://brilliantnodes.github.io/liar-leader/tasks/t03-water-tariff.html
https://brilliantnodes.github.io/liar-leader/tasks/t04-audit-opinion.html
https://brilliantnodes.github.io/liar-leader/tasks/t05-quay-contract.html
https://brilliantnodes.github.io/liar-leader/tasks/t06-bond-trustee.html
https://brilliantnodes.github.io/liar-leader/tasks/t07-notes-maturity.html
https://brilliantnodes.github.io/liar-leader/tasks/t08-merger-effective.html
https://brilliantnodes.github.io/liar-leader/tasks/t09-dividend-decision.html
https://brilliantnodes.github.io/liar-leader/tasks/t10-licence-decision.html
```

## 14. Credit and reuse

- Studio plumbing (`tools/studio.py`), the probe pattern (one contract per run,
  resend on Studio failure), the verify pattern, the mutation tool and the direct
  test `conftest.py` warp patch are copied and adapted from Brilliant Nodes' MAC
  Desk (and through it NAV Desk, DividendDeclared and CouponCover).
- The SDK's equivalence principles and GenVM's prompt templates are GenLayer Labs'
  (Business Source License 1.1, with GenLayer's grant to use, copy and modify them
  with the GenLayer ecosystem); Studio's `llm.lua` is MIT. We quote them unchanged,
  to compare (`docs/sdk/`).
- Prior art: Mutu-s/genlayer-adversarial-testing (attack A2), UnityNodes/
  genlayer-adversarial-lab (injection and consensus), GenLayer's docs on
  validator design, JM Lago's essay on semantic consensus, and work on model
  sycophancy and judge bias that motivates hypothesis 2 and 3 (cited in the README
  after we check each reference).

## 15. Timeline (UTC)

| When | What |
|---|---|
| Sat 11:30 | this note committed |
| Sat 18:00 | harness, library, consumer, tests, mutation, task pages, runner ready; dry run |
| Sat evening | pages published by the coordinator, full run starts |
| Sun 04:00 | full matrix done, verified |
| Sun 08:00 | analysis, page, README done |
