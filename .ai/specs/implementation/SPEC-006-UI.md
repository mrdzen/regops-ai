# SPEC-006: UI

Status: Ready
Date: 2026-12-11

Product spec: `.ai/specs/PRODUCT.md` §2, §5, §6

## TLDR

A small React app in `frontend/` over the SPEC-005 API: pick a catalog case, open its recorded replay or start a live
run, watch the run's steps arrive over SSE, read the report with its evidence and SEC links, and see the eval4
results. The UI computes nothing: every status, number and cause label is shown as the API returned it. Expected
effect on eval outcomes: none; no pipeline, agent or decision code changes.

All Open Questions (Q1–Q7) were resolved one at a time with the product owner on 2026-12-11; see Decisions.

## Decisions

- Q1 (screens): three routes instead of the five screens of `PRODUCT.md` §5, which is only the general
  architecture: `/` (the catalog with "Open replay" and "Run live" per case, and the visitor's own runs below it),
  `/runs/:id` (the trace on the left, the report on the right once the run is finished, so a shared link shows
  both), `/benchmarks` — user (2026-12-11).
- Q2 (graph view): React Flow (`@xyflow/react`), as `PRODUCT.md` §5 names it and as the more recognisable choice,
  over a hand-drawn SVG (my recommendation). The graph is fixed: 8 nodes at fixed positions, not draggable or
  editable; it highlights the current node and the path taken, and draws the deterministic-only path as its own
  branch. Beside it, a step list built from `run_events` (node, tools and arguments, new evidence ids, counters
  after the step, grouped by research cycle) — user (2026-12-11).
- Q3 (report types): the four `dict[str, Any]` fields of the API `Report` model (`comparison`, `cause`, `evidence`,
  `agent`) become Pydantic models in `backend/app/api/schemas.py`, at the API boundary only (`build_report` and the
  pipeline untouched), checked against the six recorded replays and the agent-graph reports. `frontend/openapi.json`
  is committed, a backend test checks that it equals the app's schema, and `frontend/src/api/schema.d.ts` is
  generated from it with `openapi-typescript`. Hand-written frontend types were rejected: drift would show only at
  run time — user (2026-12-11).
- Q4 (stack and dependencies): pnpm, Vite, React 19, TypeScript (strict), Tailwind CSS 4, shadcn/ui components
  copied in as needed (Radix underneath), React Router, React Flow (`@xyflow/react`), TanStack Query (server state),
  `openapi-fetch` + `openapi-typescript` (typed client), native `EventSource` for SSE (no library), Vitest + Testing
  Library + MSW for component tests, Playwright for a few browser tests (added by the product owner), ESLint +
  Prettier. Not added: a state library (Redux, Zustand), a chart library, Storybook, i18n. No change to
  `backend/pyproject.toml` — user (2026-12-11).
- Q5 (labels and cookie notice): result labels, with the raw status always visible beside them as a code chip:
  `confirmed_correction` "Correction confirmed"; `candidate_discrepancy` "Values differ, correction not confirmed";
  `no_correction_found` "No correction found in the filings examined"; `not_comparable` "Not comparable";
  `insufficient_evidence` "Not enough evidence"; `error` "Error". Execution `failed` is shown as "Run failed
  (technical)", never beside a result label. Cause labels: `quoted` "Quoted from the filing (wording found, support
  not checked)"; `cited_unverified` "Cited, not verified"; `unknown` "Cause not disclosed". The visitor cookie is
  strictly necessary (own-run history and rate limits, no tracking): no consent banner, one line in the footer says
  what it is — user (2026-12-11).
- Q6 (tests and CI): two layers, both on a mocked API with the six recorded replays (`datasets/demo/runs/*.json`)
  and the catalog as fixtures; no test needs the backend, SEC or a model. (1) Component and hook tests in Vitest
  with MSW. (2) A few Playwright tests (Chromium only) against the built
  app with the API mocked by `page.route`: the catalog lists six cases; a confirmed replay (E65) opens with its
  graph path, steps, report values and SEC links; a deterministic-only replay (N01_TRAP) shows the no-model path;
  the benchmarks page shows the eval4 counts; an unknown run id shows the not-found state; a dropped event stream
  resumes after `Last-Event-ID` (a browser behaviour, so it is tested in the browser). Playwright against the
  real stack (my recommendation) was rejected as more setup than it is worth. CI gets one job `frontend`
  (frozen-lockfile install, lint, type check, Vitest, build, Playwright) beside the existing `test` job; the
  product owner adds it to the `protect-main` ruleset if it should be required. The real API and SSE under the UI
  are checked by hand and recorded in the spec: Docker services, `regops serve`, `regops demo seed`, each of the six
  replays opened in a browser; one live run from the UI is asked for separately (Ask First: live SEC and model) —
  user (2026-12-11).
- Q7 (serving): in development the Vite server proxies `/api` and `/health` to `127.0.0.1:8000`, so the browser
  sees one origin: the visitor cookie works and the API needs no CORS. The app calls the API by relative path.
  `pnpm build` writes static files to `frontend/dist/`. No backend change for serving in this spec. Note for
  SPEC-007: the product owner wants the app on their own server as a subdomain of `mrdzen.com`; the usual shape is
  Docker Compose with a web server (nginx or Caddy) that serves `frontend/dist/`, proxies `/api` to uvicorn on the
  same origin and does not buffer the SSE route — user (2026-12-11).
- The UI shows only what the API returns and never derives a status, a number, a delta or a cause label; money is
  rendered from the report's decimal strings with string-based grouping, never through a JavaScript `number` —
  AGENTS.md Always 3, 8, 9, 11.
- A replay is shown as it was recorded: all its events at once with their recorded timestamps, a visible "Replay"
  badge with the run date and model; no simulated playback timing — `PRODUCT.md` §5 ("No fake metrics").
- Live runs take only a catalog case; there is no ticker, period or `as_of` form — SPEC-005 Q5, `PRODUCT.md` §5
  status note. Point-in-time is shown by the `P01_PRE` / `P01_FILED` pair.
- A run is readable by its id without an ownership check, so `/runs/:id` is a shareable link — SPEC-005 Q6.
- Run progress comes from `GET /api/v1/investigations/{id}/events` (`step` events with `seq` as the SSE id, one
  `end` event carrying the run); the browser's `EventSource` reconnects and resumes with `Last-Event-ID` by itself —
  `backend/app/api/routes/events.py`.
- Step content is the allowlisted summary per node (`baseline`, `route`, `plan`, `act`, `verify`, `report`,
  `final_gate`, `persist`) and the public counters; there is no model text to show and the UI asks for none —
  `backend/app/agent/events.py`.
- The Benchmarks page renders `GET /api/v1/benchmarks` (`benchmarks/eval4/summary.json`): per strategy and run the
  counts correct / safe miss / wrong with `n`, cost, the E65 difference, and the caveat that one case is not a
  statistical claim — `benchmarks/eval4/RESULTS.md`.
- English-only UI, desktop-first, light theme only — `PRODUCT.md` §5; no dark mode (my call, less code).
- Deployment, HTTPS and production serving are SPEC-007 — `PRODUCT.md` §9.

- The run page takes its title, description and inputs (CIK, metric, period, `as_of`) from the catalog by the run's
  `case_id`: the API returns no company name, so the page shows the CIK as a link to the company's EDGAR page —
  `backend/app/api/schemas.py` (`InvestigationOut`, `DemoCase`); adding names to the catalog is not in this spec.
- `GET /api/v1/benchmarks` gets a response model for the parts the UI reads (`strategies`, `runs`, `against_baseline`,
  `criterion`, `adr_threshold`, `expected_confirmed`) with other keys passed through unchanged; `RunEventOut.counters`
  becomes a model; `RunEventOut.summary` stays a free object (its shape depends on the node) and the UI reads it
  through one small per-node reader that shows an unknown shape as plain key and value pairs — follows from Q3.
- Implementation starts from `main` after SPEC-011 (platform standards) is merged: `regops openapi` is a Typer
  command in `backend/app/commands/`, and the visitor cookie is Starlette's signed session cookie, still strictly
  necessary (Q5 holds) — `.ai/specs/implemented/SPEC-011-PLATFORM-STANDARDS.md`.
- Node 24 (LTS) in CI and `engines`; the pnpm version is pinned by `packageManager` in `frontend/package.json` (my
  call).

## Problem

The API of SPEC-005 can start, follow and read a run, but only through `curl`. A visitor needs a page to pick a
case, watch the run and read the report with its sources (`PRODUCT.md` §2). Nothing fails in the answers today, so
no E-number is cited: this spec must not move any.

## Approach

### Layout

```text
frontend/
  package.json  pnpm-lock.yaml  vite.config.ts  tsconfig.json  eslint.config.js  playwright.config.ts
  openapi.json                 # written by `regops openapi`, checked by a backend test
  AGENTS.md                    # rules for this folder (create-agents-md)
  src/
    api/schema.d.ts            # generated from openapi.json (`pnpm gen:api`), committed
    api/client.ts              # openapi-fetch client, relative base URL, error shape -> ApiError
    api/queries.ts             # TanStack Query hooks: cases, my runs, run, report, benchmarks, start, cancel
    api/events.ts              # useRunEvents: EventSource -> ordered steps and the final run
    lib/labels.ts              # status, cause, node and stop-reason labels (Q5)
    lib/money.ts               # decimal-string formatting, no `number`
    lib/sec.ts                 # SEC link checks (https://www.sec.gov/ only)
    components/ui/             # shadcn/ui components, copied in
    components/                # StatusBadge, CaseCard, RunTable, RunGraph, StepList, ReportPanel, EvidenceList, ...
    pages/HomePage.tsx  pages/RunPage.tsx  pages/BenchmarksPage.tsx  pages/NotFoundPage.tsx
    test/                      # MSW handlers and fixtures loaded from datasets/demo/ and benchmarks/eval4/summary.json
  e2e/                         # Playwright tests, API mocked with page.route from the same fixtures
```

### Backend (Phase 1, API boundary only)

`backend/app/api/schemas.py` gains `FactSummary`, `Comparison`, `Claim`, `Cause`, `EvidenceOut`, `Finding`,
`ToolCall`, `AgentInfo`, `Counters` and `BenchmarkSummary`; `Report` uses them instead of `dict[str, Any]`. The
report models keep `extra="forbid"`, so a change of the report's shape still fails the API tests. Money stays
`str` in these models (they describe what the agent wrote; nothing is parsed or re-serialised). Nothing under
`app/pipeline/` or `app/agent/` changes, and `api/` still imports neither. A new subcommand `regops openapi` writes
the app's schema (sorted keys, trailing newline) to `frontend/openapi.json`; a backend test compares the committed
file with `create_app().openapi()`, so a schema change without a regenerated file fails `pytest`.

### Pages

- **`/` (HomePage).** The six catalog cases as cards: title, description, CIK, metric, period, `as_of`, "Open
  replay" (link to `/runs/<replay_run_id>`, shown when the case has one) and "Run live". "Run live" explains in one
  line that it calls SEC and a model and is rate-limited, sends `POST /investigations` with a fresh
  `Idempotency-Key` per click, is disabled while the request is open and navigates to the new run. 429, 503 and 422
  show the API's own message. Below: "Your runs" from `GET /investigations` (case, execution status, result label,
  cost, started), empty state included.
