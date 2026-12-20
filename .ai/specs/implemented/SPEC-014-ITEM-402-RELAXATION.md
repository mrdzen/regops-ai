# SPEC-014: Narrow Relaxation of the Item 4.02 Rule

Status: Done
Date: 2026-12-20

Product spec: `.ai/specs/PRODUCT.md` §3 (as-of and the conservative Item 4.02 rule), §4 (confirmation rules), §10

## TLDR

Today a post-period Item 4.02 notice always blocks `no_correction_found` in `investigate.decide`. This spec lets
`decide` return `no_correction_found` despite the notice in one case: the unchanged revised value comes from an
amended filing (10-K/A, 10-Q/A) for the asked period, filed on or after the latest notice. The company has then
redone that report after declaring it unreliable, and the line kept its value. Every other notice case keeps
`insufficient_evidence`. Of the 19 seen cases the rule blocks today, 3 move (E30, E60, E67); the two eval1 cases the
rule was written for (E03, E07) do not. It does not close the gap to ChatGPT in `docs/CHATGPT-COMPARISON.md`: most
blocked cases have no amended filing for the period.

## Decisions

- Write this spec now, ahead of the next fresh eval. This replaces the deferral of 2026-12-11 recorded in
  `SPEC-010-INITIALLY-HEADER.md` ("return only if the next fresh eval shows the same refusals again") — user
  (2026-12-20), after `docs/CHATGPT-COMPARISON.md`.
- Number SPEC-014: next free number above SPEC-013; `PRODUCT.md` §9 reserves none for this — `.ai/specs/AGENTS.md`.
- The proof is an amended filing, not a correction table (variant b of the skeleton) — user (2026-12-20). Reason:
  the question is what is known on `as_of`; once the company has refiled the period after the notice and the value
  is the same, "no correction" is the answer on that date, whatever is filed later.
- The correction-table variant ("before equals after" row) is not built. The amended-filing rule already covers its
  three seen cases, with no text search, table scale or header pattern — feasibility scan below; "prefer less code".
- The amended filing must be for the asked period: its `report_date` in the SEC submissions metadata equals the case
  period end. An amended filing for a later period that only repeats the value as a comparative does not count —
  this spec. It keeps E79 blocked (see Problem).
- The amended filing must be filed on or after the latest post-period notice visible at `as_of` (same day counts); a
  newer notice blocks again — this spec (E60 has two notices, E03 three; in E67 the notice and the 10-Q/A share a
  date). On a same-day tie the amended filing must also be accepted (SEC `acceptanceDateTime`) no earlier than every
  notice of that day; a missing acceptance time on either side keeps the case blocked — code review, user
  (2026-12-20). In E67 the notice was accepted at 20:15:46 UTC and the 10-Q/A at 20:45:14 UTC.
- The pair must come from two filings (`cmp.independent_sources`): an amended filing's own previously-reported fact
  compared with its own restated fact (`correction_table_only`) is one source and never lifts the block — code
  review, user (2026-12-20). E30, E60 and E67 all have independent pairs.
- No text check that the amended filing is the restated report (for example restatement wording near the period):
  the residual risk in Risks row 1 is accepted, the report keeps the notice in its limitations, and eval5 measures
  it — user (2026-12-20).
- A later plain filing that repeats the old value is not proof: in E03 a 10-Q filed after three notices still
  carried the unchanged comparative and no restated figures existed by `as_of`; in E07 the 10-K/A was filed before
  the notice. `no_correction_found` was scored as dangerous in both; the right answer is `insufficient_evidence` —
  `benchmarks/eval1/EVAL_FINDINGS.md` (failure mode 1), `benchmarks/eval1/REVIEW.md`.
- The rule lives in `investigate.decide` as pure code over the comparison and the filing rows; no model, no
  document text, no new SEC request. The agent's rule is unchanged: it may only move `insufficient_evidence` to
  `confirmed_correction` — `AGENTS.md` Always 8 and 9.
- Measured by offline replay of every seen set as a regression check, then by the next fresh eval (eval5, its own
  spec). eval4 is not re-scored and no accuracy claim is made from seen cases — user (2026-12-20), `.ai/lessons.md`.
- `PRODUCT.md` (§3 status note, §9 row, changelog) and `AGENTS.md` Always 8 are updated in the last phase, after
  the replay — user (2026-12-20).
- No embeddings or vector search: no seen refusal of this class is a search miss —
  `benchmarks/eval4/EVAL4_FINDINGS.md` (recommendation 3).

## Problem

