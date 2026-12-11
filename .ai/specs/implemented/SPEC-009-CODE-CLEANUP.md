# SPEC-009: Code Cleanup After SPEC-004

Status: Done
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §7 (evaluation artifacts)

## TLDR

Apply the code-review and simplification findings on the SPEC-004 code: the eval-set scorer (`src/evaluate.py`,
`--score`) and the agent's `duration_s` (`src/agent/graph.py`). The scorer gets stricter where it could miscount
(golden confirmation with no delta, duplicate or missing cause scores, delta format, run order) and shorter where it
repeats itself. The pipeline, the decision rules and every status are unchanged: re-scoring eval3 and eval4 must give
the same outcomes, and offline replay of `cases.json` must not move.

## Decisions

- Q1 controls: the case-id prefix `C` stays the rule for control cases of an eval set, documented in the scorer
  docstring and the `fresh-eval` skill; no golden field, no case-file load — product owner (2026-12-11).
- Q2 labels: keep the `<strategy>-run<N>` convention and the CLI flags `--baseline`, `--pre-rule`, `--candidate`;
  `summarize` takes them as required keyword arguments; no `runs.json` — product owner (2026-12-11).
- Q3 tolerance: no code; the docstring states that `DELTA_TOLERANCE` is an absolute USD amount, and the `fresh-eval`
  skill requires the golden brief of a future eval to give a non-USD case its own tolerance (all 100 eval cases so far are USD) — product owner (2026-12-11).
- Q4 golden confirmation with no delta: `load_eval_golden` refuses it; `case_outcome` no longer has a "golden delta
  missing" branch that counts as `wrong` (a missing system delta on a confirmation stays `wrong`) — product owner (2026-12-11).
- Q5 cause scores: a duplicate `(case_id, claim)` is refused; coverage is reported as `scored` k of `claims` n per run
  in `summary.json` and `RESULTS.md`; a partial run is allowed — product owner (2026-12-11).
- Q6 duration: the misleading comment and test name are fixed; `run_agent` records the invocation start and whether
  it resumes a checkpoint, `n_persist` writes `duration_s` and `resumed`, and `run_agent` drops the entry in `finally` (so a crashed run leaves none either); latency median and p95
  leave resumed runs out and report `n_resumed`; strategy A keeps no `duration_s`, noted under the latency table — product owner (2026-12-11).
- Q7 PRODUCT.md §9 gets a SPEC-009 row (approved edit) — product owner (2026-12-11).
- Number and slug: SPEC-009, the next free number above SPEC-008; branch `refactor/spec-009-cleanup` — `.ai/specs/AGENTS.md`, product owner (2026-12-11).
- Scope is the SPEC-004 code only: `src/evaluate.py` (scorer part), `src/agent/graph.py` (`duration_s`), their tests.
  The old `--results` path of `src/evaluate.py` is touched only to share the main-comparison helper — review findings (2026-12-11).
- No change to `investigate.decide`, statuses, data layer, agent tools or prompts; no SEC or model call — product owner (2026-12-11).
- Proof of no behaviour change: re-score `spikes/001-sec-edgar/eval3` (against its stored `score.json`) and
  `benchmarks/eval4` (outcomes per run equal to the committed `summary.json`; only the intended `RESULTS.md` format
  changes differ) — this spec.
- Done in SPEC-004 already, not repeated here: the eval3 regression test no longer reads `golden.json`; case-file
  leakage checks cover every case file; shared `score()` test helper — commits `20b5c85`, `ccf8330`.
- Cleanup list (no question needed), from the reviews of 2026-12-11:
  1. `STATUSES = frozenset(get_args(Status))` from `src/models.py`, not a second hand-typed list.
  2. One `_main_comparison(output)` helper for the three copies of the main-comparison lookup.
  3. `score/*.json`, `summary.json`, `RESULTS.md` written with `sec_client.write_atomic`.
  4. `adr_threshold` reads `n` and `insufficient_evidence` from `summary`; `score_run` counts matches with one `Counter`.
  5. Unused view fields `confirming_evidence_ids` and `error` dropped from `result_view` (and from the test that asserts them).
  6. `spread` compares confirmed deltas as `Decimal`, not as strings.
  7. Runs of a strategy sorted by run number (`c-run2` before `c-run10`), so "run 1" in `criterion` is the run labelled 1.
  8. Small forms: `{...} if durs else None`; `_strategy` as one `rsplit`; `METRIC_KEYS` constant; table rows built in one list.
  9. `RESULTS.md`: the `Within $1` header built from `DELTA_TOLERANCE`; `Exact` and `Within` columns as "k of n confirmed expected".
- Kept on purpose: `check_denominators` in both `score_run` and `summarize`, and `_status` in `case_outcome` (cheap
  defensive checks on hand-editable files) — review findings (2026-12-11).

## Problem

