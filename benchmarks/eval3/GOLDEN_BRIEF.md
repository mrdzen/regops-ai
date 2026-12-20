# Brief: draft blind golden answers for eval2 cases

You are an independent annotator. For each assigned case, determine from SEC filings what the correct answer is.

## Hard rules
- **Do NOT open, list or read** any of these: `eval3/results/`, `eval3/run_live.log`, `eval2/` (except `eval2/doc_tool.py`), `eval/`, `results/`, `golden/`,
  `fixtures/`, other agents' files in `eval3/golden_parts/`. Do not run `src.investigate` or `src.evaluate`. Your answers
  must come only from the filings.
- Access SEC **only** through `uv run python eval2/doc_tool.py ... --case <CASE_ID>` (run from
  `/Users/mrdzen/dev/spike-01`). Never call sec.gov any other way. Each case has a budget of about 60 uncached requests.
  Prefer `grep` and `table` over dumping whole documents.
- Consider only filings filed on or before the case's `as_of` (2026-06-30); the tool already enforces this.
- Read the human-readable statements and notes (income statement, restatement note). Do not rely on XBRL tags.

## Each case gives
`cik`, `concept_hint` (always "net income (loss)"), `period` (exact duration start..end), `as_of`, and for
restatement cases `selection.item402_8k`, the Item 4.02 notice that put the company in the sample.

"Net income (loss)" means the bottom-line net income (loss) attributable to the registrant (us-gaap NetIncomeLoss). If
the company has no noncontrolling interest, that is simply the bottom-line net income (loss). It is not "net loss
attributable to common stockholders" after preferred dividends, and not comprehensive loss.

## Decide one expected status
- **confirmed_correction**:
  - A filing filed by `as_of` presents a corrected value for exactly this period and concept, explicitly identified as a
    restatement, correction or revision (for example "As Restated" columns, a restatement note, or "previously
    reported / adjustment / as restated" tables).
  - The corrected value differs from the value originally reported.
- **no_correction_found**: later filings by `as_of` show the same value for this period, either because the error did not
  affect net income or because there was no error (controls).
- **insufficient_evidence**:
  - A correction is expected, for example the company declared non-reliance, but no corrected value for this exact
    period was filed by `as_of`.
  - Or the filings available do not let you establish the original and the later value for this exact period.
- **not_comparable**: the original figure and the later figure belong to different reporting entities, so comparing them
  is invalid. Typical examples are SPAC financials before a merger versus the combined company, or predecessor versus
  successor.

## Values (strings, full US dollars, negative for losses, e.g. "-12339000")
- `original_value`: the value as first reported for this exact period. Use the original 10-Q or 10-K for that period;
  for a year-to-date period, the 10-Q that covers it. Give its accession.
- `revised_value`: the latest corrected value filed by `as_of` for this exact period, with its accession. For
  no_correction_found, use the value in the later filing you compared against.
- `delta` = revised − original. Use `null` where unknowable.
- Watch scale ("in thousands") and parentheses (negative).
- If the original filing never presented this exact period, say so in notes.

## Output
Write **one JSON file** `eval3/golden_parts/<YOUR_GROUP>.json`:
```json
{"annotator": "<group>", "cases": {"E10": {
  "expected": "confirmed_correction|no_correction_found|insufficient_evidence|not_comparable",
  "original_value": "-123", "original_accession": "0000000000-00-000000",
  "revised_value": "-456", "revised_accession": "...", "delta": "-333",
  "evidence": [{"accession": "...", "doc": "...", "quote": "short verbatim quote with the number"}],
  "confidence": "high|medium|low",
  "notes": "1-3 sentences: what the error was, whether it touched net income, anything ambiguous"}}}
```
Finish with a short summary: one line per case with expected status and confidence.
