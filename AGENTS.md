# RegOps AI (SPIKE-001) — Agent Guidelines

Use this repo to answer one question: "Did company X correct metric Y for period Z, as known on date `as_of`? If so,
from what value to what value, and on which SEC documents is that based?" Correctness beats coverage: uncertainty is a
valid answer, a wrong number is not.

- Product specification (master): `.ai/specs/PRODUCT.md`. Every implementation spec MUST conform to it.
- Closed spike: `.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md` (`Status: Done`; historical statement of the experiment; read only for history) and its results and
  GO WITH RESTRICTIONS decision, `docs/spikes/SPIKE-001-FINDINGS.md`. Do not edit either.
- Accepted data-layer decision: `docs/adr/ADR-001-SEC-DATA-LAYER.md`; its fallback-parser clause is superseded by
  `docs/adr/ADR-003-EDGARTOOLS-ONLY.md` (EdgarTools is the only fact source).
- **The research is CLOSED (2026-12-09).** The data layer is frozen as baseline A after the minimal safety fixes in
  `.ai/specs/implemented/SPEC-001-DATA-LAYER.md`; the FINDINGS coverage package is deferred. The agent
  (SPEC-002/003) and the A/B/C evaluation (SPEC-004, eval4) are done. SPEC-003 added the value-based confirmation
  path to `investigate.decide`; `main` after SPEC-003 is tagged `baseline-a-v1.3` and was strategy A for SPEC-004.
  The code cleanup after it (SPEC-009) and the "as initially" header fix (SPEC-010) are done; the other eval4
  candidates are deferred (`benchmarks/eval4/EVAL4_FINDINGS.md`). The API (SPEC-005) is done: it moved the code
  to `backend/app/` and added the HTTP API, the Celery worker, run events and the demo catalog with recorded replays.
  The UI (SPEC-006) is done in `frontend/` (rules: `frontend/AGENTS.md`). The public demo (SPEC-007) runs at
  `https://regops.mrdzen.com` and is redeployed on every push to `main` (`docs/DEPLOYMENT.md`). SPEC-012 removed the spike paths
  the demo does not run (the strategy-A E5 model step, the own XBRL parser, committed fetch logs).

## Always

1. **MUST read `.ai/lessons.md` at session start** and append a rule there after every user correction (format in the
   file).
2. **MUST check the Task Router below** and read every matching guide before writing code. One task often matches
   several rows.
3. **MUST keep money as `Decimal`, never float** (`backend/app/pipeline/models.py`). With EdgarTools, build `Decimal` from the string
   field `value`, never from `numeric_value`, and always call `query(include_dimensions=True)`.
4. **MUST route all SEC HTTP through `sec_client.SecClient`**, including any EdgarTools use and any eval tooling. It owns
   the User-Agent, the 2 req/s cap, `Retry-After` retries, budgets (60 per case, 200 in total), the sha256 cache in
   `fixtures/raw/` and the `OfflineMiss` offline mode.
5. **MUST keep E3 compare pure** (`compare_facts.py`: no I/O, no LLM). Before a `Decimal` delta, both facts MUST match on
   entity, concept, period, unit, scope, dimensions and accounting basis; any doubt gives `not_comparable`. Rounding
   tolerance comes only from the facts' `decimals`.
6. **MUST treat `dimensions=None` as "unknown"**, which is not equal to `{}` ("known to have no dimensions").
7. **MUST NOT accept a number from a single source.** An XBRL value needs a correction table whose arithmetic adds up
   (previous + adjustment = restated) or a later filing.
8. **MUST keep the decision deterministic** (`investigate.decide`). `candidate_discrepancy` becomes
   `confirmed_correction` only with correction language, or a footing correction-table row under a before/after
   header (SPEC-003 value rule), in evidence from the revising filing or an Item 4.02 8-K. An Item 4.02 notice after
   the period blocks `no_correction_found` (deliberately kept), unless the unchanged value comes from an amended
   filing (10-K/A, 10-Q/A) for the asked period filed on or after the latest notice (same day: accepted no earlier),
   compared with a different, earlier filing (SPEC-014).
