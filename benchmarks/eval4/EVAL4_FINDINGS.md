# Eval4 Findings: A/B/C on a Fresh Unseen Dataset (SPEC-004)

Protocol log, written as the eval runs. Spec: `.ai/specs/implementation/SPEC-004-EVALUATION.md`; protocol:
`.ai/skills/fresh-eval/SKILL.md`.

## Protocol log

### 2026-12-10: freeze (Phase 2.1)
- Code under test: tag `eval4-freeze` (commit `d304b82`): `baseline-a-v1.3` plus the SPEC-004 scorer and the agent's
  `duration_s` field. `freeze.json` holds the sha256 of every `src/**/*.py` file and `uv.lock` (24 files), the agent's
  model, prompt and graph versions and limits, and the SEC budget for this eval (3,000 total, 60 per case, 2 requests
  per second). The hashes are re-checked before every system run.

### 2026-12-10: selection (Phase 2.2–2.4)
- **Positives (30).** Pool items after index 57 of `spikes/001-sec-edgar/eval/candidate_pool.json`, in the 1-based
  numbering used by `eval2/selection.json` and `eval3/cases_eval3.json` (pool index = position in `shuffled` + 1):
  indexes 59–96, cases E50–E79. Nine items were skipped, all because the company was used in an earlier case set
  (58, 61, 63, 65, 67, 71, 74, 77, 81); none for any other reason. The period of each case is the latest period its
  Item 4.02 notice names, year-to-date for quarters, as in eval2/eval3; the rule applied is recorded per case in
  `cases_eval4.json` (`selection.period_rule`) and the notice excerpt in `selection.json`.
- **Cases kept by the rule that the system may find hard** (recorded before any run, not a reason to skip): three
  notices concern predecessor or acquired-business statements rather than the registrant's own periodic reports
  (E51 TechTarget, E66 Acuren, E75 Kestrel), one concerns a 10-KT transition period with no income-statement effect
  (E64 Rivulet), and two concern statements filed without an auditor's report (E71 Spire, E79 Finnovate).
- **Reserve.** Pool indexes 97–135 hold 31 companies not used in any case set; they are untouched and kept for the
  next fresh eval.
- **Controls (8).** Seeded sample of `company_tickers.json`, eval3 rule, cases C14–C21 (`controls.json`: seed,
  procedure, source sha256, every rejection). Seed deviation: the spec's "selection date as YYYYMMDD" gives 20261210,
  which eval1 already used for its control sample (`eval/control_pool.json`); eval2 and eval3 used 20261211 and
  20261212, so eval4 uses the next number, 20261213. Eval1's sampling procedure is not recorded and could not be
  reproduced, so the procedure is now written into `controls.json`. 16 companies were drawn: 8 picked, 7 rejected
  for no FY2024 10-K, 1 (KG) rejected because it is already an eval4 positive.
- **SEC requests for selection:** 67 uncached (EVAL4_SEL 22, EVAL4_SEL2 30, EVAL4_CTRL 15); the cumulative counter
  is 1,133. No 403 or 429 responses.
- `cases_eval4.json` is committed before any system run; `tests/test_harness.py` checks that it holds public inputs
  only, 38 unique CIKs unused in earlier case files, and `as_of` 2026-06-30 on every case.
