# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

SPIKE-001: time-boxed feasibility code for **RegOps AI**, a product that answers this question: "Did company X correct
metric Y for period Z, as known on date `as_of`? If so, from what value to what value, and on which SEC documents is
that based?" This is discovery code, not production code.
- Spec: `SPIKE-01.md`.
- Results and the GO WITH RESTRICTIONS decision: `FINDINGS.md`.
- Accepted data-layer decision: `docs/adr/ADR-001-sec-data-layer.md`, written in Russian.

**The research is CLOSED (2026-12-09).** The next work is the MVP package listed in `FINDINGS.md` under
"Status: CLOSED". The product owner decided that all of it is built as **one package**, followed by **one fresh blind
eval**. Do not apply those fixes piecemeal or re-score on old eval sets as if they were unseen.

## Commands

```bash
uv sync                                                                   # Python >=3.12, deps pinned in uv.lock
uv run pytest -q                                                          # all tests
uv run pytest tests/test_compare.py::test_name -q                         # single test
uv run python -m src.investigate --case P01_FILED --mode live --no-llm   # one case, live SEC (cache-first)
uv run python -m src.investigate --all --mode offline --no-llm           # replay from fixtures, no network
uv run python -m src.investigate --case P02 --mode live --llm            # + OpenAI explanation
uv run python -m src.investigate --case P02 --mode offline --stub-llm    # labeled stub, plumbing only
uv run python -m src.investigate --all --cases-file eval3/cases_eval3.json --out eval3/results --mode live --no-llm
uv run python -m src.evaluate --results results/                         # scores against golden/
```

- `--mode offline --llm` is refused.
- Offline replay and the fixture-backed tests (`test_offline_replay.py`, `test_edgartools_backend.py`) need
  `fixtures/raw/` (about 76 MB, gitignored). Without it they **skip** rather than fail. A live pass rebuilds the
  fixtures.

Environment (`.env`, copied from `.env.example`; never commit it):
- `EDGAR_IDENTITY` is required for live SEC requests.
- `OPENAI_API_KEY` and `LLM_MODEL` are needed only for `--llm`.
- `XBRL_BACKEND=edgartools|own` selects the fact source.
- `SEC_TOTAL_BUDGET` and `SEC_REQUESTS_PER_SECOND` set the request budget and rate. The rate is capped at 2.
- `XBRL_FULL=1` also fetches the schema and linkbase files.

## Architecture

The pipeline lives in `src/investigate.py`. Its stages E1–E5 mirror the spec:

1. **E1 fetch** (`fetch_filings.py`) goes through `sec_client.SecClient`. It is the **only** owner of SEC HTTP. It
   handles:
   - the User-Agent, a limit of 2 requests per second, and retries that honour `Retry-After`;
   - request budgets: 60 per case and 200 in total;
   - a sha256-checksummed cache in `fixtures/raw/` (`index.json`) and the fetch log;
   - offline mode, which raises `OfflineMiss`.

   All new network access must go through this client, including any EdgarTools use; EdgarTools' own fetching and
   throttling were never tested.
2. **E2 extract** (`extract_facts.py`) builds versioned `FinancialFact`s from two sources:
   - Company Facts, used as a quick first step only, because it drops dimensions;
   - filing-level XBRL, which carries the restatement-axis roles `as_previously_reported` / `adjustment` /
     `as_restated`.

   Supporting modules:
   - `xbrl_edgartools.py` is the default backend. Always call `query(include_dimensions=True)`, and build `Decimal`
     from the string field `value`, never from `numeric_value`.
   - `xbrl_instance.py` is the lxml fallback. It also reads `dei:EntityRegistrantName`.
   - `CONCEPT_CANDIDATES` holds the hand-mapped concept list, which is a known restriction.
   - `html_tables.py` is a narrow fallback that parses correction tables and statement rows from HTML.
3. **E3 compare** (`compare_facts.py`) is pure: no I/O, no LLM. Before it computes a `Decimal` delta, it checks that
   both facts match on entity, concept, period, unit, scope, dimensions and accounting basis. Any doubt gives
   `not_comparable`. A rounding tolerance comes only from the facts' `decimals`. `filter_as_of` keeps filings with
   filed date ≤ `as_of`, inclusive.
4. **E4 evidence** (`retrieve_evidence.py`) selects candidate documents filed by the cutoff, splits them into blocks,
   scores the blocks by keyword and keeps an evidence registry with IDs.
5. **Decision** (`investigate.decide`) is deterministic.
   - A `candidate_discrepancy` becomes `confirmed_correction` only when evidence from the revising filing, or from an
     8-K with an Item 4.02 notice, contains correction language.
   - An Item 4.02 notice after the period blocks `no_correction_found`. This conservative rule is deliberately kept.
6. **E5 LLM** (`llm.py`, OpenAI structured output) only *explains*.
   - The LLM is given the computed comparison and the evidence, and it may not change numbers or status.
   - Its citations are validated against the evidence registry.
   - If its status disagrees with the deterministic one, the deterministic status wins and the disagreement is logged
     in the limitations.

Invariants that span modules:
- **Money is always `Decimal`, never float.** See `models.py`.
- In `dimensions`, `None` means "unknown" and is not equal to `{}`, which means "known to have no dimensions".
- No number is accepted from a single source: an XBRL value must be backed by a correction table whose arithmetic
  adds up (previous + adjustment = restated) or by a later filing.
- Statuses: `confirmed_correction`, `candidate_discrepancy`, `no_correction_found`, `not_comparable`,
  `insufficient_evidence`, `error`. Uncertainty is a valid answer.

### Data and leakage separation

- `cases.json` (and `eval*/cases_eval*.json`) hold **public inputs only**.
- `golden/expected.json` may be read **only** by `src/evaluate.py`. Never import golden data in the pipeline.
- Per-case output goes to `results/cases/<case_id>.<mode>[.<variant>].json`. `evaluate.py` aggregates these into
  `results/*.json(l)`.
- `P01_FILED` is a documented variant of P01. The spec's `as_of` (2025-04-04) falls before the correction's filing
  date (2025-04-07).
- `N01_TRAP` mismatches the periods on purpose. It must come out as `not_comparable`.

### Eval directories (`eval/`, `eval2/`, `eval3/`)

These are frozen records of past unseen-case evaluations: case lists, blind golden answers, scores and `*_FINDINGS.md`.
Treat them as historical artifacts.

The protocol for the next fresh eval:
1. Freeze the code hashes before selecting cases (`freeze.json`).
2. Select cases by rule from the seeded pool in `eval/candidate_pool.json`.
3. Have blind annotators write the golden answers. They read SEC only through `eval2/doc_tool.py`, which goes through
   `SecClient` under a cross-process lock.
4. Do not view system output before scoring.
5. Have a human spot-check the riskiest cases.

The honest headline figure is eval3: 25 unseen cases, 0 wrong answers, 12 of 15 corrections found with the exact delta.

### Known accepted risk

SPAC mergers and renames under one CIK can make a predecessor's filing look like the new company's. This is not
detected yet; it is part of the MVP package.
