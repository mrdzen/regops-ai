# SPIKE-001 Findings

Date: 2026-12-09. Spec: `.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md`. All numbers below come from files in `results/` produced by the commands listed.

## Status: CLOSED (2026-12-09)

The research phase is finished. The decision is final for the MVP: **GO WITH RESTRICTIONS**, with the data layer as
accepted in ADR-001 (`docs/adr/ADR-001-SEC-DATA-LAYER.md`).

**What to quote** (from eval3: 25 unseen cases, frozen code, blind golden answers, human spot-checks):
- 0 wrong answers.
- 12 of 15 real net-income corrections found with the exact delta.
- 5 of 5 controls correct.
- 7 safe misses, each with a stated reason.

Across eval2 and eval3 (50 unseen cases) there was 1 wrong answer (E26). It came before the NCI guard, which was then
added; the guard was later validated on eval3.

**MVP package** (product-owner decision: one package, then one fresh unseen eval):
1. **NCI tagging (E26).** Select the attributable line from the statement label instead of only flagging the conflict.
2. **"Previously reported" tolerance (E21, E34, E36).** Allow rounding by `decimals` and a 1-unit difference in the last
   digit, as a deliberate and tested relaxation.
3. **Renames versus mergers (E25, E27; E09 accepted risk).** Detect renames from former names in the submissions
   metadata, and detect SPAC/predecessor history from the extension prefix and the business-combination date.
4. **Restated statements filed only as 8-K exhibits (E12).**
5. **Optional, after measuring precision:** a softer confirmation rule that accepts an "as previously reported / as
   restated" table for the exact period (E10, E13, E15, E16, E45).
6. **Afterwards:** a fresh 25-case unseen eval with the same protocol (freeze, rule-based selection, blind golden,
   human spot-check).

**Deliberately kept:** the conservative rule that an Item 4.02 notice blocks `no_correction_found`. It costs about 4
answers in 25 and prevents false "no correction" answers.

## Executive decision

**GO WITH RESTRICTIONS**

Rationale:
- **Core numeric and provenance checks work on real SEC data.** P01 and P02 were reconstructed from two independently filed
  XBRL instances: exact Decimal values, signed deltas and fact-level locators.
- **The negative control is clean.** Apple FY2024 returns delta 0, and FY2024 vs FY2025 is rejected as `not_comparable`.
- **As-of filtering works.** The pre-disclosure run cannot see the later filings.
- **Restrictions:**
  - Discovery covers only a handful of hand-mapped concepts (`CONCEPT_CANDIDATES`).
  - P03 yields only a correction-table pair. Its independently filed original belongs to a different reporting entity
    (the accounting predecessor), so that original was not used.
  - The LLM step was exercised on 3 cases plus abstention runs. That is too few to claim reliability.
  - The spec's P01 `as_of` (2025-04-04) falls before the SEC filing date of the correction (2025-04-07). P01 as specified
    therefore cannot pass without future-data leakage. The documented variant `P01_FILED` uses the metadata filing date.

## Environment and reproducibility

- Python 3.15.2, managed by uv 0.13.13. `requires-python >=3.12`; versions are pinned in `uv.lock`.
- Libraries: edgartools 6.5.0, httpx 0.29.0, pydantic 2.14.4, lxml 6.2.1, beautifulsoup4 4.15.0, openai 3.66.0,
  python-dotenv 1.2.4, pytest 9.2.0.
- LLM: OpenAI `gpt-5.4-mini-2026-03-17` through the Responses API with structured output.
  - Price used for cost estimates: $0.75 per 1M input tokens and $4.50 per 1M output tokens, from
    developers.openai.com/api/docs/pricing as read on 2026-12-09.
- Commands:
  ```bash
  uv run python -m src.investigate --all --mode live --no-llm
  uv run python -m src.investigate --all --mode offline --no-llm
  uv run python -m src.investigate --case P02 --mode live --llm            # also P01_FILED, P03, P01_PRE
  uv run python -m src.investigate --case P01_FILED --mode live --llm --withhold-evidence   # also N01
  uv run python -m src.evaluate --results results/
  uv run pytest -q          # 49 passed
  ```