The SPEC-004 scorer was written under a code freeze and reviewed after eval4 closed (code review and simplification
review, 2026-12-11). Nothing it produced for eval4 was wrong (0 wrong outcomes in every run, cause scores complete),
but it has three ways to miscount a future eval: a golden confirmation with no delta counts as a system error,
duplicate hand scores inflate cause counts silently, and the same delta in two formats looks like run-to-run spread.
It also repeats itself (status list, main-comparison lookup, counters) and writes files non-atomically. The agent's
`duration_s` comment is wrong and resumed runs distort latency.

## Approach

Only the eval tooling and one agent report field change; E1–E5, `decide`, the tools and the prompts do not.

- `src/evaluate.py`, scorer part (`--score`): the Decisions list items 1–9 plus Q1–Q5. Outcomes are computed by the
  same rules; the only rule change is Q4, which moves a malformed golden entry from "counted as wrong" to "refused at
  load". `summary.json` gains `n_resumed` in latency and a `scored` count in causes; `RESULTS.md` gains denominators
  on the Exact and Within columns and a note that strategy A has no timing.
- `src/evaluate.py`, legacy `--results` part: only the shared `_main_comparison` helper; its output is unchanged.
- `src/agent/graph.py`: Q6. The report gains `resumed` (bool); `duration_s` keeps its meaning (wall time of the last
  invocation) with a correct comment; `Runtime.invoked_at` no longer grows.
- Docs: scorer docstring (controls, tolerance, labels), `.ai/skills/fresh-eval/SKILL.md` (C prefix, non-USD
  tolerance), PRODUCT.md §9 row.
- The committed eval4 artifacts (`summary.json`, `RESULTS.md`, `score/`) are regenerated once at the end, so they
  match the new format; outcome counts must not change.

**Rejected alternative:** a `runs.json` per eval set and a control flag in golden files — more files and fields for a
convention all four sets already follow (product owner, Q1–Q2).

## Invariants Touched

| Invariant (AGENTS.md → Always / Never) | How it stays intact |
|---|---|
| Money is `Decimal` | Spread compares `Decimal(delta)`; tolerance stays `Decimal`; costs still summed as `Decimal`. |
| Golden read only in `src/evaluate.py` | `load_eval_golden` gains a check, nothing else reads golden; tests use synthetic golden dicts. |
| Deterministic decision | `investigate.decide` is not touched; offline replay of `cases.json` must be unchanged. |
| LLM explains only | The agent change only adds a report field after the graph has decided; no prompt or tool change. |
| Status set | `STATUSES` is derived from `models.Status`, so the two cannot drift; the set itself is unchanged. |
| Old evals are regression checks only | eval3 and eval4 are re-scored to prove no change, never to tune. |

## Eval Predictions

No behaviour change in the pipeline, so no E-case moves.

| Check | Today | Expected after | Why |
|---|---|---|---|
| eval3 re-score (25 cases) | equal to stored `score.json` | equal (must not move) | same outcome rules; Q4 only refuses malformed golden |
| eval4 re-score, every run | A 20, B 20, C 21 of 38, 0 wrong | same counts and same case lists | same rules; only output format grows |
| eval4 cause scores | b-run1 74, c-run1 66 claims | same, `scored` 74 of 74, 66 of 66 | no duplicates today |
| Offline replay of `cases.json` | current statuses | unchanged | no pipeline change |

Q4 cannot refuse the existing golden files: the stored scores show a golden delta for every expected confirmation
(eval3 14 of 14, eval4 19 of 19 in every run), checked 2026-12-11.

## Phases

### Phase 1: scorer cleanup (`src/evaluate.py`)
- [x] 1.1 Items 1, 2, 3, 5 (status set from `models.Status`, `_main_comparison`, `write_atomic`, unused view fields) —
  tests: existing `tests/test_eval_score.py` stays green; `test_both_report_shapes_read_the_same` drops the removed fields.
- [x] 1.2 Items 4, 8, Q2 (`Counter` for matches, `adr_threshold` from summary, small forms, `METRIC_KEYS`, required
  keyword arguments) — tests: existing tests; their `summarize` calls pass the labels through one test helper.
- [x] 1.3 Q4 — tests: golden `confirmed_correction` without delta is refused at load (negative); a system confirmation
  without delta is still `wrong`.
- [x] 1.4 Items 6, 7 — tests: deltas `-100` and `-100.00` are not spread; with runs `c-run1`, `c-run2`, `c-run10`, run 1
  is `c-run1` and the order is 1, 2, 10.
- [x] 1.5 Q5 — tests: duplicate `(case_id, claim)` refused; a partial score reports `scored` k of n; a full score n of n.
- [x] 1.6 Item 9 and docs (docstring for Q1–Q3) — tests: `RESULTS.md` header built from `DELTA_TOLERANCE`; Exact and
  Within show "k of n".
- [x] 1.7 Re-score check: eval3 via the existing regression test (golden fields rebuilt from its `score.json`; nothing
  is written under `spikes/`); eval4 re-scored in place with `--score benchmarks/eval4` and compared run by run with
  the committed version (`git show HEAD:benchmarks/eval4/summary.json`): outcomes, case lists, criterion, ADR
  threshold. The golden file is not copied anywhere. This check is repeated in 3.1 after Phase 2.

