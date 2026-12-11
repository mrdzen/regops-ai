# SPEC-004: A/B/C Evaluation on a Fresh Unseen Dataset

Status: Done
Date: 2026-12-10

Product spec: `.ai/specs/PRODUCT.md` §3.1, §7, §9

## TLDR

Run the next fresh blind eval (eval4) on 38 new cases (30 from the seeded Item 4.02 pool, 8 controls) and score
three strategies on the same cases, the same cached documents and the same golden answers: A (deterministic
pipeline, `baseline-a-v1.3`), B (the agent with one research cycle) and C (the agent of SPEC-002/003). The run
tests the core hypothesis of PRODUCT.md §1: does the agent confirm more corrections than the baseline without
adding a wrong answer, and at what cost. It also measures what earlier specs left for it: the value rule's own
effect, search misses, and how often a `quoted` cause does not support its claim. No decision rule, prompt or
data-layer behaviour changes; the new code is a scorer that writes reproducible score artifacts and one timing
field in the agent report.

## Decisions

- **Strategy B is the existing agent with `--max-cycles 1`** (a single-pass agent, labelled so in every table; no
  new code). It measures whether the loop adds anything over one pass. A classical top-k one-shot RAG is not built:
  with one fixed search and the same rules it cannot move a status beyond baseline A. B is an eval configuration
  only; the product runs C. Needs a PRODUCT.md §7 status note (asked for first) — user (2026-12-10), SPEC-002
  Decisions.
- **Dataset: 30 positives + 8 controls, `as_of` 2026-06-30** (unchanged from eval3, so
  `spikes/001-sec-edgar/eval2/doc_tool.py` is used as it is). The pool has 61 unused companies after index 57; the
  31 not selected stay untouched as the reserve for the next fresh eval (for example of a pipeline that gives the
  model a larger role). Only "values differ, no confirming passage" refusals are in the agent's reach (4 of 69 seen
  cases), so about 2 cases are expected where the strategies can differ; no statistical claim is made — user
  (2026-12-10), PRODUCT.md §7, §8.
- **Causes are in the golden answers and are hand-scored.** The blind annotators also record the cause the company
  disclosed: a short statement, the accession and a verbatim quote (`null` when no cause is disclosed). After the
  run each kept cause claim of B and C is scored against it as `supports`, `does_not_support` or
  `other_correction`. The scores are drafted from the cited passages; the product owner judges every disputed claim
  and every `quoted` claim scored `does_not_support`. The share of `quoted` claims that do not support their claim
  is the trigger for a verifier model — user (2026-12-10), PRODUCT.md §7, SPEC-003 Notes for SPEC-004.
- **Strategy A is also run at `baseline-a-v1.2`** (reported as "A-1.2", before the value rule) to show the value
  rule's own effect on unseen cases. It runs from a separate git worktree of that tag, after the `baseline-a-v1.3`
  run, in `--mode offline` against the same `fixtures/raw/` cache, so it reads the same document snapshot and makes
  no SEC request. The headline strategy A stays `baseline-a-v1.3` — user (2026-12-10), SPEC-003 Notes for SPEC-004.
- **B and C use production routing** (no `--force-agent`): the agent runs when baseline A gives
  `insufficient_evidence` or `confirmed_correction`; `no_correction_found` and `not_comparable` take the
  deterministic path with no model call and are reported as such. Cost and latency per case are therefore the ones
  a user would see — user (2026-12-10), SPEC-002 Decisions.
- **B and C are each run three times; A once** (A is deterministic on a fixed cache). The headline is run 1; runs 2
  and 3 are scored for status and delta only and report the spread: the number of cases whose status or
  confirmation differs between runs. Causes are hand-scored for run 1 only — user (2026-12-10), PRODUCT.md §7
  ("where possible, repeat runs").