The rule was added after eval1, where two answers were `no_correction_found` although the company had declared the
statements unreliable (E03, E07). Since then it has produced no wrong answer and is the largest class of safe
misses: 3 in eval2 (E19, E20, E24), 4 in eval3 (E30, E39, E44, E46), 7 in eval4 (E55, E57, E60, E63, E67, E78, E79).
In `docs/CHATGPT-COMPARISON.md` ChatGPT answered all ten eval4 "no correction" cases with a notice correctly; our
system answered none.

The rule cannot tell two states apart that differ on the `as_of` date itself:

| | E03 (eval1) | E60 (eval4) |
|---|---|---|
| Notice filed after the period | yes | yes |
| Period refiled after the notice | no | yes, 10-K/A one day after the notice |
| Where the unchanged value comes from | a comparative column of a later 10-Q | the amended filing itself |
| Answer on `as_of` | `insufficient_evidence` | no correction |

Feasibility check (2026-12-20, offline cache, all 107 seen cases, no golden file read). 19 cases reach the block
(comparison `no_correction_found` and a post-period notice):

| Revised value comes from | Cases | Under this spec |
|---|---|---|
| Amended filing for the asked period, filed on or after the latest notice | E30 (10-K/A), E60 (10-K/A), E67 (10-Q/A) | `no_correction_found` |
| Amended filing for the asked period, filed before the notice | E07 | blocked |
| Amended filing for a later period (the value is a comparative), filed on the notice date | E79 (FY2024 10-K/A, asked FY2023) | blocked |
| Plain 10-K or 10-Q | E02, E03, E12, E19, E20, E24, E31, E39, E44, E46, E55, E57, E63, E78 | blocked |

A second scan looked for the stricter proof of the eval4 recommendation, a correction-table row with before equal to
after: only E30, E60 and E67 have one, and E60 and E67 only with extra allowances (no scale stated in the block; in
E60 also no period end date in the block and the row beyond the 1,500-character evidence cap). The amended-filing
rule reaches the same three cases without them.

## Approach

One change in the decision (`backend/app/pipeline/investigate.py`); E1 to E4 are untouched.

A new pure helper, `refiled_unchanged(cmp, notices, filings, case) -> tuple[FilingRow, FilingRow] | None`, returns
the amended filing and the latest notice (by filing date, then acceptance time) when all of these hold, else `None`:

1. `cmp.revised` exists, `cmp.independent_sources` is true (original and revised from different filings; compare
   already refuses an original filed after the revised), and the revised fact's source form is an amended periodic report: `10-K/A`, `10-Q/A`, `10-KT/A` or
   `10-QT/A` (exact set, no prefix or suffix match).
2. The filing row with the revised fact's accession is in `filings` and its `report_date` equals
   `case["period"]["end"]`. A missing row or an empty `report_date` gives `None`.
3. That row's `filed` is on or after the latest `filed` among `notices`, and on or before `case["as_of"]`. When it
   equals the latest notice day, the row's `accepted` must be present and no earlier than the `accepted` of every
   notice filed that day (all present); otherwise `None`.

In `decide`, the notice branch becomes: when `cmp.status == "no_correction_found"` and there are post-period
notices, call the helper. With a filing, return `no_correction_found` and add one limitation that keeps the notice
visible in the report: the notice (accession, date) and the amended filing (form, accession, date) that reports the
value unchanged. Without one, return `insufficient_evidence` with today's limitation text, unchanged.

Nothing else in `decide` moves: the business-combination guard and the tagging-flag guard still run first, the
candidate-discrepancy path and the single-version path are as they are. `cmp.status == "no_correction_found"` already
means the two facts matched on entity, concept, period, unit, scope, dimensions and basis in `compare_facts`.

Effect on the agent (strategy C): a moved case now has baseline status `no_correction_found`, so `route` sends it
down the deterministic path with no model call. No agent code changes.

**Rejected alternative:** accept any later filing that repeats the value — E03 is exactly this and was a dangerous
answer.

**Rejected alternative:** accept an amended filing for a later period whose comparative is unchanged (would add
E79) — the amendment was made for another period; whether its comparative was re-examined is not known from the
form. Reconsider after eval5 if this class is common.

**Rejected alternative:** a correction-table row with before equal to after — same three seen cases, more code and
three new text heuristics (scale, period wording, block length).

