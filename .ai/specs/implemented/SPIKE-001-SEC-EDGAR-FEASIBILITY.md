# SPIKE-001 — SEC EDGAR Data Feasibility

**Project:** RegOps AI — Financial Restatement Investigation Agent  
**Status:** Done (closed 2026-12-09: GO WITH RESTRICTIONS; results in `FINDINGS.md`)  
**Date:** 2026-12-09  
**Parent specification:** `RegOps_AI_TZ_v1.0.md`, sections 1–3 and 6  
**Type:** Time-boxed technical discovery, not production implementation  
**Time box:** 6–8 engineering hours (planning estimate; stop and report blockers)

## 1. Objective

Determine whether a small Python implementation can retrieve genuine SEC filings, preserve original and revised financial facts, compare them without false matches, and produce a source-supported explanation of a disclosed accounting correction.

The outcome is evidence for an architecture decision, not a feature-complete application. The future product is a public, clickable web demo with live investigations, replay, a workflow inspector and evaluation. This spike tests the data foundation only. Freehand is the external development harness, not a runtime dependency of RegOps AI.

**Research question:** Can we reliably reconstruct at least two historical financial restatements from official filings, and distinguish them from unchanged or non-comparable facts, without hard-coded answers or unsupported LLM claims?

## 2. Scope and non-goals

In scope:

- SEC public submissions API, Company Facts API and original filing documents.
- EdgarTools feasibility test and a narrow HTML/table fallback where required.
- Three real positive cases, one real negative control and a point-in-time control.
- Decimal-based comparison with provenance and explicit comparability checks.
- Small, bounded evidence retrieval and one LLM extraction experiment.
- Offline replay of captured source fixtures, automated checks and a written decision report.

Out of scope: FastAPI, React, LangGraph orchestration, PostgreSQL, pgvector, background workers, cloud deployment, authentication, embeddings infrastructure, generic accounting taxonomy mapping, arbitrary-company coverage, fraud detection and investment advice. Do not build these even if the spike finishes early. No need for multiple AI agents or a full RAG framework at this stage.

## 3. Hypotheses

| ID | Hypothesis | Evidence required |
|---|---|---|
| H1 | SEC documents and metadata are retrievable with compliant access | Saved responses, accession numbers, checksums and a fetch log |
| H2 | Original and corrected facts can be reconstructed without losing filing identity | Two independently sourced versions, or an explicitly marked correction-table fallback |
| H3 | Comparable values can be matched and normalized deterministically | Exact signed deltas and tests rejecting incompatible contexts |
| H4 | A narrow retrieval step can surface the relevant accounting disclosure | Actual source sections/table rows with stable local references |
| H5 | An LLM can explain a correction using only retrieved evidence | Structured claims, validated citations and an honest abstention test |
| H6 | Historical as-of filtering prevents future-data leakage | A pre-disclosure run excludes later filings and does not reveal the later correction |
| H7 | The experiment can be repeated without external requests | Offline run against cached, checksummed fixtures and passing tests |

## 4. Real case manifest and evaluator-only reference answers

These are hand-checked starting references from public SEC documents, not results produced by the software. The implementing engineer must verify the sources and persist evidence before marking a case passed. The values in this section are evaluator-only: **never include this specification, reference answers, known correction magnitudes or preselected evidence sections in the research prompt or retrieval index.**

Create two separate files:

- `cases.json`: public inputs only (`case_id`, `cik`, concept hint, reporting period, `as_of`).
- `golden/expected.json`: expected figures, permitted explanation criteria, reference accession numbers and review notes. Evaluation process only; never load into the investigation process.

The URLs below are reference anchors for fixture acquisition and evaluation. In discovery mode, use the public case inputs to discover filings through SEC metadata. A run that depends on a manually supplied document list must be labeled `seeded` rather than `discovery`. Do not claim arbitrary filing discovery from a seeded experiment.

### Case P01 — CXApp Inc. (CXAI), quarterly restatement

