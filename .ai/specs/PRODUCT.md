# RegOps AI — Product Specification v1.9

**Financial Restatement Investigation Agent**  
*Investigate financial restatements with real SEC filings, adaptive AI workflows and verifiable evidence.*

**Path:** `.ai/specs/PRODUCT.md`  
**Status:** current product specification after SPIKE-001, December 9, 2026; status notes from SPEC-002 and SPEC-003, December 10, 2026; SPEC-004 results, December 11, 2026; SPEC-005 and SPEC-006 status notes, December 11, 2026; SPEC-014 status note, December 20, 2026.  
**Spike decision:** CLOSED — GO WITH RESTRICTIONS.  
**Previous revision:** `RegOps_AI_TZ_v1.0.md`. Keep further versions in Git; the document version is not the application version.

This document defines the product and the MVP commitments. Implementation specs refine the implementation; accepted ADRs define architectural decisions. The numeric limits and thresholds below are design settings unless explicitly stated to be experimental results. Do not treat future capabilities as implemented.

### 0.1. Sources and change rules

- The original v1.0 specification; SPIKE-001; `docs/spikes/SPIKE-001-FINDINGS.md`; the accepted `docs/adr/ADR-001-SEC-DATA-LAYER.md`; `benchmarks/eval2/score.json`, `benchmarks/eval3/score.json`, `benchmarks/eval3/run_live.log` from the spike snapshot.
- Do not retroactively change historical results, frozen code or the golden dataset. Record errors in reports as a separate erratum; keep the original report.
- On a conflict between requirements, an ADR and an implementation spec, stop the affected work and request a decision from the product owner. New ADRs may not silently expand scope.
- Implementation continues in the same repository. Specify the path to the preserved spike snapshot during the reorganization; the file names above refer to the original archive, not to the target structure that has already been created.

### 0.2. What the Spike proved and what it has not yet proved

| Experiment | Result / restriction |
|---|---|
| SEC retrieval | Availability confirmed in the spike environment; limit of 2 requests/s; public hosting not yet verified |
| EdgarTools vs own parser | 64 saved XBRL instances, 47,515 numeric facts compared, 5,172 exact duplicates skipped, 19/19 identical pipeline results (per ADR-001) |
| Point-in-time | CXApp: report date 2025-04-03, filing date 2025-04-07; as-of 2025-04-04 correctly excludes later documents |
| Comparison | P01_FILED, P02: independent XBRL pairs; P03: correction table only; Apple: negative control, FY2024 vs FY2025 not comparable |
| Eval2 (frozen, before the NCI fix) | 13 correct, 11 safe misses, 1 wrong / 25 |
| Eval3 (frozen, with the NCI guard) | 18 correct, 7 safe misses, 0 wrong / 25; 5/5 controls |
| LLM | A small separate experiment; all 25 eval3 records have `llm=None`; not an assessment of the agent or of root-cause accuracy |
| Tests | 115 passing per FINDINGS; offline replay depends on the presence of fixtures, a clean clone may skip tests |

**Erratum to the eval3 statistics:** the FINDINGS and ADR aggregates state 12/15 exact corrections, but `benchmarks/eval3/score.json` contains 14 cases with expected `confirmed_correction`, 11 of them correct, including E43 with a $1 deviation (75,858 vs 75,857). Therefore, based on score.json: 11/14 (78.6%) confirmations under the current methodology, 10/14 exact matches; 18/25 correct overall. Until the scoring pipeline is reconciled, do not publish 12/15 exact. Do not treat 0 wrong in this sample as a guarantee that there are no errors. Eval2 and eval3 are different code versions and different samples; do not combine them into a metric for a single version.

**Restrictions:** a narrow concept allowlist, XBRL tagging errors, incomplete coverage of historical submissions, a correction-table fallback with limited verification, ambiguous reporting entities/SPACs, no full agentic evaluation. The public UI, LangGraph, vector RAG and deployment are still to be implemented.

## 1. Goal and boundaries

Build a public web product for investigating historical corrections to the financial statements of US public companies using real SEC EDGAR data. The user selects a company and a period, starts an investigation, watches the graph execute, and receives a report with the original and corrected values, documented causes and links to sources.

The portfolio goal is to show the ability of a Senior Backend Engineer to quickly learn Python and apply experience in designing reliable systems to Applied AI Engineering. The product is not tied to EPAM and is not an investment advisor, an audit, or a tool for detecting unknown fraud. Freehand is an external development tool, not a product component.

**Core hypothesis:** adaptive agentic investigation can increase the coverage of confirmed findings relative to a deterministic baseline and one-shot RAG without increasing the share of wrong financial findings, at an acceptable cost. This is a testable hypothesis, not a promised result. The deterministic data layer remains the source of numbers and mandatory checks.

## 2. User scenario