### Phase 2: agent duration (`src/agent/graph.py`)
- [x] 2.1 Q6 — tests: rename `test_duration_comes_from_the_injected_clock_outside_graph_state` and fix its claim; a
  fresh run reports `resumed: false` and leaves `Runtime.invocations` (was `invoked_at`) empty; a crashed run leaves it empty too; the resumed run in
  `tests/test_agent_recovery.py::test_a_run_interrupted_after_act_resumes_without_repeating_completed_nodes`
  reports `resumed: true`.
- [x] 2.2 `result_view` reads `resumed` from an agent report (a report without the field, such as every committed eval4
  report, counts as not resumed) and `METRIC_KEYS` carries it; `run_metrics` leaves resumed runs out of median and
  p95 and reports `n_resumed` — tests: one resumed and two fresh durations give n=2, `n_resumed` 1; a report without
  the field counts as fresh.

### Phase 3: regenerate and document
- [x] 3.1 Regenerate `benchmarks/eval4/score/`, `summary.json`, `RESULTS.md` with the new scorer; repeat the 1.7
  comparison; the diff shows format changes only (no outcome change; `n_resumed` 0 in every run).
- [x] 3.2 `.ai/skills/fresh-eval/SKILL.md` (its golden-brief and selection steps; each eval's `GOLDEN_BRIEF.md` is a
  frozen record and is not edited): C prefix for controls, non-USD tolerance; PRODUCT.md §9 row; AGENTS.md
  only if a command or path changed.
- [x] 3.3 Full validation: `pytest -q`, `ruff check`, `ruff format --check`, `mypy`, offline replay of `cases.json`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A refactor changes an outcome rule unnoticed | High | wrong score (published accuracy) | eval3 and eval4 re-scored and compared case by case (1.7, 3.1) | low |
| Q4 refuses a future golden file | Low | none (scoring stops) | the annotator adds the delta; existing files checked (all have it) | none |
| Regenerated eval4 artifacts differ in counts | High | wrong published numbers | 3.1 diff reviewed; counts must equal the committed ones | low |
| `resumed` detection wrong, or missing field miscounted | Low | latency figure only | PostgreSQL resume test; missing field = fresh, tested | low |

No change can produce a false confirmation, a wrong delta or a false "no correction": the pipeline is not touched.

## Done Criteria

- `uv run pytest -q` green (state skips); `ruff check`, `ruff format --check`, `mypy` clean.
- Offline replay of `cases.json` unchanged.
- eval3 re-score equals its stored `score.json`; eval4 re-score has the same outcomes, case lists, criterion and ADR
  threshold as before; regenerated artifacts committed.
- Every item in Decisions done or explicitly dropped in the Changelog.

## Implementation Status

| Phase | Step | State | Note |
|---|---|---|---|
| 1 | 1.1–1.7 scorer cleanup | done | 788 passed; eval4 re-score equal to the committed one (per-run counts, against-baseline, spread, criterion, ADR threshold, causes, all eight `score/*.json`); new fields only: `expected_confirmed` 19, causes `scored` 74 of 74 and 66 of 66; artifacts reverted until 3.1 |
| 2 | 2.1–2.2 agent duration | done | 789 passed; `Runtime.invocations` (start, resumed) cleared in `finally`; report field `resumed`; latency over non-resumed runs, `n_resumed`, Resumed column and a note that A has no timing; eval4 re-score: metrics equal, `n_resumed` 0 in every run |
| 3 | 3.1–3.3 regenerate and document | done | eval4 artifacts regenerated: outcomes, case lists, criterion, ADR threshold, causes and per-case scores equal to the committed ones (only `resumed`, `n_resumed`, `expected_confirmed`, `scored` added; Exact/Within denominators and Resumed column in `RESULTS.md`); `fresh-eval` skill: C prefix, golden delta required, non-USD tolerance; offline replay of `cases.json` 7 of 7 statuses unchanged; 789 passed, ruff, format, mypy clean; AGENTS.md unchanged (no command or path changed) |

## Changelog

### 2026-12-11
- Follow-up (product owner, after Done): latency median rounded to 3 places; run-level cells of the cause table shown once per run; fresh-eval pool note lists eval4's indexes (58–96) and its reserve; eval4 artifacts regenerated, outcomes unchanged
- Closed by the product owner: Status Done, moved to `.ai/specs/implemented/`
- Phase 3 done: eval4 artifacts regenerated (no outcome change), fresh-eval skill updated; all phases done
- Phase 2 done: `resumed` in the agent report and latency; per-run entry cleared in `run_agent`'s `finally` instead of `n_persist` (also covers a crash)
- Phase 1 done: scorer cleanup (items 1–9, Q1–Q5); eval3 and eval4 re-score unchanged; Status: In progress
- Readiness audit: Ready; fixes applied (`resumed` through `result_view` and `METRIC_KEYS`, missing field = fresh;
  eval4 re-scored in place against git, golden not copied; fresh-eval skill instead of a non-existent brief
  template; named resume test; no `TypeError` test; Q4 risk closed by the stored scores)
- Open questions resolved with the product owner (all proposed defaults); full design written; Status: Ready
- Skeleton with open questions
