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

### 2026-12-10: blind golden answers (Phase 3)
- `GOLDEN_BRIEF.md`: the eval3 brief with eval4 paths, the longer forbidden list (eval4 `results/`, `logs/`, `score/`,
  every earlier eval directory, `results/`, `golden/`, `fixtures/`, `src/`) and the new `cause` field.
- Three annotator agents ran in parallel, each given only the brief and its case list: G1 E50–E62, G2 E63–E75,
  G3 E76–E79 and C14–C21. Each read SEC only through `spikes/001-sec-edgar/eval2/doc_tool.py --case <ID>` and wrote
  one file to `golden_parts/`. No system run had happened, so no system output existed to leak.
- Merged into `golden.json` by a scratch helper (not committed, as in eval3). The helper also ran the 3.2 format
  check: every case present once, statuses from the allowed set, values `Decimal`-parsable,
  delta = revised − original, a non-zero delta for every confirmation, `cause` as `{statement, accession, quote}` or
  `null`. No problem was found. Deviation from the spec: 3.2 names the scorer for this check, but `src/` is frozen at
  `eval4-freeze` and the scorer's loader checks only the statuses, so the check ran in the helper.
- Golden classes: 19 `confirmed_correction`, 18 `no_correction_found` (8 controls), 1 `insufficient_evidence`;
  confidence 32 high, 6 medium.
- Medium-confidence cases, for the spot-check: E51 (TechTarget; the original is the predecessor's figure in an 8-K/A
  exhibit), E61 (Nukkleus; no corrected value filed by `as_of`), E66 (Acuren) and E75 (Kestrel) (originals first
  shown in an S-4 under the same CIK, judged the same predecessor entity), E71 (Spire; labelled a revision, not a
  restatement), E77 (Immersion; several adjustments mixed, the net effect raised income).
- Annotators noted: C20 and C21 report in millions with one decimal (exact only to $0.1 million); E69 and E75 cite
  the filing that shows the exact full-dollar figure rather than the latest filing.
- SEC requests for the golden answers: 117 uncached (at most 6 per case, charged to `GOLD_<case>`); the cumulative
  counter is 1,250. The fetch-log noise the tool wrote under `results/` was reverted, not committed.

### 2026-12-10: blind system runs (Phase 4)
- The freeze hashes were re-checked before A and before B1; they matched (`src/` and `uv.lock` unchanged since
  `eval4-freeze`). Every run used the frozen command of the spec; stdout and stderr went to `logs/<label>.log`.
- Only exit codes, file counts, the count of `*.error.json` and, for B and C, the last log line (`batch cost`) were
  read. No result file or log was opened before scoring.

| Order | Run | Mode | Exit | Files | Error files | Model cost USD | Cumulative SEC counter |
|---|---|---|---|---|---|---|---|
| 1 | A | live, no model | 0 | 38 | 0 | 0 | 1,640 (+390) |
| 2 | A-1.2 | offline, worktree of `baseline-a-v1.2`, `fixtures/raw` linked | 0 | 38 | 0 | 0 | 1,640 (+0) |
| 3 | B1 | live model, `--max-cycles 1` | 0 | 38 | 0 | 0.257 | 1,653 |
| 4 | C1 | live model | 0 | 38 | 0 | 0.720 | 1,668 |
| 5 | B2 | live model, `--max-cycles 1` | 0 | 38 | 0 | 0.254 | |
| 6 | C2 | live model | 0 | 38 | 0 | 0.734 | |
| 7 | B3 | live model, `--max-cycles 1` | 0 | 38 | 0 | 0.251 | |
| 8 | C3 | live model | 0 | 38 | 0 | 0.758 | 1,668 |

- A-1.2 logged no `OfflineMiss`: it read the same document snapshot as A. The worktree was removed afterwards.
- No case produced an error file, so no blind re-run was needed.
- Model spend for the six B and C runs: $2.974 (B $0.762, C $2.212), within the $10 cap; the cap rule was applied
  before every run and never stopped one. All six runs were on one day, alternating B and C.
- SEC requests for the system runs: 405 (A 390, the agent runs 15); the cumulative counter is 1,668 of 3,000.

### 2026-12-10: scoring (Phase 5.1)
- `uv run python -m src.evaluate --score benchmarks/eval4` wrote `score/<label>.json` for all eight runs,
  `summary.json` and `RESULTS.md`; the denominators check passed (38 golden cases, 38 scored, outcomes add up).

## Results (`RESULTS.md`, `summary.json`)

