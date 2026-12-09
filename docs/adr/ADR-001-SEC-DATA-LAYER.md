# ADR-001: SEC data source and processing for reconstructing reporting corrections

- **Status:** accepted (2026-12-09). EdgarTools is the default fact source; our parser remains as a fallback (`XBRL_BACKEND=own`).
- **Decision owner:** RegOps AI product owner
- **Basis:** SPIKE-001 (`FINDINGS.md`) and a check on 12 random cases (`eval/EVAL_FINDINGS.md`)

## 1. Context

Given a query of "company, metric, period, cutoff date", RegOps AI must answer whether the company corrected that metric,
and if so, from what value, to what value, and on the basis of which documents.

What the spike showed:
- **The data is available.** The public SEC APIs and the EDGAR archive provide everything needed for free. Over ~380 requests
  there was not a single refusal (403/429) at a rate of 2 requests per second.
- **The numbers in the documents are reliable; the tagging is not always.** "As previously reported / adjustment / as restated"
  tables in the document text added up in every case checked. The machine-readable XBRL tagging had clear errors in roughly 2
  cases out of 10 (wrong year, a total tagged as an adjustment, different tags for the same line), mostly at small companies.
- **Restated numbers may not exist yet.** A company announces an error (8-K Item 4.02) and files the corrected report
  months later.
- **The aggregated Company Facts API loses what is needed.** It drops dimensions, and that is exactly where the
  "as previously reported" / "adjustment" markers live.

## 2. Decision

1. **XBRL is read through the EdgarTools library** (version pinned in `uv.lock`, currently 6.5.0), calling
   `query(include_dimensions=True)`. Values are taken from the string field `value` into `Decimal`, not from `numeric_value`
   (which is a float).
2. **No number is accepted from a single source.** An XBRL value is checked against a second source: a correction
   table in the document text or the same metric in a later report. A correction table is accepted only
   if the arithmetic "previous + adjustment = restated" adds up.
3. **Exact arithmetic only (`Decimal`).** The rounding tolerance is taken from the fact's `decimals` attribute, not set
   by hand.
4. **Compare only what is comparable.** Before comparing, the following are checked: company (CIK and name), metric, period,
   unit, dimensions, consolidation scope. On any mismatch the answer is "not comparable".
5. **The cutoff date is enforced strictly.** Only documents filed no later than the cutoff date are taken into account.
6. **Uncertainty is an answer.** If the sources disagree or there is no restatement yet, the system answers "insufficient
   data" and explains why. An Item 4.02 notice after the end of the period forbids the answer "no correction".
7. **Working with SEC by SEC's rules.** One client for the whole application: no more than 2 requests per second, a User-Agent with
   contact details, retries that honor `Retry-After`, a request budget per case. Every document is cached with a SHA-256 hash and
   a link to the source, so an answer can be reproduced without the network.
8. **The LLM only explains; it does not calculate.** The model receives the already computed comparison and the retrieved fragments, and writes
   an explanation citing them. The citations are checked by code; the model does not change numbers.

### Preliminary check of EdgarTools (2026-12-09, no requests to SEC)

EdgarTools was connected as an alternative fact source (`src/xbrl_edgartools.py`; now the default,
our parser is `XBRL_BACKEND=own`) and compared with our parser on all 64 saved reports from the spike and the check:
- **Facts:** 47 515 numeric facts. Values, periods, dimensions (including RestatementAxis) and precision matched for all of them.
  EdgarTools does not return 5 172 facts, but all of them are exact duplicates (the same number shown again in the document).
  It did not lose a single number with a different value.
- **System answers:** all 19 cases (7 from the spike and 12 from the check) gave identical statuses, deltas, source facts and
  document references with both sources.
- **Difference in notation:** compound units are written differently ("USD/shares" vs. "iso4217:USD shares"). This does not affect
  the code, but one notation must be chosen when switching over.
- **Speed:** about 45 ms per report vs. 5 ms for our parser, which is insignificant at our volume.
- The regression test `tests/test_edgartools_backend.py` checks the match on every saved report.

Not checked: fetching documents over the network by EdgarTools itself (its rate limiter). All requests go through our
client, and the decision keeps this rule.

## 3. Options considered

| Option | Why it was not chosen |
|---|---|
| Company Facts API only | Loses dimensions, i.e. the "previous / restated" markers; does not see corrections within a single report. Used only as a quick first step. |
| Our own full XBRL parser | A narrow parser has already been written for the spike, but maintaining full parsing (relationships, taxonomy extensions, Inline XBRL) costs more than taking a ready-made library. Our own parser is kept as a fallback and for tests. |
| Commercial data vendor | Costs money and adds an intermediary: in a regulatory product a reference must lead to the original SEC source, not to someone else's database. This option can be revisited if coverage beyond SEC is needed. |
| Trust XBRL tagging without cross-checking | On a random sample this would have given wrong answers in roughly 1 case out of 10. |

## 4. Consequences

**Pros**
- Not a single false "correction found" on the spike or on the random sample.
- Every answer is verifiable: a link to the document, the location in the document, a hash.
- Free source, with no licensing restrictions.

**Cons and cost**
- In roughly a third of cases the answer is "insufficient data". The interface must explain the reason and show what to expect
  (for example, "the company announced an error; the restatement has not been filed yet").
- Dependency on EdgarTools: when upgrading the version, the regression tests must be run on the saved documents.
- Each case costs 20–60 requests to SEC, i.e. from 10 seconds to half a minute on the first run (repeat runs come from the cache).

**Open risks (tasks for the MVP)**
- **SPAC mergers and name changes** under one CIK: an old SPAC report looks like a report of the new company (the Abpro case).
  **Accepted risk for the demo (product owner decision, 2026-12-09):** detection is not done until the MVP.
  - In the Abpro case the system answered safely ("insufficient data"), but by chance, not because it recognized the SPAC.
    In a similar case it could have compared the SPAC's numbers with the new company's numbers.
  - In the demo we do not use companies that recently went through a SPAC merger, or we state this restriction explicitly.
  - The MVP needs a company-change signal: the extension taxonomy prefix and the merger date.
- Checked only on net income and a few balance sheet lines; other metrics require a separate check.
- The "after fixes" metrics were obtained on the same cases where the errors were searched for; they must be confirmed on a new sample.

### Summary of checks (research closed 2026-12-09)
- **Third check:** 25 new random cases, code frozen, golden answers written blind. 0 wrong answers,
  12 of 15 corrections found with the exact delta, all 5 control companies correct.
- **MVP improvements** are made as one package, followed by one joint check on a new sample. The list is in `FINDINGS.md`,
  section "Status: CLOSED".

## 5. When to revisit

- If SEC starts denying access or changes its rules.
- If EdgarTools stops being maintained or breaks compatibility.
- If on a new sample the share of "insufficient data" exceeds ~40% or even one false confirmation appears.
