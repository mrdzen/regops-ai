# Eval2: 25 unseen cases, code frozen, golden answers written blind

## Protocol
- **Code frozen before case selection.** Hashes are in `freeze.json`; I checked them before the run. No fixes were made
  after the run.
- **Positives (20).** The next items from the same seeded pool of Item 4.02 8-Ks (`eval/candidate_pool.json`, indexes
  10–32). Three items were excluded, each by a rule:
  - Arax: the notice names no financial-statement period; it is about a filing-deadline error.
  - Allurion and dMY Squared: companies already used.

  Inputs (`cases_eval2.json`):
  - concept: "net income (loss)";
  - period: the latest period the notice names (year-to-date for quarters);
  - as_of: 2026-06-30.
- **Controls (5).** A seeded sample of `company_tickers.json` (seed 20261211); each has a 10-K for a fiscal year ending
  in 2024 and a later 10-K (`controls.json`).
- **Golden answers.** Three annotator agents wrote them (`golden_parts/`, merged in `golden.json`). They worked only from
  filing text, through `doc_tool.py`, with no access to system outputs. They had to quote numbers verbatim.
- **Human check (2026-12-09):** the reviewer confirmed E26 against the 10-Q/A restatement table and E23 against the FY2024 10-K restated income statement.
- **Leak note.** I (the system's author) accidentally saw system statuses for E10–E19 in a log line before the golden
  answers were written. That is why the golden answers were delegated.
- **SEC requests:** about 390 for the system run plus the annotators' reads; no 403/429 responses.

## Result (`score.json`)

| Outcome | Cases | Count |
|---|---|---|
| Correct | E11, E14, E17, E18, E22, E23, E28, E29, C04–C08 | **13 / 25** |
| Safe miss: "insufficient" or "not comparable" when an answer existed | E10, E12, E13, E15, E16, E19, E20, E21, E24, E25, E27 | **11 / 25** |
| Wrong answer: correction confirmed, wrong line | E26 | **1 / 25** |
| Invented correction, or "no correction" when one existed | none | **0 / 25** |

**By golden class**
- **Real corrections to net income (14).** 6 were confirmed with the exact delta. 1 was confirmed with the wrong line
  (E26). 7 were not confirmed.
- **Restatement notices that did not change net income (4).** None was wrongly confirmed; the system said
  "insufficient" or "not comparable".
- **Correction expected but not filed by as_of (2).** Both were correct.
- **Controls (5).** All 5 were correct.

This is lower than eval1 after the fixes (10/12). That number was optimistic because the fixes were made on the same
cases. **The honest estimate is this one:** the system confirms about half of real net-income corrections exactly, never
invents a correction, and almost never says "no correction" wrongly.

## Failure analysis (causes, not fixed: code is frozen)

1. **The filer's tag puts the wrong line under NetIncomeLoss (E26, Camber).**
   - The text shows "Net loss" of −64,891,096 for the whole group, including the minority share, and "Net loss
     attributable to Camber" of −63,670,948.
   - The XBRL tags the group total as `NetIncomeLoss`. The attributable amount is tagged
     `NetIncomeLossAvailableToCommonStockholdersBasic`.
   - The system followed the tags. The correction is real, but the delta belongs to the wrong line: −946,587 instead of
     −572,685.
   - **MVP check:** if NCI is nonzero and `NetIncomeLoss` equals `ProfitLoss`, flag a tagging error and check it
     against the statement label.
2. **The confirmation step is too strict (E10, E13, E15, E16).**
   - The values differ and a restatement exists, but retrieval found no passage naming line, period and correction.
   - E13 and E15 had the exact delta. E16 had the first restatement but not the second.
   - E10 is ambiguous: the change comes from a later "revision" unrelated to the 4.02.
3. **A renamed company is treated as a different entity (E25 Minim→FiEE, E27 Conduit→CDT Equity).**
   - The name check that protects against SPAC predecessors also blocks plain renames.
   - Both answers are safe but wrong. A rename should be recognised from former names in submissions metadata.
4. **"Previously reported" rounding (E21).**
   - The original 10-Q has 11,472,321; the restatement table, in thousands, has 11,472.
   - The exact-equality check rejected the mapping. Tolerance from `decimals` should apply here as it does elsewhere.
5. **A 4.02 notice blocks "no correction" (E19, E20, E24).**
   - The error did not touch net income, so the golden answer is "no correction" and the system says "insufficient".
   - This is the conservative rule added after eval1. It costs 3 answers and prevents dangerous ones.
6. **The restatement appears only in an 8-K exhibit (E12).** The system does not read restated statements filed as 8-K
   exhibits.

## Post-scoring defensive change (2026-12-09, product-owner decision)
- **Change:** a simplified version of fix 1. If a filing tags `NetIncomeLoss` equal to consolidated `ProfitLoss` while the
  noncontrolling interest is nonzero, the fact is flagged. The case then returns `insufficient_evidence` and names the
  likely tagging error.
- **Rerun:** offline, on all 37 cases (spike, eval1 and eval2). **Only E26 changed**, from wrong line to safe miss
  (`results_postfix/`).
- **Eval2 is now** 13 correct, 12 safe misses and 0 wrong answers. This one change was made after seeing E26, so the
  "0 wrong" needs to be confirmed on a new set.
- **Deferred to the MVP:** selecting the correct attributable line instead of only flagging the conflict.

## Conclusion for the demo
- Safe to show: confirmed corrections come with exact deltas and source documents, and controls produce no false alarms.
- Must be explained in the UI: about 45% of cases end in "insufficient" or "not comparable", each with its reason.
- Must be fixed before relying on deltas for companies with minority interests: the tagging check for E26.
