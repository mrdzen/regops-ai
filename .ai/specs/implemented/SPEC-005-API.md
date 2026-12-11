# SPEC-005: API

Status: Done
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §3.1, §5, §6, §7

## TLDR

A small HTTP API over the existing pipeline: start an investigation, follow its events, read its report, read saved
replays and the eval4 benchmark. It adds no decision logic and changes no answer: every status and number still comes
from `investigate.decide` through `run_agent`. The code also moves from `src/` to `backend/app/`. Expected effect on eval outcomes: none; the offline
replay of every seen case set must stay identical.

All Open Questions (Q1–Q11) were resolved one at a time with the product owner on 2026-12-11; see Decisions.

## Decisions

- The API is also portfolio evidence of backend engineering: keep the conventional framework-grade parts (ORM and
  migrations, a queue with a separate worker, validation, rate limits, idempotency, events, layers) and cut only what
  shows nothing — user (2026-12-11).
- Q1 (scope): SPEC-005 holds the API, the queue and worker, events, limits and the move to `backend/`. Deferred
  until a concrete need: free input of ticker and period with the refresh policy for mutable SEC data, the
  cross-process SEC rate limiter (only the one worker calls SEC), a second status vocabulary — user (2026-12-11);
  Q5 and Q8 still confirm the last two items one by one.
- Q3: the code moves to the layout of the official FastAPI full-stack template, `backend/` beside a later
  `frontend/`, as a pure move accepted only on an identical offline replay of every seen case set; the CLI stays as
  thin commands over the same services — user (2026-12-11), after a survey of the FastAPI template, PyPA, uv, Netflix
  Dispatch and Cosmic Python layouts.
- Layout details: the package is `backend/app/` (`pipeline/` for today's modules, `agent/`, `api/`, `db/`,
  `alembic/`, `worker.py`, `cli.py`, `config.py`) with `backend/tests/`; `pyproject.toml` and `uv.lock` live in
  `backend/` with no uv workspace (one Python package); `cases.json`, `fixtures/`, `golden/`, `results/`,
  `benchmarks/`, `spikes/` and `docs/` stay at the repo root, and the code takes the repo root from one place
  (`app/config.py`, overridable by an environment variable); the CLI becomes one `regops` command with subcommands
  declared in `pyproject.toml` — user (2026-12-11).
- Q2 (queue): Celery with Redis as the broker and one worker process at concurrency 1 — user (2026-12-11), chosen
  over a hand-rolled PostgreSQL run table (my recommendation) and Procrastinate for being the most recognisable
  Python stack and the closest to Laravel with Redis. Consequences to design: `acks_late` with
  `reject_on_worker_lost` and a short Redis `visibility_timeout` so a crashed run is redelivered and resumes from its
  checkpoint; the `investigations` row stays the source of truth for status, idempotency and cancel (a flag checked
  between graph nodes, not `revoke(terminate=True)`); Redis in Docker Compose and CI; a status note in `PRODUCT.md`
  §6 ("Redis is not needed for the MVP"); new dependencies `celery` and `redis`.
- Q4 (database): SQLAlchemy 2.0 typed models (`Mapped[...]`) with synchronous sessions on `psycopg` 3, Alembic
  migrations applied in tests, a thin repository layer, and two tables: `investigations` and `run_events`. No tables
  for companies, filings, facts or evidence (they stay in the file cache and the JSON report; the data layer is
  frozen). The LangGraph checkpoint tables are created by an Alembic revision that calls `saver.setup()`
  (the library versions their schema) and are excluded from autogenerate and `alembic check`. New
  dependencies `sqlalchemy` and `alembic` — user (2026-12-11).
- Q5 (live input): a live run takes only a case from the prepared catalog (`POST /investigations {"case_id": ...}`);
  point-in-time is shown by catalog pairs with different `as_of` (as `P01` / `P01_FILED`). Structured input for
  allowed companies is expected later, so the `investigations` row stores the resolved inputs (CIK, concept, period,
  `as_of`), not only the case id, and the request schema can gain a second shape without a data migration. That
  extension needs the refresh policy for mutable SEC data and its own spec — user (2026-12-11).
