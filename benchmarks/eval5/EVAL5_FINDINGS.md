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

### 2026-12-20: blind golden (Phase 3)
- `GOLDEN_BRIEF.md`: the eval4 brief with eval5 paths, the doc_tool command from the repository root, a neutral
  "Cause" heading, and a forbidden list covering every other `benchmarks/` folder, `fixtures/`, `var/`, `datasets/`,
  the application code and the specs.
- Three annotator agents in parallel, each with the brief and only its case list: G1 E80–E92, G2 E93–E105, G3
  E106–E109 and C22–C29. Each reported reading only the brief, its own entries of `cases_eval5.json` and
  `selection.json`, and SEC through `doc_tool.py --case`.
- `golden.json` merged from `golden_parts/` (38 cases, every `confirmed_correction` with a delta) and loaded by the
  scorer's own loader. Classes: 17 `confirmed_correction`, 19 `no_correction_found`, 1 `insufficient_evidence`, 1
  `not_comparable`.
- SEC requests for the golden answers: 111 uncached; the cumulative counter is 1,851.
- Judgement calls the annotators flagged, for the human spot-check: E87 (IFRS original against a later US GAAP
  figure; `insufficient_evidence`, medium), E88 (original taken from unaudited figures in an Item 2.02 8-K; low),
  E104 (thousands against a later full-dollar figure, see below), E107 (reverse merger; `not_comparable`, medium),
  C25 (a control with a disclosed revision of FY2024), E96, E98, E103 (attributable-to-parent line and a restatement
  table whose parts do not foot).
- **Rules fixed before any system run** — user (2026-12-20); `golden.json` itself is not edited:
  - **E104:** a delta of either 2,314,000 (both values as reported in thousands) or 2,313,497 (the restated value as
    later reported in full dollars) is correct; the difference is rounding to thousands only. If the scorer marks
    the case `wrong` for the other delta, the case is re-marked `correct` by hand in the findings and the headline.
  - **E88:** the user checks it by hand in the spot-check. If the user agrees that the original value comes from the
    first 10-K for the period, as the brief says (both 10-Ks show −668,255), the expected status is
    `no_correction_found` and the case is re-marked by hand; otherwise the annotator's answer stands.

### 2026-12-20: blind system runs (Phase 4)
- The freeze hashes were re-checked before `a`; they matched. Every run used the frozen command of the spec;
  stdout and stderr went to `logs/<label>.log`. Only exit codes, file counts and the count of error files were read;
  no result file or log line was opened.

| Order | Run | Mode | Exit | Files | Error files | Model cost USD | Cumulative SEC counter |
|---|---|---|---|---|---|---|---|
| 1 | a | live, no model | 0 | 38 | 0 | 0 | 2,267 (+416) |
| 2 | a-pre014 | offline, worktree of `f8282cb`, `REGOPS_ROOT` of this checkout | 0 | 38 | 0 | 0 | 2,267 (+0) |
| 3 | c-run1 | live model, `--batch-usd 8` | 0 | 38 | 0 | 0.713 | 2,282 (+15) |
| 4 | c-run2 | live model, `--batch-usd 8` | 0 | 38 | 0 | 0.697 | 2,284 (+2) |
| 5 | c-run3 | live model, `--batch-usd 8` | 0 | 38 | 0 | 0.720 | 2,284 (+0) |

- `a-pre014` logged no `OfflineMiss` (`grep -c` gave 0): it read the same document snapshot as `a`. The worktree was
  removed afterwards.
- **Deviation: `--batch-usd 8` instead of 3** — user (2026-12-20). The first `c-run1` attempt exited 2 before any
  case ran (`worst case 7.60 USD exceeds --batch-usd 3.00`): the agent refuses a ceiling below cases × the per-run
  limit (38 × $0.20). No model call, no SEC request, no output file. The C runs use `--batch-usd 8`, as eval4; the $5
  hand cap for all three runs is unchanged. `freeze.json` keeps the value recorded at the freeze; the code is not
  affected.
- For the C runs only the last log line (`batch cost`) was read in addition. The freeze hashes were re-checked before
  each C run; they matched. The $5 cap rule was applied before `c-run2` ($2.14) and `c-run3` ($2.84) and never stopped
  a run. Model spend for the three C runs: $2.131. No case produced an error file, so no blind re-run was needed.
- SEC requests for the system runs: 433 (`a` 416, the C runs 17); the cumulative counter is 2,284 of 3,000.

### 2026-12-20: scoring (Phase 5.1–5.2)
- `uv run regops evaluate --score benchmarks/eval5 --baseline a --candidate c` wrote `score/<label>.json` for all
  five runs, `summary.json` and `RESULTS.md`; the denominators check passed (38 golden cases, 38 scored).

| Run | Correct | Exact delta | Safe miss | Wrong | Error | `insufficient_evidence` | Controls |
|---|---|---|---|---|---|---|---|
| a | 22 of 38 | 11 of 17 | 15 | 1 (E88) | 0 | 14 | 7 of 8 |
| a-pre014 | 20 of 38 | 11 of 17 | 17 | 1 (E88) | 0 | 16 | 7 of 8 |
| c-run1, c-run2, c-run3 | 22 of 38 each | 11 of 17 | 15 | 1 (E88) | 0 | 14 | 7 of 8 |

- **Criterion (a), SPEC-014: held.** `a` and `a-pre014` differ in two cases only, E101 and E109, both
  `insufficient_evidence` to `no_correction_found`, both scored `correct` (golden `no_correction_found`). No
  SPEC-014 flip is wrong; the rule stays. It adds two correct answers on this set.
- **Criterion (b), C against A: not_shown.** All three C runs equal `a` on every case (status and delta); no new
  wrong. Spread across C runs: none.
- **Criterion (c), ADR-001 threshold for A: triggered by E88** (counted as a false confirmation);
  `insufficient_evidence` 14 of 38 (37%), under the 40% limit.
- **E104:** the system's delta equals golden (2,314,000); the pre-fixed rounding rule was not needed.
- **E88, the only wrong answer, in every run including `a-pre014`** (so not caused by SPEC-014). The system confirmed
  a correction of +141,000 from the company's own restatement table in the first FY2024 10-K
  (`0001641172-25-009968`, "Originally Presented" −809,255, restated −668,255; `correction_table_only`). Golden
  (low confidence) is +198,997, from the unaudited −867,252 in the November 2024 8-K. The brief's literal reading
  (original value from the first 10-K, which already shows −668,255) gives `no_correction_found`. The case has three
  readings; under the pre-fixed rule the system's answer is wrong under both golden and the literal reading.

### 2026-12-20: closed without spot-check — user
- The user stopped the work on this branch after scoring. Not done: the human spot-check (Phase 5.4, including E88),
  cause scoring of `c-run1` (Phase 5.3), and the documents of Phase 6 (`benchmarks/README.md`, `AGENTS.md`,
  `PRODUCT.md`). The numbers above are the scorer's, unreviewed; E88 stays `wrong` as scored.
- Spend: model $2.131 (three C runs); SEC 616 uncached requests in this eval (selection 72, golden 111, runs 433);
  the cumulative counter is 2,284 of 3,000.