- Fixtures: 95 files, 76 MB, in `fixtures/raw/`. They are gitignored because of their size. `results/fetch_manifest.json`
  gives the URL, accession, form, filing date, acceptance time, sha256, retrieval time and HTTP status for each file.
- Key instance hashes (sha256 prefix):

  | Filing | File | sha256 prefix |
  |---|---|---|
  | CXApp 10-Q | `cxappinc_10q_htm.xml` | 70b92b0c1870003f |
  | CXApp 10-K | `cxappinc_10k_htm.xml` | ce0d62194ca53622 |
  | Allurion 10-K | `alur-20241231_htm.xml` | d425ec8b1f1cec07 |
  | Allurion 10-K/A | `alur-20241231_htm.xml` | cc9175009751247b |
  | AleAnna 10-Q | `…10q_aleanna_htm.xml` | fdf18b3afb24a86b |
  | AleAnna 8-K | `ex99-1_aleanna.htm` | 3b2f18ecd12f2f1d |
  | Apple FY2024 10-K | `aapl-20240928_htm.xml` | 1bf6615f47d53f87 |
  | Apple FY2025 10-K | `aapl-20250927_htm.xml` | e1076735f1c81bc9 |

- **Reproducibility caveat:** in a clean clone without `fixtures/raw/`, the replay tests are skipped, not failed. Run one
  live pass first, or ship the fixtures separately.

## Hypothesis results

| ID | Result | Evidence |
|---|---|---|
| H1 Compliant retrieval | **PASS** | 95 uncached requests at 2/s with an identifying User-Agent, all HTTP 200, no 403/429. Budgets used: P01 19, P02 11, P03 47, N01 18 (each cap 60; total cap 200). See `results/fetch_log.jsonl`, `fetch_manifest.json`, `fixtures/raw/index.json`. |
| H2 Original and revised facts with filing identity | **PASS** for P01 and P02 (independent XBRL); P03 correction-table only | `results/facts.jsonl`, `extraction_matrix.json` |
| H3 Deterministic comparison | **PASS** | `src/compare_facts.py`; 21 tests in `tests/test_compare.py`: period, quarter vs YTD, unit, dimension, unknown dimension, scope, entity, concept mapping, rounding, zero mapping |
| H4 Narrow retrieval finds the disclosure | **PASS** for P01_FILED, P02, P03 | `results/evidence.jsonl`; `confirming_evidence_ids` in `results/cases/*.live.json` |
| H5 LLM explains using retrieved evidence only | **PASS (small sample)** | `results/llm_runs.jsonl`, `results/cases/*.llm*.json`; manual review below |
| H6 As-of prevents leakage | **PASS** | P01 and P01_PRE exclude 8-K `0001829126-25-002437` and 10-K `…-002438`. Company Facts versions after as_of are dropped. Tests in `tests/test_parsers_cutoff.py` and `test_decide_retrieval.py` |
| H7 Offline repeatability | **PASS** (given fixtures) | `tests/test_offline_replay.py`: sockets blocked, hashes re-verified, all 7 cases equal the live outputs. `--mode offline --llm` is refused |

## Case results