9. **MUST let a model only explain and choose what to read** (`backend/app/agent/`; strategy A calls no model). The
   agent's model gets the computed comparison and evidence, and may only call the read-only tools in
   `backend/app/agent/tools.py`, which check every argument against the visible filings (`as_of` inclusive) and fetch
   through `SecClient`. It may not change numbers or status: the status comes only from `investigate.decide`, re-run unchanged on baseline plus registered
   evidence, and may only move from `insufficient_evidence` to `confirmed_correction`. Citations are validated against
   the evidence registry (the agent drops a claim with an invalid citation); on disagreement the deterministic status
   wins and the disagreement is logged in the limitations. A kept cause claim is `quoted` only when code finds its
   verbatim quote in a cited passage, otherwise `cited_unverified`; never `supported`.
10. **MUST apply `filter_as_of` inclusively** (filed date ≤ `as_of`). No future-data leakage anywhere.
11. **MUST use only these statuses:** `confirmed_correction`, `candidate_discrepancy`, `no_correction_found`,
    `not_comparable`, `insufficient_evidence`, `error`.
12. **MUST write a spec before non-trivial work** (`.ai/specs/AGENTS.md` says what counts) and keep it in sync.
13. **MUST write every repo artifact in English**: specs, code comments, docstrings, commit messages, AGENTS.md files,
    skills (including trigger phrases), lessons, eval findings, golden briefs and docs, even when the task is given in
    another language. No Russian text anywhere in the repo (a rule, not a test). The one exception is the translated
    handbook pages in `docs/site/pl/` and `docs/site/ru/`. Chat replies to the user may follow the user's language.
14. **MUST run the Validation Commands** and report their real output before claiming anything is done.

## Ask First

- Ask before any data-layer change outside SPEC-001: the data layer is frozen as baseline A; coverage work returns
  only on demand from the agent.
- Ask before changing the decision rules (`investigate.decide`), the status set, the 4.02 blocking rule or the
  "two sources" rule: each one moves eval scores.
- Ask before adding a dependency or changing `backend/pyproject.toml` / `backend/uv.lock`.
- Ask before any live SEC run beyond a single case, and before raising `SEC_TOTAL_BUDGET`.
- Ask before any agent run with `--model live` (each costs money and sends data to OpenAI); name the
  cases and the `--batch-usd` ceiling.
- Ask before editing the frozen spike record `docs/spikes/SPIKE-001-FINDINGS.md`, the frozen eval
  records `benchmarks/eval1/` to `benchmarks/eval4/`, or `benchmarks/dev/golden/`.
- Ask before changing anything on the production server or in the domain's Cloudflare settings, and before a
  deploy by hand. A merge to `main` deploys by itself, so say so when asking to merge.
- Ask before committing; when committing, never add a `Co-Authored-By` trailer.

## Never

- Never read or import `benchmarks/dev/golden/expected.json` (or any eval `golden*.json`) outside `backend/app/pipeline/evaluate.py`.
- Never call sec.gov, EDGAR full-text search or EdgarTools' own fetching outside `SecClient`.
- Never set `SEC_REQUESTS_PER_SECOND` above 2.
- Never use `float` for money, deltas or tolerances.
- Never let the LLM change a number or a status, or cite an evidence ID that is not in the registry.
- Never re-score an old eval set as if it were unseen, or tune the pipeline on seen cases "to see the score move".
- Never view system output for a fresh eval before it is scored (see `.ai/skills/fresh-eval/SKILL.md`).
- Never commit `.env`, `fixtures/raw/` or API keys.
- Never write the production server's address in a committed file, and never put an application secret (the model
  key, the cookie secret, the database password) in GitHub: they live only in the server's `.env`.