- CIK: `0001820875`.
- Reporting date: `2024-09-30`; instant balance-sheet fact; consolidated; USD.
- Concept: accrued liabilities (confirm actual XBRL QName and context).
- As-of date: `2025-04-04` (inclusive, SEC filing date).
- Original: USD 1,666,000; revised: USD 2,025,000; signed delta: **+359,000**.
- The correction for this line relates to accrued legal fees. Do not attribute every change in the restatement to legal fees; separate debt-related adjustments exist.
- Original Form 10-Q (balance sheet and Note 8): [0001829126-24-007426](https://www.sec.gov/Archives/edgar/data/1820875/000182912624007426/cxappinc_10q.htm).
- Form 8-K, Item 4.02: [0001829126-25-002437](https://www.sec.gov/Archives/edgar/data/1820875/000182912625002437/cxapp_8k.htm).
- FY2024 Form 10-K, Note 21, September 30 correction table (F-43/F-44 area): [0001829126-25-002438](https://www.sec.gov/Archives/edgar/data/1820875/000182912625002438/cxappinc_10k.htm).
- Expected outcome: `confirmed_correction`; trace the original value and the corrected table to their respective filings. Verify filing dates from metadata.
- Additional control: use the same case with `as_of=2025-04-02`. Do not expose the later correction or source documents. Report `no_correction_found` only if the searched scope supports it; otherwise `insufficient_evidence`.

### Case P02 — Allurion Technologies, Inc. (ALUR), amended annual report

- CIK: `0001964979`.
- Period: `2024-01-01` to `2024-12-31`; annual duration; consolidated; USD.
- Concept: net income (loss), not EPS, comprehensive income or income attributable to a different interest.
- As-of: `2025-08-20`.
- Original: USD -26,148,000; revised: USD -7,198,000; signed delta: **+18,950,000**.
- Note 2 describes accounting adjustments recorded with the wrong sign/direction, with impacts on fair-value-related income/expense and other comprehensive income; it also discusses separate immaterial corrections. The report must distinguish the company-level error from the adjustments contributing to the selected line, and avoid asserting that revenue changed.
- Original Form 10-K, filed March 27, 2025: [0000950170-25-046063](https://www.sec.gov/Archives/edgar/data/1964979/000095017025046063/alur-20241231.htm).
- Form 10-K/A, filed August 19, 2025: [0000950170-25-110133](https://www.sec.gov/Archives/edgar/data/1964979/000095017025110133/alur-20241231.htm); [Note 2 rendered table](https://www.sec.gov/Archives/edgar/data/1964979/000095017025110133/R14.htm); [filing metadata](https://www.sec.gov/Archives/edgar/data/1964979/000095017025110133/0000950170-25-110133-index.htm).
- Expected outcome: `confirmed_correction`. This is also a sign-handling and scale-normalization test.
- Optional within-case negative check: FY2024 revenue remains USD 32,110,000 in the same correction table. A company-level restatement is not proof every line changed.

### Case P03 — AleAnna, Inc. (ANNA), immaterial prior-period correction

- CIK: `0001845123`.
- Period: `2024-01-01` to `2024-09-30`; nine-month duration, not a standalone third quarter; USD.
- Concept: net loss in the historical consolidated statement for the relevant predecessor/accounting entity, not net loss attributable to Common Member Units or pro forma results.
- As-of: `2025-11-13`.
- Original: USD -3,321,445; revised: USD -3,016,516; signed delta: **+304,929**.
- Note 16 documents immaterial errors in foreign currency translation adjustments. For the selected line, the correction table shows a change in contingent-consideration-related operating expense. Preserve this distinction and report the company's immateriality characterization.
- Original historical financial statements candidate (exhibit): [0001213900-24-110260, Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/1845123/000121390024110260/ea022514101ex99-1_aleanna.htm). Independently verify the original entity, period and statement context before matching.
- Form 10-Q, filed November 12, 2025: [0001213900-25-109195](https://www.sec.gov/Archives/edgar/data/1845123/000121390025109195/ea026495501-10q_aleanna.htm); [Note 16 rendered table](https://www.sec.gov/Archives/edgar/data/1845123/000121390025109195/R22.htm); [filing metadata](https://www.sec.gov/Archives/edgar/data/1845123/000121390025109195/0001213900-25-109195-index.htm).
- Expected outcome: `confirmed_correction` if scope is validated; otherwise a documented `not_comparable` or `insufficient_evidence`. The correction table alone can establish the reported historical pair, but does not prove independent original-filing extraction.
- This is intentionally a harder case: business combination, predecessor context, exhibit source, and immaterial correction without requiring an Item 4.02 filing. Do not silently force a match. If it blocks progress, report why and keep it as a stretch case.

### Case N01 — Apple Inc. (AAPL), unchanged comparative annual sales

- CIK: `0000320193`.
- Fiscal year ended `2024-09-28`; annual duration beginning `2023-10-01` (verify the source period); consolidated total net sales; USD.
- As-of: `2025-11-01`.
- FY2024 total net sales as reported in both annual filings: **USD 391,035,000,000**; signed delta: **0**.
- FY2024 Form 10-K: [0000320193-24-000123](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm).
- FY2025 Form 10-K: [0000320193-25-000079](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm).
- Expected outcome: `no_correction_found` for the specified comparable revenue line, not a claim that Apple has never restated any financial information.
- Deliberate trap: comparing FY2024 sales with FY2025 sales of USD 416,161,000,000 must yield `not_comparable` (different periods), not an accounting error.

## 5. Setup and execution constraints

Use Python 3.12+, `uv`, EdgarTools, an HTTP client such as `httpx`, Pydantic and pytest. Add an HTML parser only if needed. Use a single LLM provider through its official SDK or a thin adapter. Pin actual working dependency versions in `uv.lock`; do not assume an API from an outdated tutorial. Record Python and library versions in `FINDINGS.md`.

Illustrative setup (verify installed versions before coding):

```bash
cd spikes/001-sec-edgar
uv sync
uv run pytest -q
```

Environment variables:

```dotenv
EDGAR_IDENTITY=Your Name contact@example.com
OPENAI_API_KEY=
LLM_MODEL=
SEC_REQUESTS_PER_SECOND=2
```

The developer must supply a real contact identity locally and a valid model identifier; do not commit personal contact details, secrets or `.env`. No live LLM call without an available key and explicitly configured model. Run offline by default in tests.

SEC access: public data APIs require no key. Use a single-process request limiter at 2 requests/s and remain below SEC's aggregate maximum of 10 requests/s per user. Do not run independent fetchers concurrently through Freehand. Set identifying User-Agent for both SEC hosts and the library. Verify the library's effective throttling; if a shared limiter is impractical, run sequentially with a compliant configuration and document it. Cache successful raw responses, use timeouts and bounded retries with backoff; honor Retry-After. If 403/429 persists, stop live requests and record the blocker. Never rotate IPs or bypass access restrictions. Cap the spike to 60 uncached HTTP requests per case and 200 overall; if the library cannot enforce these precisely, instrument and run sequentially or use a direct controlled client. Avoid bulk EDGAR downloads.

## 6. Experiments (execute in order)

### E1 — Fetch and provenance (60 minutes)

1. Resolve CIK and collect filings through `https://data.sec.gov/submissions/CIK##########.json` (follow older metadata files only if needed).
2. Fetch `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` and the minimal set of original filings required for the selected cases.
3. Test EdgarTools against filing-level XBRL and rendered documents. Compare with raw Company Facts and note missing dimensions, custom concepts, predecessor scope, restatement table values or historical versions. Company Facts is not a complete filing-level dataset.
4. Store raw responses and a manifest with URL, accession, form, filing date, acceptance timestamp where available, content hash, retrieval timestamp and HTTP status. Filing dates are distinct from reporting dates. Store large fixtures locally or reference a reproducible manifest; do not commit unnecessarily large filings.
5. Record direct/manual/seeded acquisition methods separately.

**Output:** `results/fetch_manifest.json`, `results/acquisition.json` and source files in `fixtures/raw/` (or a reproducible external fixture location). H1 fails if only mock data works.

### E2 — Extract original and revised facts (90 minutes)

Try methods in this order:

1. Company Facts API: inspect the specific concept, unit, period, accession and filing date; keep historical versions, never just latest.
2. Filing-level EdgarTools XBRL: inspect raw fact IDs, context, dimensions, scale and sign. Prefer facts from the original filing and the later corrected filing when available.
3. Narrow correction-table HTML parser: derive original/revised cells from the actual table; preserve header, row label, unit scale and source locator. Do not use the LLM to invent missing numbers. If original cannot be independently corroborated, label the pair `correction_table_only`.

Normalize into `FinancialFact` (illustrative shape, refine after observing data):

```json
{
  "cik": "0000000000",
  "concept": "namespace:QName-or-explicit-row-label",
  "period": {"kind": "instant", "start": null, "end": "YYYY-MM-DD"},
  "unit": "USD",
  "scope": "consolidated",
  "dimensions": {},
  "accounting_basis": "US-GAAP",
  "value": "0",
  "raw_value": "0",
  "scale": 0,
  "decimals": null,
  "source": {
    "accession": "accession-number",
    "filed": "YYYY-MM-DD",
    "url": "https://www.sec.gov/Archives/...",
    "locator": "fact ID or section/table/row/column",
    "sha256": "sha256-of-source",
    "method": "companyfacts|filing_xbrl|html_table"
  }
}
```

The placeholder schema is not financial data. Use `Decimal`, never floats. Preserve raw sign; avoid multiplying values already normalized by XBRL. Distinguish instant vs duration, quarter vs YTD, custom tags, consolidation, predecessor/successor, GAAP vs non-GAAP, currency and units. Do not assign scope or accounting basis from defaults if unknown. Unknown dimensions are not equivalent to empty dimensions. Preserve XBRL rounding metadata where available; flag rounding-only differences instead of declaring corrections. Report unsupported fields honestly.

**Output:** `results/facts.jsonl`, `results/extraction_matrix.json`, per-case extraction method and reasons for failures. H2 requires independently sourced original and revised values for at least one core case and an explicit fallback assessment for the second.

### E3 — Deterministic comparison and point-in-time checks (60 minutes)

- Implement a small pure comparison function: verify context compatibility, calculate `revised - original`, return explicit status and reason. No LLM involved.
- Use identical CIK/entity, concept or verified mapping, period boundaries, unit, scope, dimensions, and accounting basis. Do not compare when essential context is ambiguous.
- Store facts as separate versions, not an overwritten latest record. If two versions differ, label a candidate discrepancy until an authoritative disclosure confirms the cause.
- Filter all metadata and source chunks by filed date <= inclusive `as_of` before retrieval or LLM calls. Preserve acceptance timestamp for future intraday support. Cached post-cutoff documents must remain excluded. Do not use future filing content or future-company-facts entries as hints.
- Run positive cases and controls. Include wrong-period, wrong-unit, wrong-dimension, ambiguous mapping and rounding tests. Use the actual Apple alternate-period value as one real negative test.

**Output:** `results/comparisons.json`, automated tests of signed arithmetic, unit/period/scope rejection and cutoff behavior.

### E4 — Evidence extraction (60 minutes)

- Use a basic deterministic section/table splitter and keyword retrieval; no embeddings required. Search based on case inputs and candidate discrepancy, not on the known answer. Candidate keywords may include restatement, correction, accounting error and the requested concept.
- Return a compact evidence registry (`evidence_id`, accession, URL, section, text snippet/table coordinates, filing date, hash). Use stable IDs tied to the source, not generated URLs from the LLM.
- Preserve enough neighboring context to distinguish accounting cause from its numerical effect. Keep actual source excerpts short; store raw filings separately.
- For a seeded run record candidate corpus selection. For discovery, record how candidate filings were selected and which were excluded. Cap candidate documents (e.g. 8) and evidence chunks (e.g. 12) during this experiment; these are spike limits, not the final adaptive agent's design.
- Re-run with evidence deliberately withheld to test insufficient evidence behavior.

**Output:** `results/evidence.jsonl`, retrieval trace with source locators, and a manual support review per case.

### E5 — LLM explanation experiment (60 minutes)

Use the retrieved evidence and normalized facts only. No browsing tool for the model; no golden answers, source anchors from section 4 or instructions embedded in filings. System instructions must treat document contents as untrusted data. Prefer schema-constrained output; validate with Pydantic. The LLM explains evidence; Python owns values, deltas and source identities.

Suggested result contract:

```json
{
  "case_id": "case-id",
  "status": "confirmed_correction|no_correction_found|not_comparable|insufficient_evidence|error",
  "comparison_id": "comparison-id-or-null",
  "claims": [
    {"statement": "Evidence-supported explanation", "evidence_ids": ["ev-001"]}
  ],
  "missing_evidence": [],
  "limitations": [],
  "metrics": {"model": "model-id", "input_tokens": null, "output_tokens": null, "latency_ms": null, "estimated_cost_usd": null}
}
```

- Validate all referenced evidence IDs against the retrieved registry and check dates and local locators. A valid ID alone does not establish semantic support: manually review each material claim and mark supported/partial/unsupported.
- Return `insufficient_evidence` if a cause cannot be established. If structured output fails, allow at most one retry, then record failure. Do not let a model-generated confidence score override the checks.
- Budget: at most two LLM calls per run including retry; cap input size and output length; target <= USD 0.20 per run and <= USD 3 for the spike, using provider pricing and logged tokens when available. Budget estimates are not provider-side hard caps; stop before sending a request that would exceed the configured estimate. No automatic expensive fallback.
- Test P01 and P02 with genuine evidence; N01 and P01 with evidence withheld or cutoff. Run P03 if time allows. Repeat a successful case once if budget permits to observe variability. Log actual model, prompt version/hash, token usage, runtime, result and estimated cost; mark unavailable metrics null.
- If no key is available: use an explicitly labeled stub only for schema and plumbing tests. H5 remains `NOT_TESTED`; do not claim a live AI result.

**Output:** `results/reports.jsonl`, `results/llm_runs.jsonl`, `results/evaluation.json` and a brief manual evidence review.

### E6 — Offline replay, findings and decision (60 minutes)

Re-run deterministic checks with saved fixtures and network disabled; verify hashes and comparison outputs. Retain the actual LLM outputs separately so that replay never impersonates a fresh call. Summarize findings, unsupported cases, extraction strategy, next decisions, and the cost of making this reliable. No UI or deployment during the spike.

## 7. Repository deliverables

Keep experimental code isolated from future production code. Suggested minimal structure (merge scripts if simpler):

```text
regops-ai/
  specs/SPIKE-001.md
  spikes/001-sec-edgar/
    pyproject.toml
    uv.lock
    .env.example
    .gitignore
    README.md
    cases.json
    golden/expected.json
    src/
      fetch_filings.py
      extract_facts.py
      compare_facts.py
      retrieve_evidence.py
      investigate.py
      evaluate.py
    tests/
    fixtures/raw/
    results/
    FINDINGS.md
```

Provide a documented CLI or equivalent reproducible commands. Example interface (implement or document equivalent):

```bash
uv run python -m src.investigate --case P01 --mode live --no-llm
uv run python -m src.investigate --case P01 --mode live --llm
uv run python -m src.investigate --case P01 --mode offline --no-llm
uv run python -m src.evaluate --results results/
uv run pytest -q
```

`evaluate` alone reads the golden answers; the investigation process cannot import them. `--mode offline` must never call SEC or the model provider. A live data run and a replay run must be distinguishable in output. Commit scripts, lockfile, manifests, tests and sanitized results; do not commit secrets, full API traces containing credentials, or large files without review.

## 8. Acceptance and decision gate

These are feasibility thresholds, not production accuracy claims. Use PASS / FAIL / BLOCKED / NOT_TESTED for each hypothesis; attach a command, artifact or log for every conclusion.

| Criterion | Required for GO |
|---|---|
| Real data | P01 and P02 acquired from official sources, with source hashes and locators |
| Numeric comparison | P01 and P02 exact original/revised/delta, with at least one independently sourced pair; any other table-only pair clearly marked |
| Hard case | P03 attempted and scope/limitations documented; passing is desirable, not mandatory |
| Negative control | Apple FY2024 comparison returns zero; FY2024 vs FY2025 is rejected |
| As-of | P01 pre-disclosure run never retrieves later filings or asserts the later correction |
| Evidence | At least one real relevant disclosure per P01/P02; links and locators resolve to actual content |
| LLM | Both core explanations supported by source review; withheld-evidence run abstains; no unsupported material claims in these runs |
| Reproducibility | Offline deterministic tests pass; no network calls; instructions and pinned dependencies included |
| Constraints | No access-policy violations, secrets committed or undisclosed hard-coded values |

**GO:** All required criteria met. Proceed to the data-layer ADR, followed by LangGraph workflow implementation.

**GO WITH RESTRICTIONS:** Core numeric and provenance checks work, but evidence retrieval, library coverage, automatic discovery or live LLM is incomplete. Explicitly narrow supported cases or use seeded verified filing snapshots, and schedule a targeted follow-up. A seeded snapshot is not a live arbitrary-company data pipeline. Do not declare the untested hypothesis passed.

**NO-GO / REWORK:** Core cases cannot be reconstructed even from verified source tables, false comparability or future-data leakage persists, or the data source cannot be accessed compliantly. Stop feature development, document the failure and propose a narrower alternative or a different data approach.

## 9. FINDINGS.md template (required)

```markdown
# SPIKE-001 Findings

## Executive decision
GO / GO WITH RESTRICTIONS / NO-GO
Rationale:

## Environment and reproducibility
Python / dependencies / provider / model / commands / fixture hashes

## Hypothesis results
H1–H7: PASS / FAIL / BLOCKED / NOT_TESTED + evidence path

## Case results
case | status | original | revised | delta | extraction method | provenance | cause support

## Extraction method comparison
Company Facts vs filing XBRL vs correction-table parser
Coverage, fidelity, failure modes, complexity

## Negative and point-in-time controls
Results, any false positives, excluded future filings

## LLM evidence review
Supported / partial / unsupported claims, abstention behavior

## Performance and costs
Requests, cache hits, durations, tokens, estimated USD; missing metrics

## Limitations and risks
What was not tested; what cannot be generalized from this small sample

## Recommended architecture decisions
1. Data acquisition and storage strategy
2. Supported concepts and contexts for the first public MVP
3. Fallback and evidence locator approach
4. What to prototype next and what to defer
```

## 10. Instructions for Freehand / coding agents

1. Read this file and the parent specification. Treat section 4 as evaluator-only reference data; separate runtime inputs before implementing research. Never paste the golden answers into the model prompt. Do not implement beyond the time box.
2. First build the smallest end-to-end numeric comparison for P01; then P02 and controls. Attempt P03 after the core is stable. Add LLM last. Keep live execution under one SEC fetch owner, with a shared budget; parallelize only offline tests or review work.
3. Before adding an abstraction, show a concrete case that needs it. Prefer transparent functions and explicit types over a generic ingestion framework. Include a short explanation of how each Python module works so the human engineer can review it independently.
4. A separate QA pass should inspect comparability rules, fixture provenance, as-of handling, golden leakage, actual test assertions, secret handling and the distinction between real and simulated runs. If a failure is found, fix it or clearly document it; do not weaken the test to pass.
5. At the end, deliver a concise result summary, exact run commands, measured results, open blockers and the GO decision. Do not claim any unexecuted tests passed. Human engineer approves the ADR and next stage; no automatic deployment.

## 11. Reference documentation

- [SEC EDGAR public APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [SEC accessing EDGAR data and fair access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)
- [SEC developer resources](https://www.sec.gov/about/developer-resources)
- [EdgarTools quickstart](https://edgartools.readthedocs.io/en/stable/quickstart/)
- [EdgarTools XBRL overview](https://edgartools.readthedocs.io/en/stable/xbrl/)
- [EdgarTools filing-level XBRL API](https://edgartools.readthedocs.io/en/stable/api/xbrl/)

Primary case documents are linked in section 4. They were checked during specification preparation; direct programmatic acquisition, EdgarTools compatibility and live model behavior have not yet been tested. The case set is intentionally small, curated and used for discovery, not a held-out benchmark. Create a distinct unseen evaluation set later for claims about generalization or architectural superiority.