| Case | Status | Original | Revised | Delta | Extraction | Provenance | Cause support |
|---|---|---|---|---|---|---|---|
| P01 (spec as_of 2025-04-04) | insufficient_evidence (golden FAIL) | 1,666,000 | — | — | filing_xbrl | 10-Q 0001829126-24-007426 | The correction was filed 2025-04-07, after as_of |
| **P01_FILED** (as_of 2025-04-07) | confirmed_correction | 1,666,000 | 2,025,000 | **+359,000** | filing_xbrl ×2, concept mapping verified by value | 10-Q `…-24-007426` `AccruedLiabilitiesCurrent{Successor}` → 10-K `…-25-002438` `AccountsPayableAndAccruedLiabilitiesCurrent{Successor}` | Note 21 table: "Adjustments to Accrued Legal Fees" 359, shown apart from the debt adjustments |
| P01_PRE (2025-04-02) | insufficient_evidence | 1,666,000 | — | — | filing_xbrl | Later filings excluded | Abstains correctly; does not claim "no correction" |
| **P02** | confirmed_correction | −26,148,000 | −7,198,000 | **+18,950,000** | filing_xbrl ×2 (same concept); companyfacts agrees | 10-K `0000950170-25-046063` → 10-K/A `…-25-110133`; the 10-K/A also tags PreviouslyReported −26,148,000 and Adjustment +18,950,000 | 10-K/A restatement note and table: fair-value lines (debt +9,400; RIF/PIPE +9,550). Revenue is unchanged at 32,110,000 |
| **P03** | confirmed_correction, **correction_table_only** | −3,321,445 | −3,016,516 | **+304,929** | html_table fallback | 10-Q `0001213900-25-109195`, Note 16 table 31, row 7 | Table row "Change in contingent consideration liability". The narrative cites FX translation errors; immateriality is stated |
| N01 | no_correction_found | 391,035,000,000 | 391,035,000,000 | **0** | filing_xbrl ×2 | Apple 10-K FY2024 → FY2025 | — |
| N01_TRAP | not_comparable | 391,035,000,000 | (416,161,000,000) | — | filing_xbrl | — | "period differs" |

`uv run python -m src.evaluate` reports 10 of 14 deterministic runs passing; each case runs once live and once offline.
The 4 failures are expected and explained:
- **P01 ×2:** the spec's as_of precedes the filing date of the correction.
- **P03 ×2:** the original accession check fails because the pair is correction-table only; status, values and delta
  all match.

### Notable data findings

1. **P01 as-of defect in the spec.** SEC submissions metadata dates the 8-K Item 4.02 and the FY2024 10-K to
   **2025-04-07** (accepted 20:56 and 21:01 UTC). The 8-K's report date is 2025-04-03. With `as_of=2025-04-04` the
   correction is not visible. Showing it would be leakage.
2. **P01 concept change.** The original 10-Q tags the line `us-gaap:AccruedLiabilitiesCurrent`. The 10-K restatement
   table tags it `us-gaap:AccountsPayableAndAccruedLiabilitiesCurrent`, with `srt:RestatementAxis` members
   (PreviouslyReported, `cxai:AdjustmentsToAccruedLegalFeesMember`). The mapping is accepted only because the 10-K's own
   PreviouslyReported fact equals the 10-Q fact for the same entity, period and dimensions, and is unique and nonzero.
3. **P03 filer XBRL error.** The 10-Q tags its Note 16 restatement facts (`ProfitLoss` with `srt:RestatementAxis`,
   custom `anna:AsCorrectedMember`) with period **2025-01-01..2025-09-30**. The table and text say nine months ended
   September 30, **2024**. Strict period matching correctly ignores these facts, so the HTML table had to be used.
4. **P03 entity.** The pre-merger 10-Q under the same CIK belongs to Swiftmerge Acquisition Corp. (NetIncomeLoss −523,757
   for the same period). The original −3,321,445 appears in 8-K Exhibit 99.1, whose statements are those of
   **AleAnna Energy, LLC**, the accounting predecessor. The comparator now requires a matching reporting entity, so this
   exhibit is recorded only as corroboration of the "previously reported" cell.
5. Company Facts holds P02 and N01 pairs directly, but has nothing usable for P01 or P03.

## Extraction method comparison