| Run | Correct | Exact delta | Safe miss | Wrong | Error | `insufficient_evidence` | Controls |
|---|---|---|---|---|---|---|---|
| A | 20 / 38 | 12 | 18 | **0** | 0 | 15 / 38 | 7 / 8 |
| A-1.2 | 20 / 38 | 12 | 18 | 0 | 0 | 15 / 38 | 7 / 8 |
| B, runs 1–3 | 20 / 38 each | 12 | 18 | 0 | 0 | 15 / 38 | 7 / 8 |
| C, runs 1–3 | **21 / 38 each** | 13 | 17 | 0 | 0 | 14 / 38 | 7 / 8 |

- **Hypothesis criterion: held, on one case.** C confirmed E65 (PEDEVCO, FY2023 net income 264,000 → 1,699,000)
  with the exact delta in all three runs; A and B leave it `insufficient_evidence`. No run of any strategy gave a
  wrong answer. With one case in reach this is the narrow result the spec expected, not a statistical claim.
- **B equals A** in every run: one research cycle never moved a status. **Spread is zero**: the three runs of B, and
  the three of C, agree on every status and delta.
- **The value rule added nothing on unseen cases**: A and A-1.2 agree on all 38 (no value-rule-only confirmation).
- **ADR-001 threshold not triggered**: no false confirmation; `insufficient_evidence` 15 of 38 (39.5%, the limit is
  more than 40%, i.e. 16), one case below the limit.
- By golden class (A): confirmed corrections 12 of 19 correct (all exact), 7 safe misses; "no correction" 7 of 18
  correct, all of them controls: none of the 10 notice cases whose error did not touch net income came out
  `no_correction_found`; the one `insufficient_evidence` case (E61) correct.
- Cost and latency (warm cache; 27 of 38 cases routed to the model, 11 took the deterministic path): B $0.25 per run
  ($0.009 per routed case), median 4.2 s and p95 6.5 s per case; C $0.74 per run ($0.027 per routed case),
  median 7.0 s and p95 11.0 s. C's stop reasons in run 1: model stopped 15, no progress 9, budget (cycles) 2,
  evidence sufficient 1; no run stopped on cost.

### Refusal classes of A's 18 safe misses (Phase 5.2)

| Class | Count | Cases |
|---|---|---|
| Item 4.02 notice blocks `no_correction_found` (error did not touch net income) | 7 | E55, E57, E60, E63, E67, E78, E79 |
| Strict confirmation (values differ, no accepted passage) | 4 | E58, E62, E65, C14 |
| Rounding or unknown scope in the "previously reported" check (`not_comparable`) | 3 | E54, E69, E74 |
| Single visible version or no candidate fact | 3 | E64, E66, E75 |
| Rename or merger guard (entity name differs) | 1 | E53 |

The Item 4.02 rule is again the largest class (eval3: 4 of 7). It never produced a wrong answer and costs 7 correct
answers here.

### Search misses (golden confirms, C run 1 does not, A's comparison is `candidate_discrepancy`)
- **E58 (Equator): `rule_refused`.** The agent registered the restatement passages of the Item 4.02 8-K and the
  10-Q/A; none names the net income line, the period and a correction together, and the 10-Q/A has no
  before/after table, so `decide` did not accept them.
- **E62 (Cytta): `rule_refused`.** The agent registered the 10-Q/A correction table whose net loss row foots
  exactly (−687,143 − 36,976 = −724,119, the golden delta), but its header reads "As initially reported", which the
  value rule's header pattern (`previously`, `as reported`, `as originally`, `as filed`) does not cover. A narrow
  candidate fix for after this eval (eval4 is then a seen set).
- No `search_miss` and no `not_reachable` case: in both misses the passage was found and registered.

### Causes (hand-scored draft, run 1 of B and C; `cause_scores.json`)
- 140 kept claims (B1 74, C1 66), each scored against the golden cause and its cited passages by a scoring agent;
  the product owner reviews the disputed ones (below).
- **`quoted` claims that do not support their claim: B1 3 of 65 (4.6%), C1 2 of 44 (4.5%)**, just below the
  predicted 5–20%; `cited_unverified` claims: B1 0 of 9, C1 2 of 22. On this sample the quote check is not a weak
  label, so the verifier-model trigger is not met.
- Cases with a supporting claim that states the disclosed cause (not only numbers): B1 8 of 19, C1 10 of 19; with any
  supporting claim (numbers included, the figure in `summary.json`): B1 17, C1 16. The scorer counts every kind;
  the cause-only figure comes from the `kind` tag in `cause_scores.json`.
- Disputed claims for the product owner: E60 claim 0 (B1 and C1), E63 claim 1 (B1 and C1), E65 B1 claim 3, E75 C1
  claim 0, E72 C1 claim 3 (the `why` field of each entry gives the reason).

### Scorer defect found while reading `RESULTS.md`
- The latency median is printed as a raw float (`6.891500000000001` for C2), and the "Cases supported" cell repeats
  on every cause row. Cosmetic; `src/` stays frozen until this eval is closed, then it is fixed.