- **`/runs/:id` (RunPage).** Header: the catalog case, a "Replay" badge with the recorded date and model for a
  replay or a "Live" badge, the execution status, the result badge once there is one, "Cancel" while the run is
  `queued` or `running`. Left: the graph (React Flow, fixed positions for `baseline`, `route`, `plan`, `act`,
  `verify`, `report`, `final_gate`, `persist`; edges for the research loop and for the deterministic branch
  `route -> final_gate`; visited nodes and edges and the current node are highlighted from the node names of the
  received events; the loop edge shows the cycle count from the counters) and the step list (one row per event:
  node label, the allowlisted summary, counters after the step, time; rows grouped by research cycle; a run on the
  deterministic path says "No model call was made"). Right: the report once the run is `completed`. `failed` shows
  "Run failed (technical)" and no result; `cancelled` shows the steps received and no report.
- **Report panel.** The result badge with the raw status; baseline status and what changed it
  (`status_changed_by`); original and revised value, each with form, filing date and accession linked to SEC, the
  delta, the pair label (`independent` / `correction_table_only`) and the comparison reason; a dated list of the
  filings involved (original, revised, evidence filings, the `as_of` cutoff), ordered by the date strings; the cause
  label, summary and each claim with its quote, support label and cited evidence; the evidence list (section,
  locator, excerpt, SEC link, sha256); limitations, missing evidence and the stop reason; counters, cost, duration
  and versions; "Download JSON" (the report as received).