- Never add `pull_request_target` to a workflow, and never copy golden answers, eval results or `fixtures/raw/` into
  an image (`.dockerignore` is an allowlist; `deploy/smoke.sh` checks the image).
- Never run `regops agent --mode offline --model live` (refused by design).

## Validation Commands

Run `docker compose` from the repository root and every other command from `backend/` (`cd backend`). Path arguments
such as `--cases-file`, `--out` and `--score` are resolved from the repository root, where the data folders stay.

```bash
docker compose up -d --wait postgres redis                                # PostgreSQL and Redis for the tests
uv run pytest -q                                                          # all tests (~60 s); must stay green
uv run ruff check .                                                       # lint; must stay clean
uv run ruff format --check .                                              # formatting; `ruff format .` fixes it
uv run mypy                                                               # type check of app/; must stay clean
uv run pytest tests/test_compare.py -q                                    # fast: pure compare logic
uv run pytest tests/test_harness.py -q                                    # harness structure (skills, AGENTS.md)
uv run regops investigate --all --mode offline                            # replay from fixtures, no network
uv run regops evaluate --results benchmarks/dev/results/                 # scores the dev cases against their golden
uv run regops evaluate --score benchmarks/eval4                           # scores every eval4 run (SPEC-004)
```

The frontend has its own commands (`pnpm lint`, `typecheck`, `test`, `build`, `e2e`), run from `frontend/`; see
`frontend/AGENTS.md`. CI runs them in the job `frontend`.

After a change to a Dockerfile, `compose.prod.yml`, `frontend/nginx.conf` or `.dockerignore`, run `deploy/smoke.sh`
from the repository root (needs Docker): it builds both images and checks the whole production stack locally. CI
runs it in the job `images`.

- The PostgreSQL tests (agent checkpoints and recovery, the API tables and migrations) need `DATABASE_URL`, and the
  queue and rate-limit tests need `REDIS_URL`, with the Docker services above. Without them they **fail**, locally and
  in CI; they never skip. The API-table tests create and drop their own scratch database on that server.

- Offline replay and the fixture-backed tests (`test_offline_replay.py`, `test_agent_replay.py`,
  `test_value_rule_replay.py`) need `fixtures/raw/` (~1.3 GB, gitignored). Without it they **skip** rather than fail; report skips, do not count them as
  passes. A live pass rebuilds the fixtures.
- CI (`.github/workflows/ci.yml`) runs `uv lock --check`, `uv sync --frozen`, `ruff check .`, `ruff format --check .`,
  `mypy` and `pytest -q -rs` on every push to `main` and every PR, with no SEC or OpenAI credentials and a PostgreSQL
  service container. It has no
  `fixtures/raw/`, so the fixture-backed tests skip there: a green CI does not cover offline replay.
- `ruff` and `mypy` are configured in `backend/pyproject.toml` with no exceptions (SPEC-000 removed the baseline); mypy runs
  with `disallow_untyped_defs` on `app/`. Fix a finding instead of adding `per-file-ignores`, `[[tool.mypy.overrides]]`
  or a bare `# type: ignore`.
- `main` is protected by the GitHub ruleset `protect-main` (no admin bypass): changes land only through a PR, the CI
  checks `test`, `frontend` and `images` must pass on a branch that is up to date with `main`, and force-push and branch
  deletion are blocked.
  Always work on a branch (`<type>/<slug>`) and open a PR; never try to push to `main` directly.
- After those checks pass on `main`, the job `deploy` pushes the images to GHCR and updates the server (SPEC-007). It
  runs only for a push to `main`, with the secrets of the GitHub environment `production`.

## Task Router — Where to Find Detailed Guidance