1. A visitor opens the site without registering and either selects a prepared historical case or enters a ticker/CIK, a supported financial metric, a reporting period and an information cutoff date (as-of; defaults to the current date). In Live Mode, optional free-form input is limited to supported companies and periods.
2. The system resolves the CIK, finds the relevant filings and extracts comparable financial facts.
3. The deterministic pipeline produces an initial result and a list of gaps. If the evidence is sufficient for all required claims, a report is built without an LLM. Otherwise the agent investigates the causes, requests documents and fragments, verifies the evidence and repeats the search if needed. The user sees which path was used.
4. The user sees the executed nodes, tool calls, sources found, budget consumption and status in real time.
5. The system produces a structured report. If confirmation is insufficient, it says so explicitly; the user can open every primary source.

Demo outcomes: a confirmed correction; an ordinary non-comparable difference; no correction found within the data examined; insufficient information; an interrupted investigation that is resumed.

## 3. Data and deterministic comparison (P0)

- SEC EDGAR: `data.sec.gov/submissions/CIK##########.json`, `data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, original filings in `www.sec.gov/Archives/edgar/data/`; 10-K, 10-Q, 10-K/A, 10-Q/A, 8-K Item 4.02 and subsequent reports with revised data. Item 4.02 is a signal, not a guarantee that corrected numbers exist; corrections may also be disclosed without it.
- EdgarTools is the primary filing-level XBRL parser per the accepted ADR-001 (6.5.0 in the spike; keep the lockfile; upgrades only with regression tests). `query(include_dimensions=True)`, string `value` → `Decimal`, not float `numeric_value`. EdgarTools is the only fact source; the own narrow parser was removed (ADR-003); do not develop a universal parser. All HTTP requests go through our own SEC client, not through the EdgarTools network layer. The Company Facts API is a supplementary cross-check, not a replacement for filing-level XBRL, because it loses dimensions.
- Cross-check numeric facts against a second source per the ADR: an independent filing or a correction table with verification of arithmetic, period, entity and provenance. On a conflict between XBRL and text, do not accept metadata automatically; a verified HTML fallback is allowed with the explicit label `correction_table_only` until an independent comparable original is found. Do not present two columns of one document as two independent filings. Store the source kind and locator (`instance#factId` or document + table/row/column, block/offset).
- Store the accession number, CIK, form, filed/accepted date, URL, checksum, text/table and locator (section, table row, fact identifier or fragment), and download date. Cache documents and index only the needed filings; no bulk EDGAR download in the MVP.
- Compare only the same entity, the same concept (or an explicitly verified mapping), unit/currency, period type and boundaries, dimensions/segment and accounting basis. Normalize scale/sign taking the source and rounding into account; amounts via Decimal. Do not compare a quarter with YTD, GAAP with non-GAAP, or consolidated data with segments. Label reclassification, rounding, accounting change and non-comparability separately. Do not treat every change as a restatement.
- Supported MVP scope: a limited allowlist of net income and verified balance sheet concepts; exact instant/duration periods, consolidated facts without additional dimensions, and explicitly verified Successor/Predecessor scenarios. Match the CIK together with the reporting entity/accounting predecessor, not the CIK alone. An unknown entity, a recent de-SPAC or a merger without confirmed comparability is `not_comparable`/`insufficient_evidence`; exclude such companies from the live catalog until verified. Do not promise support for any line of a report or an arbitrary ticker.
- NCI: distinguish consolidated ProfitLoss from NetIncomeLoss attributable to parent; on a conflict keep the guard from the spike, improve line selection only with a verifiable statement label. Rounding: Decimal and XBRL `decimals`, an explicit tolerance policy for previously-reported mapping, do not hide a real difference; separate metrics for exact vs within tolerance. Do not weaken concept mapping verification (unique, nonzero, verified context).
- Do not overwrite old values with a new version. The original and the corrected fact are linked to their respective accession numbers; difference = revised − original. A percentage only if original != 0, with an explicitly defined formula; the MVP may omit the percentage.
- The as-of filter is applied to all sources before retrieval, including the cache, embeddings and benchmark. Use the EDGAR filing date (`filingDate`, the SEC calendar date in US Eastern), not the report date: a document is visible when `filingDate` ≤ as_of, inclusive. No UTC conversion and no use of `acceptanceDateTime` (the acceptance date is never later than the filing date, so the rule cannot leak). Store the convention in the results (SPEC-001). Do not use future publications. A single visible filing or an Item 4.02 without a confirmed adjustment does not prove the absence of a correction. Keep the conservative Item 4.02 rule: block `no_correction_found` when a post-period notice is available as of the as-of date, until a specific relaxation is approved and verified.
- Fair access: an identifying User-Agent, a shared limit across all worker processes (design starting value 2 requests/s, never exceed 10 requests/s), a cache, limited retries with backoff, handling of 403/429 without circumventing restrictions. Verify access from the hosting IP.

