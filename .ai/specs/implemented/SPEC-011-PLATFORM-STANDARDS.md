# SPEC-011: Platform Standards (logging, worker resources, session cookie, Typer CLI)

Status: Done
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §6 (architecture), §9

## TLDR

This spec replaces four pieces of hand-written plumbing from SPEC-005 with standard equivalents:
- one logging configuration for the API and the worker;
- per-process worker resources with a connection pool for the checkpointer;
- Starlette's `SessionMiddleware` for the visitor cookie;
- a Typer CLI in `app/commands/`.

No pipeline, decision, agent, status or API-contract behaviour changes, so no eval case can move.

## Decisions

- Do all four items in one PR, and add `typer`, `itsdangerous` and `psycopg-pool` as direct dependencies — user
  (2026-12-11).
- Number 011: the next free number after SPEC-010; `PRODUCT.md` §9 reserves only up to 007 — this spec.
- Command names, flags and defaults stay the same, so `AGENTS.md`, the skills and the eval briefs keep working —
  this spec.
- Usage errors stay plain text on stderr with exit code 2 (`error: <msg>`), not Rich panels, so messages are never
  wrapped — this spec.
- The worker builds its resources lazily on the first task, once per process, which is safe for prefork and solo
  pools. It closes them on the shutdown signals — this spec.
- The visitor cookie becomes a rolling signed session (`itsdangerous`, re-signed on every response). Cookies issued
  before the change are not readable, so those visitors get a new id. This is acceptable for an anonymous demo —
  this spec.

## Problem

1. Logging is not configured anywhere. The worker sets `worker_hijack_root_logger=False`, so application INFO records
   are dropped, and warnings and errors reach stderr only through Python's last-resort handler, without time or
   level.
2. `worker/tasks.py` keeps a lazy global `Worker`, opens a new checkpointer connection on every run and never disposes
   the engine.
3. `api/deps.py` signs the visitor cookie with about 50 lines of its own HMAC code. Starlette ships
   `SessionMiddleware` for exactly this.
4. `app/cli.py` dispatches subcommands by hand, and `investigate`, `evaluate`, `agent` and `demo` each parse arguments
   with their own `argparse` inside pipeline or agent modules.

## Approach

- **Logging** (`app/logs.py`): one `dictConfig` (stderr, `time level logger: message`, root INFO, uvicorn loggers on
  the same handler, `httpx`/`httpcore` at WARNING).
  - `regops serve` passes it to uvicorn as `log_config`.
  - The worker applies it from Celery's `setup_logging` signal.
  - Command output stays `print`: it is the result, not a log.
- **Worker resources** (`worker/tasks.py`): `WorkerResources` holds the engine, the sessionmaker, a `psycopg_pool`
  connection pool and one `PostgresSaver` on that pool.
  - `LiveRun(checkpointer)` is the production run function.
  - `worker_process_shutdown` and `worker_shutdown` close the resources.
- **Session cookie** (`api/main.py`, `api/deps.py`): `SessionMiddleware` (cookie `regops_visitor`, one year, `lax`,
  `https_only` from `COOKIE_SECURE`) with `COOKIE_SECRET`.
  - `create_app` checks the required settings when the app is built, because the middleware needs the secret.
  - The `visitor_id` dependency reads the id from the session and creates one when it is missing.