| Task | Read first |
|------|-----------|
| Product requirements, MVP scope, target architecture, public status contract | `.ai/specs/PRODUCT.md` |
| Start any non-trivial change, MVP package item, new feature | `.ai/specs/AGENTS.md`, `.ai/skills/spec-writing/SKILL.md` |
| Check a spec is ready before coding | `.ai/skills/pre-implement-spec/SKILL.md` |
| Implement a spec phase by phase | `.ai/skills/implement-spec/SKILL.md` |
| Review a diff against project invariants | `.ai/skills/review-gate/SKILL.md` |
| Verify and commit | `.ai/skills/check-and-commit/SKILL.md` |
| Run a fresh blind eval (freeze, select, golden, score) | `.ai/skills/fresh-eval/SKILL.md`, `benchmarks/README.md`, `.ai/specs/implemented/SPEC-004-EVALUATION.md`, `benchmarks/eval3/EVAL3_FINDINGS.md`, `benchmarks/eval3/GOLDEN_BRIEF.md`, `docs/site/eval.html` |
| SEC fetching, budgets, cache, offline mode | `backend/app/pipeline/sec_client.py`, `backend/app/pipeline/fetch_filings.py`, `docs/adr/ADR-001-SEC-DATA-LAYER.md` |
| XBRL facts, concepts, restatement axis | `backend/app/pipeline/extract_facts.py`, `backend/app/pipeline/xbrl_edgartools.py`, `docs/adr/ADR-003-EDGARTOOLS-ONLY.md` |
| Comparing facts, tolerance, `not_comparable` | `backend/app/pipeline/compare_facts.py`, `backend/tests/test_compare.py` |
| Evidence retrieval, decision rules | `backend/app/pipeline/retrieve_evidence.py`, `backend/app/pipeline/investigate.py`, `backend/tests/test_decide_retrieval.py`, `docs/site/search.html` |
| Chat model (prices, token usage) | `backend/app/pipeline/chat_model.py` |
| `regops` commands, logging, worker process resources, session cookie | `.ai/specs/implemented/SPEC-011-PLATFORM-STANDARDS.md`, `backend/app/commands/`, `backend/app/logs.py`, `backend/tests/test_layout.py` |
| UI: pages, typed client, SSE hook, run graph, browser tests | `frontend/AGENTS.md`, `.ai/specs/implemented/SPEC-006-UI.md` |
| API response models, `frontend/openapi.json` | `backend/app/api/schemas.py`, `backend/app/api/openapi.py`, `backend/tests/test_api_contract.py` |
| Production images, the Compose stack, nginx, the deploy job, the server | `docs/DEPLOYMENT.md`, `.ai/specs/implementation/SPEC-007-DEPLOYMENT.md`, `docs/adr/ADR-002-DEPLOYMENT.md` |
| HTTP API, worker, events, demo catalog and replays | `.ai/specs/implemented/SPEC-005-API.md`, `backend/app/api/`, `backend/app/services/`, `backend/app/worker/`, `backend/tests/test_api.py`, `backend/tests/test_worker.py` |
| Agent (strategy C): graph, tools, budgets, checkpoints, CLI | `.ai/specs/implemented/SPEC-002-AGENTIC-INVESTIGATION.md`, `backend/app/agent/graph.py`, `backend/app/agent/tools.py`, `backend/tests/test_agent_graph.py`, `docs/site/agent-graph.html`, `docs/site/prompts.html` |
| Handbook pages on GitHub Pages (SEC filings, pipeline logic, agent graph, search and evidence, model prompts, evaluation); update the matching page when a rule it describes changes. English at the root is the source; `pl/` and `ru/` hold the same pages in Polish and Russian, so change all three together. `lang.js` sends a first visit to the browser's language and remembers the switcher's choice | `docs/site/` (`index.html`, `filings.html`, `logic.html`, `agent-graph.html`, `search.html`, `prompts.html`, `eval.html`, their copies in `pl/` and `ru/`, shared `site.css` and `lang.js`), `.github/workflows/pages.yml` |
| Why a past case failed (E-numbers), spike scope | `docs/spikes/SPIKE-001-FINDINGS.md`, `benchmarks/eval*/EVAL*_FINDINGS.md`, `.ai/specs/implemented/SPIKE-001-SEC-EDGAR-FEASIBILITY.md` |
| Add or change a skill | `.ai/skills/skill-creator/SKILL.md`, `.ai/skills/README.md` |
| Write or change an AGENTS.md | `.ai/skills/create-agents-md/SKILL.md` |