> **Status (SPEC-014, 2026-12-20):** the Item 4.02 rule is relaxed in one case only: `no_correction_found` stands
> despite a post-period notice when the unchanged value comes from an amended filing (10-K/A, 10-Q/A, 10-KT/A,
> 10-QT/A) for the asked period, filed on or after the latest notice (on a same-day tie, accepted no earlier) and on
> or before `as_of`, compared with an earlier, different filing (never a table compared with itself); the report keeps the
> notice in its limitations. Every other notice case stays `insufficient_evidence`. Replay of the 107 seen cases moved
> only E30, E60 and E67; the honest measure is the next fresh eval, where one wrong answer from this rule reverts it.

### 3.1. Transition from the spike to the production data layer

The spike is frozen as the Git tag `spike-001-final` (plus the hashes in `benchmarks/eval*/freeze.json`); no physical copy of the spike code is kept. The deterministic pipeline is kept in place in `src/`, without rewriting it from scratch. Restructuring the code into the target layout (`backend/`) is deferred to SPEC-005, when the API introduces a second runtime component; it is a pure move, accepted only if the offline replay of every frozen case set gives identical statuses, deltas and sources. The data layer is frozen as strategy A after SPEC-001's minimal safety fixes (silent wrong-line NCI paths, a business-combination guard against SPAC predecessors, the as-of record, the eval3 erratum). Coverage items from the FINDINGS package (previously-reported rounding, 8-K exhibits, rename recognition, attributable-line selection, a softer confirmation rule) are deferred and return only when the agent's needs or the A/B/C results show they matter; designs are recorded in SPEC-001. Where there is no reliable solution, keep the safe refusal and restrict the catalog. Do not block the MVP on a universal taxonomy mapper. The goal is not 100% deterministic coverage: the remaining safe misses are where the agent's value is tested.

Production hardening before public Live Mode (SPEC-005, not SPEC-001; it does not change answers): a shared cross-process SEC rate limiter, atomic storage of the raw cache and manifest, a refresh policy for mutable submissions/Company Facts, immutable versions of raw filings, concurrent-safe budgets, reproducible fixtures with checksums. A network/parsing error is a technical status, not a negative financial finding. Ensure the original fixtures can be restored from the manifest; mandatory regression tests must not be silently skipped in release CI.

No separate fresh evaluation of the data layer: the next unseen evaluation is the SPEC-004 A/B/C run on a new dataset, where the frozen pipeline is strategy A. The review threshold from ADR-001 applies to strategy A there: any false confirmation or an `insufficient_evidence` share above ~40%; if triggered, stop expanding the live scope and record the decision. Eval sets that have already been used are regression/development sets, not a new holdout. Details are in SPEC-001.

## 4. Agentic Workflow (P0)

```mermaid
flowchart TD
  A[Resolve company, metric and period] --> B[Discover filings and normalize facts]
  B --> C[Compare comparable facts and retrieve initial evidence]
  C --> R{Required findings supported?}
  R -->|Yes| H[Build deterministic report]
  R -->|Evidence gap; budget remains| D[Plan next evidence search]
  R -->|Unsupported scope or no budget| I[Partial report or abstention]
  D --> E[Execute allowed read-only tools]
  E --> F[Verify evidence and update state]
  F --> G{Evidence and budget}
  G -->|Missing evidence; budget remains| D
  G -->|Sufficient evidence| K[Build structured agent report]
  G -->|Budget exhausted or no progress| I
  H --> V[Final verification gate]
  K --> V
  I --> V
  V --> J[Persist verified report and execution trace]
```

LangGraph manages state and transitions; LangChain handles model, retrieval and tool integrations. One researcher agent, not a team of artificially separated agents. Deterministic nodes are responsible for numbers, constraints, link verification and budget-based transitions. The model chooses the next search step, proposes explanations and identifies gaps in the evidence. The agent may request additional facts but does not change numbers, comparability results or the as-of filter. Deterministic verification is not replaced by an LLM decision. For the benchmark, support forcing individual strategies to run; production routing does not hide the fact that no LLM calls were made.

Tools with typed arguments and results:

| Tool | Purpose |
|---|---|
| `list_filings` | Find documents by CIK, form, period and as-of |
| `get_financial_facts` | Get the versions of a financial fact and their provenance |
| `compare_facts` | Check comparability and compute the difference |
| `search_filing_sections` | Search for relevant fragments in the available documents |
| `get_evidence` | Get a specific fragment and its metadata |

Initial RAG: text sections and table fragments, embeddings, pgvector, CIK/accession/section/date metadata. Numbers are extracted from facts/tables, not from embeddings. When a gap is found, the search must expand the document set or refine the query. Hybrid search/reranking only if the baseline is insufficient.

> **Status (SPEC-002, 2026-12-10):** the agent searches by keywords over the baseline block splitter; no embeddings or
> pgvector yet. Whether to add them is decided in SPEC-003, from run traces where keyword search missed.

> **Status (SPEC-003, 2026-12-10):** no embeddings or pgvector. In the seen cases keyword search reached every
> correction table that was in a visible filing (E13, E16, E45); no trace shows a keyword miss. Vector search is
> designed only if a fresh eval shows a passage in a visible filing that keyword search could not reach (SPEC-004
> measures this); the `search_filing_sections` signature stays as it is.

