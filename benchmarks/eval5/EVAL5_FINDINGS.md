# Eval5 Findings

Fresh unseen evaluation of `main` after SPEC-014 (SPEC-015, `.ai/specs/implementation/SPEC-015-EVAL5.md`), with the
protocol of `.ai/skills/fresh-eval/SKILL.md`. Each step below is recorded when it is done.

## Log

### 2026-12-20: freeze (Phase 1)
- Tag `eval5-freeze` on `ca03fb7` (merge of PR #30, SPEC-014), pushed to GitHub. `pre_rule` for `a-pre014`:
  `f8282cb`, `main` before the SPEC-014 merge.
- `freeze.json`: sha256 of the 62 files `backend/app/**/*.py` and `backend/uv.lock`, each checked equal to the blob
  at the tag; the agent model `gpt-5.4-mini-2026-03-17`, prompt `agent-v4`, graph `spec-003-v1`, limits as on `main`
  (6 cycles, 20 tool calls, 60,000 tokens, 120 s, $0.20 per run, 1,500 output tokens per call), `--batch-usd 3` per C
  run, $5 hand cap; SEC budgets 3,000 total, 60 per case, 2 requests/s; the cumulative SEC counter at the freeze is
  1,668; `as_of` 2026-06-30.
- `uv run pytest -q` on the frozen code: 462 passed, 0 skipped (`fixtures/raw/` present). The hash re-check command of
  the spec prints `freeze ok`.

### 2026-12-20: selection (Phase 2)
- **Positives (30).** The eval4 reserve, pool indexes 97–135 of `benchmarks/eval1/candidate_pool.json` (1-based
  numbering of `shuffled`, as in eval2–eval4): cases E80–E109. Eight items were skipped: seven because the company was
  used in an earlier case set (97, 100, 109, 124, 128, 131, 135) and one because the company was already selected
  (108, ABVC, also at 99). 31 companies qualified; by the "first 30" rule index 134 (Gold Resource) was not taken.
  The pool is now exhausted: the next fresh eval needs a new seeded pool. The period of each case is the latest
  period its Item 4.02 notice names, year-to-date for quarters; the rule applied is recorded per case in
  `cases_eval5.json` (`selection.period_rule`) and the notice excerpt in `selection.json`.
- **Cases kept by the rule that the system may find hard** (recorded before any run, not a reason to skip): notices
  about cash-flow classification only (E83 Cardiff Lexington, E85 EIDP, E89 Eagle Bancorp Montana) or disclosure only
  (E100 America's Car-Mart, E106 HCM II); an 8-K/A saying the planned 10-K/A will not be filed (E81 ABVC); interim
  statements first reported on Form 6-K under IFRS (E87 Profound Medical); statements filed only in an 8-K (E88 Regen
  BioPharma, E107 Horizon Kinetics); a 10-K filed without the auditor's consent (E102 Groove Botanicals); periods from
  2022 named in a 2025 notice (E91 Veradigm); SPACs (E101 Iris Acquisition, E106 HCM II).
- **Controls (8).** Seed `20261220`, the eval4 procedure and rule unchanged, cases C22–C29 (`controls.json`: seed,
  procedure, source sha256, every rejection). `company_tickers.json` came from the cache, the eval4 snapshot (sha256
  `9686b680…`, the same as eval4's), so the draw is reproducible offline. 12 companies drawn: 8 picked, 4 rejected for
  no FY2024 10-K.
- **SEC requests for selection:** 72 uncached (`GOLD_EVAL5_SEL` 60 — `doc_tool.py` prefixes its case ids with
  `GOLD_` — and `EVAL5_CTRL` 12); the cumulative counter is 1,740. No 403 or 429 responses.
- `cases_eval5.json`, `selection.json` and `controls.json` are fixed from here, before golden answers and any run.
