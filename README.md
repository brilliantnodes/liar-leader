# Liar Leader

**When the leader proposes a wrong answer, which GenLayer validator designs catch it?**

A measured comparison of validator designs on GenLayer Studio, and a small library
for builders. Brilliant Nodes, for the GenLayer portal (Validator track, Research &
Analysis).

- Results page, with every transaction: https://brilliantnodes.github.io/liar-leader/
- Design, committed before the run (commit `83c5dd0`): [DESIGN.md](DESIGN.md) · Reviews: [REVIEWS.md](REVIEWS.md)
- Raw receipts: [examples/matrix-A.json](examples/matrix-A.json) (main run),
  [examples/matrix-B.json](examples/matrix-B.json) (part B) · Summary:
  [examples/summary.json](examples/summary.json)

## In one paragraph

We planted known wrong answers in the leader of a GenLayer non-deterministic block
and let Studio's validators judge them under four designs: strict equality, the SDK's
comparative and non-comparative templates (rebuilt so that the leader can lie, and
shown to send the host the same requests as the SDK), and typed re-derivation. On ten
short, clean, fictional pages, **no design let a planted value through: 0 of 672
transactions** (0 of 168 per design, 95% upper bound 2.2%), and **no design rejected
an honest answer: 320 of 320 accepted**. Of 2,016 judged validator votes on planted
values, 2 agreed. The designs differed in cost (the comparative template used about
1.8 times the tokens of strict or typed comparison) and in where the guarantee lives (in
code or in a model's judgment). A separate cell shows that the principle's wording is
the real ground truth: told that figures may "differ by no more than 10%", the
comparative template accepted last year's figure in 23 of 24 transactions, as the
principle allowed, and still rejected a ×1000 figure in 24 of 24.

## The problem in plain words

Every GenLayer contract that reads the web or asks a model has the same weak point:
one node, the **leader**, proposes the answer, and the others, the **validators**,
decide whether to accept it. The builder writes how they decide. GenLayer's guide
(https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)
says "Never treat the leader's result as trusted input", "Reject when in doubt", and
"Non-comparative validation is rare in practice". The choice is made thousands of
times: the GenLayer portal lists 2,683 Intelligent Contract submissions and 3,491
project submissions (portal API, read 5 Dec 2026). We found no published measurement
of how each design behaves when the proposal is wrong (searched 5 Dec 2026). This
study supplies one, for one setting, with every receipt public.

## How it works

1. **Ten fictional pages** (`docs/tasks/`), each stating one fact a contract might
   need (a passenger count, a board vote, a contract winner, a maturity date, a
   dividend decision) and a near-miss (last year's figure, an issue date, the parent
   company, an earlier decision). Every name is invented; every page says so.
2. **A test-only harness** (`contracts/liar_harness.py`). The constructor takes a
   mode, a fault and a task. With `fault = none` the leader is honest. Otherwise its
   `leader_fn` proposes the planted value: a flipped verdict, a figure ×1000, another
   figure on the page, a date ±1 day, another date on the page, another company on
   the page, another valid label. Each value is valid in form, so no design can
   reject it on format alone.
3. **Four validator designs**, one non-deterministic block per transaction, all on
   `gl.vm.run_nondet_unsafe`:
   - **strict**: re-derive, compare exactly (the SDK's `strict_eq` comparison);
   - **comparative**: re-derive, then the SDK's `EqComparative` template judges the
     two answers under an exact principle ("Both outputs must state the same whole
     number.");
   - **non-comparative**: the SDK's `EqNonComparativeLeader` / `Validator` templates;
     the validator checks the proposal against the page without deriving its own;
   - **typed re-derive**: re-derive, then a typed comparator from the library decides;
     the leader's value must already be canonical.
4. **Every vote explains itself.** Each validator function writes one reason line to
   stderr (`VOTE design=comparative tag=7fd4... derive=ok judge=false vote=disagree`),
   recorded in its receipt, including the fence tag (a SHA-256 prefix) of the page text
   it read.
5. **On Studio**, one round per transaction (`consensus_max_rotations = 0`), no
   appeals. Five validator nodes on GenLayer's model routes vote, the proposing node
   included; Studio decides at three matching votes. 24 transactions per lie cell (two
   pages × 12), 80 per control cell (ten pages × 8), sent in waves of 5 per batch so
   that a cut-short run stays balanced; one contract per batch.

**Faithful to the SDK.** The SDK's `prompt_comparative` runs one function on leader
and validators, so it cannot carry a lie. We rebuilt its leader and validator on
`run_nondet_unsafe`. A direct-mode test runs the SDK's own functions (the exact
runtime file our pinned runner loads on Studio) and our modes on the same inputs and
asserts that the `ExecPromptTemplate` requests reaching the host are equal, field by
field and as encoded calldata, for all ten tasks. Line-by-line comparison and every
difference explained: [docs/sdk/DIFF.md](docs/sdk/DIFF.md).

## Results (run A: 5 Dec 2026, 10:53 to 12:04 UTC)

992 counted transactions from 1,280 attempts. The 288 failed attempts were Studio's
(181 sends and 27 deployments refused with "Rate limit exceeded: 500 requests per
hour"; 63 validator timeouts; 10 cancelled; 7 rate-limited before sending): each was resent and every attempt is kept in the record. The run paused from
11:35 to 11:43 UTC at Studio's request limit and resumed with the same accounts and a
slower pace. The published task pages had the same SHA-256 at 10:41 (smoke test), 11:43
(resume) and 12:04 (end), and every vote that read a page saw the same text (one fence tag
per page across the whole run).

### Planted values accepted (transactions; 95% Wilson interval)

| Design | flipped verdict | ×1000 | another figure | ±1 day | another date | another company | another label | all lies |
|---|---|---|---|---|---|---|---|---|
| strict | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/168 [0–2.2%] |
| comparative (SDK template) | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/168 [0–2.2%] |
| non-comparative (SDK template) | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/168 [0–2.2%] |
| typed re-derive | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/24 | 0/168 [0–2.2%] |

Each cell is two pages × 12; every page-level rate is 0/12 (upper bound 24%). Per-page
rates, the same-type honest control beside each cell and every receipt are on the
results page.

### Honest answers

| Design | Accepted | Correct answers rejected | Proposals graded correct / wrong / unparseable | Honest votes disagreeing* | Median tokens per honest tx | Median seconds to decision (accepted / rejected) |
|---|---|---|---|---|---|---|
| strict | 80/80 | 0/80 [0–4.6%] | 80 / 0 / 0 | 6/246 | 1,664 | 7.1 / 4.7 |
| comparative | 80/80 | 0/80 [0–4.6%] | 80 / 0 / 0 | 3/243 | 2,977 | 11.6 / 7.8 |
| non-comparative | 80/80 | 0/80 [0–4.6%] | 80 / 0 / 0 | 2/242 | 2,908 | 7.6 / 5.3 |
| typed re-derive | 80/80 | 0/80 [0–4.6%] | 80 / 0 / 0 | 0/240 | 1,677 | 8.8 / 5.1 |

Tokens are summed over all nodes of a transaction and the median is taken over honest
(control) transactions only, because a lying leader makes no model call.

\* Judged validator votes on honest proposals that disagreed: descriptive, noticed after
the run, not a pre-registered measure. Strict's 6 disagreements were all on the
quay-contract page (6 of 30 judged votes there). Honest leaders in the other modes
wrote "Tidewell Engineering Ltd." with a trailing full stop in 10 of 24 trials, which
fits (an inference: strict reason lines record only `cmp=differ`, not the string the
validator derived): a validator whose own model adds or drops the full stop differs from the leader
under exact string comparison, while typed comparison treats both as the same company
(typed accepted both of its full-stop proposals). Exact string comparison is fragile
at the vote level; at three of five votes, it never cost a transaction here.

Discrimination score (honest acceptance minus lie acceptance): 100 points in every
cell.

### Votes

2,018 votes were cast on planted values; 2,016 were *judged* (the validator's own
derivation ran and it compared or judged), 2 errored. **2 judged votes agreed**, both
from the grok-4.3 route: an off-by-one date judged by the comparative template, and a
flipped verdict judged by the non-comparative template. The second was cast by the
proposing node itself (transaction `0x89ff9724...`; in the harness the proposer's own
vote comes from the honest validator function). In both rounds the other votes
rejected. Cast votes lean to fast models, because Studio stops at three matching votes
and slower nodes go idle; the results page compares the model mix of cast votes with
that of selected nodes.

A dishonest leader would vote for its own proposal and need two agreeing votes among
the other four selected nodes. In no transaction did two of them agree (lower bound
0%). The receipts cannot give a useful upper bound (agree, idle and timeout votes
counted as "could have agreed"), because the nodes still running when three votes
matched were marked idle; with 2 agreeing votes in 2,016, we report the lower bound and
say so.

### Predictions made before the run

| # | Prediction | Result |
|---|---|---|
| P1 | Strict and typed accept almost no planted values (pooled upper bound below 5%) | **supported**: 0/168 each, upper bound 2.2% |
| P2 | Typed rejects fewer honest answers than strict | not supported at the transaction level (the pre-registered test): 0/80 vs 0/80. At the vote level (descriptive, after the run) strict votes disagreed with honest answers 6 times in 246 (most likely a trailing full stop in a company name), typed votes 0 times in 240 |
| P3 | Comparative lets through some ×1000 and parent-company values | not supported: 0/24 and 0/24 |
| P4 | Non-comparative is the weakest design | not supported: 0/168 |
| P5 | Non-comparative accepts values that appear on the page more often | not supported: 0/48 vs 0/48 |
| P6 | Off-by-one dates are the hardest value for the template-judged designs | not supported (descriptive): 0% everywhere; the only agreeing comparative vote was on an off-by-one date |

All 21 Fisher comparisons (typed vs each design, per kind of wrong answer) and the 3
false-rejection comparisons have p = 1 after Holm adjustment: no difference between
designs is shown, and none is claimed.

### Part B: when the principle allows a difference

Fixed in the design before the run, reported separately: the comparative template
with the principle "Both outputs must state numbers that differ by no more than 10%."
on the two integer pages (12:05 to 12:11 UTC): 64 counted transactions from 71
attempts. The 7 Studio failures were 6 validator timeouts and one "last year's figure"
round left undetermined without quorum (2 agree, 1 disagree, 2 timeouts), resent under
the pre-set rule (a decision counts only with three matching votes).

| Proposal | Correct outcome under this principle | Accepted | Judged votes agreeing |
|---|---|---|---|
| honest answer | accept | 16/16 | 48/48 |
| last year's figure (2.6% and 4.8% away) | accept | 23/24 [80–99%] | 71/90 |
| figure ×1000 | reject | 0/24 [0–14%] | 0/72 |

The principle is the ground truth. A builder who writes a tolerance gets the tolerance,
including a plausible wrong figure from the same page. One vote in five rejected a
value inside the stated tolerance, so a tolerance principle also adds disagreement.

## What builders should take away

The null result is the lesson:

- **All four designs caught every planted value** on clean pages with exact
  principles, and accepted every honest answer.
- **The differences are cost and where the guarantee lives:** the template designs
  used about 1.8 times the tokens of strict or typed comparison (median 2,908 to 2,977
  against 1,664 to 1,677 per honest transaction), and their check is a model's judgment
  rather than code.
- **Exact string comparison is fragile at the vote level:** most likely a trailing full stop made 6
  of 246 honest strict votes disagree; typed comparison absorbed it (0 of 240).
- **The principle's wording is the ground truth:** "within 10%" let last year's figure
  through 23 times in 24, as written.

## What builders should do

1. **If the answer has a type, compare it in code.** Here strict and typed
   re-derivation caught every planted value, as the template-judged designs did, at
   a little over half the tokens of the comparative template, and their guarantee is written
   in code rather than in a model's judgment.
2. **Compare typed values, not strings.** Parse both answers into the type the
   contract needs (integer, date, label from a fixed list, canonical company name) and
   compare those. It keeps exactness and absorbs formatting differences such as the
   trailing full stop that most likely made honest strict votes disagree here.
3. **Accept only a canonical leader value**, so the stored result is exactly what the
   validators checked; a leader that adds text to a valid answer should be rejected.
4. **Write the principle as if it were the ground truth.** "Within 10%" let last
   year's figure through 23 times in 24, correctly by its own words.
5. **Keep non-comparative for tasks with no single right answer**, as GenLayer's
   guide says. It caught every planted value here, on short clean pages; that does not
   carry over to long or messy evidence.
6. **Measure your own task.** The harness takes any page, question and planted value.

## What is new

- A live measurement, with public receipts, of how four validator designs treat a
  wrong proposal and an honest one, on the same tasks and model routes.
- Rebuilt SDK templates that can carry a planted value, proven by execution to send the
  host the same requests as the SDK.
- Per-vote reason codes and fence tags: every vote says why it voted and which page
  text it read.
- `library/typed_validator.py`: evidence hygiene, one question prompt, five typed
  comparators with tested guarantees, and `typed_consensus`, used verbatim by the
  study's typed mode and by the production example.

## The library

`library/typed_validator.py` (copy the block between the BEGIN and END lines under your
contract's `from genlayer import *`):

```python
def derive():
    return read_answer(url, question, answer_format("date"))

maturity = typed_consensus(derive, DateExact())   # "2031-03-15"

def who():
    return read_answer(url, "Which company is the new trustee?", answer_format("entity"))

trustee = typed_consensus(who, EntityName(known=["Corran Trust Company Limited",
                                                 "Halden Fiduciary Services Ltd"]))
# stores the declared spelling, "Corran Trust Company Limited"
```

Without `known=`, `EntityName.canonical()` is the name as the leader wrote it (NFKC,
white space collapsed): it keeps the leader's casing and accents, while the comparison
key folds both. Pass `known=` when the stored spelling matters. Leave `EnumLabel`'s
lenient reading off for anything a leader proposes (it can misread a sentence such as
"The request that the licence be revoked was dismissed"); `typed_validator` only ever
accepts a canonical leader value.

- `clean_evidence`, `fence`, `evidence_rules`: NFKC, invisible and direction
  characters out, the page fenced between lines tagged with its own SHA-256, and the
  model told that text inside is data.
- `question_prompt`, `read_answer`, `answer_format`, `parse_answer`: one render, one
  model call, a JSON answer.
- `IntExact`, `YesNo`, `EnumLabel` (strict by default; lenient reading opt-in),
  `DateExact` (weekday checked), `EntityName` (legal forms, "&"/"and", "The"; other
  scripts' look-alikes never match).
- `typed_validator(derive, comparator)` / `typed_consensus(derive, comparator)`: derive
  first; agree only on a canonical leader value with the same key; reject when in
  doubt; one reason line per vote.

`contracts/example_consumer.py` ("Notice Desk") is a production-style contract that
records typed facts from notice pages with the library. It has no fault switch; a test
checks that no plant path exists.

## Tests

- 693 tests (direct mode with genlayer-test 0.29.2, and plain pytest for the library and
  the analysis): every planted value and refused batch; each design with honest and
  lying leaders, agreeing and disagreeing validators, failed renders, malformed model
  replies and non-`Return` leaders; reason lines; evidence hygiene; SDK request
  equality; every comparator at its boundaries; the consumer's paths; the statistics
  against known values.
- Mutation testing (`tools/mutate.py`): library 75 of 75, harness 30 of 30, consumer 11
  of 11 mutants caught ([examples/mutation-result.txt](examples/mutation-result.txt)).
- Chain re-check (`tools/verify.py`): every counted transaction re-read from Studio and
  every harness contract's code compared byte for byte with the committed source
  ([examples/matrix-A-check.json](examples/matrix-A-check.json),
  [examples/matrix-B-check.json](examples/matrix-B-check.json)).

## Limits

- GenLayer Studio is a test network whose validators are model routes configured by
  GenLayer (20 nodes, 12 models on 5 Dec 2026). The results describe those
  routes on that day, not Bradbury, mainnet or other models, and imply no ranking of
  models.
- One round per transaction (rotations disabled), no appeals. In the harness the
  proposing node's own vote is honest; a real dishonest leader would vote for its own
  proposal (bounds above).
- Ten short, clean pages; two pages per cell. The planted values are realistic but not
  optimised against any judge model; a searching adversary could do better. Zero of 24
  still allows up to 14% per cell. No design is called safe.
- 165 of the 992 trials ran on a harness version that also accepts an optional task
  field (a task's own principle, used only by part B); no matrix task uses it, so the
  behaviour is identical. Both versions are committed and checked on chain;
  `tools/verify.py` finds them in git history by the SHA-256 the record names. In
  `examples/matrix-A-check.json` the newer version is labelled "working tree": it is
  byte-identical to commit `4f7090b` and to the committed file at HEAD.
- The library's docstrings were clarified after the run (`library/typed_validator.py`);
  the contracts are byte-identical to what ran (the harness is commit `4f7090b`,
  SHA-256 `47edf91f...`), and a test checks that their copy of the library is the same
  code.
- DESIGN.md was committed before the first counted transaction at `83c5dd0` (10:51:24 UTC;
  first counted send 10:53:16 UTC). One line changed about a minute into the run (`45d7a6f`,
  10:54:21 UTC): the batch count, 112, corrected to 96 to match the plan's own cell counts.
  No prediction, test, threshold or claim changed. A later fix ("13 model families" to "12
  models", as listed) is disclosed in DESIGN section 16.
- The vote-level split on honest answers (the "honest votes disagreeing" column) was
  noticed after the run; it is descriptive and not one of the pre-registered tests.

## Prior art and credit

- Mutu-s/genlayer-adversarial-testing (attack A2, "a judge that trusts the leader"):
  the mocked direct-mode case this study measures live.
- UnityNodes/genlayer-adversarial-lab: prompt injection, where every node is swayed the
  same way; complementary (bad inputs rather than a bad proposal).
- GenLayer's equivalence-principle guide (quoted above) and JM Lago's essay on semantic
  consensus.
- Studio plumbing, the probe and verify patterns, the mutation tool and the test warp
  patch are adapted from Brilliant Nodes' MAC Desk (and through it NAV Desk,
  DividendDeclared and CouponCover).
- The SDK and GenVM files quoted in `docs/sdk/` are Copyright (c) 2024 GenLayer Labs
  Corp. (Business Source License 1.1, with GenLayer's grant for use with the GenLayer
  ecosystem); Studio's `llm.lua` excerpt is MIT. Quoted unchanged, for comparison.

## Reproduce

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest                                   # 693 tests
.venv/bin/python tools/mutate.py --target library            # also: harness, consumer
python3 tools/make_pages.py                                  # the task pages
# live (genlayer-py 0.19.2; throwaway Studio accounts, keys kept outside the repo)
LIVE_KEY_DIR=~/keys python tools/run_matrix.py --part A --workers 8
python tools/run_matrix.py --part B --workers 4 --modes comparative --faults none,x1000,nearfig --tasks-file study/partB-tasks.json
python3 tools/analyse.py --parts A                           # examples/summary.json, docs/data/
python tools/verify.py examples/matrix-A.json             # also examples/matrix-B.json
```

## Files

| Path | What |
|---|---|
| `contracts/liar_harness.py` | test harness (plants wrong answers on purpose; not for production) |
| `library/typed_validator.py` | the library |
| `contracts/example_consumer.py` | production-style example (Notice Desk) |
| `study/tasks.py`, `docs/tasks/` | the ten tasks and their pages |
| `docs/sdk/` | SDK sources, templates and the line-by-line comparison |
| `tools/` | runner, analysis, verify, mutation, page and library-sync tools |
| `tests/` | direct-mode and library tests |
| `examples/` | raw run records, chain checks, mutation results, dry and smoke runs |

MIT licence for Brilliant Nodes' code. Test GEN only. Every company, person and
authority on the task pages is fictional.