**Completion condition:** a confirmed change requires comparable original and corrected facts and references to them; a claim about the cause requires a separate source that actually supports it. If the cause is not disclosed, it is `unknown`, even when the figures are confirmed. Verifying that a reference exists does not prove semantic support: check that separately. The final verification gate must remove unsupported claims or explicitly mark them as unverified, not merely record an error next to the published claim. Do not present an unconfirmed cause as fact; a confirmed delta may be shown separately. Evaluate the semantic check on labeled examples; LLM self-confidence is not a stopping criterion.

> **Status (SPEC-002, 2026-12-10):** citations are checked for registry, filing date and locator only, so a kept cause
> is labelled `cited_unverified`, never `supported`; the semantic check is SPEC-003. Confirmation still uses the
> word-based rule of `investigate.decide`, shared with strategy A; a value-based check (the comparison's values and
> adjustment appear in a correction table of an accepted source) is SPEC-003.

> **Status (SPEC-003, 2026-12-10):** confirmation has a second deterministic path, shared by strategies A and C: a
> table row of an accepted source holds the original value, the revised value and their difference exactly, under a
> before/after correction header (`investigate.value_confirms`). Each cause claim carries a verbatim quote that code
> checks against a cited passage: the cause is `quoted` when every kept claim's quote is found, otherwise
> `cited_unverified`, and `unknown` with no kept claim. A quote shows that the words are in the source, not that they
> support the claim (seen live in SPEC-003 Phase 3, E16), so this is not the semantic check: "evaluate the semantic
> check on labeled examples" stays open, and a verifier model is decided after SPEC-004 from hand-scored causes.
> Strategy A with the value rule is tagged `baseline-a-v1.3`.

Preliminary per-run settings (to be checked after the agentic evaluation): up to 6 research cycles, up to 20 tool calls, up to 60k total tokens, a wall-clock budget of 120 seconds, a target of $0.20. The values are configurable; before each call check the remaining budget and limit the response size; the actual cost of external requests may differ. Timeout, lack of progress, cancellation and terminal status are handled separately. When the budget is exhausted, save a partial report rather than producing fabricated confidence.

State (typed): `run_id`, CIK, reporting period, as_of, filing IDs, comparable facts, discrepancies, evidence IDs, open questions, tool counts, token/cost counters, errors, status. PostgreSQL checkpointer; a rerun with the same run/thread ID, idempotent writes of the result and events, re-executing a node does not create duplicates. In the MVP, one reproducible scenario of recovery after a worker restart.

> **Status (SPEC-002, 2026-12-10):** the PostgreSQL checkpointer, reruns by `run_id` and one recovery scenario are
> built; each run writes one atomically replaced report. Run events (`run_events`) are not built; they come with the
> API in SPEC-005.

## 5. Report and public UI (P0)

Pydantic/JSON report: company, CIK, period, as_of, outcome (`confirmed_restatement`, `no_restatement_found`, `incomparable`, `insufficient_evidence`, `partial`), discrepancies (concept, reporting entity, period, original/revised Decimal strings, unit, delta, evidence IDs, pair provenance: independent / correction_table_only, rounding policy), a cause with status `supported`/`unknown`, a list of evidence (accession, SEC URL, locator, excerpt), limitations, coverage, metrics (duration, tokens, cost, document/tool counts), model/prompt/workflow versions. Separately, strategy/routing (`deterministic`, `one_shot_rag`, `adaptive_agent`), the reason for the choice and the stop reason. Define the mapping of the spike statuses (`confirmed_correction`, `no_correction_found`, `not_comparable`) to the public contract in SPEC-005 (including whether a separate public vocabulary is needed at all); the confirmed_restatement status must not imply a formal material restatement if only a correction was disclosed. The UI must clearly distinguish the correction type from an unknown type. Execution status is separate (queued/running/completed/partial/failed/cancelled). A network error must never be presented as a negative business result.

> **Status (SPEC-003, 2026-12-10):** the agent report labels a cause `quoted`, `cited_unverified` or `unknown`;
> `supported` is not produced until a semantic check is measured. The public mapping is SPEC-005.

> **Status (SPEC-005, 2026-12-11):** one status vocabulary, no separate public one. The API returns the six
> statuses `confirmed_correction`, `candidate_discrepancy`, `no_correction_found`, `not_comparable`,
> `insufficient_evidence`, `error` and the cause labels `quoted` / `cited_unverified` / `unknown`; human-readable
> labels are SPEC-006. There is no `partial` outcome: a run stopped by its budget reports `insufficient_evidence`
> with a `stop_reason`. The execution status is `queued` / `running` / `completed` / `failed` / `cancelled`; a
> technical failure is `failed` with no result status. Live runs take only a catalog case (six cases in
> `datasets/demo/catalog.json`); free input is a later spec. Replays are recorded live runs seeded as replay rows
> and read through the same routes.

An English-language responsive React UI, desktop-first. Five screens:

| Screen | Minimum functionality |
|---|---|
| Investigate | Choose a prepared case or a supported ticker, period, as-of, mode |
| Workflow Inspector | React Flow, current node, cycles, routing reason, list of tools, evidence fragments, counters, cancellation; explicitly show the deterministic-only path |
| Report | Restatement timeline, original vs revised, cause, provenance type (independent / table-only), uncertainty, limitations, SEC links, JSON export |
| History | Prepared public cases and the current session's history, reopening |
| Benchmarks | Real experiment results, sample size, strategy comparison, errors, links to the configuration |

The Workflow Inspector shows observable actions and brief explanations, not the model's hidden reasoning. On SSE reconnect, restore events by sequence ID without requiring a rerun. Errors, empty states and replay mode are clearly visible.

> **Status (SPEC-006, 2026-12-11):** the five screens are three routes (product-owner decision): `/` holds
> Investigate and History (the catalog with "Open replay" and "Run live" per case, the visitor's own runs below it);
> `/runs/:id` holds the Workflow Inspector and the Report (the trace on the left, the report on the right once the
> run is finished, so a shared link shows both); `/benchmarks` renders the eval4 summary. There is no ticker, period
> or `as_of` form (live runs take only a catalog case, SPEC-005). The graph is React Flow with 8 fixed nodes and
> draws the deterministic-only path as its own branch; the step list shows the allowlisted per-node summaries and
> counters, never model text. A replay shows all its recorded events at once with a "Replay" badge, its date and
> model, with no simulated playback. The UI uses the API's six statuses and three cause labels with plain-English
> labels and the raw code beside them, derives no status, number or cause, and renders money from decimal strings.
> English only, desktop-first, light theme only. Types are generated from the committed `frontend/openapi.json`.

Two modes:
- Replay — a saved result of an investigation that was actually executed, with date, model and trace; no new LLM calls. No fake metrics.
- Live — a real run of the backend and the model; document caching is allowed. No registration, with server-side limits and a global budget. At least three prepared historical cases; an arbitrary CIK/period only after its support has been verified.

## 6. Architecture and API (P0)

A modular monolith: Python 3.12+, FastAPI, Pydantic, SQLAlchemy/Alembic, uv, LangChain/LangGraph, PostgreSQL + pgvector, PostgreSQL checkpointer, one worker from the same codebase. A PostgreSQL-based queue with atomic claim/lease; Redis is not needed for the MVP. React/TypeScript/Vite, Tailwind/shadcn/ui, React Flow, SSE. One LLM provider behind a compact adapter (OpenAI is the preliminary choice), pytest, Ruff, mypy, Docker Compose, GitHub Actions. Reuse the verified lockfile/dependency versions of the data layer where compatible. Pin a specific Python version for the production container (the spike used 3.15.2; choose the production version after compatibility and CI checks). Do not build a universal agent framework.

> **Status (SPEC-003, 2026-12-10):** PostgreSQL holds the agent checkpoints; pgvector is not used (§4).

> **Status (SPEC-005, 2026-12-11):** the queue is Celery with Redis (one worker, concurrency 1, `acks_late`), not a
> PostgreSQL queue; the run row stays the source of truth. The database holds only `investigations` and
> `run_events`; companies, filings, facts and evidence stay in the file cache and the JSON report. Code lives in
> `backend/app/` with one `regops` command. A visitor is a signed cookie with no server session: the history lists
> the visitor's own runs, but a run is readable by its id without an ownership check, so a report link can be
> shared; the ownership check waits for free input.

Main entities: companies, filings, facts, chunks, investigations, evidence, run_events, reports, evaluation_runs/results. Documents are kept in persistent storage with checksums; secrets are not stored in the DB/trace. Checkpoints are a separate LangGraph store; the business status and events are kept consistent through idempotent operations.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/demo-cases` | Public catalog |
| POST | `/api/v1/investigations` | Create a live run, 202 + run ID |
| GET | `/api/v1/investigations/{id}` | Status and metrics |
| GET | `/api/v1/investigations/{id}/events` | SSE; Last-Event-ID |
| GET | `/api/v1/investigations/{id}/report` | Structured report |
| POST | `/api/v1/investigations/{id}/cancel` | Cancellation |
| GET | `/api/v1/benchmarks` | Published results |
| GET | `/health` | Health check |

A replay is stored as a snapshot of a public case; it does not start a worker. Live runs are accessible to their own anonymous session; published replays/benchmarks are read-only. A repeated POST with the same idempotency key does not create a second billable run.

## 7. Evaluation and security (P0)

Assemble 10 manually verified real cases for the first release, including negative/non-comparable examples. The v1.0 target is 30–50 cases. Ground truth: CIK, period, as-of, expected facts and causes, accessions/locators, the acceptable outcome, the required evidence. Keep the answers separate from the search index; split dev and holdout by company/event; freeze the source documents and the configuration. An official disclosure of the cause remains an acceptable source, but the labeled answer is not passed to the agent.

Compare three strategies on one fixed dataset:
- A — the deterministic pipeline without an LLM (the migrated and stabilized spike); the baseline for coverage and safety.
- B — one-shot RAG with a fixed top-k and a single generation step.
- C — an adaptive LangGraph agent that searches until the evidence is sufficient or the budget is exhausted.

> **Status (SPEC-002, 2026-12-10):** strategy B is not built; whether SPEC-004 needs it is decided there.

> **Status (SPEC-004, 2026-12-11):** strategy B was run as the agent limited to one research cycle, not as one-shot
> RAG with a fixed top-k (product-owner decision). On 38 fresh unseen cases (`benchmarks/eval4/`), three runs each for
> B and C: no strategy gave a wrong answer; A 20 of 38 correct, B 20 of 38, C 21 of 38 in every run (C alone
> confirmed E65, checked by the product owner in the filings). The hypothesis criterion held, on one case; no
> statistical claim. The ADR-001 threshold was not triggered (`insufficient_evidence` 15 of 38, one case below the
> limit). Model spend $2.97; C cost about $0.027 per routed case, B $0.009. No keyword-search miss was found, so no
> vector search; `quoted` claims not supporting their claim were 4.5–4.6%, so the verifier model waits for two
> deterministic claim checks first. Details and recommendations: `benchmarks/eval4/EVAL4_FINDINGS.md`.

> **Status (SPEC-005, 2026-12-11):** limits are a rate limit on starting a run (per visitor 5 and per IP 20 an hour,
> counted in Redis and so shared across processes) and an `Idempotency-Key`. There is no global daily spend cap in
> code: total spend is capped by the usage limit on the OpenAI key, and each run by its own 0.20 USD budget.
> Concurrent runs are limited to one by the worker's concurrency.

A shared data layer, corpus snapshot, as-of, scoring criteria and final verifier for A/B/C. For B/C: the same model, prompts with the same available facts, and comparable maximum budgets; actual consumption is published separately. A gets no LLM budget. Production hybrid routing may be measured separately without mixing it with the C results. A fixed-depth agent is P1. Save the result of every run and the configuration version. Do not tune to the holdout. Where possible, repeat runs, state the actual n, and make no statistical claims on a small sample.

Metrics: exact match of comparable numbers and, separately, falling within an explicitly declared tolerance; correct / safe miss / wrong under a methodology compatible with the spike (do not count an abstention as a correct answer if the golden answer requires a confirmation); root-cause accuracy with manual assessment of disputed findings; evidence completeness and citation support (separate from URL existence); false positives on control cases; unsupported claims; correctness of abstention; docs/tool calls, tokens, cost, latency (median/p95 with n stated). Show coverage and quality among answered cases separately. Include errors and limitations in the README even if the adaptive agent does not win. Generate the results tables from the score artifacts automatically, check denominators and categories; show provenance and frozen code/config hashes. Do not carry the 72%/0 wrong from eval3 over to the agent's metrics. Evaluate the quality of causes separately, since the spike benchmark did not fully measure them.

Acceptance: 100% of deterministic unit tests pass; on the prepared tests there is no comparison of incompatible facts, no future sources, no duplicate result writes and no unconfirmed numbers in the report. 100% of the links in verifiable reports lead to saved primary sources. The target root-cause accuracy of ≥80% on labeled positive cases with a disclosed cause is a guideline; publish the actual value and coverage. Do not claim audit readiness.

Tests: a mock provider for CI, integration tests on saved real filings, a separate opt-in live benchmark, prompt injection from a document, a wrong reference, 429/timeout, rerun, checkpoint recovery, SSE reconnect. Documents are untrusted; tools are read-only only, an SEC URL/host allowlist, SSRF protection, argument validation, size limits, no shell/SQL/arbitrary URLs. The API key lives only on the server. Before publishing, revoke/replace the key that previously ended up in the archive, check the Git history and other secrets, keep `.env.example`, exclude `.env*` except the template; do not carry secrets from the snapshot into the new backend. Live budget reservation and rate limits must be atomic and shared across processes. Rate limit, a global daily spend cap, a limit on concurrent runs (start with one), session isolation. Replay remains available when the live budget is exhausted.

## 8. Deployment, releases and Definition of Done

Host on Railway or on a single DigitalOcean Droplet (chosen after checking SEC connectivity, RAM and budget). HTTPS, env secrets, a persistent volume/DB, automatic CI and deploy after tests pass, a health check, basic logs and backups. Docker Compose locally. A public URL with an interactive UI, working Replay/Live modes and GitHub are mandatory. Before the public launch, confirm SEC availability from the chosen region/IP, global spending limits, session isolation and safe handling of concurrent requests. Confirm the hosting and LLM budget experimentally; no secrets or BYOK in the MVP.

| Stage | Result |
|---|---|
| Spike (CLOSED) | GO WITH RESTRICTIONS; data suitability confirmed in a limited scope, not all pairs are independent; baseline recorded |
| Data layer | SPEC-001: minimal safety fixes, as-of record, eval3 erratum, freeze as baseline A (no separate evaluation) |
| Agentic core | SPEC-002/003: routing, LangGraph, adaptive search, RAG, verification gate |
| Vertical slice | One complete live workflow, report, state persistence, basic UI |
| Public MVP | Five screens, 3 replay cases, live mode with a budget, 10 evaluation cases, public deployment |
| Portfolio v1.0 | 30–50 cases, reproducible benchmarks, recovery demo, README/ADR, 90-second English video |

P1: manual review/feedback, fixed-depth benchmark, hybrid retrieval, an expanded catalog. Out of MVP: GraphRAG, Policy-to-Rule, AWS Bedrock, model tournament, a universal workflow builder, microservices/Kubernetes, complex RBAC, a custom agent framework, automated trading or detection of undisclosed fraud.

**Ready for the CV** when an external visitor without registration can run a real case, see the trace, open the evidence, replay a saved run and view real metrics; CI is green, recovery is tested, and English documentation describes how to run it and its limitations. The author can explain and modify the key Python code on their own.

README: demo URL, screenshots/video, quick start, architecture, example report, benchmark command, evaluation data manifest, limitations, licensing. Separate ADRs: XBRL comparability, adaptive stopping, evaluation fairness, deployment. Freehand is used through a spec-first process and is not included in the runtime.

## Reference sources

- SEC APIs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- SEC access policy: https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
- EdgarTools: https://edgartools.readthedocs.io/en/stable/guides/financial-data/
- LangGraph: https://docs.langchain.com/oss/python/langgraph/overview
- References from earlier research (not dependencies): https://github.com/Zhonghui-li/sec-filing-agent ; https://github.com/Ghazaleh-Ramezani/financial-claim-audit-agent ; https://github.com/filipovicfilip222/FinAgent

## 9. Specification structure and implementation order

| Document | Purpose |
|---|---|
| `.ai/specs/PRODUCT.md` | Current master specification (this document) |
| `.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md` | Historical statement of the experiment (done) |
| `.ai/specs/implemented/SPEC-001-DATA-LAYER.md` | Minimal safety fixes in `src/`, support matrix, regression, freeze as baseline A; deferred coverage designs |
| `.ai/specs/implemented/SPEC-002-AGENTIC-INVESTIGATION.md` | LangGraph, state, router, tools, adaptive loop and recovery |
| `.ai/specs/implemented/SPEC-008-DATA-LAYER-DEDUP.md` | One copy of the shared data-layer rules (refactor, no behaviour change; tag `baseline-a-v1.2`) |
| `.ai/specs/implemented/SPEC-003-RAG-VERIFICATION.md` | Retrieval, citations, final verification gate |
| `.ai/specs/implemented/SPEC-004-EVALUATION.md` | Dataset, three-strategy experiment, reproducible score artifacts |
| `.ai/specs/implemented/SPEC-009-CODE-CLEANUP.md` | Cleanup of the SPEC-004 scorer and agent duration after review (no behaviour change) |
| `.ai/specs/implemented/SPEC-010-INITIALLY-HEADER.md` | "As initially reported" in the value rule header (E62); other eval4 candidates deferred |
| `.ai/specs/implemented/SPEC-005-API.md` | FastAPI, queue, events, sessions, budgets; restructuring into `backend/` and data-layer production hardening (§3.1) |
| `.ai/specs/implemented/SPEC-006-UI.md` | English-language clickable UI, report, replay and benchmarks |
| `.ai/specs/implementation/SPEC-007-DEPLOYMENT.md` | Public hosting, CI/CD, secrets, operational checks |
| `.ai/specs/implemented/SPEC-012-DEMO-CLEANUP.md` | Removal of spike paths the demo does not run (E5 step, own XBRL backend, committed fetch logs) |
| `.ai/specs/implementation/SPEC-013-BENCHMARKS-LAYOUT.md` | Every eval set (dev cases, eval1–eval4) and the golden drafting tool under `benchmarks/` |
| `.ai/specs/implemented/SPEC-014-ITEM-402-RELAXATION.md` | Narrow relaxation of the Item 4.02 rule: an amended filing for the period, filed after the latest notice, lets an unchanged value stand |
| `docs/adr/ADR-001-SEC-DATA-LAYER.md` | Architectural decision already accepted |
| `AGENTS.md` | Rules for Freehand/coding agents, the order for reading specifications, checks and approval of changes |

Target organization (the paths are not a statement about the current repository structure):

```text
regops-ai/
  .ai/specs/PRODUCT.md
  .ai/specs/spikes/
  .ai/specs/implemented/
  .ai/specs/implementation/
  docs/adr/
  docs/spikes/            # spike findings; frozen spike code lives in Git tag spike-001-final
  backend/               # reusable production modules and tests
  frontend/
  datasets/              # corpus manifests; golden answers isolated from runtime
  benchmarks/            # every eval set: dev cases, eval1-eval4, golden answers, scores (SPEC-013)
  AGENTS.md
  README.md
  docker-compose.yml
```

Keep the spike's Git history and the `spike-001-final` tag; before the SPEC-005 restructuring, check the relative fixture paths and reproducibility. Do not use the frozen code as a mutable production dependency. Large raw fixtures may be stored separately via a manifest; do not include secrets or golden answers in the public runtime image. Order: SPEC-001 (small) → SPEC-002/003 (agent) → SPEC-004 (A/B/C evaluation, the next fresh unseen eval) → SPEC-005/006 (API, UI) → SPEC-007 (deployment); data-layer improvements only on demand from the agent; create detailed specs and ADRs as needed, and do not build infrastructure in advance.

## 10. Open decisions and restrictions of v1.1

- The exact allowlist of concepts and companies, the NCI/rounding rules, the scope of 8-K exhibits and renames: the support matrix and the safety rules are in SPEC-001; rounding, 8-K exhibits and renames are deferred there with recorded designs.
- The eval3 statistics require reconciling the reports with the score artifacts (erratum §0.2). No new results were obtained while preparing this revision.
- Semantic verification of claims, routing thresholds, model/embeddings, budget and stop policy: SPEC-002/003. SPEC-002 built routing by baseline status, the budgets and stop policy (the §4 defaults) and the model interface; semantic verification, embeddings and the value-based confirmation check are SPEC-003. The success of the adaptive agent has not yet been measured (live batch 1 ran on 8 seen cases only). SPEC-003 built the value-based confirmation and the verbatim quote check, and decided against embeddings for now; semantic verification of causes stays open until after SPEC-004.
- The production Python version, the raw storage approach, hosting, actual costs and SEC connectivity: verify during implementation/deployment.

> **Status (SPEC-004, 2026-12-11):** the A/B/C evaluation is run, scored and spot-checked; results in
> `benchmarks/eval4/RESULTS.md` and `EVAL4_FINDINGS.md`. Its recommendations (a narrow Item 4.02 relaxation, previously-
> reported rounding, two deterministic cause-claim checks) are candidate specs, each with its own predictions,
> measured on the next fresh eval; eval4 is now a seen set.

- SPEC-001 must record the acceptance criteria for the restrictions from the ADR, including recent SPACs/mergers; with incomplete support, a restricted catalog, not false findings.

### Changelog

- v1.0: initial description of the financial AI agent, UI, evaluation and deployment.
- v1.9 (2026-12-20): status note from SPEC-014 in §3 and a row in §9: the Item 4.02 rule relaxed for an unchanged value in an amended filing for the period filed after the latest notice (product-owner decision).
- v1.8 (2026-12-11): status note from SPEC-006 in §5: three routes instead of five screens, catalog-only live runs, replay without simulated playback, plain-English labels beside the raw statuses, desktop-first light theme (product-owner decision).
- v1.7 (2026-12-11): status notes from SPEC-005 in §5, §6 and §7: one status vocabulary with a separate execution status and no `partial`; live runs only from the catalog; Celery with Redis instead of a PostgreSQL queue; two tables; shareable run links; rate limit and idempotency, spend capped by the provider key (product-owner decision).
- v1.6 (2026-12-11): status notes from SPEC-004 in §7 and §10: strategy B as a one-cycle agent, eval4 results (0 wrong in every strategy, C one case ahead, ADR-001 threshold not triggered), next candidate specs (product-owner decision).
- v1.5 (2026-12-10): status notes from SPEC-003 in §4, §5, §6, §9 and §10: value-based confirmation shared by A and C, verbatim quote check with the cause label `quoted`, no embeddings or pgvector until a fresh eval shows a keyword miss, the semantic check still open (product-owner decision).
- v1.4 (2026-12-10): status notes from SPEC-002 in §4, §7 and §10: keyword search now, embeddings and pgvector decided in SPEC-003; causes labelled `cited_unverified` until the SPEC-003 semantic check; value-based confirmation check moved to SPEC-003; run events with SPEC-005; strategy B decided in SPEC-004 (product-owner decision).
- v1.3 (2026-12-09): data layer frozen after minimal safety fixes; the FINDINGS coverage package deferred; no separate data-layer eval, the next unseen eval is SPEC-004 A/B/C; order SPEC-001 → agent → evaluation → API/UI → deployment; as-of rule fixed to the EDGAR filing date; public status mapping moved to SPEC-005 (product-owner decision).
- v1.2 (2026-12-09): SPEC-001 narrowed to the fix package, data contracts and the fresh eval, applied in place in `src/`; the spike is frozen by the Git tag `spike-001-final` instead of a copied snapshot; restructuring into `backend/` and production hardening moved to SPEC-005 (product-owner decision, option D).
- v1.1: recorded the SPIKE-001 and ADR-001 results, data restrictions, the eval3 erratum, deterministic-first routing, the final verification gate, the A/B/C benchmark, the code migration and the production hardening plan. Kept the product goal, the interactive public UI and the original MVP restrictions.