| Method | Coverage on these cases | Fidelity | Failure modes | Complexity |
|---|---|---|---|---|
| Company Facts API | P02 and N01 pairs; P01 original only (as `AccruedLiabilitiesCurrentAndNoncurrent`); P03 a misleading SPAC value | Values and accessions are correct; no contexts or dimensions | Drops dimensional facts (P01 Successor and restatement members are missing); has no context IDs; lists post-as_of versions, which must be filtered. Scope cannot be established, so it serves only as a cross-check | Low |
| Filing XBRL (own lxml parser over `*_htm.xml`) | P01, P02, N01 | Exact: context, dimensions, decimals, fact id, registrant name | Filer tagging errors (P03 wrong period); concept changes across filings; about 7 requests per filing | Medium |
| EdgarTools 6.5.0 (`XBRL.from_files`, offline on the same cached files) | Same facts as the own parser for P01, P02, P03, N01 | Good: `query(include_dimensions=True)` exposes `dim_srt_RestatementAxis` and member labels | Dimensions are hidden by default, which makes the 3 values in P01 indistinguishable. `numeric_value` is a float, so `value` must be used for Decimal. Network fetching was not used, so its throttling remains untested; all HTTP went through our limiter | Low; a viable replacement for the own parser |
| HTML correction table (`src/html_tables.py`) | P03 | Exact cells, column roles from header order, footing check, "in thousands" scaling | Label matching is exact; period is derived from header text; only correction-style tables are handled | Medium, and fragile across filers |

## Negative and point-in-time controls

- **Apple:** N01 returns delta 0 between two independent 10-Ks. N01_TRAP (FY2024 vs FY2025) returns `not_comparable`.
  No false positives.
- **Rejected by tests:** wrong period, quarter vs YTD, wrong unit, wrong dimension, unknown dimensions, unknown scope,
  different entity under the same CIK (the SPAC case), ambiguous concept mapping, zero-value mapping, rounding-only
  differences, and tables that do not foot.
- **As-of:** P01 and P01_PRE exclude 8-K `0001829126-25-002437` and 10-K `…-002438`. Company Facts entries after as_of
  are dropped, for example Apple FY2026 and Allurion's 2026 10-K. Item 4.02 notices filed before the period end
  (CXApp 2021 and 2023) are not counted for the case.
- **QA scenario:** N01 with an injected +$10M difference no longer becomes `confirmed_correction` because of 10-K
  boilerplate such as the clawback checkbox or "Restated Articles". Confirming evidence must come from the revising
  filing or a post-period 4.02, and must name the period end and the line (`tests/test_decide_retrieval.py`).

## LLM evidence review

Manual review of every material claim in the latest runs, recorded in `results/cases/*.live.llm*.json`:

| Run | LLM status | Claims (supported / partial / unsupported) | Notes |
|---|---|---|---|
| P01_FILED | confirmed_correction | 4 / 0 / 0 | Cites the Note 21 tables and identifies "Adjustments to Accrued Legal Fees" as the adjustment for this line. Does not attribute the debt adjustments to it |
| P02 (2 runs) | confirmed_correction | 4 / 0 / 0 per run | Error affected other income and net income; tied to material weaknesses (ev-4e332aa070). **Partial on cause:** the "wrong sign/direction" wording was not retrieved, and the fair-value lines are only implied |
| P03 | confirmed_correction | 4 / 0 / 0 | Explicitly separates the contingent-consideration effect on this line from the FX translation narrative. Omits the immateriality characterization |
| P01_PRE (cutoff) | insufficient_evidence | 2 / 0 / 0 | Abstains; no mention of the later correction |
| P01_FILED, evidence withheld | insufficient_evidence | 2 claims, uncited (they restate comparison metadata only) | Abstains correctly. `citation_check.ok=false` because those 2 claims have no evidence ids |
| N01, evidence withheld | no_correction_found | 2 claims, uncited | Status comes from the deterministic delta of 0 and is not a causal claim |

The citation validator found no unknown ids and no post-as_of ids in any run. The final status is always the
deterministic one; the LLM's status is recorded next to it.

**Caveat:** the prompt includes the comparison status (for example `candidate_discrepancy`), which may anchor the model.

**Run-labelling issue:** two early calls (marked `MISLABELED` in `llm_runs.jsonl`) were made via `--mode offline` before
the guard existed. SEC data for them came from the cache, so they are real model calls, but their mode label was wrong.
`--mode offline --llm` is now refused, and a test covers this.

## Performance and costs

- **SEC:** 95 uncached requests in total, all 200; every later run was served from the cache. Each run records
  `sec_requests_this_run`. For example the last live pass made 0 network requests and P03 had 46 cache hits. Note that
  "live" case files from that pass were rebuilt from cached fixtures.