- **Spend ceilings.** Model `gpt-5.4-mini-2026-03-17` (the model of the SPEC-002/003 live batches; recorded in
  `freeze.json`), per-run limit $0.20, `--batch-usd 8` for each of the six runs of B and C (worst case $7.60 per
  run and $45.60 in total; expected about $5 in total at about $0.02 per case). `SEC_TOTAL_BUDGET=3000` for this
  eval (the cumulative counter is at 1,066, above the default 2,000 after this eval; eval3's system run cost 310
  uncached requests for 25 cases, about 12 per case, so about 470 are expected for A plus at most 15 per
  agent-routed case for B and C, about 800–1,000 in total; 3,000 leaves a margin); the rate stays 2 requests per second. The cases and ceilings are named again before each live run — user
  (2026-12-10), `AGENTS.md` Ask First.
- **Protocol: `fresh-eval`** (`.ai/skills/fresh-eval/SKILL.md`): freeze, selection by rule, blind golden, blind system
  run, score, human spot-check. This spec only states the differences from eval3 — PRODUCT.md §3.1, `AGENTS.md`.
- **Location: `benchmarks/eval4/`** (cases, selection, freeze, golden, results per strategy, score, findings) —
  `fresh-eval` skill, PRODUCT.md §9 target layout. `spikes/001-sec-edgar/` is frozen and is not written to.
- **Code under test:** `baseline-a-v1.3` plus Phase 1 of this spec (scorer, `duration_s`), tagged `eval4-freeze`.
  Phase 1 changes no status, delta, evidence or prompt, which the offline replay shows. Strategies A, B and C run
  from that one commit — SPEC-003, SPEC-008 Decisions.
