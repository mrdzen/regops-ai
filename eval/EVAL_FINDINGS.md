# Eval follow-up: 12 unseen cases

**Golden status (2026-12-09):**
- E02, E03 and E04 were confirmed by the human reviewer against the source documents (screenshots in the chat).
- E09 was verified by Claude from Note 1 of the 10-Q.
- The remaining 8 golden answers (E01, E05–E08, C01–C03) are drafted from filing tables and not yet spot-checked.

## How cases were chosen (no cherry-picking)
- **Positives (9).** An SEC full-text search for "non-reliance" in 8-Ks filed 2025-01..2025-09 returned 1,313 hits.
  Ranked pages were scanned until no Item 4.02 8-K appeared, giving 135 Item 4.02 8-Ks. These were shuffled with seed
  20261209 and the first 9 taken, none skipped (`candidate_pool.json`).
- **Controls (3).** Companies were drawn at random from `company_tickers.json` (seed 20261210). The first 3 that file a
  10-K and have both FY2024 and FY2025 10-Ks were taken (`controls.json`).
- **Inputs, fixed by rule before running** (`cases_eval.json`):
  - concept: always "net income (loss)";
  - period: the most recent period the 4.02 names; for quarters, the year-to-date total;
  - `as_of`: 2026-06-30.
- **SEC requests:** 185 for this eval (total counter 287 of 380), all HTTP 200.

## Results versus the golden answers (`score.json`)

| | Correct | Safe miss | Dangerous |
|---|---|---|---|
| **Before fixes** (live run; `results_prefix/`) | 8 / 12 | 2 | **2** |
| After fixes (offline replay; `results/`) | 10 / 12 | 2 | 0 |

- **Dangerous** means one of two things: the system said "no correction" although the company declared those statements
  unreliable, or it confirmed a correction that does not exist.
- **The "after" figures are optimistic.** The fixes were made after seeing these same cases. Only an unseen set can
  measure them honestly.

## Failure modes found
1. **A non-reliance notice was ignored (E03, E07).** The values were unchanged because restated figures had not been
   filed yet, or had not reached the comparatives. **Fix:** a post-period Item 4.02 8-K now blocks
   `no_correction_found` and the case returns `insufficient_evidence`.
   - Cost: E02, where only the cash-flow statement was wrong, now returns "insufficient" instead of "no correction".
     This errs on the safe side.
2. **The filer mis-tagged the restated total (E06).** Benitec put the restated total under `RestatementAdjustmentMember`.
   **Fix:** take the restated value from a later filing's as-reported fact. Also recognize custom members named
   `AsRestated` / `AsCorrected`.
3. **A renamed registrant hides a predecessor (E09).** The Q3 2024 10-Q carries the new name "Abpro Holdings" but holds
   the SPAC's financials (extension prefix `acab`). The entity-name check does not catch this. **Not fixed: accepted risk for the demo (product-owner decision, 2026-12-09); deferred to the MVP.** The result
   is safe only because the two filings used different concepts. Possible signal: a change in extension namespace
   prefix, or the dei/business-combination date.
4. **Duplicate rounded facts.** The same 10-Q contains −21,770,000 and −21,800,000 (MD&A rounding). **Fix:** prefer the
   fact equal to previously-reported, otherwise the most precise one.

## What this suggests for the MVP
- On randomly chosen restatements, the system confirmed 5 of 5 real corrections to net income (after the fixes; 4 of 5
  before). It never claimed a false correction.
- It returns "insufficient" in about 1 case in 3, mostly when restated figures do not exist yet. That is honest
  behaviour, but a demo should explain it in the UI.
- The remaining blind spot is predecessor and SPAC history under one CIK.