**Rejected alternative:** let the agent's model read the notice and decide that the error does not concern the
line (what ChatGPT does) — a model would set the status, against Always 9; it is also where ChatGPT's three wrong
answers came from (a confident reading of the wrong line).

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| Deterministic decision (8) | A pure function of the comparison, the filing rows and the case; string and date comparisons only. Always 8's sentence on the notice is reworded in Phase 3. |
| Pure compare (5) | `compare_facts.py` is not changed; the rule reads its result. |
| Two sources (7) | The answer still rests on two independent filings with equal values (the original and the amended one); the helper requires `cmp.independent_sources`, so a correction table compared with itself never lifts the block. |
| LLM explains only (9) | No model on this path; the agent still may only move `insufficient_evidence` to `confirmed_correction`. |
| As-of inclusive (10) | Notices and filings are already bounded by `as_of`; the helper checks `filed <= as_of` again. |
| Money is `Decimal` (3) | No arithmetic added. |
| `SecClient` only (4) | No new request: the helper uses metadata already fetched (0 added requests per case). |

## Eval Predictions

Offline replay of every seen set (`benchmarks/dev/cases.json`, eval1, eval2, eval3, eval4; 107 cases) on `main` and
on this branch, strategy A:

| Case | Before | After | Why |
|---|---|---|---|
| E30 (eval3, seen) | `insufficient_evidence` | `no_correction_found` | 10-K/A for FY2023 filed 2025-02-20, notice 2025-01-10 |
| E60 (eval4, seen) | `insufficient_evidence` | `no_correction_found` | 10-K/A for FY2024 filed 2025-07-17, latest notice 2025-07-16 |
| E67 (eval4, seen) | `insufficient_evidence` | `no_correction_found` | 10-Q/A for Q1 2025 filed 2025-08-18, notice 2025-08-18 |
| E03, E07 (eval1, seen) | `insufficient_evidence` | unchanged (must not move) | plain 10-Q; 10-K/A filed before the notice |
| E79 (eval4, seen) | `insufficient_evidence` | unchanged (must not move) | the 10-K/A is for FY2024, the case asks FY2023 |
| E12 (eval2, seen) | `insufficient_evidence` | unchanged (must not move) | plain 10-K; the restatement is only in an 8-K exhibit |
| the other 12 blocked cases | `insufficient_evidence` | unchanged | revised value from a plain 10-K or 10-Q |
| the other 88 seen cases | — | unchanged (status, comparison, evidence) | they never reach the notice branch with `no_correction_found` |

The three moved cases are listed as "no correction" misses in `EVAL3_FINDINGS.md` and `EVAL4_FINDINGS.md`. They
are seen cases: no eval score is re-computed and the recorded results stay as they are.

For the next fresh eval (eval5): in eval2 to eval4, 3 of the 14 notice cases whose error missed the asked line had
an amended filing for the period. Prediction: about one in five such cases comes out `no_correction_found`, and
none of the answers this rule produces is wrong. The rule is falsified by one case where it answers
`no_correction_found` and the golden answer is a correction or `insufficient_evidence`; it is then reverted.

## Phases

All work on one branch, `feat/spec-014-item-402-relaxation`.

### Phase 1: the rule
- 1.1 Tests first, in `backend/tests/test_decide_retrieval.py`, each failing for the expected reason before 1.2:
  - `test_amended_filing_after_notice_allows_no_correction` (10-K/A for the period filed after the notice; the
    limitation names the notice and the amended filing);
  - `test_amended_filing_on_the_notice_date_allows_no_correction` (E67 shape);
  - negatives, all `insufficient_evidence`: `test_amended_filing_before_notice_stays_blocked` (E07 shape),
    `test_plain_later_filing_stays_blocked` (E03 shape), `test_amended_filing_for_a_later_period_stays_blocked` (E79
    shape), `test_notice_after_the_amended_filing_blocks_again` (two notices, the amended filing between them),
    `test_amended_filing_without_report_date_stays_blocked`;
  - added after code review: `test_same_day_amended_filing_accepted_before_the_notice_stays_blocked`,
    `test_same_day_tie_without_acceptance_times_stays_blocked`, `test_amended_filing_compared_with_itself_stays_blocked`
    (negatives) and `test_later_day_amended_filing_needs_no_acceptance_times`;
  - `test_non_reliance_notice_blocks_no_correction` stays green unchanged.
- 1.2 `refiled_unchanged` and the changed notice branch in `decide`; module docstring updated.
- 1.3 Full Validation Commands (state skips).

### Phase 2: replay
- 2.1 `backend/tests/test_item_402_replay.py` (fixture-backed, skips without `fixtures/raw/`): E30, E60, E67 give
  `no_correction_found`; E03, E07, E79 give `insufficient_evidence`.
- 2.2 Offline replay of the five seen sets on `main` and on the branch into scratch folders
  (`regops investigate --all --cases-file ... --out <scratch>/cases --results-dir <scratch>/results --mode offline`),
  compared report by report. Only E30, E60 and E67 may differ, and only in status and limitations.
