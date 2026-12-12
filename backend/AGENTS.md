# Backend — Agent Guidelines

Use `backend/` for everything Python: the pipeline, the agent, the HTTP API, the worker, the database and the `regops`
command. The root `AGENTS.md` applies here too. Two packages have their own rules, read them before touching them:
`app/pipeline/AGENTS.md` (baseline A) and `app/agent/AGENTS.md` (strategy C). This file covers the rest: `app/api/`,
`app/services/`, `app/db/`, `app/worker/`, `app/commands/`, `app/config.py`, `app/logs.py`, `tests/`.

## Always

1. **MUST keep the dependency direction**: `commands` and `worker` → `services` → `db`; `api` → `services`; the
   pipeline and the agent import none of them. `app/api/` never imports `app.pipeline` or `app.agent`
   (`test_the_api_package_never_imports_the_pipeline`); the API reaches the worker by task name (`worker.celery_app.TASK`).
2. **MUST store and return what the pipeline and the agent produced, unchanged** — no route, service, repository or
   task computes a status, a number or a cause label. A technical failure sets the execution status `failed` and
   `error`, never a result status.
3. **MUST keep routes thin**: a route names its service (`deps.Investigations`, `deps.Feed`) and calls it. Raise a
   `ServiceError` subclass in the service and map it once in `api/errors.SERVICE_ERRORS`; no `try`/`except` in a
   route, no HTTP in a service. Every error answers `{"error": {"code", "message"}}`.
4. **MUST read and write the tables only through `db/repository.InvestigationRepository`**; the caller commits.
   Policy (who may cancel, when a run is claimed) lives in the services.
5. **MUST change the schema with an Alembic migration** in `app/alembic/versions/` (`uv run alembic revision
   --autogenerate -m "<slug>"`, then read the file), with a working downgrade. The worker creates no tables.
6. **MUST type every response in `api/schemas.py`** (money as `Decimal`, serialised as a string) and, after any API
   change, run `uv run regops openapi` and then `pnpm gen:api` in `frontend/`, and commit both files:
   `test_api_contract.py` fails while `frontend/openapi.json` differs from the app's schema.
7. **MUST read configuration only through `config.Settings`** (`get_settings()`), and the repository root only from
   `config.ROOT`. Add a new variable to `Settings`, `.env.example` and the Environment list below.
8. **MUST keep a run restartable**: the task acknowledges late, a redelivered run resumes from its checkpoint, and
   an event write is idempotent by `(investigation_id, seq)`. Keep `execute` safe to call twice for one run.
9. **MUST add a command as one module in `app/commands/`** (Typer, registered in `commands/__init__.py`): parse and
   check options there, call a plain function elsewhere, and import heavy modules inside the command.
10. **MUST log through `logging` in the API and the worker** (`app/logs.py`) and keep `print` for the result of a
    batch command.
11. **MUST write tests that need no network**: the queue is replaced by `create_app(enqueue=...)`, the worker by
    `tasks.make_worker`, the model by `agent.fake`. PostgreSQL and Redis are real (Docker) and their absence fails.

## Ask First

- Ask before adding a dependency or changing `pyproject.toml` / `uv.lock`.
- Ask before changing a public route, a response field or an error code: the UI and the recorded replays depend on
  them.
- Ask before changing the rate limits, the cookie settings, `worker_max_attempts` or the Celery delivery settings
  (`acks_late`, `visibility_timeout`, concurrency 1).
- Ask before letting the API run a case that is not in `datasets/demo/catalog.json`.
- Ask before starting `regops worker` against live SEC and a paid model, and before `regops demo export` of a run
  that would replace a committed replay.

## Never

- Never import `app.pipeline` or `app.agent` under `app/api/`.
- Never return another visitor's run from a list, or accept a visitor id from the request body or a header: it comes
  only from the signed session cookie (`deps.visitor_id`).
- Never copy model text into a run event (see `agent/events.summarize`), and never export the visitor id or the
  idempotency key with a replay.
- Never write worker output under the tracked `results/`; it goes under `worker_data_dir` (`var/`, gitignored).
- Never add `per-file-ignores`, `[[tool.mypy.overrides]]` or a bare `# type: ignore`; fix the finding.
- Never skip a PostgreSQL or Redis test when the service is missing; it must fail.

## Validation Commands

`docker compose` from the repository root, the rest from `backend/`:

```bash
docker compose up -d --wait postgres redis
uv run pytest tests/test_api.py tests/test_api_contract.py -q          # routes, errors, the OpenAPI file
uv run pytest tests/test_worker.py tests/test_db.py tests/test_demo.py -q
uv run pytest tests/test_layout.py tests/test_settings.py tests/test_logs.py -q   # commands, root, settings
uv run pytest -q -rs                                                   # everything; report the skips
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Commands

```bash
uv sync                                                                   # Python >=3.12, deps pinned in uv.lock
uv run pytest tests/test_compare.py::test_name -q                         # single test
uv run regops investigate --case P01_FILED --mode live --no-llm           # one case, live SEC (cache-first)
uv run regops investigate --case P02 --mode live --llm                    # + OpenAI explanation (Ask First)
uv run regops investigate --case P02 --mode offline --stub-llm            # labeled stub, plumbing only
uv run regops investigate --all --cases-file spikes/001-sec-edgar/eval3/cases_eval3.json --out spikes/001-sec-edgar/eval3/results --mode live --no-llm
uv run regops agent --case P02 --mode offline --model fake                # agent, cached SEC data, scripted model, free
uv run regops agent --case P02 --mode live --model live                   # agent + OpenAI (Ask First)
uv run regops agent --case P02 --mode live --model live --run-id P02-<id> # resume or replay a run
uv run alembic upgrade head                                               # create or update the API and checkpoint tables
uv run regops serve --reload                                              # HTTP API on 127.0.0.1:8000 (needs COOKIE_SECRET)
uv run regops worker                                                      # Celery worker: runs queued live runs (Ask First)
uv run regops demo seed                                                   # load datasets/demo/runs/ as replay runs
uv run regops demo export <run_id>                                        # record a completed run as a replay
uv run regops openapi                                                     # write frontend/openapi.json (then `pnpm gen:api`)
```

Path options (`--cases-file`, `--out`, `--results-dir`, `--score`) are resolved from the repository root.

## Environment

Copy `.env.example` to `.env` at the repository root. `Settings` reads the process environment first, then `.env`;
an empty value counts as unset. `REGOPS_ROOT` overrides the repository root.

| Variable | When to set |
|---|---|
| `EDGAR_IDENTITY` | Any live SEC request |
| `OPENAI_API_KEY`, `LLM_MODEL` | `--llm` and `--model live` only |
| `LLM_PRICE_IN_PER_MTOK`, `LLM_PRICE_OUT_PER_MTOK` | To price model calls; unset uses a conservative ceiling |
| `DATABASE_URL` | Agent checkpoints, the API tables and their tests (PostgreSQL from `docker-compose.yml`) |
| `REDIS_URL` | The Celery broker, the rate limits and their tests |
| `XBRL_BACKEND`, `XBRL_FULL` | `edgartools` (default) or `own`; `XBRL_FULL=1` also fetches schema and linkbase files |
| `SEC_TOTAL_BUDGET`, `SEC_REQUESTS_PER_SECOND` | Request budget (Ask First) and rate (capped at 2) |
| `COOKIE_SECRET`, `COOKIE_SECURE` | `regops serve` refuses to start without the secret; secure cookie behind HTTPS |
| `RATE_LIMIT_VISITOR_PER_HOUR`, `RATE_LIMIT_IP_PER_HOUR` | Limits on starting runs |

## Layout

| Path | When to modify |
|---|---|
| `app/api/routes/` | A route: `investigations`, `events` (SSE, `Last-Event-ID`), `demo`, `benchmarks`, `health` |
| `app/api/deps.py`, `main.py`, `errors.py` | Shared resources and the visitor cookie, the app factory, the error shape |
| `app/api/schemas.py`, `openapi.py` | Request and response models; what FastAPI cannot see in the schema (SSE items) |
| `app/services/investigations.py` | Starting, reading and cancelling runs; idempotency; the event feed |
| `app/services/runs.py` | Executing one queued run: claim, attempts, events, cancel between nodes |
| `app/services/catalog.py`, `demo.py` | The demo catalog; exporting and seeding recorded replays |
| `app/db/` | Tables (`investigations`, `run_events`), sessions, the repository |
| `app/worker/` | The Celery app and `enqueue`; the task, `WorkerResources`, `LiveRun` |
| `app/commands/` | One module per `regops` command; shared options in `cases.py` |
| `app/alembic/` | Migrations for the API tables and the LangGraph checkpoint tables |
| `tests/conftest.py` | PostgreSQL and Redis fixtures (a scratch database per run) |
| `scripts/eval3_erratum.py` | The frozen eval3 recount (`docs/errata/ERRATUM-001-EVAL3-COUNTS.md`); do not extend |
