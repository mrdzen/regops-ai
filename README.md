# SPIKE-001 — SEC EDGAR data feasibility

Time-boxed discovery code for `.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md`. Not production code. Results and the decision: `spikes/001-sec-edgar/FINDINGS.md`.
Product specification: `.ai/specs/PRODUCT.md`. Agent rules: `AGENTS.md`.

## Setup

```bash
brew install uv            # once
uv sync                    # Python >=3.12 (resolved: 3.15.2), deps pinned in uv.lock
cp .env.example .env       # then fill in:
#   EDGAR_IDENTITY="Name contact@example.com"   (required for live SEC requests)
#   OPENAI_API_KEY=... LLM_MODEL=...            (only for --llm)
#   LLM_PRICE_IN_PER_MTOK / LLM_PRICE_OUT_PER_MTOK  (USD per 1M tokens, for cost estimates)
```

`.env` is gitignored. Never commit it.

## Commands

```bash
uv run python -m src.investigate --case P01_FILED --mode live --no-llm   # live SEC (cache-first, 2 req/s, budgets)
uv run python -m src.investigate --all --mode live --no-llm
uv run python -m src.investigate --all --mode offline --no-llm           # replay from fixtures; network never used
uv run python -m src.investigate --case P02 --mode live --llm            # + OpenAI explanation (<=2 calls, budget-guarded)
uv run python -m src.investigate --case P01_FILED --mode live --llm --withhold-evidence   # abstention test
uv run python -m src.investigate --case P02 --mode offline --stub-llm   # labeled stub, plumbing only
uv run python -m src.evaluate --results results/                         # only module that reads golden/
uv run python -m src.evaluate --score benchmarks/eval4                   # score every eval4 run: score/, summary.json, RESULTS.md
uv run pytest -q
```

`--mode offline --llm` is refused. Offline replay needs `fixtures/raw/` (about 1.3 GB, gitignored). A live pass rebuilds it,
and `results/fetch_manifest.json` lists every URL with its sha256.

## Cases

`cases.json` holds public inputs only. `P01_FILED` is an added, documented variant of P01: it uses the SEC filing date of
the correction, 2025-04-07, because the spec's `as_of` of 2025-04-04 falls before it. `N01_TRAP` compares FY2024 with
FY2025 on purpose. `golden/expected.json` is read only by `src/evaluate.py`.

## Modules (how each works is in its docstring)

| Module | Role |
|---|---|
| `src/sec_client.py` | One SEC HTTP owner: User-Agent, 2 req/s limiter, cache + sha256, retries/Retry-After, 60/case and 200 total budgets, offline mode, fetch log |
| `src/fetch_filings.py` | E1: submissions, Company Facts, filing index, XBRL files, provenance manifest |
| `src/xbrl_edgartools.py` | Default XBRL fact source: EdgarTools adapter (offline `XBRL.from_files`, Decimal from `value`) |
| `src/xbrl_instance.py` | Fallback lxml XBRL parser (`XBRL_BACKEND=own`); also reads `dei:EntityRegistrantName` |
| `src/extract_facts.py` | E2: metadata-based discovery, Company Facts versions, filing-XBRL facts with restatement roles |
| `src/html_tables.py` | E2 fallback: narrow correction-table / statement-row HTML parser |
| `src/compare_facts.py` | E3: pure comparison (context checks, Decimal delta, rounding flag), as-of filter, pair selection |
| `src/retrieve_evidence.py` | E4: cutoff-filtered candidate docs, block splitter, keyword scoring, evidence registry |
| `src/llm.py` | E5: OpenAI structured output, untrusted-data prompt, budget guard, citation validation, labeled stub |
| `src/investigate.py` | Pipeline/CLI, HTML fallback, deterministic status decision |
| `src/evaluate.py` | Scores results against golden answers, writes aggregate artifacts |