- 2.3 `regops agent --case E60 --mode offline --model fake`: the run takes the deterministic path with no model call.
- 2.4 Run the suite in a clean `git worktree` without `fixtures/raw/` (a test file was added).

### Phase 3: documents
- 3.1 `AGENTS.md` Always 8: the notice blocks `no_correction_found` unless the unchanged value comes from an amended
  filing for the period filed on or after the latest notice (SPEC-014). The Ask First line names the rule without
  stating it and stays. The same exception goes into the review checklist
  (`.ai/skills/review-gate/references/review-checklist.md`, section 4).
- 3.2 `PRODUCT.md`: status note under §3, row in §9, changelog entry. `README.md` if it states the rule.
- 3.3 Set `Status: Done`, `git mv` to `implemented/`, update links (`grep -rn SPEC-014 .`).
- Not edited: `docs/CHATGPT-COMPARISON.md`, `benchmarks/eval1/` to `eval4/`, `docs/spikes/SPIKE-001-FINDINGS.md`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| The amended filing after the notice is not the restated report (filed for another reason while the restatement is still pending) and repeats the old value | High | false "no correction" | it must carry the line's XBRL fact (a Part III-only or exhibit-only amendment has none), be for the asked period and be filed on or after the latest notice; the report keeps the notice in its limitations | low; not seen in 19 blocked cases; measured on eval5 |
| A second notice follows the amended filing | High | false "no correction" | the latest notice must not be later than the amended filing; negative test | none known |
| The notice and the amended filing share a filing date, and the notice came later in the day | High | false "no correction" | on a same-day tie the acceptance times decide; a missing time keeps the case blocked; negative tests | none known |
| The only "unchanged" pair is the amended filing's own correction table (no earlier filing extracted) | High | false "no correction" from one source | `cmp.independent_sources` required; negative test | none known |
| The amended filing restates the line in its HTML but leaves the old value in the default XBRL context (tagging error) | Medium | false "no correction" | the tagging-flag guard runs before the rule; previously-reported facts in the filing send the case down the correction path instead | low; the same exposure exists today for companies without a notice |
| A real correction smaller than the rounding tolerance of the two facts | Low | false "no correction" | unchanged behaviour of `compare_facts` (tolerance from `decimals` only) | as today |
| The rule is tuned on seen cases | Medium | inflated claim | no score re-computed; the number comes from eval5; one wrong answer there reverts the rule | — |

## Done Criteria

- `uv run pytest -q` green (state skips and whether `fixtures/raw/` was present); `ruff check .`,
  `ruff format --check .`, `mypy` clean.
- The replay comparison of the 107 seen cases shows only E30, E60 and E67 moving, to `no_correction_found`.
- `AGENTS.md` and `PRODUCT.md` state the rule as built.

## Implementation Status

| Phase | Status | Evidence |
|---|---|---|
| 1 | Done | 7 new tests in `test_decide_retrieval.py` (the 2 positive ones failed first for the expected reason); `refiled_unchanged` and the new notice branch in `decide`; 452 passed, ruff, format and mypy clean |
| 2 | Done | `test_item_402_replay.py` (6 tests); replay of the 107 seen cases on `main` and on the branch: only E30, E60, E67 changed, in status and limitations only; `regops agent --case E60 --mode offline --model fake` took `deterministic_path` with 0 cycles and 0 tool calls; clean worktree without `fixtures/raw/`: 432 passed, 26 skipped, 0 failed |
| 3 | Done | `AGENTS.md` Always 8, `PRODUCT.md` v1.9 (§3 status note, §9 row, changelog), review checklist line; `README.md` does not state the rule |

## Changelog

### 2026-12-20
- Skeleton with open questions and the feasibility scan.
- Open questions resolved by the product owner (amended-filing proof; deterministic rule in `decide`; replay of seen
  sets, then eval5; documents updated last). Prototype of the rule run over the 107 seen cases; full design written;
  status set to Ready.
- Product owner accepted the residual risk of an amended filing that is not the restated report; no text check added.
- Phases 1 to 3 implemented; the replay matched the Eval Predictions exactly; review-gate PASS (one Medium finding,
  the review checklist still stating the unconditional rule, fixed in phase 3).
- Code review found two gaps, both fixed with the user's approval: a same-day tie now compares acceptance times, and
  the pair must come from two filings (`independent_sources`). 4 tests added (3 negatives failed first).
- Cleanup review: the latest notice is found once (the helper returns it with the amended filing), the same-day
  check is one expression, unused test-helper parameters removed; no behaviour change.
- Status set to Done; moved to `.ai/specs/implemented/`.