- **Dev and holdout:** the 69 seen cases are the development set; eval4 is the holdout. No pipeline, prompt or rule
  change between the freeze and the score — PRODUCT.md §7, `.ai/lessons.md` ("Score a changed pipeline only on
  unseen cases").
- **Positives** are the next pool items after index 57 of `spikes/001-sec-edgar/eval/candidate_pool.json`, skipping
  only companies used in an earlier case set (66 CIKs); **controls** are a new seeded sample by the eval3 rule —
  `fresh-eval` skill, `spikes/001-sec-edgar/eval3/controls.json`.
- **One document snapshot for all strategies:** A runs first and fills the `SecClient` cache; B and C read the same
  cache and may add requests inside the per-case budget (at most 15 extra per case, SPEC-002) — `src/sec_client.py`.
- **The scorer lives in `src/evaluate.py`**, the only module allowed to read golden files (`AGENTS.md` Never). It is
  written and tested before the freeze; its regression test is that it reproduces
  `spikes/001-sec-edgar/eval3/score.json` from the stored eval3 results. It generates the result tables of the
  findings from `score.json` and checks the denominators — PRODUCT.md §7. No eval3 scoring script exists in the repo.
- **Outcomes** are `correct` / `safe_miss` / `wrong` as in eval3, with delta tolerance ±$1 only for documented
  rounding differences; exact and within-tolerance matches are counted separately — `fresh-eval` skill,
  PRODUCT.md §7, `docs/errata/ERRATUM-001-EVAL3-COUNTS.md`.
- **Also measured** (SPEC-003 Notes for SPEC-004): confirmations that only the value rule accepts (cases confirmed by
  A and not by A-1.2); search misses (the confirming passage was in a visible filing and the agent did not register
  it); `quoted` claims whose quote does not support the claim; the refusal class of every safe miss of A. Cost, tokens, tool calls, SEC requests and latency per strategy come from the run reports.
- **The hypothesis criterion is fixed before the run** — user (2026-12-10):
  - *Held:* in run 1 strategy C gives at least one correct confirmation that A does not give, that same case is
    confirmed in at least two of C's three runs, and in none of the three runs C gives a wrong answer that A does
    not give.
  - *Not shown on this sample:* every other result without a new wrong answer, including "C adds nothing". The word
    "refuted" is not used: one or two cases in reach are expected.
  - *Failed:* C gives a wrong answer that A does not give, in any run.
  - *Threshold for A* (ADR-001, PRODUCT.md §3.1): any false confirmation by A, or `insufficient_evidence` in more
    than 40% of A's 38 answers (16 or more), stops the expansion of the live scope; the decision is recorded in the
    findings.
  - B against C, cause accuracy, cost and latency have no threshold; the actual values are published.
- **No one-off code in the repo.** Runs use the existing CLIs (`src.investigate`, `src.agent.run`). Helpers for
  selection and for merging golden parts are run from a scratch directory and are not committed; their outputs are
  committed together with the rule and the log, as in eval3. The `baseline-a-v1.2` worktree is removed after its
  run — user (2026-12-10).
- **Latency is reported for B and C only**, from a new `duration_s` field of the agent report. All strategies read a
  warm document cache, so the figure is model and tool time, not SEC download time; strategy A's time is not
  reported — PRODUCT.md §7, `src/agent/graph.py` (`build_report` has no timing field).
- **The golden drafting and the system have separate SEC counters:** `doc_tool.py` charges `GOLD_<case>`, the
  system charges `<case>`, so annotators cannot exhaust a case's 60-request budget —
  `spikes/001-sec-edgar/eval2/doc_tool.py`.
- **Not in this spec:** relaxing the Item 4.02 rule, rounding tolerance, vector search, a verifier model. Each is
  decided after this eval from its data — SPEC-003 Decisions.

## Problem

The agent has no unseen measurement. It was developed on the 69 seen cases; its only live batches ran on 8 and 4 of
them (SPEC-002 Phase 4.2, SPEC-003 Phase 3). The quotable unseen figure (eval3: 18 of 25 correct, 0 wrong) belongs
to an older strategy A, before the SPEC-001 guards and the SPEC-003 value rule, and PRODUCT.md §7 forbids carrying
it over to the agent. Four decisions wait for fresh data: relaxing the Item 4.02 rule, a rounding tolerance, vector
search and a verifier model (SPEC-003 Decisions). Earlier evals were scored by hand: no scoring script is in the
repo, and the eval3 aggregates needed an erratum (`docs/errata/ERRATUM-001-EVAL3-COUNTS.md`).

## Approach

### Strategies and runs

| Label | What runs | Runs |
|---|---|---|
| A | deterministic pipeline at `eval4-freeze` | 1 |
| A-1.2 | the same pipeline at `baseline-a-v1.2` (no value rule), from a worktree of the tag | 1 |
| B | agent, one research cycle | 3 (`b-run1`..`b-run3`) |
| C | agent, default limits (6 cycles) | 3 (`c-run1`..`c-run3`) |

The exact commands, frozen with the spec (`E=benchmarks/eval4`, `CF=$E/cases_eval4.json`; stdout and stderr go to
`$E/logs/<label>.log`). Every run names its case file, output directory and fetch-log directory, so no run writes
to `results/` or mixes with another run:

```bash
# A
uv run python -m src.investigate --all --cases-file $CF --mode live --no-llm \
  --out $E/results/a --results-dir $E/logs/a
# A-1.2, from the worktree ../eval4-a12 of baseline-a-v1.2 (its fixtures/raw is a link to the main cache);
# absolute paths point back into the main checkout
uv run python -m src.investigate --all --cases-file $MAIN/$CF --mode offline --no-llm \
  --out $MAIN/$E/results/a-1.2 --results-dir $MAIN/$E/logs/a-1.2
# B, run N (N = 1, 2, 3)
uv run python -m src.agent.run --all --cases-file $CF --mode live --model live --max-cycles 1 --batch-usd 8 \
  --out $E/results/b-runN --results-dir $E/logs/b-runN
# C, run N
uv run python -m src.agent.run --all --cases-file $CF --mode live --model live --batch-usd 8 \
  --out $E/results/c-runN --results-dir $E/logs/c-runN
```

Both CLIs join these paths onto their repo root with `ROOT / path`, so an absolute `$MAIN/...` path is used as it
is and A-1.2's files land in the main checkout.

Order: A, A-1.2, then B and C alternating by run (B1, C1, B2, C2, B3, C3) on one day, so a provider-side change
would touch both. A runs first and fills the `SecClient` cache; every later run is cache-first. A-1.2 runs in
`--mode offline` with the worktree's `fixtures/raw` linked to the main cache: fetching code is identical between the
two tags (`git diff baseline-a-v1.2 baseline-a-v1.3 -- src` touches only `investigate.py`, `agent/graph.py` and
`agent/prompts.py`), so an `OfflineMiss` there is a finding, not an expected event.

### Layout (`benchmarks/eval4/`)

```text
freeze.json            # sha256 of src/**/*.py and uv.lock, commit, tag, model, prompt and graph versions, limits
cases_eval4.json       # public inputs only, eval3 shape, `selection` block per case
selection.json         # pool indexes, every skip with its rule, the reserve (untouched pool indexes)
controls.json          # seed, rule, pick and rejection log
GOLDEN_BRIEF.md        # eval3 brief + cause field + updated forbidden list
golden_parts/*.json    # one file per annotator
golden.json            # merged; read only by src/evaluate.py
results/a/ results/a-1.2/ results/b-run{1,2,3}/ results/c-run{1,2,3}/
logs/                  # redirected stdout/stderr and the SEC fetch log of each run (`--results-dir`)
score/<label>.json     # one per run, eval3 shape plus the fields below
cause_scores.json      # hand scores of run-1 cause claims (written after status scoring)
summary.json           # all strategies, spread, hypothesis criterion, ADR threshold, costs
RESULTS.md             # generated from summary.json; never edited by hand
EVAL4_FINDINGS.md      # protocol log and interpretation
```

### Scorer (`src/evaluate.py`, new `--score` mode)

- Reads `golden.json` and one results directory; accepts both report shapes (baseline per-case output and agent
  report) through one small adapter that returns status, delta, confirming evidence ids, baseline status, cost and
  counters. It knows nothing about strategy names, so a later strategy is scored by the same code.
- Outcome per case, as in the `fresh-eval` skill: `correct`, `safe_miss`, `wrong`. A run that produced an error file
  or no file is `error`: a technical outcome, counted separately and never as a safe miss (PRODUCT.md §5). Deltas
  are `Decimal`; a delta within ±$1 of golden is `correct` with `match: within_tolerance`, an equal delta is
  `match: exact`; the two are counted separately.
- `summary.json`: counts per strategy with denominators; answered-only quality; controls; A against A-1.2; B and C
  against A (cases gained, lost, wrong); spread across the three runs; the hypothesis criterion and the ADR
  threshold evaluated by code from the Decisions above; cost, tokens, tool calls, SEC requests and `duration_s`
  (median and p95 with n); cause-score aggregates when `cause_scores.json` exists.
- A check fails the command when denominators do not add up (cases in golden = cases scored = sum of outcomes).
- The existing spike aggregation of `src.evaluate --results` is untouched.

### Golden answers

The eval3 brief, with: paths under `benchmarks/eval4/`; the forbidden list extended (`benchmarks/eval4/results/`,
`logs/`, `score/`, every earlier eval directory, `results/`, `golden/`, `fixtures/`); and one more field per case,
`cause`: `{"statement", "accession", "quote"}` for the disclosed cause of this line's correction, or `null` when
none is disclosed. Three blind annotator agents, 12 or 13 cases each, SEC only through `doc_tool.py --case <ID>`.

### Hand-scored parts (after `score/` is written)

- **Causes (run 1 of B and C).** Each kept claim gets `supports`, `does_not_support` or `other_correction` against
  the golden cause and the cited passage. Reported: claims by label, split by the code label (`quoted` /
  `cited_unverified`); cases with at least one supporting claim over positive cases with a disclosed cause.
- **Search misses.** For every case where golden is `confirmed_correction`, C's run 1 is not, and baseline A's
  comparison is `candidate_discrepancy`: is the golden evidence passage in a filing the agent could read, and did
  the agent register it? Classes: `rule_refused` (registered, `decide` did not accept), `search_miss` (readable,
  not registered), `not_reachable` (not in a readable filing).
- **Refusal classes of A.** Every safe miss of A gets one class from its `reason` and `limits`: Item 4.02 block,
  rounding, strict confirmation, single version, tagging flag, rename or merger guard, other. This is the list of
  places where a rule could later be replaced or relaxed, with a count for each.
- **Human spot-check** (product owner): every `wrong`, every confirmation on a former SPAC or renamed CIK, every
  low-confidence golden, every case confirmed only by the value rule, every case C or B confirms and A does not.

### Blind-run rules

- Between the freeze and the last `score/` file: no edit under `src/`, no view of `results/` or `logs/`. Only exit
  codes and file counts (including the count of `*.error.json`) are read.
- A case with an error file is re-run once with the same command for that case, still blind; what remains is scored
  `error`.
- **Model spend cap of $10 for all six B and C runs (temporary, by hand; user 2026-12-10).** `--batch-usd` only checks
  the worst case before a run starts and does not stop a run on actual spend, and the frozen code is not changed for
  this. After each B or C run only the last line of its log, `batch cost X USD`, is read (it holds no answer). The
  next run starts only if the spend so far plus twice the most expensive run so far stays within $10; otherwise the
  runs stop and the product owner decides. The spend of every run is recorded in the findings.
- No case is dropped or re-selected after the first system run.

**Rejected alternatives:**
- A classical top-k one-shot RAG for B — new code whose statuses equal A's by construction.
- Marking value-rule confirmations by re-running `value_confirms` in the scorer — replaced by the A-1.2 run (user).
- A standalone scorer under `benchmarks/` — golden files may be read only by `src/evaluate.py`.
- All 61 pool companies now — leaves no unseen reserve for a changed pipeline.

## PRODUCT.md Differences

| PRODUCT.md | This spec | Needs |
|---|---|---|
| §7: B is one-shot RAG with a fixed top-k | B is the agent with one research cycle | status note in §7 (ask first) |
| §7: latency for all strategies | B and C only, on a warm cache | stated in the results |
| §7: 10 manually verified cases for the first release | 38 blind-annotated cases; the product owner verifies the risk list by hand | none |
| §9: `SPEC-004` "dataset, three-strategy experiment, reproducible score artifacts" | as listed, plus the A-1.2 run | none |

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| Money is `Decimal` | The scorer parses golden and system deltas as `Decimal` from strings; the ±$1 tolerance is a `Decimal`; costs stay `Decimal`. |
| All SEC HTTP through `SecClient` | Runs use the existing CLIs; annotators use `doc_tool.py`; the scorer does no I/O beyond local files. |
| Deterministic decision; LLM explains only | No change to `decide`, prompts or tools; `duration_s` is an output field. |
| As-of inclusive | Cases carry `as_of` 2026-06-30; `doc_tool.py` enforces the same date for golden. |
| Only the six statuses | The scorer rejects an unknown status; `error` as an outcome is the existing `error` status. |
| Golden read only by `src/evaluate.py` | The scorer is in that module; tests use synthetic golden data, and the regression test calls the module. |
| Budgets (60 per case, total) | `SEC_TOTAL_BUDGET=3000` approved for this eval; rate 2 requests per second; per-case budget unchanged. |
| Never tune on seen cases, never view fresh output early | Blind-run rules above; 31 pool companies stay in reserve. |

## Eval Predictions

No behaviour change, so no seen case may move: the offline replay of every seen case file at `eval4-freeze` equals
`baseline-a-v1.3` in status, delta and confirming ids.

Predictions for the 38 unseen cases, written before selection (rates from the seen sets; the eval3 set scored at
today's code is a seen figure, used only as a prior):

| Measure | Prediction | Basis |
|---|---|---|
| A: wrong answers | 0 | eval3 frozen: 0 of 25; guards added since |
| A: correct | 24–30 of 38 | eval2 52%, eval3 72% frozen |
| A: `insufficient_evidence` share | 25–40% (threshold: over 40%) | eval2 40%, eval3 28%; the threshold may trigger |
| A: controls correct | 7 or 8 of 8 | eval3 5 of 5; one seen control now refuses on the tagging flag |
| A against A-1.2 | 0–2 more confirmations, none wrong | 2 of 69 seen (E13, E45) |
| C against A, run 1 | 0–2 more correct confirmations, no new wrong | 1 of 69 seen moves by the agent (E16) |
| B against C | same status in at least 37 of 38 | search reach differs only in cycles |
| Spread | status differs between runs in at most 2 cases | not measured before |
| `quoted` claims scored `does_not_support` or `other_correction` | 5–20% | 1 of 14 in the SPEC-003 batch |
| Model cost | under $0.05 per agent-routed case; no run stops on cost | $0.017–$0.025 in the SPEC-003 batch |
| Hypothesis criterion | "held" or "not shown" about equally likely; "failed" unlikely | one or two cases in reach |

## Phases

### Phase 1: Scorer and report field (before the freeze)
- 1.1 Result adapter and `score_case` for eval sets — tests: `tests/test_eval_score.py` (both report shapes; false
  confirmation, wrong delta and false `no_correction_found` are `wrong`; an abstention where golden confirms is
  `safe_miss`; an abstention where golden is `insufficient_evidence` is `correct`; ±$1 is `within_tolerance` and
  $2 is `wrong`; an error file is `error`; an unknown status raises).
- 1.2 Regression: scoring `spikes/001-sec-edgar/eval3/results/` against its golden reproduces `expected`, `system`,
  `golden_delta`, `system_delta` and `outcome` of all 25 cases in `eval3/score.json` (read-only; nothing is written
  under `spikes/`). The test reads `eval3/golden.json` only through the `src/evaluate.py` loader, never with its
  own `open`.
- 1.3 `summary`: strategy comparison, spread, hypothesis criterion, ADR threshold, metrics, denominators check —
  tests on synthetic runs: held; one-of-three confirmation is "not shown"; a wrong answer in run 3 is "failed"; 16 of
  38 `insufficient_evidence` triggers the threshold and 15 does not; a missing case fails the denominators check.
- 1.4 `RESULTS.md` generation from `summary.json` and cause-score aggregation — tests: table denominators equal the
  summary; a claim id in `cause_scores.json` that is not in the run fails.
- 1.5 `duration_s` in the agent report, measured with the runtime's existing `clock` outside the graph state (state
  holds data only, SPEC-002); for a resumed run it is the time of the last invocation — test in
  `tests/test_agent_graph.py` (present, non-negative, taken from an injected fake clock; fake model).
- 1.6 Harness: `fresh-eval` skill updated for the A/B/C runs (freeze covers `src/**/*.py` and `uv.lock`, results
  per strategy, cause field, error re-run rule); `AGENTS.md` (commands, Data and Leakage: `benchmarks/eval4/`,
  reserve); `README.md` benchmark command. PRODUCT.md §7 and §10 status notes are asked for first.
- 1.7 Validation Commands green; offline replay of the seen sets unchanged; tag `eval4-freeze` on this phase's
  commit of the spec branch (all runs use that commit; `main` receives it with the spec's PR, which is merged with
  a merge commit, never squashed or rebased, so the tagged commit stays in `main`'s history).

### Phase 2: Freeze and select
- 2.1 `freeze.json`; hashes re-checked before every system run.
- 2.2 Positives: pool indexes from 58, first 30 companies not used before; every skip logged; the remaining indexes
  listed as the reserve. Period rule as in eval2/eval3.
- 2.3 Controls: seed 20261213 (the next number after eval3's 20261212; the selection date 20261210 was already
  eval1's seed), eval3 rule, 8 picks, every rejection logged, sampling procedure and source sha256 recorded.
- 2.4 `cases_eval4.json` committed before any system run — test: `tests/test_harness.py` checks that the case file
  holds public inputs only (no `expected`, `golden`, `status`, `delta` keys), 38 unique CIKs unused in earlier
  case files, and `as_of` 2026-06-30 on every case.

### Phase 3: Blind golden
- 3.1 `GOLDEN_BRIEF.md`; three annotator agents in parallel; `golden_parts/`; merge into `golden.json`.
- 3.2 Format check of `golden.json` by the scorer (statuses from the allowed set, `Decimal`-parsable values,
  delta = revised − original, cause shape).

### Phase 4: Blind system runs (asked for before each live run, with the cases and ceilings)
- 4.1 A (live). 4.2 A-1.2 (offline, worktree; worktree removed). 4.3 B1, C1, B2, C2, B3, C3.
- 4.4 One blind re-run of cases with error files. Only exit codes and file counts are read.

### Phase 5: Score and report
- 5.1 `src.evaluate --score` for every run; `summary.json`; `RESULTS.md`.
- 5.2 Hand scoring: causes, search misses, refusal classes; product-owner spot-check.
- 5.3 `EVAL4_FINDINGS.md`: protocol log, results, comparison with the Eval Predictions, the criterion's verdict, the
  ADR threshold decision, and a recommendation on each waiting decision (Item 4.02 rule, rounding, vector search,
  verifier model, cycle limit).
- 5.4 PRODUCT.md status notes (asked for first), README results section, `AGENTS.md` headline; spec to `Done`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A golden answer is wrong and a correct system answer is scored `wrong`, or the reverse | High | mis-scored confirmation or delta | Blind annotators with quotes and confidence; every `wrong`, every low-confidence golden and every agent-only confirmation is checked by the product owner against the filing | One annotator per case |
| The scorer labels a false confirmation as `safe_miss` or `correct` | High | hidden wrong answer | Unit tests for each wrong type; eval3 regression; every non-`correct` case is read in 5.2 | Low |
| System output is seen before scoring, or an annotator reads results | High | leaked eval (number not quotable) | Blind-run rules; forbidden list in the brief; logs redirected; golden merged before the first run | Relies on discipline |
| A-1.2 reads different documents than A | Medium | false difference between the tags | Offline mode on the linked cache after A's run; any `OfflineMiss` is reported | Low |
| The provider changes the model between runs | Medium | spread mistaken for instability | Dated model id in `freeze.json`; six runs alternated on one day | Provider-side changes are invisible |
| A wider search surfaces a table of another correction and the value or word rule accepts it (B, C) | High | false confirmation | Unchanged rules of SPEC-002/003; this eval is the measurement; counted in all three runs | Unknown until scored |
| Fixes are tuned on eval4 after scoring and re-scored there | Medium | inflated accuracy | eval4 becomes a seen set once scored; 31 companies stay in reserve | Reserve allows one more eval of this size |
| SEC budget or a network error stops a run | Low | none (technical `error`) | `SEC_TOTAL_BUDGET=3000`; one blind re-run; `error` counted apart | Errors reduce n |
| One or two cases in reach: no difference between strategies shows | Medium | none (inconclusive result) | Criterion states "not shown"; causes, refusal classes and costs are still measured | The hypothesis may stay open |

## Implementation Status

| Phase | Step | State | Notes |
|---|---|---|---|
| 1 | 1.1 adapter, outcomes | done | `src/evaluate.py`: `result_view`, `load_run`, `case_outcome`, `score_run`; `tests/test_eval_score.py` |
| 1 | 1.2 eval3 regression | done | all 25 cases reproduce `expected`, `system`, `golden_delta`, `system_delta`, `outcome`; nothing written under `spikes/` |
| 1 | 1.3 summary | done | `summarize`, `against`, `spread`, `criterion`, `adr_threshold`, `check_denominators`; controls are the case ids starting with `C` (eval convention) |
| 1 | 1.4 RESULTS.md, causes | done | `render_results`, `cause_aggregates`; a claim is `<case_id>` plus its index among the kept claims; CLI `--score <eval dir>` |
| 1 | 1.5 `duration_s` | done | `Runtime.invoked_at` (by run id, outside graph state), written by `persist`; test with an injected clock |
| 1 | 1.6 harness | done except PRODUCT.md | `fresh-eval` skill, `AGENTS.md`, `README.md`; PRODUCT.md §7/§9 notes wait for the product owner |
| 1 | 1.7 validation, tag | done | 611 passed, 0 skipped (fixtures present), ruff, format, mypy clean; offline replay of `cases.json` and eval3 runs clean; `git diff baseline-a-v1.3 -- src` touches only `evaluate.py` and `agent/graph.py`; commit `d304b82` tagged `eval4-freeze`, PR #17 |
| 2 | 2.1 freeze | done | `benchmarks/eval4/freeze.json`: 24 files (`src/**/*.py`, `uv.lock`), commit, tags, model, versions, limits |
| 2 | 2.2 positives | done | pool indexes 59–96 (1-based, as in eval2/eval3), E50–E79; 9 skips, all "company already used"; reserve 97–135 (31 companies) |
| 2 | 2.3 controls | done | seed 20261213 (see 2.3), C14–C21; 16 drawn, 7 without an FY2024 10-K, 1 already an eval4 positive |
| 2 | 2.4 case file | done | `cases_eval4.json` committed before any run; harness test; 67 uncached SEC requests for selection (counter 1,133) |
| 3 | 3.1 blind golden | done | brief, three annotators (G1 E50–E62, G2 E63–E75, G3 E76–E79 and controls), `golden_parts/`, merged `golden.json`; 19 confirmed, 18 no correction, 1 insufficient; 117 SEC requests |
| 3 | 3.2 format check | done | ran in a scratch helper, not the scorer (`src/` is frozen; the loader checks statuses only); no problem found |
| 4 | 4.1–4.4 blind runs | done | A, A-1.2, B1, C1, B2, C2, B3, C3: all exit 0, 38 files, no error file (no re-run); model $2.974 of the $10 cap; 405 SEC requests (counter 1,668) |
| 5 | 5.1 score | done | all eight runs scored; A 20/38, C 21/38 in every run, 0 wrong anywhere; criterion held (E65); ADR threshold not triggered (15/38) |
| 5 | 5.2 hand scoring | done | causes 140 claims (quoted not supporting B1 3/65, C1 2/44), search misses (E58, E62: rule_refused), refusal classes; product-owner spot-check 2026-12-11: E65, E56, E77 confirmed in filings, E51 and E71 counted (predecessor figures, immaterial revision), disputed causes scored as drafted; no golden change |
| 5 | 5.3 findings | done | predictions against actuals (A correct below range: Item 4.02 rule), verdicts (criterion held narrowly; ADR threshold not triggered, one-case margin), recommendations on the five waiting decisions |
| 5 | 5.4 docs | done | PRODUCT.md v1.6 status notes in §7 and §10 (product owner approved), README Results section, AGENTS.md headline; spec closed by the product owner |

## Done Criteria

- `uv run pytest -q` green (skips stated, `fixtures/raw/` presence stated); `ruff` and `mypy` clean.
- Offline replay of the seen case files unchanged at `eval4-freeze`.
- The scorer reproduces the eval3 outcomes for all 25 cases.
- `benchmarks/eval4/` holds the freeze, cases, selection, golden, results of all eight runs, scores, `summary.json`,
  the generated `RESULTS.md` and `EVAL4_FINDINGS.md`; freeze hashes verified before each run.
- Findings state the criterion's verdict, the ADR threshold result, every prediction against its actual value, the
  spot-check result and the SEC and model spend against the ceilings.
- The 31 reserve pool indexes are listed and untouched.

## Changelog

### 2026-12-11
- Closed by the product owner: Status Done, moved to `.ai/specs/implemented/`; `src/` freeze lifted after the merge. Follow-up: a code-cleanup spec for the review findings

### 2026-12-10
- Phase 5.4 docs: PRODUCT.md v1.6 notes, README results, AGENTS.md headline; spec not yet Done
- Phases 5.2 and 5.3 done: product-owner spot-check (no golden change), findings, verdicts, recommendations
- Phase 5.1 done and 5.2 drafted: scores, summary, RESULTS.md, cause scores; spot-check pending
- Phase 4 done: eight blind runs, no errors, $2.974 model spend
- Phase 3 done: blind golden answers for 38 cases; the 3.2 format check ran in a scratch helper because `src/` is
  frozen
- Model spend cap: $10 for all B and C runs, checked by hand between runs from each log's `batch cost` line
  (temporary measure, no code)
- Phase 2 done: freeze, 30 positives, 8 controls, `cases_eval4.json`; control seed 20261213 instead of the
  selection date, which eval1 had already used as its seed
- Phase 1 implemented (steps 1.1–1.6): eval-set scorer `src.evaluate --score`, `duration_s` in the agent report,
  harness updates; Status: In progress
- Readiness review fixes: exact commands for all eight runs (case file, output and fetch-log directories); SEC
  request estimate corrected (eval3 system run cost 310, not 1,050); merge-commit rule for the `eval4-freeze` tag;
  `duration_s` measured outside graph state; golden read only through `src/evaluate.py` in the regression test;
  `as_of` check on the case file
- Open questions resolved with the product owner (strategy B, dataset size, causes, A-1.2, routing, repeats and
  ceilings, hypothesis criterion); full design written; Status: Ready
- Skeleton with open questions