- **CLI** (`app/commands/`, one module per command, as Laravel's `app/Console/Commands`): Typer commands parse and
  check options.
  - They call plain functions: `pipeline.investigate.run_batch`, `pipeline.evaluate.evaluate_results` /
    `score_eval_dir`, `agent.run.run_batch`, `services.demo`.
  - `app/cli.py` and the `argparse` code in the pipeline and agent are removed.
  - The golden file is still read only in `pipeline/evaluate.py`.

**Rejected alternative:** Click directly. Typer is Click with typed signatures and gives the same help, at the cost of
one more dependency (`typer`, plus `rich` and `shellingham`).

## Invariants Touched

| Invariant | How it stays intact |
|---|---|
| Golden read only in `evaluate.py` | `evaluate_results` keeps the read; the guard test also scans `app/commands/` (except `commands/evaluate.py`) |
| `--mode offline --llm` / `--model live` refused | The same checks move into the commands, with the same messages; tests kept |
| Batch cost ceiling for live agent runs | Same check and message in `commands/agent.py`; tests kept |
| Deterministic decision, statuses, compare, SEC access | Not touched |

## Eval Predictions

| Case | Today | Expected after | Why |
|---|---|---|---|
| Every case in `cases.json` (offline replay) | as on `main` | identical status | Only argument parsing moves; the pipeline is untouched |

## Phases

### Phase A: Logging
- `app/logs.py`; `serve` passes `log_config`; the worker's `setup_logging` receiver.
- Tests: the format of an `app.*` INFO record; the receiver is connected; `serve` passes `log_config`.

### Phase B: Worker resources
- `WorkerResources`, `LiveRun`, and closing on the shutdown signals.
- Tests (PostgreSQL): a checkpoint round trip through the pool; `close()` is idempotent; the shutdown receiver
  closes the resources it built and does nothing when none were built; the Celery end-to-end test stays green.

### Phase C: Session cookie
- `SessionMiddleware`; `visitor_id` from the session; settings checked in `create_app`.
- Tests: a POST sets `regops_visitor`; a tampered cookie gives a new visitor with an empty history; a 4xx response
  carries the cookie; a missing `COOKIE_SECRET` is refused by `create_app`.

### Phase D: Typer CLI
- `app/commands/` and the plain batch functions; `app/cli.py` is removed; the entry point is `app.commands:main`.
- Tests through `typer.testing.CliRunner`:
  - the command list;
  - an unknown command (exit 2);
  - usage errors (exit 2 and the message);
  - worker arguments passed through;
  - `serve` arguments;
  - `demo` without an action or with a bad id.
- The golden guard covers `app/commands/`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A moved CLI check is lost (offline LLM refusal, batch ceiling) | High | none (cost or policy leak) | The existing negative tests are kept against the new commands | Low |
| An option default changes in the move | Medium | wrong output location | Offline replay with explicit paths; `--help` output checked against the old defaults | Low |
| The pool holds a dead connection after a database restart | Low | none (run fails, retried) | `check=ConnectionPool.check_connection` | Low |

## Done Criteria

- `uv run pytest -q` green, 0 skipped. `ruff`, `mypy` and `uv lock --check` clean.
- Offline replay of `cases.json` gives the same statuses as `main`.
- `regops serve` logs in the new format and sets the session cookie; `regops worker` starts with the same format.

## Changelog

### 2026-12-11
- Initial specification. Scope and dependencies were agreed with the user; status In progress.

### 2026-12-11 (Phases A-D, Done)
- A: `app/logs.py` (one `dictConfig`); `regops serve` passes it to uvicorn as `log_config`; the worker applies it from
  Celery's `setup_logging` signal. Tests: `tests/test_logs.py` (record format, numeric Celery levels) and the
  signal's receiver.
- B: `WorkerResources` (engine, sessions, a `psycopg_pool` pool with `check_connection`, one `PostgresSaver` on it),
  `LiveRun`, and `close_resources` on `worker_process_shutdown` and `worker_shutdown`. Tests: a checkpoint round trip
  through the pool, an idempotent `close()`, and the shutdown receiver with and without built resources.
- C: `SessionMiddleware` (cookie `regops_visitor`, one year, `lax`, `https_only` from `COOKIE_SECURE`). `visitor_id`
  reads the id from the session or creates it. `create_app` refuses missing settings. Tests:
  - a tampered signature gives a new visitor, and the genuine cookie keeps the old history;
  - a 422 still sets the cookie;
  - the cookie attributes are correct, and `secure` is set when `COOKIE_SECURE` is on;
  - `create_app` refuses to start without `COOKIE_SECRET`.
- D: `app/commands/` (Typer, `rich_markup_mode=None` for plain Click help and errors, no Rich tracebacks);
  `run_batch` in `pipeline/investigate.py` and `agent/run.py`, `evaluate_results` in `pipeline/evaluate.py`;
  `app/cli.py` removed. The CLI tests use `typer.testing.CliRunner`. The golden guard also scans `app/commands/`.
  Option defaults are checked against the old ones (`results/cases`, `results/agent`, `results`, `cases.json`,
  offline, fake).
- Verification:
  - 898 tests passed, 0 skipped; ruff, mypy and `uv lock --check` clean.
  - The offline replay of `cases.json` through the new command gives the same status as `main` for 7 of 7 cases.
  - `regops serve`: logs in the new format, `/health` ok, the session cookie set on a 422.
  - `regops worker`: started on an isolated queue, logged in the new format, warm shutdown on Ctrl-C.