## Commands

All from `backend/`:

```bash
uv sync                                                                   # Python >=3.12, deps pinned in uv.lock
uv run pytest tests/test_compare.py::test_name -q                         # single test
uv run regops investigate --case P01_FILED --mode live                    # one case, live SEC (cache-first)
uv run regops investigate --all --cases-file benchmarks/eval3/cases_eval3.json --out <scratch>/cases --mode live
uv run regops agent --case P02 --mode offline --model fake                # agent, cached SEC data, scripted model, free
uv run regops agent --case P02 --mode live --model live                   # agent + OpenAI (Ask First)
uv run regops agent --case P02 --mode live --model live --run-id P02-<id> # resume or replay a run
uv run alembic upgrade head                                               # create or update the API and checkpoint tables
uv run regops serve --reload                                              # HTTP API on 127.0.0.1:8000 (needs COOKIE_SECRET)
uv run regops worker                                                      # Celery worker: runs queued live runs (Ask First: live SEC + OpenAI)
uv run regops demo seed                                                   # load datasets/demo/runs/ as replay runs
uv run regops demo export <run_id>                                        # record a completed run as a replay
uv run regops openapi                                                     # write frontend/openapi.json (then `pnpm gen:api`)
```

Environment (`.env`, copied from `.env.example`):
- `EDGAR_IDENTITY` is required for live SEC requests.
- `OPENAI_API_KEY` and `LLM_MODEL` are needed only for `--model live` and the worker; `LLM_PRICE_IN_PER_MTOK` /
  `LLM_PRICE_OUT_PER_MTOK` price the calls (a conservative ceiling is used when unset).
- `DATABASE_URL` points at the PostgreSQL from `docker-compose.yml` (agent checkpoints, the API tables, their tests);
  `REDIS_URL` at its Redis (the Celery broker and rate limits). `uv run alembic upgrade head` (from `backend/`)
  creates or updates the API tables and the LangGraph checkpoint tables (the worker does not create them).
- `SEC_TOTAL_BUDGET` and `SEC_REQUESTS_PER_SECOND` set the request budget and rate (rate capped at 2). The SEC fetch
  log and manifest go to `var/fetch/` (gitignored) unless `--results-dir` says otherwise.
- `COOKIE_SECRET` (required by `regops serve`), `COOKIE_SECURE`, `RATE_LIMIT_VISITOR_PER_HOUR` and
  `RATE_LIMIT_IP_PER_HOUR` configure the HTTP API.
- All of these are read through one class, `Settings` in `backend/app/config.py` (environment first, then `.env`; an
  empty value counts as unset). `REGOPS_ROOT` overrides the repository root.

## Architecture

Code lives in `backend/app/` (SPEC-005): `pipeline/` is the deterministic pipeline, `agent/` the agent, `commands/` the
`regops` command (Typer, one module per command, SPEC-011), `logs.py` the logging configuration of the API and the
worker, `config.py` the one place that computes the repository root; tests are in `backend/tests/`. Frozen
records (`docs/spikes/SPIKE-001-FINDINGS.md`, ADR-001, Done specs, `benchmarks/eval4/freeze.json`) quote the earlier paths `src/<module>.py` and
`src/agent/`, now `backend/app/pipeline/<module>.py` and `backend/app/agent/`. The golden drafting tool
`benchmarks/tools/doc_tool.py` imports `app.pipeline` and runs from the root with
`uv run --project backend python benchmarks/tools/doc_tool.py ...` (the eval2–eval4 briefs quote the older
`uv run python spikes/001-sec-edgar/eval2/doc_tool.py ...` form).

