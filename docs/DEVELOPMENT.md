# Development

How to set up, run and check RegOps AI on a developer machine. The product overview is in `README.md`, the agent
rules in `AGENTS.md`, the production setup in `docs/DEPLOYMENT.md`. Paths are relative to the repository root.

The repository started as SPIKE-001 (`.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md`; results and the
decision in `spikes/001-sec-edgar/FINDINGS.md`); the pipeline commands below come from it.

## Setup

```bash
brew install uv            # once
cd backend && uv sync      # Python >=3.12 (resolved: 3.15.2), deps pinned in backend/uv.lock
cd ..
cp .env.example .env       # then fill in:
#   EDGAR_IDENTITY="Name contact@example.com"   (required for live SEC requests)
#   OPENAI_API_KEY=... LLM_MODEL=...            (only for --llm)
#   LLM_PRICE_IN_PER_MTOK / LLM_PRICE_OUT_PER_MTOK  (USD per 1M tokens, for cost estimates)
```

`.env` is gitignored. Never commit it.

## Commands

From `backend/`; path arguments are resolved from the repository root.

```bash
uv run regops investigate --case P01_FILED --mode live --no-llm           # live SEC (cache-first, 2 req/s, budgets)
uv run regops investigate --all --mode live --no-llm
uv run regops investigate --all --mode offline --no-llm                   # replay from fixtures; network never used
uv run regops investigate --case P02 --mode live --llm                    # + OpenAI explanation (<=2 calls, budget-guarded)
uv run regops investigate --case P01_FILED --mode live --llm --withhold-evidence   # abstention test
uv run regops investigate --case P02 --mode offline --stub-llm            # labeled stub, plumbing only
uv run regops evaluate --results results/                                 # only module that reads golden/
uv run regops evaluate --score benchmarks/eval4                           # score every eval4 run: score/, summary.json, RESULTS.md
uv run pytest -q
```

HTTP API (SPEC-005), with PostgreSQL and Redis from `docker compose up -d --wait postgres redis` and `COOKIE_SECRET`,
`DATABASE_URL`, `REDIS_URL` in `.env`:

```bash
uv run alembic upgrade head && uv run regops demo seed    # API and checkpoint tables, then the recorded replays
uv run regops serve                                       # http://127.0.0.1:8000/docs
uv run regops worker                                      # live runs of catalog cases (live SEC + OpenAI)
```

UI (SPEC-006), from `frontend/` with Node 24 and pnpm, while `regops serve` runs (Vite proxies `/api` to it):

```bash
pnpm install && pnpm dev                                  # http://127.0.0.1:5173
pnpm lint && pnpm typecheck && pnpm test && pnpm e2e      # checks; the API is mocked in tests
```

`--mode offline --llm` is refused. Offline replay needs `fixtures/raw/` (about 1.3 GB, gitignored). A live pass rebuilds it,
and `results/fetch_manifest.json` lists every URL with its sha256.

## Cases

`cases.json` holds public inputs only. `P01_FILED` is an added, documented variant of P01: it uses the SEC filing date of
the correction, 2025-04-07, because the spec's `as_of` of 2025-04-04 falls before it. `N01_TRAP` compares FY2024 with
FY2025 on purpose. `golden/expected.json` is read only by `backend/app/pipeline/evaluate.py`.

## Results

The latest fresh unseen evaluation is eval4 (SPEC-004): 38 cases (30 events, 8 controls), golden answers written
blind, every run scored by `regops evaluate --score`. Generated tables: `benchmarks/eval4/RESULTS.md`;
interpretation, spot-check and limits: `benchmarks/eval4/EVAL4_FINDINGS.md`.

| Strategy | Runs | Correct | Wrong | `insufficient_evidence` | Model cost per run |
|---|---|---|---|---|---|
| A: deterministic pipeline (`baseline-a-v1.3`) | 1 | 20 of 38 | 0 | 15 of 38 | none |
| B: agent, one research cycle | 3 | 20 of 38 each | 0 | 15 of 38 | $0.25 |
| C: agent, up to 6 cycles | 3 | 21 of 38 each | 0 | 14 of 38 | $0.72–0.76 |

C's one extra correct answer (E65) is the whole difference: no statistical claim is made. Known limits: the Item
4.02 rule costs A 7 correct "no correction" answers; about 4.5% of quoted cause claims do not support what they
say. Eval4 is now a seen set and is never re-scored as unseen.

## Modules (how each works is in its docstring)

| Module | Role |
|---|---|
| `backend/app/pipeline/sec_client.py` | One SEC HTTP owner: User-Agent, 2 req/s limiter, cache + sha256, retries/Retry-After, 60/case and 200 total budgets, offline mode, fetch log |
| `backend/app/pipeline/fetch_filings.py` | E1: submissions, Company Facts, filing index, XBRL files, provenance manifest |
| `backend/app/pipeline/xbrl_edgartools.py` | Default XBRL fact source: EdgarTools adapter (offline `XBRL.from_files`, Decimal from `value`) |
| `backend/app/pipeline/xbrl_instance.py` | Fallback lxml XBRL parser (`XBRL_BACKEND=own`); also reads `dei:EntityRegistrantName` |
| `backend/app/pipeline/extract_facts.py` | E2: metadata-based discovery, Company Facts versions, filing-XBRL facts with restatement roles |
| `backend/app/pipeline/html_tables.py` | E2 fallback: narrow correction-table / statement-row HTML parser |
| `backend/app/pipeline/compare_facts.py` | E3: pure comparison (context checks, Decimal delta, rounding flag), as-of filter, pair selection |
| `backend/app/pipeline/retrieve_evidence.py` | E4: cutoff-filtered candidate docs, block splitter, keyword scoring, evidence registry |
| `backend/app/pipeline/llm.py` | E5: OpenAI structured output, untrusted-data prompt, budget guard, citation validation, labeled stub |
| `backend/app/pipeline/investigate.py` | Pipeline/CLI, HTML fallback, deterministic status decision |
| `backend/app/pipeline/evaluate.py` | Scores results against golden answers, writes aggregate artifacts |
| `backend/app/agent/` | Strategy C: the LangGraph agent (graph, read-only tools, budgets, checkpoints) |
| `backend/app/api/` | HTTP API (FastAPI): demo catalog, start and read runs, SSE events, cancel, report, benchmarks |
| `backend/app/services/` | Use cases behind the API and the worker: start, cancel, run execution, catalog, demo export/seed |
| `backend/app/db/`, `backend/app/alembic/` | SQLAlchemy models (`investigations`, `run_events`), repository, migrations |
| `backend/app/worker/` | Celery app and the task that runs one queued investigation |
| `backend/app/commands/` | The `regops` command (Typer): `investigate`, `evaluate`, `agent`, `serve`, `worker`, `demo`, `openapi` |
| `frontend/` | The UI (React, Vite, TypeScript): catalog, run trace and report, benchmarks |
| `backend/app/config.py` | The repository root, where the data folders stay |