- **`/benchmarks` (BenchmarksPage).** From `GET /benchmarks`: one row per run (strategy, n, correct, safe miss,
  wrong, exact, cost, median duration), the case C gained over A, the ADR-001 threshold line, and fixed text: 38
  unseen cases, one case is not a statistical claim, eval4 is now a seen set, link to `benchmarks/eval4/RESULTS.md`.

### Data flow

TanStack Query holds the catalog, the run, the report and the benchmark summary. `useRunEvents(id)` opens
`EventSource('/api/v1/investigations/<id>/events')` after the run was read (an unknown id never opens a stream),
appends `step` events in `seq` order (a repeated `seq` is ignored), and on `end` stores the final run in the query
cache and closes the source, so the browser does not reconnect to a finished stream. Reconnecting and
`Last-Event-ID` are the browser's own behaviour. A replay goes through the same hook: its events arrive at once.

### Rules of display

The UI never derives a result: no status, delta, percentage or cause label is computed in the browser. Money is
formatted by `lib/money.ts` on the decimal string (sign, thousands separators, the unit from the case inputs); the
string never passes through `Number`, `parseFloat` or arithmetic. A missing value is shown as "not available",
never as zero. Text from filings and from the model (evidence excerpts, quotes, claim statements, summaries, tool
arguments) is rendered as plain text. A link is rendered only when its URL starts with `https://www.sec.gov/`;
otherwise the URL is shown as text.

