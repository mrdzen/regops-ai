# Pipeline (baseline A) — Agent Guidelines

Use `app.pipeline` for the deterministic investigation: fetch (E1), extract (E2), compare (E3), evidence (E4), the
decision, and the optional explanation (E5). It is frozen as baseline A (`baseline-a-v1.3`, SPEC-001 and SPEC-003);
the agent, the worker and the eval tooling call it and never copy it. The root `AGENTS.md` applies here too and holds
the invariants (Always 3–11); this file says where each one lives in the code.

## Always

1. **MUST check whether a change is allowed before writing it** — the data layer (`sec_client.py`,
   `fetch_filings.py`, `extract_facts.py`, the XBRL backends, `html_tables.py`) and the decision rules
   (`investigate.decide`, `confirming_evidence`, `value_confirms`, `post_period_402`) are both Ask First in the root.
   A bug fix with no behaviour change and a test-only addition are free.
2. **MUST fetch only through the `SecClient` passed in** (`fetch_filings.submissions`, `company_facts`, `fetch_doc`,
   `filing_index`, `fetch_xbrl_files`). Never build a second client, an `httpx`/`requests` call or an EdgarTools
   fetch: the budgets (`PER_CASE_BUDGET`, `DEFAULT_TOTAL_BUDGET`), the cache and `OfflineMiss` live in the client.
3. **MUST build every money value as `Decimal` from text** — `html_tables.parse_number` for table cells, the string
   field `value` for EdgarTools facts. Tolerances come from the facts' `decimals` (`compare_facts._rounding_only`).
4. **MUST keep `compare_facts.py` free of I/O, clocks and model calls**, and return `not_comparable` with a reason
   whenever entity, concept, period, unit, scope, dimensions or accounting basis is in doubt.
5. **MUST apply the cutoff where data enters**: `compare_facts.filter_as_of` (filed ≤ `as_of`) for filings and facts,
   `retrieve_evidence.candidate_documents` for documents (period end ≤ filed ≤ `as_of`). `LeakageError` is a bug to
   fix, never an error to catch.
6. **MUST give evidence its id from `retrieve_evidence.evidence_id`** and split text with `retrieve_evidence._blocks`
   — the agent reuses both, so a block index means the same thing in every strategy.
7. **MUST pass `--results-dir` (CLI) or `results_dir=tmp_path` (tests) for any run that is not a deliberate live
   pass**: a run appends to `fetch_log.jsonl` and rewrites `fetch_manifest.json` in that folder, and the ones under
   `results/` are tracked (`.ai/lessons.md`).
8. **MUST state in the spec which past eval cases (E-numbers) a behaviour change is expected to flip**, and add a
   regression test on a seen case; a seen case never proves accuracy.

## Ask First

- Ask before any change to the data layer or the decision rules (see Always 1), to `CONCEPT_CANDIDATES`, to
  `CORRECTION_TERMS` or to the value-rule patterns (`VALUE_BEFORE`, `VALUE_AFTER`, `VALUE_MIN_SIG_DIGITS`).
- Ask before changing `models.py` shapes (`Case`, `FinancialFact`, `Comparison`, `Evidence`): the agent state, the
  recorded replays and the API report model all read them.
- Ask before changing the E5 prompt (`llm.SYSTEM`, `PROMPT_VERSION`) or its budgets (`RUN_BUDGET_USD`,
  `SPIKE_BUDGET_USD`).
- Ask before a live run of more than one case and before any `--llm` run.

## Never

- Never read a `golden*.json` outside `evaluate.py`, and never import `evaluate.py` from another pipeline module.
- Never import `app.agent`, `app.api`, `app.services`, `app.db` or `app.worker` here: the dependency runs one way.
- Never compare `dimensions=None` as equal to `{}`.
- Never turn `candidate_discrepancy` into `confirmed_correction` outside `investigate.decide`.
- Never raise `SecClient`'s rate above 2 requests per second or catch `SecBlocked` to retry around it.
- Never tune a rule against a seen eval case "to see the score move".

## Validation Commands