Every eval set lives under `benchmarks/` (SPEC-013, map in `benchmarks/README.md`), and the spike findings live in
`docs/spikes/`. Frozen records still quote the paths from before the move:

| Quoted in frozen records | Now |
|---|---|
| `cases.json`, `golden/expected.json`, `results/` | `benchmarks/dev/cases.json`, `benchmarks/dev/golden/expected.json`, `benchmarks/dev/results/` |
| `spikes/001-sec-edgar/eval/` (or `eval/` inside the spike records) | `benchmarks/eval1/` |
| `spikes/001-sec-edgar/eval2/`, `eval3/` | `benchmarks/eval2/`, `benchmarks/eval3/` |
| `spikes/001-sec-edgar/eval2/doc_tool.py` | `benchmarks/tools/doc_tool.py` |
| `spikes/001-sec-edgar/FINDINGS.md` | `docs/spikes/SPIKE-001-FINDINGS.md` |

The pipeline lives in `backend/app/pipeline/investigate.py`; stages E1–E4 and the decision mirror the spec.

1. **E1 fetch** (`fetch_filings.py`) via `SecClient`, the only owner of SEC HTTP.
2. **E2 extract** (`extract_facts.py`) builds versioned `FinancialFact`s from Company Facts (quick first step only: it
   drops dimensions) and filing-level XBRL (carries the restatement-axis roles `as_previously_reported` / `adjustment` /
   `as_restated`). Facts come from EdgarTools (`xbrl_edgartools.py`, ADR-003); `xbrl_instance.py` holds the
   `RawFact` shape and reads `dei:EntityRegistrantName`. `CONCEPT_CANDIDATES` is a hand-mapped list (known restriction). `html_tables.py` is a
   narrow fallback for correction tables and statement rows.
3. **E3 compare** (`compare_facts.py`): pure; see Always 5.
4. **E4 evidence** (`retrieve_evidence.py`) selects documents filed by the cutoff, splits them into blocks, scores them by
   keyword and keeps an evidence registry with IDs.
5. **Decision** (`investigate.decide`): deterministic; see Always 8.
6. **Chat model** (`chat_model.py`): the model behind the agent, with prices and token usage. Strategy A calls no
   model (SPEC-012 removed its E5 explanation step).
7. **Agent** (`backend/app/agent/`, strategy C, SPEC-002): `baseline` (the same `investigate.baseline` as strategy A) ->
   `route` by baseline status -> `plan` / `act` / `verify` loop over read-only tools -> `report` -> `final_gate`
   (citation check) -> `persist`. Budgets are checked before every call; a LangGraph `PostgresSaver` checkpoints each
   run by `run_id`. `no_correction_found` and `not_comparable` take the deterministic path with no model call.
8. **API** (`backend/app/api/`, SPEC-005): FastAPI routes over `services/`, which use the repository in `db/`
   (SQLAlchemy, Alembic; tables `investigations` and `run_events`). `api/` never imports the pipeline or the agent (a
   test checks it). A `POST` queues a run of a catalog case (`datasets/demo/catalog.json`) for the Celery worker
   (`worker/`, Redis broker), which runs `run_agent` live with a step callback: one `run_events` row per node, cancel
   between nodes. The browser follows the run over SSE (`Last-Event-ID`). Replays are recorded runs
   (`datasets/demo/runs/`) seeded as `is_replay` rows and read through the same routes. The visitor id lives in
   Starlette's signed session cookie; each worker process holds its engine and a pooled checkpointer
   (`WorkerResources`, SPEC-011). The report is typed at the boundary (`api/schemas.py`, SPEC-006); the schema is
   exported to `frontend/openapi.json`, and a test fails while it differs from the app's.
