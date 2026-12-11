# SPEC-010: "As initially reported" in the Value Rule Header

Status: Done
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §4 (confirmation rules), §10

## TLDR

The SPEC-003 value rule accepts a footing correction-table row only under a header with a "before" word. The pattern
lacked "as initially", so the E62 table ("As initially reported / Adjustment / Restated") was refused. This spec adds
the two words. It is the only accuracy candidate from `benchmarks/eval4/EVAL4_FINDINGS.md` taken now; the rest are
deferred (see Decisions).

## Decisions

- Take only the E62 header fix from the eval4 recommendations; defer the Item 4.02 relaxation, the rounding design
  and the two cause-claim checks until the next fresh eval shows the same refusals again; go on to the API
  (SPEC-005) next. Reason: each deferred item adds code for 1–7 seen cases, and the 4.02 relaxation can produce a
  wrong `no_correction_found` — user (2026-12-11).
- Match `as initially`, not `initially` alone, in line with `as originally`: a bare "initially" also appears in
  narrative and recognition headers ("Initially recognized") — this spec.
- No separate fresh eval: the change is measured by the next fresh eval (eval5) together with whatever precedes it —
  user (2026-12-11).

## Problem

E62 (eval4, Cytta, three months ended 2024-12-31): the 10-Q/A table block reads "As initially reported Adjustment
Restated | … | Net loss three months ended December, 2024 ( 687,143 ( 36,976 ( 724,119". The row foots and matches
the candidate pair exactly, but `VALUE_BEFORE` (`previously`, `as reported`, `as originally`, `as filed`) did not
match the header, so `decide` left the case `insufficient_evidence` in every strategy.

## Approach

One change in `src/investigate.py`: `VALUE_BEFORE` gains `as initially`. Every other condition of the value rule is
unchanged (an "after" word, no non-GAAP or legal-restatement header, the period end date, the stated scale, a footing
row of before | adjustment | after with at least 4 significant digits, an accepted source filed by `as_of`).

**Rejected alternative:** a broader header vocabulary ("originally", "initially", "as stated") — no seen case needs
it, and each word widens what the rule accepts.

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| Deterministic decision (8) | Still a pure regex and exact `Decimal` arithmetic in `investigate.decide`. |
| Two sources (7) | The row must still foot against both XBRL facts; the header word only admits the table. |
| As-of cutoff (10) | Unchanged: the caller still bounds sources by `as_of`. |

## Eval Predictions

Offline replay of every seen case set (`cases.json`, eval2, eval3, eval4; 95 cases) on `main` and on this branch:

| Case | Before | After | Why |
|---|---|---|---|
| E62 (eval4, seen) | `insufficient_evidence` | `confirmed_correction`, delta −36,976 (equals the golden delta) | the header now matches; strategy A finds the table itself, not only the agent |
| the other 94 seen cases | — | unchanged (status, comparisons, evidence) | no other accepted block has "as initially" in its header |

E62 is a seen case: eval4's scores are not re-computed and its results stay as recorded. On the next fresh eval the
rule is expected to flip at most a rare case, never to a wrong answer (the footing row still has to match both facts).

## Phases

### Phase 1: header word
- 1.1 Tests first: `tests/test_decide_retrieval.py::test_value_rule_accepts_an_as_initially_reported_header` (the E62
  row) and `::test_value_rule_refuses_initially_without_as` (negative). The first failed for the expected reason.
- 1.2 `VALUE_BEFORE` gains `as initially`.
- 1.3 Offline replay of the four seen sets on `main` and on the branch, compared report by report.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A non-correction table headed "as initially …" with a row that happens to foot to both facts | Low | false confirmation | all other value-rule conditions still apply (after word, period date, exact footing, 4 significant digits) | negligible |

## Done Criteria

- `uv run pytest -q` green (state skips); `ruff check .`, `ruff format --check .`, `mypy` clean.
- The replay comparison shows only E62 moving.

## Implementation Status

| Phase | Status | Evidence |
|---|---|---|
| 1 | Done | 2 new tests; replay of 95 seen cases: only E62 moved, to the golden delta |

## Changelog

### 2026-12-11
- Written and implemented in one step after the product owner chose to take only this fix from the eval4
  recommendations; deferred items recorded in `benchmarks/eval4/EVAL4_FINDINGS.md`.