From `backend/`:

```bash
uv run pytest tests/test_compare.py -q                                    # E3, pure, fast
uv run pytest tests/test_decide_retrieval.py tests/test_value_rule_replay.py -q   # decision rules and E4
uv run pytest tests/test_fetch_plumbing.py tests/test_parsers_cutoff.py -q        # SecClient, parsers, cutoff
uv run pytest tests/test_merger_guard.py tests/test_nci_guards.py tests/test_audit_fixes.py -q
uv run pytest tests/test_llm_step.py -q                                   # E5 citation checks, no network
uv run pytest tests/test_offline_replay.py tests/test_edgartools_backend.py -q -rs  # need fixtures/raw/, else skip
uv run regops investigate --all --mode offline --no-llm --out /tmp/regops/cases --results-dir /tmp/regops/results
```

Report skipped fixture-backed tests as skipped. Then run the full root Validation Commands.

## Key Files

| File | When to modify |
|---|---|
| `investigate.py` | Stage order, `baseline` (shared with the agent), the HTML fallback, `decide` and its helpers |
| `sec_client.py` | Rate limit, retries, budgets, the sha256 cache, offline mode |
| `fetch_filings.py` | Which SEC endpoints are read and how a fetch is recorded in the manifest |
| `extract_facts.py` | Filing discovery, concept mapping, restatement-axis roles, scope and NCI guards |
| `xbrl_edgartools.py`, `xbrl_instance.py` | Reading one XBRL instance (`XBRL_BACKEND=edgartools` or `own`) |
| `html_tables.py` | Correction tables and statement rows when XBRL gives no usable pair |
| `compare_facts.py` | Comparability checks, the delta, `filter_as_of`, `select_pairs` |
| `retrieve_evidence.py` | Candidate documents, block splitting, keyword scoring, the evidence registry |
| `llm.py`, `chat_model.py` | The E5 explanation, citation validation, token and price accounting |
| `models.py` | Typed records and the one validator of a public case (`CASE`) |
| `evaluate.py` | Scoring against golden answers (`regops evaluate`); the only reader of golden files |
| `batch.py` | The one-case-at-a-time loop shared by `regops investigate` and `regops agent` |

## Stages

1. **E1 fetch** (`fetch_filings.py`): submissions, Company Facts, filing indexes and documents, all through `SecClient`.
2. **E2 extract** (`extract_facts.py`): versioned `FinancialFact`s. Use Company Facts only as the quick first step (it
   drops dimensions); use filing-level XBRL for the restatement-axis roles `as_previously_reported` / `adjustment` /
   `as_restated`. `xbrl_instance.py` also reads `dei:EntityRegistrantName` for the name check.
3. **E3 compare** (`compare_facts.py`): pure; a difference is only a `candidate_discrepancy`.
4. **E4 evidence** (`retrieve_evidence.py`): documents filed by the cutoff, split into blocks, scored by keyword, kept
   in an evidence registry with ids.
5. **Decision** (`investigate.decide`), then **E5** (`llm.py`): the model gets the computed comparison and the
   evidence, and only explains.

`investigate.baseline` runs steps 1–4 and the decision for one case; strategy A and the agent both call it.

## Decision Order (`investigate.decide`)

The first matching step gives the status:

1. A business-combination signal after the period (`business_combination_signal`), when the pair comes from
   independent sources → `not_comparable`.
2. A quality flag on either compared fact (a possible XBRL tagging error) → `insufficient_evidence`.
3. `candidate_discrepancy` → `confirmed_correction` only through `confirming_evidence`: correction language
   (`_word_confirms`) or a footing correction-table row under a before/after header (`value_confirms`), in evidence
   from the revising filing or an Item 4.02 8-K (`confirming_sources`). Otherwise `insufficient_evidence`.
4. `no_correction_found` with an Item 4.02 notice after the period (`post_period_402`) → `insufficient_evidence`.
5. Anything else keeps the status E3 gave (`not_comparable`, `no_correction_found`, `insufficient_evidence`).

Read the function before relying on this list; the code is the rule.