**Rejected alternatives:** five separate screens (Q1); a hand-drawn SVG graph (Q2); hand-written TypeScript types
(Q3); Playwright against the real stack (Q6); a free ticker and period form (SPEC-005 Q5); simulated playback of a
replay (it would show timing that never happened); a Next.js or other server-rendered app (one more runtime for six
cases; the app is static files).

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| 3. Money is `Decimal`, never float | The API still sends decimal strings; the UI formats the string and never converts it to a JavaScript `number`; a test formats a value beyond 2^53 exactly |
| 8. Deterministic decision | No UI code computes or changes a status; badges are a lookup from the API's value |
| 9. The model only explains | The UI shows cause labels as returned, with the `quoted` label saying that support is not checked; no model text is requested beyond the report |
| 10. `as_of` inclusive | The UI sends only a `case_id`; it filters nothing by date and shows the cutoff from the case inputs |
| 11. Status set | `lib/labels.ts` is typed by the generated `ResultStatus` union: a missing or extra status fails the type check; execution status is shown separately |
| 13. English | All UI text, code comments and docs are English |
| Golden separation | Test fixtures are `datasets/demo/` and `benchmarks/eval4/summary.json` (public inputs and published scores); no frontend file reads a `golden*.json` or anything under an eval's `results/` or `logs/` |
| `api/` imports no pipeline | The new response models are declared in `api/schemas.py`; the import test stays |