- Q6 (sessions): a signed cookie with a random visitor id, no server-side session store. The id is stored on the
  `investigations` row and used for `GET /investigations` (the visitor's own runs, for the History screen) and for
  per-visitor limits. Reading a run by its UUID needs no ownership check, so a report link can be shared; the
  ownership check of `PRODUCT.md` §6 waits for free input (status note needed). SPEC-006 must decide whether the UI
  shows a cookie notice and show it if needed — user (2026-12-11).
- Q7 (limits): only two limits. A rate limit on `POST /investigations` per visitor and per IP (defaults 5 and 20
  an hour, settings), counted in Redis by a small FastAPI dependency, no rate-limit library; and an
  `Idempotency-Key` header backed by a unique index, so a repeated `POST` returns the first run. No global daily
  spend cap and no queue-length limit: the demo is public for a week or two and simplicity wins; total spend is
  capped outside the code by the usage limit on the OpenAI key. This departs from `PRODUCT.md` §7 (status note
  needed) — user (2026-12-11).
- Q8 (statuses): one vocabulary. The API returns the six result statuses of AGENTS.md Always 11 and the cause
  labels `quoted` / `cited_unverified` / `unknown`, and a separate execution status (`queued`, `running`,
  `completed`, `failed`, `cancelled`). No `partial` outcome: a run stopped by its budget reports
  `insufficient_evidence` with a `stop_reason`. A technical failure is `failed`, never a negative finding.
  Human-readable labels are SPEC-006. The outcome list of `PRODUCT.md` §5 gets a status note — user (2026-12-11).
- `PRODUCT.md` is a sketch, not a strict requirements document: the product owner decides each departure here, and
  the departures are written into it as one batch of status notes when this spec is Ready — user (2026-12-11).
- Q9 (events and cancel): one `run_events` row per finished graph node (node name, short summary, budget
  counters), numbered from the checkpoint step with a unique index on (run, number) so a resumed run writes no
  duplicate. `run_agent` gains an optional per-step callback and runs the same graph through LangGraph's stream; the
  CLI passes none. `GET .../events` is SSE: it sends the stored events, then polls the table about twice a second
  while the run is live, resumes after `Last-Event-ID`, and closes after a final event; no Redis pub/sub and no
  token-level streaming. Cancel sets a flag on the run that the worker checks between nodes (a queued run is
  cancelled when claimed); no `revoke(terminate=True)` — user (2026-12-11).
- Q10 (catalog, replays, benchmarks): the catalog is a committed file (`datasets/demo/catalog.json`: id, title,
  description, public inputs; no golden data) served by `GET /demo-cases` and used to validate `POST`. A visitor's
  run of a catalog case is a real live run (SEC, model, events). A replay is a real run exported once through the
  finished API (`regops demo export`, committed under `datasets/demo/runs/`) and loaded idempotently into the same
  tables with a replay flag (`regops demo seed`), so reports and events are read by the same code as live runs.
  Recording the replays is a live model run and is asked for separately (AGENTS.md Ask First). The catalog holds six
  or seven seen cases covering every outcome; the exact list is proposed in Phase 7.1 for approval.
  `GET /benchmarks` returns `benchmarks/eval4/summary.json` — user (2026-12-11).
- Free input is a later spec, in two steps: allowed companies with a free metric, period and `as_of`, then any
  ticker. It needs a second request shape, ticker-to-CIK lookup, a refresh rule for cached SEC submissions (a stale
  cache can give a false `no_correction_found`), a clear unsupported-input answer, the daily spend cap back, and a
  fresh unseen eval for each step — user (2026-12-11).
- Q11 (dependencies): add `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `celery`, `redis` and `pydantic-settings`
  (typed settings in one class); add a build section with the `regops` command and rename the project from
  `sec-edgar-spike` to `regops`; add a Redis service to `docker-compose.yml` and CI, where the queue and rate-limit
  tests fail without it rather than skip. Not added: `slowapi`, `itsdangerous` (stdlib `hmac`), `typer` / `click`
  (stdlib `argparse`), `sse-starlette`, `flower`, an async database driver — user (2026-12-11).
- Package audit (read-only, 2026-12-11): little of `src/` duplicates a package. Taken into this spec: (1) one
  `Settings` class instead of 11 `os.getenv`, 3 `load_dotenv` and 4 `ROOT` copies; (2) shared parent parsers and one
  batch loop for the `regops` subcommands; (3) `pydantic.TypeAdapter(Case)` as the single case validator; (4) events
  from LangGraph's stream with checkpoint step numbers instead of a hand-written callback; (5) a Pydantic response
  model for the report at the API boundary only. Items 1–3 touch frozen data-layer modules at their environment and
  argument edges and form their own phase after the pure move — user (2026-12-11). Left alone on purpose: `SecClient`
  retries and throttle (every attempt is budgeted and logged), the token estimate and budgets (changing them moves
  where a run stops), the agent tool schemas, `xbrl_instance.py` (ADR-001 fallback), JSON writers of result files.
- The API runs the agent graph (`src.agent.graph.run_agent`), which already takes the deterministic path with no model
  call for `no_correction_found` and `not_comparable` — `src/agent/graph.py`.
- PostgreSQL checkpoints and resume by `run_id` exist and are tested — SPEC-002, `tests/test_agent_graph.py`.
- The raw cache is already written atomically (`write_atomic`, `os.replace`) — `src/sec_client.py:39`.
- Run events were deferred to this spec — `PRODUCT.md` §4 status note (SPEC-002).
- Hosting, HTTPS, deploy and the SEC connectivity check from the hosting IP are SPEC-007, not this spec —
  `PRODUCT.md` §9.

## Problem

The pipeline and the agent can be run only from the command line. The UI (SPEC-006) needs to start a run, watch it,
read its report and open saved runs over HTTP. Nothing fails in the answers today, so no E-number is cited: this spec
must not move any.

## Approach

### Layout (Phase 1, a pure move)

```text
backend/
  pyproject.toml  uv.lock  alembic.ini
  app/
    config.py        # Settings (pydantic-settings) and the repo root, the only place that computes it
    cli.py           # `regops investigate | evaluate | agent | serve | worker | demo export | demo seed`
    pipeline/        # today's src/*.py, unchanged: investigate, compare_facts, sec_client, evaluate, ...
    agent/           # today's src/agent/, unchanged except `on_step` (Phase 5)
    db/              # models.py, session.py, repository.py
    alembic/         # env.py, versions/
    api/             # main.py, deps.py, schemas.py, routes/{investigations,demo,benchmarks,health}.py
    services/        # investigations.py (create, read, cancel), demo.py (catalog, export, seed)
    worker/          # celery_app.py, tasks.py
  tests/
datasets/demo/catalog.json  datasets/demo/runs/<case_id>.json
cases.json  fixtures/  golden/  results/  benchmarks/  spikes/  docs/  docker-compose.yml   # unchanged places
```

Every `from src.x` becomes `from app.pipeline.x` (`src.agent` becomes `app.agent`); each `python -m src....` in
`AGENTS.md`, `README.md`, the skills and the active docs becomes the matching `regops` subcommand, run from
`backend/`. The frozen records (`spikes/001-sec-edgar/`, ADR-001, Done specs) keep their old paths as history. The
three `main()` functions keep their arguments; `cli.py` only dispatches to them. CI runs with
`working-directory: backend`.

### Settings, CLI and case validation (Phase 2)

`Settings(BaseSettings)` in `app/config.py` holds the repo root and every environment variable. Rules that keep
behaviour unchanged: it is constructed at call time, never as an import-time singleton (tests change the environment
between calls); `env_ignore_empty=True`, because `.env.example` leaves the price variables empty; the OpenAI key is
passed to `ChatOpenAI` explicitly, because pydantic-settings does not export `.env` into `os.environ` as
`load_dotenv` did; `SEC_REQUESTS_PER_SECOND` keeps the silent `min(value, 2)` clamp instead of a validation error.
`python-dotenv` stops being a direct dependency if nothing else imports it. The `regops` subcommands share parent
parsers (cases file, case ids, mode, output directories), one case-id helper and one per-case error loop.
`TypeAdapter(Case)` validates a case for the CLI, the catalog and `POST /investigations`; values stay strings, so
the `stored["case"] != case` resume check is unaffected, and an unknown case raises a normal exception that the CLI
turns into its exit code.

### Data model (Phase 3)

`investigations`: `id` (UUID, also the agent `run_id` and checkpoint thread id), `visitor_id`, `idempotency_key`
(unique with `visitor_id`, nullable), `case_id`, `inputs` (JSONB: the resolved public case), `is_replay`,
`execution_status` (`queued` / `running` / `completed` / `failed` / `cancelled`), `cancel_requested`, `attempts`,
`error` (text, technical only), `report` (JSONB, the agent report as written today; money stays as strings),
`result_status`, `cost_usd` (`Numeric`), `model_label`, `created_at`, `started_at`, `finished_at`.

`run_events`: `investigation_id`, `seq` (unique together), `node`, `summary` (JSONB), `counters` (JSONB),
`created_at`.

### HTTP (Phases 4 and 6)

| Method | Path | Behaviour |
|---|---|---|
| GET | `/health` | process, database and Redis reachable |
| GET | `/api/v1/demo-cases` | the catalog, each case with its replay run id |
| POST | `/api/v1/investigations` | body `{"case_id"}`; validates against the catalog, applies the rate limit and the idempotency key, inserts a `queued` row, enqueues the task, answers 202 with the run; a repeated key answers 200 with the first run, the same key for another case 422 |
| GET | `/api/v1/investigations` | the visitor's own runs, newest first |
| GET | `/api/v1/investigations/{id}` | execution status, result status, counters, timestamps |
| GET | `/api/v1/investigations/{id}/report` | the report; 409 while the run is not `completed` |
| GET | `/api/v1/investigations/{id}/events` | SSE, resumes after `Last-Event-ID` |
| POST | `/api/v1/investigations/{id}/cancel` | sets the cancel flag; a replay answers 409 |
| GET | `/api/v1/benchmarks` | `benchmarks/eval4/summary.json` |

Routes are thin: they validate with Pydantic schemas and call a service; services use the repository; nothing in
`api/` imports `app.pipeline`. Errors use one JSON shape (`{"error": {"code", "message"}}`), unexpected 500s
included; service failures are exceptions mapped to status codes in one table (`api/errors.py`). The report is
returned through one Pydantic response model validated at the boundary (`model_validate(report)`); `build_report`
and the result files are not changed.

### Worker (Phase 5)

One Celery task, `run_investigation(investigation_id)`, with `acks_late=True`, `reject_on_worker_lost=True`, worker
concurrency 1 and a Redis `visibility_timeout` a little above the run's wall-clock budget. The task marks the row
`running`, increases `attempts` (more than 3 gives `failed`), builds the same `Runtime` as `regops agent --mode live
--model live` with a `PostgresSaver`, and calls `run_agent(case, rt, run_id=<id>, on_step=...)`. A redelivered task
therefore resumes from the checkpoint; a finished run returns its stored report. On return it stores the report,
`result_status` and cost and sets `completed`; an exception gives `failed` with the error text and no result status.
The worker writes SEC fetch logs and report files under a gitignored directory, never under the tracked `results/`.

`run_agent` gains an optional `on_step` argument. Without it the graph runs through `invoke` as today (the CLI).
With it the graph runs through `app.stream(..., stream_mode=["updates", "checkpoints"])` and `on_step` receives the
checkpoint step number, the node name and the node's update; returning `False` stops the iteration between nodes.
The worker's `on_step` writes the event (`seq` is the checkpoint step; a duplicate is ignored) and returns `False`
when `cancel_requested` is set; the task then sets `cancelled`. No node checks the flag itself. Event summaries are
built from an allowlist of state fields per node (status, tool names and arguments, evidence ids, counters, stop
reason); model message text is never copied. The exact stream payload shape is verified against the installed
LangGraph version in Phase 5.1 before the writer is built.

### Demo data (Phase 7)

`regops demo export <run_id>` writes one run and its events to `datasets/demo/runs/<case_id>.json`;
`regops demo seed` upserts those files as `is_replay` rows with fixed ids. Recording is one approved live run per
catalog case.

**Rejected alternatives:** a hand-rolled PostgreSQL queue and Procrastinate (Q2); plain `psycopg` without an ORM
(Q4); replays served from files by separate handlers (Q10); Redis pub/sub for events (Q9); a `src/regops/` layout
(Q3).

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| 3. Money is `Decimal` | The report is stored and returned as the agent wrote it (decimal strings); `cost_usd` is `Numeric` / `Decimal`; no float in schemas |
| 4. All SEC HTTP through `SecClient` | Only the worker reaches SEC, through the unchanged agent and `SecClient`; `api/` cannot import the pipeline (a test checks the imports) |
| 8. Deterministic decision | No code in `api/`, `services/`, `worker/` or `db/` computes or edits a status or a number; `result_status` is copied from the report |
| 9. The model only explains | Same graph and gates; the step callback reads state and cannot write it |
| 10. `as_of` inclusive | Inputs come only from the catalog and reach `run_agent` unchanged |
| 11. Status set | One vocabulary (Q8); execution status is a separate field; a technical failure never produces a result status |
| Golden separation | The catalog and exports hold public inputs and system output only; `evaluate.py` stays the only reader of golden files, at its new path |

## Eval Predictions

| Case | Today | Expected after | Why |
|---|---|---|---|
| All 95 seen cases (`cases.json`, eval2, eval3, eval4), strategy A offline replay | current statuses, values, evidence | identical (must not move) | Phase 1 is a pure move; later phases add code around the pipeline |
| Agent offline replay with the fake model on the same sets | current reports | identical except timestamps and durations | `on_step=None` keeps `invoke`; with a callback the same nodes run in the same order |

No fresh eval is run for this spec: it changes no answer.

## Phases

### Phase 1: Move to `backend/app/` and the `regops` command
- 1.1 Record the replay of all 95 seen cases on `main` into scratch (`--results-dir` and `--out` outside the repo).
- 1.2 `git mv` the code and tests; rewrite imports; `app/config.py` with the single repo root; `cli.py`;
  `pyproject.toml` (name `regops`, build section, script) and `uv.lock` in `backend/`; ruff and mypy paths; CI
  `working-directory`. `cli.py` only dispatches to the three unchanged `main()` functions; no logic is edited.
- 1.3 Update `AGENTS.md`, `README.md`, the skills, `tests/test_harness.py` and active docs to the new paths and
  commands.
- Tests: the whole suite green with the same test count and no new skips; the replay of 1.1 repeated on the branch is
  identical in `report` and `comparisons` for every case; `regops investigate --help` and the other subcommands run.
  Negative: a test that no module under `app/` computes the repo root except `config.py`.

### Phase 2: Settings, shared CLI parsers, case validation
- 2.1 Add `pydantic-settings`; `Settings` replaces every `os.getenv`, `load_dotenv` and repo-root computation.
- 2.2 Shared parent parsers, one case-id helper and one per-case error loop for the subcommands.
- 2.3 `TypeAdapter(Case)` as the single case validator.
- Tests: the existing environment tests pass unchanged in meaning (`test_audit_fixes`, `test_agent_run`,
  `test_llm_step`: call-time reads); empty price variables parse as unknown prices; a rate above 2 is clamped, not
  refused; every public case file validates with no key dropped; negatives: a case with a bad date and an unknown
  case id give a clear error and a non-zero exit. The replay of 1.1 is identical again.

### Phase 3: Models and migrations
- 3.1 Add `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `celery`, `redis`; extend `Settings` (database, Redis,
  cookie secret, rate limits, worker directories); Redis service in `docker-compose.yml` and CI.
- 3.2 SQLAlchemy models, session factory, repository; the first Alembic migration; Alembic ignores the LangGraph
  checkpoint tables.
- Tests (PostgreSQL): migration up and down; repository create / get / list by visitor; the unique idempotency key
  (negative: a second insert with the same visitor and key returns the first row); `alembic check` reports no drift
  between models and migrations.

### Phase 4: API without the worker
- 4.1 App factory, error shape, visitor cookie dependency (HMAC-signed), rate-limit dependency on Redis.
- 4.2 `health`, `demo-cases`, `POST` / `GET` investigations (enqueue behind an interface, faked in these tests),
  `report`, `benchmarks`.
- Tests (TestClient, PostgreSQL, Redis): each route's success shape; negatives: unknown `case_id` 422, tampered
  cookie gets a new visitor, sixth `POST` in the window 429, repeated `Idempotency-Key` returns the same run and
  enqueues once, report of a `queued` run 409, unknown id 404; `api/` does not import `app.pipeline`.

### Phase 5: Worker and events
- 5.1 Check the stream payload of the installed LangGraph; `on_step` in `run_agent`. Tests: with a recording callback the report equals the `invoke` report on the
  existing fake-model scenarios, and the callback sees every node once in order; with `None` nothing changes.
- 5.2 Celery app and `run_investigation`; event writer; cancel check; attempt limit.
- Tests: the task function called directly with a fake model and an injected baseline (as the agent tests do) ends
  `completed` with the report stored and one event per node; a baseline that raises ends `failed` with no result
  status; a resumed run (existing recovery scenario) writes no duplicate event; `cancel_requested` before and during
  a run ends `cancelled`; the fourth attempt ends `failed`; event summaries contain no model message text. One test
  runs a real Celery worker against Redis end to end.

### Phase 6: SSE and cancel endpoints
- Tests: a finished run streams all events then the final event and closes; `Last-Event-ID: n` starts at `n + 1`; a
  live run delivers an event written after the connection opened; cancel of a `queued` run, of a finished run (409)
  and of a replay (409).

### Phase 7: Catalog, export, seed
- 7.1 `catalog.json` with the approved case list; `demo export` and `demo seed`.
- 7.2 Record the replays (Ask First: live SEC and model for the listed cases, with a cost ceiling).
- Tests: seed twice gives the same rows; a seeded replay is read through the same routes; the catalog contains no
  key that exists only in golden files; `POST` for every catalog id is accepted.

### Phase 8: Close
- `AGENTS.md` (commands, router rows, architecture),
  `README.md`, the batch of `PRODUCT.md` status notes (shown to the product owner first), spec to `implemented/`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| The move changes a path or default and the pipeline silently reads other files | High | any | One repo root in `config.py`; identical replay of 95 cases before and after | CI has no fixtures: the replay is a local check, stated in the PR |
| A crashed or failed run is shown as a finding | High | false "no correction" | `failed` carries no result status and no report; test with a raising baseline | None known |
| A redelivered task runs the investigation twice | Medium | none (cost only) | The run id is the checkpoint thread id: finished nodes are not repeated; duplicate events are ignored | A node that crashed mid-way repeats its model call |
| Event summaries leak model text or prompt-injected document text as "system" output | Medium | none (trust) | Allowlisted fields per node; test | Tool arguments chosen by the model are shown as data |
| The streamed graph run differs from `invoke` | Medium | any | Report-equality test on existing scenarios; CLI keeps `invoke` | None known |
| A replay file is edited by hand | Medium | fabricated result | Exports come only from `demo export`; the file records run id, date and model | Not enforced by code |
| Unbounded spend without the daily cap | Low | none (cost) | Rate limits; the provider-side limit on the key (Q7) | Accepted by the product owner |

## Done Criteria

- From `backend/`: `uv run pytest -q` green with PostgreSQL and Redis (state skips), `ruff check`, `ruff format
  --check`, `mypy` clean.
- The offline replay of the 95 seen cases is identical to the recording of Phase 1.1.
- With `docker compose up`, `regops serve` and `regops worker`: a catalog case posted over HTTP runs live, its events
  arrive over SSE and resume after a dropped connection, its report is returned, a second case is cancelled, and a
  seeded replay opens with its events.
- `PRODUCT.md` carries the status notes for every departure decided here.

## Implementation Status

| Phase | State |
|---|---|
| 1 | Done 2026-12-11: replay of 107 seen cases (`cases.json`, eval, eval2, eval3, eval4) for strategy A and the fake-model agent identical before and after (214 outputs; only `started`, `run_id`, `duration_s` differ); 798 tests passed, no skips (fixtures present) |
| 2 | Done 2026-12-11: replay of the same 107 cases through `regops` identical to the Phase 1 recording; 819 tests passed, no skips |
| 3 | Done 2026-12-11: models, first migration, repository; 11 PostgreSQL tests (migration up/down, `alembic check`, checkpoint tables untouched, idempotency, ordering, status check, cascade); 830 tests passed, no skips |
| 4 | Done 2026-12-11: app factory, error shape, visitor cookie, Redis rate limit, idempotency, routes (health, demo cases, investigations, report, benchmarks), `regops serve`; 17 API tests on PostgreSQL and Redis |
| 5 | Done 2026-12-11: `run_agent(on_step=...)` over `stream`, `services/runs.py` (claim, events, cancel, attempts), Celery app and task, `regops worker`; 5 stream tests, 11 worker tests including a real Celery worker on Redis |
| 6 | Done 2026-12-11: `GET /{id}/events` (SSE, `Last-Event-ID`, polling, `end` event) and `POST /{id}/cancel`; 7 tests |
| 7 | Done 2026-12-11: catalog of 6 cases, `regops demo export` / `seed`, 6 replays recorded live (total 0.0947 USD) |
| 8 | Done 2026-12-11: AGENTS.md, README, `PRODUCT.md` v1.7 status notes (approved by the product owner), spec moved to `implemented/` |

## Changelog

### 2026-12-11
- Skeleton with Open Questions
- Q1–Q11 resolved with the product owner; Open Questions block removed
- Design written; package audit taken in (settings, CLI parsers, case validation as Phase 2; stream-based events)

### 2026-12-11 (Phase 1)
- Code moved to `backend/app/` (`pipeline/`, `agent/`), tests and scripts to `backend/`, `pyproject.toml` and
  `uv.lock` to `backend/` (project `regops`, `uv_build` backend, `regops` script; lockfile changed only in the project
  entry). `app/config.py` is the only place computing the repo root; `app/cli.py` dispatches to the three unchanged
  `main()` functions. CI runs in `backend/`. AGENTS.md, README, lessons, skills and spec rules use the new paths and
  commands; frozen records keep the old ones. `spikes/001-sec-edgar/eval2/doc_tool.py` still imports `src` (frozen
  file): it runs from a pre-SPEC-005 checkout until ported, which the fresh-eval skill now says to ask about.

### 2026-12-11 (Phase 2)
- `Settings` (pydantic-settings) in `app/config.py` replaces every `os.getenv` and `load_dotenv`; `.env` is read by
  the settings, not exported, so the OpenAI key is passed to `ChatOpenAI` explicitly; tests read only the
  environment (`config.ENV_FILE = None`). `python-dotenv` moved to the dev group (tests load `.env` once). Two edge
  cases now count an empty value as unset: an empty `XBRL_BACKEND` gives `edgartools` (it gave the lxml parser) and
  an empty `SEC_REQUESTS_PER_SECOND` gives 2 (it crashed). `SecClient` reads `EDGAR_IDENTITY` at call time as before.
- `app/pipeline/batch.py`: shared case options, `case_ids` (an unknown id or no selection is a usage error, exit 2)
  and `run_cases`; `regops investigate --case` may now repeat. A live agent batch without model settings fails
  before the first case instead of at it.
- `CASE = TypeAdapter(Case)` with ISO dates and unknown keys refused replaces the hand-written date checks; every
  public case file validates unchanged. `load_case` raises `UnknownCase` (a `LookupError`) instead of `SystemExit`.

### 2026-12-11 (Phase 3)
- Added `fastapi`, `uvicorn`, `sqlalchemy` (2.1), `alembic`, `celery`, `redis`. `app/db/`: typed models with
  server-side defaults and a status check constraint, `clock_timestamp()` timestamps (rows of one transaction keep
  their order), `sqlalchemy_url` (psycopg 3 driver), `InvestigationRepository.create` idempotent through
  `INSERT ... ON CONFLICT DO NOTHING` on (`visitor_id`, `idempotency_key`). Alembic in `backend/alembic.ini` and
  `app/alembic/`; `include_name` keeps the LangGraph checkpoint tables out. Tests migrate a scratch database created
  per session. Redis in Docker Compose, CI and `.env.example` (`REDIS_URL`); `Settings` gains `redis_url`. The cookie
  secret, limits and worker directories are added with the code that uses them (Phases 4 and 5).

### 2026-12-11 (Phase 4)
- `app/api/`: `create_app` (refuses to start without `COOKIE_SECRET`, `DATABASE_URL`, `REDIS_URL` or a loadable
  catalog), one error shape, routes over `app/services/` (`catalog.py`, `investigations.py`). The visitor cookie is
  set by a middleware so error responses carry it too (found by the queue-failure test: a dependency-set cookie was
  lost on a 503, leaving the failed run under an id the browser never got). Rate limit: fixed one-hour windows in
  Redis per visitor and per address. `POST` commits the row before enqueueing; a queue failure answers 503 and marks
  the run `failed`. A repeated `Idempotency-Key` answers 200 with the first run. The `Report` response model
  (`extra="forbid"`) is checked against reports produced by the agent graph. The catalog file itself is Phase 7;
  until then `regops serve` needs a catalog file to start.

### 2026-12-11 (Phase 5)
- 5.1 checked on LangGraph 1.3.1: with `stream_mode=["updates", "checkpoints"]` each node's update arrives as
  `("updates", {node: update})` followed by `("checkpoints", {..., "metadata": {"step": n}})`; the first node (`baseline`)
  is step 1, and steps continue across a resume. `run_agent` pairs the two and calls `on_step(step, node, update)`;
  `on_step` needs a checkpointer (event numbers are checkpoint steps). Returning `False` raises `RunCancelled`
  between nodes. The CLI path (`on_step=None`) still calls `invoke`; offline replay of all 107 seen cases (strategy
  A and the scripted agent) is unchanged.
- 5.2 The execution lives in `app/services/runs.py` (`execute`, `summarize`) so it is tested without a broker;
  `app/worker/tasks.py` only wires the live runtime (`live_run`, output under `WORKER_DATA_DIR`, default `var/`,
  gitignored) and the Celery task. The API enqueues by task name (`app/worker/celery_app.py`) and imports no agent
  code. The claim takes a row lock; a redelivered finished run is left alone; the attempt limit counts deliveries
  (`WORKER_MAX_ATTEMPTS`, default 3, so the fourth delivery fails without running). `WORKER_VISIBILITY_TIMEOUT_S`
  defaults to 300 s, above the agent's 120 s time budget plus the baseline's SEC fetches.
- Celery ships no type information: `from celery import Celery  # type: ignore[import-untyped]` in one place.
  Adding the `celery-types` stubs is a dependency change left to the product owner.
- The worker tests do not use the `no_network` guard (it would block PostgreSQL and Redis); SEC is never reached
  because the agent runs on the synthetic documents of `tests/test_agent_graph.py`.

### 2026-12-11 (Phase 6)
- `GET /api/v1/investigations/{id}/events`: a `retry` hint, then `step` events (SSE id = `seq`, data = `RunEventOut`)
  and one `end` event carrying the run once it is finished. Each poll reads the run before its events, so a run seen
  finished has all its events in that read. Settings `SSE_POLL_INTERVAL_S` (0.5), `SSE_MAX_DURATION_S` (600; the
  browser reconnects and resumes) and `SSE_KEEPALIVE_S` (15, a comment line). The generator is synchronous and runs
  in Starlette's thread pool with one short session per poll, so a slow client holds no database connection.
- `POST /api/v1/investigations/{id}/cancel` (202): a queued run becomes `cancelled` at once (the worker then skips
  it as finished); a running run gets `cancel_requested` and stops after its current node; 409 for a finished run
  or a replay; 404 for an unknown id. Cancel is not rate-limited (it adds no work).

### 2026-12-11 (Phase 7.1, code only)
- `app/services/demo.py` and `regops demo export <run_id>` / `regops demo seed`. An export holds the run (inputs,
  report, statuses, cost, timings; no visitor id or idempotency key) and its events. Seeding upserts under the
  recorded id with `is_replay = true` and visitor `replay`, replaces the events, and is idempotent. A replay reads
  through the same routes, is in no visitor's history, and cannot be cancelled.
- Waiting for the product owner: the case list of `datasets/demo/catalog.json` and the live recording run (Ask First:
  live SEC and model, with a cost ceiling).

### 2026-12-11 (Phase 7)
- The product owner approved the catalog (P01_FILED, P01_PRE, P02, E65, N01, N01_TRAP; inputs copied verbatim from
  `cases.json` and `benchmarks/eval4/cases_eval4.json`, checked by a test) and a recording run with a 2 USD ceiling.
  Each run's own limit is 0.20 USD and its counters survive a redelivery, so the worst case was 1.20 USD.
- Recorded through the real path: `regops serve` + `regops worker`, six `POST`s, the events followed over SSE. All
  six completed on the first attempt: P01_FILED, P02 and E65 `confirmed_correction` (E65 flipped by the agent from
  `insufficient_evidence`, cause `quoted`), P01_PRE `insufficient_evidence`, N01 `no_correction_found`, N01_TRAP
  `not_comparable`, the same statuses as the offline replays. Model cost 0.0947 USD in total; N01 and N01_TRAP made
  no model call.
- Found on the first (free) N01 run, before the recording: event counters carried the agent's internal
  `started_at` clock reading; the worker now drops it. The N01 replay was recorded after the fix.
- Exports are in `datasets/demo/runs/<case_id>.json`, linked from the catalog by `replay_run_id`; a test checks each
  link, inputs and event order.

### 2026-12-11 (Phase 8, Done)
- The product owner approved the `PRODUCT.md` status notes (v1.7, §5, §6, §7) and the Done status.
- Open after this spec: porting `spikes/001-sec-edgar/eval2/doc_tool.py` to the new paths before the next fresh eval;
  `celery-types` stubs instead of the one `type: ignore[import-untyped]`; the UI (SPEC-006, including the cookie
  notice decision).

### 2026-12-11 (after Done)
- `spikes/001-sec-edgar/eval2/doc_tool.py` ported to `app.pipeline` (product-owner approval); it runs from the root
  with `uv run --project backend python ...`. A test in `tests/test_layout.py` loads it against the current code.
- `celery-types` 0.26.0 added as a dev dependency (product-owner approval); the `type: ignore[import-untyped]` on the
  Celery import is gone, so `app/` has no `type: ignore` left for Celery.

### 2026-12-11 (review after Done)
- Review gate (invariants) and a four-angle cleanup review (reuse, simplification, efficiency, altitude), at the
  product owner's request. No invariant finding: no status or number is computed outside the pipeline, SEC is
  reached only through `SecClient`, money stays `Decimal`, the catalog holds public inputs only.
- Fixed:
  - The SSE endpoint held the request's database session (one pooled connection) and a thread-pool thread for the
    whole stream; it is now an async generator on FastAPI's `EventSourceResponse`, with a short session per poll in
    the thread pool that reads only the status and new events. FastAPI sends the keep-alive (`SSE_KEEPALIVE_S`
    removed).
  - The rate limit is charged inside `start`, after the idempotency lookup and the catalog check, so a retry with
    the same key and a refused request are not counted; both windows in one Redis pipeline.
  - The visitor cookie is a pure ASGI middleware (no wrapping of the streamed body).
  - All table access goes through `InvestigationRepository` (claim, events, cancel flag, replay upsert); the cancel
    policy lives in the service; `Investigation.finish()` is the one transition to a final status;
    `ExecutionStatus` is one `Literal` used by the model, the check constraint and the API schema.
  - Run events: `OnStep` takes a `Step` (seq, node, update, counters); counters come from the checkpoint state
    through `budget.public_counters` (the same view the report uses), so a resumed run's events carry full counters
    and an internal counter cannot leak; `summarize` moved to `app/agent/events.py`, next to the nodes.
  - Demo export and seed use one Pydantic model (`RunExport`), which also validates seed files.
  - Status reads defer the report and inputs columns; error bodies are documented in OpenAPI; dead code removed.
- Left as is: a `PostgresSaver` per run in the worker (one connection per run of minutes); one statement per event
  write; the reverse-proxy client address for the IP limit is a SPEC-007 setting (uvicorn forwarded headers).

### 2026-12-11 (FastAPI review)
- A review of the API as FastAPI code. Fixed:
  - An unexpected exception answered Starlette's plain-text 500; it now gets the error shape, without details (the
    server still logs the traceback).
  - The Redis client had no timeouts and the database connection no connect timeout, so an unreachable Redis or
    database hung requests and `/health`. Redis calls now time out after 2 s; `sqlalchemy_url` adds
    `connect_timeout=5` unless `DATABASE_URL` sets one.
  - An `Idempotency-Key` reused for another case returned the first run silently; it is now 422
    `idempotency_key_reused` (as in the IETF Idempotency-Key draft).
  - `InvestigationService` (a class built per request on the request's session, injected with `Depends`) and
    `RunFeed` (the stream's short-session reads) replace the module functions; service failures are `ServiceError`
    subclasses (`RunNotFound`, `UnknownCatalogCase`, `IdempotencyKeyReused`, `NotCancellable`, `ReportNotReady`,
    `QueueUnavailable`) mapped to status codes in `api/errors.py`, so routes have no `try`/`except` and no 404
    checks. Cancel moved to the investigations router.
  - Resources are lifespan state (`request.state.resources`) instead of `app.state`; the catalog loads before the
    engine and Redis are created.
  - OpenAPI: router tags, operation ids `<tag>-<function>` (`investigations-create`), error responses per route
    (our error shape for 422, not FastAPI's default), the 200 of a repeated `POST`, and a `Health` response model
    (503 when degraded).
  - New tests: the 500 shape, Redis timeouts, the connect timeout, the reused key, a degraded `/health`, the
    OpenAPI operations and error responses.

### 2026-12-11 (checkpoint tables in Alembic)
- `alembic upgrade head` is now the one step that prepares the database. Revision `c6d8cd65aa1e` runs
  `PostgresSaver.setup()` on Alembic's connection (in an autocommit block: the library creates indexes
  `CONCURRENTLY`); its downgrade drops the four checkpoint tables. The worker no longer calls `setup()` on every run.
  The CLI `regops agent` and the test checkpointer still call it, because they also run on a database that Alembic
  never migrated. `include_name` still keeps the checkpoint tables out of autogenerate and `alembic check`.
- Tests: the migration creates the checkpoint tables at the library's schema version (fails after a library upgrade
  that adds a step until a new revision calls `setup()` again); downgrade removes them; upgrading again or calling
  `setup()` changes nothing; a checkpointer writes and reads a checkpoint on the migrated tables.

### 2026-12-11 (SPEC-011)
- SPEC-011 replaces the CLI (`app/cli.py` -> `app/commands/`, Typer), the visitor cookie middleware (Starlette
  `SessionMiddleware`) and the worker's per-run checkpointer connection (`WorkerResources`, a pool), and adds one
  logging configuration (`app/logs.py`). Behaviour of the API and the worker is unchanged.