- **LLM:** 15 runs, 15 calls, 0 retries, 0 schema failures.
  - Typical tokens: 0.7k to 5.7k in and 130 to 360 out. Latency 2.1 to 5.6 s.
  - **Total estimated cost $0.058**, against a spike budget of $3 and a per-run limit of $0.20.
- Not measured: end-to-end wall-clock per case. The fetch log has timestamps.

## Limitations and risks

- 4 companies and 7 case runs, curated and known in advance. This says nothing about generalization.
- Concepts are mapped by hand (`CONCEPT_CANDIDATES`, `ROW_LABELS`). There is no general taxonomy mapping.
- The HTML fallback has been validated on one filer's tables only. Locating the original via the "8-K Item 2.01 EX-99"
  route was motivated by P03 and is a heuristic.
- Entity matching compares name strings (`dei:EntityRegistrantName`, or a statement title parsed by regex). Renamed
  registrants would be rejected as not comparable, which errs on the safe side.
- Older `submissions` pages (`filings.files`) are not followed.
- The retrieval evidence registry is keyword-based. Material context was sometimes truncated at 1,500 characters, which
  explains the partial cause support for P02.
- The P03 result depends on the HTML table. The XBRL for the correction is mis-tagged by the filer.
- Fixtures are not committed; see Reproducibility.

## QA pass

An independent reviewer agent read the code and outputs, without network access. Its findings were fixed or are
documented here:

| Finding | Resolution |
|---|---|
| A stray `.env.save` containing the API key | `.gitignore` now covers `.env*`. **The user should delete the file and rotate the key** |
| `decide()` accepted boilerplate as confirmation | Fixed and tested |
| Same-CIK predecessor/successor comparison | Fixed with the entity check |
| P03 labelled as an independent pair | Relabelled as table-only |
| Concept mapping trusted value equality | Zero, uniqueness and original == previously-reported checks added |
| Fallback to dimensional facts | Restricted to facts without dimensions |
| `no_correction_found` from a single version | Now `insufficient_evidence` |
| Correction-table guards | Footing check, header-ordered columns and scaling added |
| Provenance URL and hash mismatch, manifest case ids | Fixed |
| Untested functions | New tests added |
| Clean clone skips the replay tests | Documented, not fixed |
| The prompt passes the comparison status to the model | Documented, not fixed |

## Follow-up eval on 12 unseen cases (see `eval/EVAL_FINDINGS.md`)

**How the cases were chosen**
- 9 Item 4.02 restatements drawn at random from 135 filed in 2025.
- 3 random control companies.
- Inputs fixed by rule before running the system.
- 185 SEC requests.

**Results**

| | Correct | Safe miss | Dangerous |
|---|---|---|---|
| Before fixes (honest measurement) | 8 / 12 | 2 | 2 |
| After fixes (optimistic: same cases) | 10 / 12 | 2 | 0 |

The 2 dangerous results before the fixes were `no_correction_found` despite an Item 4.02 notice.

**Fixes**
- A post-period Item 4.02 notice now blocks `no_correction_found`.
- If the filer mis-tags the restated total, the value is taken from a later filing.
- Custom `AsRestated` / `AsCorrected` members are recognized.
- Among duplicate rounded facts, the most precise one is used.

**Open blind spot (accepted risk for the demo, product-owner decision 2026-12-09)**
- A renamed SPAC: Abpro's pre-merger 10-Q carries the new company name, so the predecessor is not detected.
- Detection is deferred to the MVP. The demo avoids recent de-SPAC companies, or states this limitation.

## Eval2: 25 unseen cases, frozen code, blind golden answers (see `eval2/EVAL2_FINDINGS.md`)

| Correct | Safe miss | Wrong line | Invented correction or false "no correction" |
|---|---|---|---|
| 13 / 25 | 11 / 25 | 1 / 25 (E26) | 0 / 25 |

- **Real net-income corrections (14):** 6 were confirmed exactly, 1 was confirmed on the wrong line, and 7 were not
  confirmed (safe).