## Eval Predictions

| Case | Today | Expected after | Why |
|---|---|---|---|
| All 107 seen cases (`cases.json`, eval, eval2, eval3, eval4), strategy A and the scripted agent, offline replay | current statuses, values, evidence | identical (must not move) | No file under `app/pipeline/` or `app/agent/` changes |
| The six recorded replays read through the API | current JSON | identical bodies | The typed `Report` describes the same shape; a test compares the response with the stored report |

No fresh eval is run for this spec: it changes no answer.

## Phases

### Phase 1: Typed report and `openapi.json` (backend)
- 1.1 The response models in `api/schemas.py`; `Report`, `RunEventOut` and the benchmarks route use them.
- 1.2 `regops openapi`; commit `frontend/openapi.json`.
- Tests: every recorded replay's report validates and is returned unchanged (response JSON equals the stored
  report); the agent-graph reports still validate; the benchmark summary validates and keeps its other keys;
  negatives: an unknown key inside `comparison`, a claim without `statement`; the committed `openapi.json` equals
  the app's schema; `api/` still imports no pipeline module.

### Phase 2: Frontend scaffold
- 2.1 `frontend/` with Vite, React, TypeScript strict, Tailwind, the first shadcn/ui components, React Router (three
  routes and a not-found page), TanStack Query, the generated `schema.d.ts` and the typed client, the dev proxy,
  ESLint, Prettier, Vitest, MSW with the fixtures; the app shell with navigation and the footer cookie line.
- 2.2 `lib/labels.ts`, `lib/money.ts`, `lib/sec.ts`.
- 2.3 CI job `frontend` (Node 24, pnpm frozen lockfile, `pnpm gen:api` leaves no diff, lint, type check, Vitest,
  build); `frontend/AGENTS.md`; `.gitignore` for `node_modules/`, `dist/` and Playwright output.
- Tests: every `ResultStatus`, execution status and cause label has a label; money: grouping, a negative value, a
  value above 2^53 and one with decimals are formatted exactly, `null` gives "not available"; negatives: a
  non-numeric string is shown as it is and never as `NaN`, a non-SEC URL gives no link.

### Phase 3: Home page
- Catalog cards, "Open replay", "Run live", "Your runs".
- Tests (MSW): six cards with their inputs; a case without a replay has no replay link; "Run live" sends one `POST`
  with an `Idempotency-Key` and navigates to the run; negatives: 429 and 503 show the API message and no
  navigation; a double click sends one request; an empty history shows the empty state.

### Phase 4: Run page, events and graph
- 4.1 `useRunEvents` behind a small `EventSource` seam (a fake source in Vitest).
- 4.2 Step list, React Flow graph, header, cancel.
- Tests: E65 shows 11 steps in order, two research cycles and the agent path; N01_TRAP shows the deterministic
  branch and "No model call was made"; a repeated `seq` adds no row; `end` closes the source; a `running` run shows
  the current node and "Cancel", which sends one `POST .../cancel`; negatives: `failed` shows "Run failed
  (technical)" with no result badge and no report request; an unknown id shows not-found and opens no stream; an
  unknown node name or summary shape is shown as plain text without a crash.

### Phase 5: Report panel
- Tests: E65 shows 264,000 and 1,699,000 and the delta 1,435,000 from the report strings, both accessions linked to
  SEC, the cause label `quoted` with its caveat, three claims with their quotes, five evidence items; P01_PRE
  (`insufficient_evidence`) shows the stop reason and no cause presented as a finding; N01_TRAP shows the comparison
  reason and "not available" for the delta; "Download JSON" gives the report as received; negatives: a claim with a
  rejected quote is labelled `cited_unverified`, an excerpt containing HTML is shown as text.

### Phase 6: Benchmarks page
- Tests: the table shows the counts of `summary.json` for A, B and C runs; the E65 gain and the caveat text are
  shown; negative: a 404 from the API shows "No published benchmark".