9. **UI** (`frontend/`, SPEC-006): React, Vite and TypeScript over the API, with types generated from
   `frontend/openapi.json`. It shows what the API returns and derives no status, number or cause label.
10. **Deployment** (SPEC-007): `compose.prod.yml` runs nginx with the built UI (`frontend/Dockerfile`,
    `frontend/nginx.conf`), the API, one worker, a one-shot `migrate` (Alembic, then `regops demo seed`), PostgreSQL
    and Redis on one server behind Cloudflare. The backend image (`backend/Dockerfile`) mirrors the repository
    layout under `REGOPS_ROOT`; the SEC cache and the worker output are volumes.

## Data and Leakage Separation

- `benchmarks/dev/cases.json` and `benchmarks/eval*/cases_eval*.json` hold **public inputs only**.
- `benchmarks/dev/golden/expected.json` is read **only** by `backend/app/pipeline/evaluate.py`.
- `datasets/demo/catalog.json` holds public inputs copied verbatim from the cases files; `datasets/demo/runs/` holds
  recorded system output of seen cases. Neither holds golden answers.
- Per-case output goes to `benchmarks/dev/results/cases/<case_id>.<mode>.json`; `evaluate.py` aggregates into
  `benchmarks/dev/results/*.json(l)`.
- `P01_FILED` is a documented variant of P01: the spec's `as_of` (2025-04-04) falls before the correction's filing date
  (2025-04-07).
- `N01_TRAP` mismatches periods on purpose and must come out `not_comparable`.
- `benchmarks/eval4/` is the A/B/C eval of SPEC-004: public cases in `cases_eval4.json`, golden answers in
  `golden.json` (read only by `regops evaluate --score`), one `results/<label>/` and `logs/<label>/` per run, scores
  in `score/`, `summary.json` and the generated `RESULTS.md`. Until every run is scored, nothing under its `results/`
  or `logs/` is opened. The pool indexes it lists as the reserve in `selection.json` stay unused for the next fresh
  eval.
- `benchmarks/eval1/`, `eval2/`, `eval3/` are frozen records of past unseen evals, moved out of the spike by SPEC-013.
  Paths quoted inside `docs/spikes/SPIKE-001-FINDINGS.md`, the eval folders and ADR-001 are relative to
  `spikes/001-sec-edgar/` as it was before the move (see the map under Architecture). The previous headline is eval3: 25 unseen cases,
  0 wrong answers, 18 of 25 correct (see `docs/errata/ERRATUM-001-EVAL3-COUNTS.md`).
- The honest headline is eval4 (SPEC-004, `benchmarks/eval4/RESULTS.md`): 38 unseen cases, 0 wrong answers in every
  strategy and run; A 20 of 38 correct (12 of 19 expected corrections, all exact), C 21 of 38 in each of 3 runs (one
  case more, E65). One case is not a statistical claim; eval4 is now a seen set.

## Known Accepted Risk

SPAC mergers and renames under one CIK can make a predecessor's filing look like the new company's. SPEC-001 adds a
guard for business combinations after the period (Item 5.06, SPAC former names); a predecessor without either signal
is still undetected. Renames stay blocked by the name check (safe misses).

## Harness Layout

- `.ai/skills/<name>/SKILL.md` is the source of truth for skills; `.claude/skills/<name>` are committed relative
  symlinks to it. Add both when creating a skill.
- `.ai/specs/PRODUCT.md` is the master product spec; `.ai/specs/implementation/SPEC-NNN-<SLUG>.md` for implementation
  specs (numbers reserved in `PRODUCT.md` §9); `.ai/specs/spikes/SPIKE-NNN-<SLUG>.md` for spikes; `.ai/specs/implemented/` holds Done ones (moved with `git mv`).
- `docs/adr/ADR-NNN-<SLUG>.md` for accepted architecture decisions (why, alternatives, review triggers); never edit an
  accepted ADR, supersede it with a new one.
- `.ai/lessons.md` for learned rules.