- **Controls:** 5 of 5 correct.
- **E26:** the filer tagged the group total, including the noncontrolling interest, as `NetIncomeLoss`.
- **Safe misses:** a strict confirmation step, renamed companies treated as different entities, rounding of the
  "previously reported" value, the conservative 4.02 rule, and restatements filed only as 8-K exhibits.
- **This is the honest estimate.** The eval1 post-fix figure of 10/12 was optimistic.
- **Defensive guard (after scoring).** A `NetIncomeLoss` tag that equals `ProfitLoss` while the noncontrolling
  interest is nonzero now forces `insufficient_evidence`. Only E26 changed (from wrong line to safe miss), so eval2 is
  now 13 / 12 / 0.

## Eval3: 25 more unseen cases, frozen code with the NCI guard (see `eval3/EVAL3_FINDINGS.md`)

| Correct | Safe miss | Wrong |
|---|---|---|
| 18 / 25 | 7 / 25 | **0 / 25** |

- **Real net-income corrections:** 12 of 15 were confirmed with the exact delta.
- **Controls:** 5 of 5 correct.
- **Process:** system outputs were not viewed before scoring.
- **Safe-miss causes (all known):** the 4.02 rule (4), rounding of the "previously reported" value (2), strict
  confirmation (1).

## EdgarTools cross-check (offline, 64 cached instances)

- **Adapter:** `src/xbrl_edgartools.py`, selected with `XBRL_BACKEND=edgartools`.
- **Facts:** 47,515 numeric facts compared by fact id. Value, period, dimensions and decimals are identical for every
  fact EdgarTools returns. The 5,172 facts it omits are all exact duplicates (same value and decimals) of facts it
  returns.
- **Pipeline:** all 19 cases give identical statuses, deltas, chosen facts and locators with either backend.
- **Differences:** only the formatting of divide units ("USD/shares" vs "iso4217:USD shares"). EdgarTools takes about
  45 ms per filing; the own parser takes about 5 ms.
- **Decision (2026-12-09):** EdgarTools is the default fact source (ADR-001 accepted). `XBRL_BACKEND=own` selects the
  own parser. All results in `results/` and `eval/results/` were regenerated with EdgarTools and are unchanged.
- **Test:** `tests/test_edgartools_backend.py`, one test per cached instance. The suite now has 115 tests, all passing.

## Recommended architecture decisions

1. **Data acquisition and storage.**
   - Keep one SEC client with a rate limiter, budgets and content-addressed raw storage plus a manifest.
   - Use submissions metadata for discovery and the filing-level XBRL instance as the primary fact source.
   - Use Company Facts only as a cross-check.
   - Store every fact version with its accession, fact id, registrant name and instance sha256. Never overwrite.
2. **Scope of the first public MVP.**
   - Restatements that the filer tags with `srt:RestatementAxis`, for a small allow-list of us-gaap concepts.
   - Instant facts and exact-duration facts only, on consolidated facts without dimensions, plus the scenario axis
     (Successor/Predecessor) handled explicitly.
   - Everything else returns `not_comparable` or `insufficient_evidence`.
3. **Fallback and evidence locators.**
   - Keep the HTML correction-table parser behind footing, period and entity checks, and always label its output
     `correction_table_only` unless the entity-matched original is found.
   - Locators: `instance#factId` for XBRL facts and `doc#table;row;col` or `doc#block;char` for HTML.
   - Confirmation requires evidence that names the period end and the line.
4. **Prototype next.**
   - A taxonomy-aware concept mapper (label and calculation linkbases), possibly using EdgarTools with
     `include_dimensions=True`.
   - Detection of business combinations and predecessor reporting (dei, Successor/Predecessor axes).
   - An unseen evaluation set of 20 to 30 restatements found through Item 4.02 8-Ks and the RestatementAxis.
   - Larger evidence windows around matched tables.
   - Removing the comparison status from the LLM prompt and A/B testing the effect.
5. **Defer.** UI, LangGraph orchestration, databases, embeddings, arbitrary-company discovery. A human engineer should
   approve the data-layer ADR first.