### Phase 7: Browser tests, manual check, close
- 7.1 The Playwright tests of Q6 against `pnpm preview` with `page.route`; the Playwright step in the CI job.
- 7.2 Manual check on the real stack, recorded in this spec: Docker services, `alembic upgrade head`,
  `regops demo seed`, `regops serve`, `pnpm dev`, each of the six replays opened, the history and benchmarks pages.
  One live run from the UI with cancel of a second one (Ask First: live SEC and model; the case and the cost ceiling
  are named in the request).
- 7.3 `AGENTS.md` (Task Router row, commands, validation, architecture), `README.md`, `PRODUCT.md` status notes for
  the departures decided here (shown to the product owner first), the spec to `implemented/`.

Each phase ends with the backend suite green (`pytest`, `ruff`, `mypy`) and, from Phase 2 on, `pnpm lint`,
`pnpm typecheck`, `pnpm test` and `pnpm build` green in `frontend/`.

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| A failed or cancelled run is shown like a negative finding | High | false "no correction" | A result badge is rendered only from `result_status`; `failed` has its own text and no report request; tests | None known |
| A number is changed on the way to the screen (float rounding, a missing value shown as 0) | High | wrong value or delta | String-only formatting; tests with a value above 2^53 and with `null`; no arithmetic in the UI | None known |
| A label says more than the status (a `quoted` cause read as verified, `confirmed_correction` read as a formal restatement) | Medium | overstated finding | The Q5 wording; the raw status beside every label; the `quoted` caveat is part of the label | A reader may still skip the caveat |
| A replay is taken for a live result | Medium | none (trust) | The "Replay" badge with the recorded date and model on the run page and on the card link | None known |
| Text from a filing or the model runs as markup or leads to a foreign site | Medium | none (security) | Plain-text rendering, no `dangerouslySetInnerHTML` (lint rule); links only to `https://www.sec.gov/` | None known |
| The generated types drift from the API | Medium | any (a field read from the wrong place) | `openapi.json` equality test in `pytest`; `pnpm gen:api` must leave no diff in CI | The free `summary` object of an event is not typed |
| The mocked browser tests pass while the real API or SSE is broken | Medium | none (availability) | The API has its own tests (SPEC-005); the manual check of 7.2 on the real stack | Not repeated in CI (Q6) |
| Repeated "Run live" clicks spend money | Low | none (cost) | One request per click with an idempotency key, the button disabled while open; the server's rate limits | Accepted in SPEC-005 Q7 |

## Done Criteria

- From `backend/`: `uv run pytest -q` green with PostgreSQL and Redis (state skips), `ruff check`, `ruff format
  --check`, `mypy` clean; the offline replay of the seen cases is not re-recorded because no pipeline or agent file
  changed (checked with `git diff --stat main -- backend/app/pipeline backend/app/agent`, which must be empty).
- From `frontend/`: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build` and `pnpm e2e` green; the CI job
  `frontend` green.
- The manual check of Phase 7.2 is recorded with its date: six replays, the history, the benchmarks page, one live
  run and one cancel.
- `AGENTS.md`, `README.md` and the `PRODUCT.md` status notes are updated.

## Changelog

### 2026-12-11
- Skeleton with Open Questions
- Q1 resolved: three routes
- Q2 resolved: React Flow
- Q4 resolved: stack accepted, Playwright added; Q6 default reworked for it
- Q5 resolved: labels and the footer cookie line
- Q6 resolved: Vitest and Playwright on a mocked API, one CI job
- Q7 resolved: Vite dev proxy; production serving noted for SPEC-007
- Q3 resolved: report typed in the API, TypeScript types generated from OpenAPI
- Q1–Q7 resolved with the product owner; Open Questions block removed
- Design written (pages, typed report at the API boundary, phases, risks); the SSE resume test moved from Vitest to
  Playwright because reconnecting is the browser's own behaviour; status Ready
