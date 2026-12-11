# SPEC-006: UI

Status: Done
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
  not checked)"; `cited_unverified` "Cited, not verified"; `unknown` "Cause unknown" (not "not disclosed": the label is
  also set when no claim survived the checks or no explanation was attempted, as on the deterministic path). The
  visitor cookie is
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
    lib/graph.ts               # graphState(events): visited nodes and edges, last finished node, cycles
    lib/links.ts               # the repository URL, one constant (the RESULTS.md link)
    components/ui/             # shadcn/ui components, copied in
    components/                # StatusBadge, CaseCard, RunTable, RunGraph, StepList, ReportPanel, EvidenceList, ...
    pages/HomePage.tsx  pages/RunPage.tsx  pages/BenchmarksPage.tsx  pages/NotFoundPage.tsx
    test/                      # MSW handlers; fixtures are imported from datasets/demo/ and
                               # benchmarks/eval4/summary.json through one alias (`@fixtures`, with Vite's
                               # `server.fs.allow` for the two folders), not copied; `test/responses.ts`
                               # turns them into API responses the way seeding and the routes do (a run gets
                               # `is_replay` and `cancel_requested`; a catalog entry becomes `items[].inputs`),
                               # typed by the generated schema and used by MSW and by Playwright (which reads
                               # the files with Node, since Vite's alias does not apply to its runner)
  e2e/                         # Playwright tests, API mocked with page.route from the same fixtures
```

### Backend (Phase 1, API boundary only)

`backend/app/api/schemas.py` gains `FactSummary`, `Comparison`, `Claim`, `Cause`, `EvidenceOut`, `Finding`,
`ToolCall`, `AgentInfo`, `Counters` and `BenchmarkSummary`; `Report` uses them instead of `dict[str, Any]`. The
report models keep `extra="forbid"`, so a change of the report's shape still fails the API tests. Money stays
`str` in these models (they describe what the agent wrote; nothing is parsed or re-serialised). Nothing under
`app/pipeline/` or `app/agent/` changes, and `api/` still imports neither. Three details keep the contract honest:
the report route returns only the fields the stored report has (`response_model_exclude_unset`), because
`quote_check` and `rejected_quote` exist only on some claims and must not appear as `null` on the others; the
events route declares `RunEventOut` (the data of a `step` event) and `InvestigationOut` (the data of `end`) in its
OpenAPI description, because an SSE route does not put them into `components.schemas` by itself and the generated
TypeScript types would miss them; a benchmark file that does not fit `BenchmarkSummary` is a 500 in the common
error shape, not a partial answer. The cause has two claim shapes, as `gate_claims` writes them
(`backend/app/agent/graph.py`): a kept claim (`statement`, `evidence_ids`, `quote`, `support`, and on a rejected
quote `quote_check` and `rejected_quote`) and a removed claim (the model's claim plus `removed_because`, no
`support`); they are two models, `Claim` and `RemovedClaim`. The six replays have no removed claim, so the shapes
are also tested on reports built by the agent graph.

`create_app` refuses to build without `COOKIE_SECRET`, `DATABASE_URL` and `REDIS_URL`, and CI has no cookie
secret, so the schema is produced by one helper, `api/openapi.py: schema()`, which builds the app with fixed
placeholder settings and never starts the lifespan (no connection is made). A new subcommand `regops openapi`
writes its result (sorted keys, trailing newline) to `frontend/openapi.json`, and a backend test compares the
committed file with the same helper, so a schema change without a regenerated file fails `pytest`.

### Pages

- **`/` (HomePage).** The six catalog cases as cards: title, description, CIK, metric, period, `as_of`, "Open
  replay" (link to `/runs/<replay_run_id>`, shown when the case has one) and "Run live". "Run live" explains in one
  line that it calls SEC and a model and is rate-limited, sends `POST /investigations` with one
  `Idempotency-Key` per start attempt, is disabled while the request is open and navigates to the run (202 or the
  200 of a repeated key). After a network failure with no answer the card offers "Try again", which sends the same
  key, so a run the server did create is returned instead of a second billable one; a new key is made only after
  an answer arrived. 429, 503 and 422 show the API's own message. Below: "Your runs" from `GET /investigations` (case,
  execution status, result label,
  cost, started), empty state included.
- **`/runs/:id` (RunPage).** Header: the catalog case, a "Replay" badge with the recorded date and model for a
  replay or a "Live" badge, the execution status, the result badge once there is one, "Cancel" while the run is
  `queued` or `running`: a queued run comes back `cancelled` at once; a running one comes back with
  `cancel_requested`, shown as "Cancellation requested" with the button disabled until the run ends; a 409 (the run
  finished meanwhile) refetches the run. Also in the header: `attempts` when above 1. Left: the graph (React Flow,
  fixed positions for `baseline`, `route`, `plan`, `act`,
  `verify`, `report`, `final_gate`, `persist`; edges for the research loop and for the deterministic branch
  `route -> final_gate`; visited nodes and edges are highlighted from the node names of the received events, and the
  last finished node is marked; an event reports a finished node and the API does not say which node is running,
  so while the run is live the page shows a "running" indicator and does not guess the next node; the loop edge
  shows the cycle count from the counters) and the step list (one row per event:
  node label, the allowlisted summary, counters after the step, time; rows grouped by research cycle; a run on the
  deterministic path says "No model call was made"). Right: the report once the run is `completed`. `failed` shows
  "Run failed (technical)" and no result; `cancelled` shows the steps received and no report.
- **Report panel.** The result badge with the raw status; baseline status and what changed it
  (`status_changed_by`); original and revised value, each with form, filing date and accession linked to SEC, the
  delta, the pair label (`independent` / `correction_table_only`) and the comparison reason; a dated list of the
  filings involved (original, revised, evidence filings, the `as_of` cutoff), ordered by the date strings; the cause
  label, summary and each claim with its quote, support label and cited evidence; the evidence list (section,
  locator, excerpt, SEC link, sha256); limitations, missing evidence, removed claims with their reason and the stop
  reason; counters, cost,
  duration (labelled "Last attempt duration" when `resumed` is true: `duration_s` covers only the last invocation,
  and no total is computed) and versions; "Download JSON" (the report as received).
  When the status is not `confirmed_correction`, the cause block is titled "What the agent found" and its claims
  are shown with their raw support labels as notes on the evidence, not as the cause of a correction; a missing
  `revised` fact shows "not available" for its value, form, date and accession.
- **`/benchmarks` (BenchmarksPage).** From `GET /benchmarks`: one row per run (strategy, n, correct, safe miss,
  wrong, exact, cost, median duration; a `null` cost or duration, as for strategy A, is "not available", not 0), the
  case C gained over A, the ADR-001 threshold line, and fixed text: 38
  unseen cases, one case is not a statistical claim, eval4 is now a seen set, link to `benchmarks/eval4/RESULTS.md` in
  the repository (`lib/links.ts`).

### Data flow

TanStack Query holds the catalog, the run, the report and the benchmark summary. `useRunEvents(id)` opens
`EventSource('/api/v1/investigations/<id>/events')` after the run was read (an unknown id never opens a stream),
appends `step` events in `seq` order (a repeated `seq` is ignored), and on `end` stores the final run in the query
cache and closes the source, so the browser does not reconnect to a finished stream. Reconnecting and
`Last-Event-ID` are the browser's own behaviour. A replay goes through the same hook: its events arrive at once.
The stream carries steps and, only at its end, the run. So while a run is `queued` or `running` the page also
refetches `GET /investigations/{id}` every 2 s and shows the execution status, `attempts` and `cancel_requested`
from that answer; it never infers "running" from the arrival of a step. Polling stops at a final status.

The connection has its own states, shown apart from any result: "connecting", "live", "reconnecting" (the browser
retries by itself, also after the server closes a stream at `SSE_MAX_DURATION_S`; the steps received stay on the
page) and "updates unavailable" when the source closes for good (for example a 404 on the stream): then the page
refetches the run once and offers "Retry". A report request that answers 409 (not finished yet) is retried after
the next status read; any other report error shows "Report unavailable" with "Retry", and never a result. Leaving
the page or moving to another run closes the source.

What the graph shows (visited nodes and edges, the last finished node, the cycle count) is one pure function of the
event list, `graphState(events)`, in `lib/graph.ts`; the React Flow component only draws its result.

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
| 11. Status set | `lib/labels.ts` is typed by the generated status union, taken from the property (`components["schemas"]["Report"]["status"]`; OpenAPI inlines the enum and has no `ResultStatus` component), likewise the execution status and the cause label: a missing or extra value fails the type check; execution status is shown separately |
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
- Tests: for each of the six recorded replays the response JSON of the report route equals the stored report (P02
  has the one claim with `quote_check` and `rejected_quote`; the other claims get no such keys); the agent-graph
  reports validate and round-trip through the route, for these scenarios of `tests/test_agent_graph.py`: the
  deterministic path, a confirmed run, a claim removed for a bad citation, a claim with a rejected quote, a claim
  without a quote, a run stopped by its budget before the report step (the incomplete `sample_report` and the
  empty-counter event fixtures of `tests/test_api.py` are brought to the real shapes, the models are not loosened);
  `RunEventOut`, `Counters` and `InvestigationOut` are in `components.schemas`; `schema()` works with
  `COOKIE_SECRET`, `DATABASE_URL` and `REDIS_URL` unset; the
  benchmarks test moves from its stub body to the real `benchmarks/eval4/summary.json`, which validates and keeps
  its other keys; negatives: an unknown key inside `comparison`, a claim without `statement`, a benchmark file of
  another shape gives 500 in the error shape; the committed `openapi.json` equals the app's schema; `api/` still
  imports no pipeline module.

### Phase 2: Frontend scaffold
- 2.1 `frontend/` with Vite, React, TypeScript strict, Tailwind, the first shadcn/ui components, React Router (three
  routes and a not-found page), TanStack Query, the generated `schema.d.ts` and the typed client, the dev proxy,
  ESLint, Prettier, Vitest, MSW with the fixtures; the app shell with navigation and the footer cookie line.
  Direct dependencies this brings beside those named in Q4: `@vitejs/plugin-react`, `@tailwindcss/vite`, `clsx`,
  `tailwind-merge`, `class-variance-authority`, `lucide-react`, the `@radix-ui/*` packages of the copied
  components, `jsdom`, `typescript-eslint`, `@playwright/test`; anything else is asked for first.
- 2.2 `lib/labels.ts`, `lib/money.ts`, `lib/sec.ts`.
- 2.3 CI job `frontend` (Node 24, pnpm frozen lockfile, `pnpm gen:api` leaves no diff, lint, type check, Vitest,
  build; the Chromium install and the Playwright step join it in Phase 7.1); `frontend/AGENTS.md`; `.gitignore` for
  `node_modules/`, `dist/` and Playwright output.
- Tests: every result status, execution status and cause label of the generated types has a label; money: grouping, a
  negative value, a
  value above 2^53 and one with decimals are formatted exactly, `null` gives "not available"; negatives: a
  non-numeric string is shown as it is and never as `NaN`, a non-SEC URL gives no link.

### Phase 3: Home page
- Catalog cards, "Open replay", "Run live", "Your runs".
- Tests (MSW): six cards with their inputs; a case without a replay has no replay link; "Run live" sends one `POST`
  with an `Idempotency-Key` and navigates to the run; negatives: 429 and 503 show the API message and no
  navigation; a double click sends one request; "Try again" after a network error sends the same key, and a 200 with
  the first
  run navigates to it; an empty history shows the empty state.

### Phase 4: Run page, events and graph
- 4.1 First, a throwaway Playwright check that `page.route` intercepts an `EventSource` request and that the
  reconnect carries `Last-Event-ID`. If it does not, the browser tests serve the events route from a small SSE stub
  server started by the Playwright config, and `page.route` mocks the rest; the result is recorded in the Changelog.
- 4.2 `useRunEvents` behind a small `EventSource` seam (a fake source in Vitest); `graphState`.
- 4.3 Step list, React Flow graph, header, cancel. React Flow does not lay out in jsdom, so Vitest tests
  `graphState` and the step list, and the drawn graph is checked in the browser tests of Phase 7.
- Tests: E65 shows 11 steps in order; `graphState` gives two research cycles and the agent path for E65 and the
  deterministic branch for N01_TRAP, whose page says "No model call was made"; `graphState` of a running run marks
  the last finished node and no later one; a repeated `seq` adds no row; `end` closes the source; a `queued` run with
  no events
  turns `running` and then `completed` from the polled run, not from the steps; a `running` run shows the "running"
  indicator and "Cancel"; cancel of a queued run shows `cancelled` with no steps and no report request; cancel of
  a running run shows "Cancellation requested" until `end`; a 409 on cancel refetches the run; the source is closed
  on leaving the page; a stream closed for good shows "updates unavailable" and keeps the steps; negatives: `failed`
  shows "Run failed
  (technical)" with no result badge and no report request; an unknown id shows not-found and opens no stream; an
  unknown node name or summary shape is shown as plain text without a crash.

### Phase 5: Report panel
- Tests: E65 shows 264,000 and 1,699,000 and the delta 1,435,000 from the report strings, both accessions linked to
  SEC, the cause label `quoted` with its caveat, three claims with their quotes, five evidence items; P01_PRE
  (`insufficient_evidence`) shows the stop reason and no cause presented as a finding; N01_TRAP shows the comparison
  reason and "not available" for the delta, while N01 (delta `"0"`) shows 0; P01_PRE shows "not available" for the
  revised value and its claim under "What the agent found"; a resumed report labels its duration "Last attempt
  duration"; a report with a removed claim shows it with its reason; a report 409 is retried and a 500 shows
  "Report unavailable"; "Download JSON" gives the report as received; negatives: the P02 claim with a
  rejected quote is labelled `cited_unverified`, an excerpt containing HTML is shown as text.

### Phase 6: Benchmarks page
- Tests: the table shows the counts of `summary.json` for A, B and C runs; the E65 gain and the caveat text are
  shown; strategy A's cost shows "not available"; negative: a 404 from the API shows "No published benchmark".

### Phase 7: Browser tests, manual check, close
- 7.1 The Playwright tests of Q6 against `pnpm preview` with `page.route` (and the SSE stub if 4.1 needed it),
  including the drawn graph for E65 and N01_TRAP; in the CI job, `playwright install --with-deps chromium` and the
  Playwright step.
- 7.2 Manual check on the real stack, recorded in this spec: Docker services, `alembic upgrade head`,
  `regops demo seed`, `regops serve`, `pnpm dev`, each of the six replays opened, the history and benchmarks pages.
  Then, after approval, `regops worker` and one live run from the UI with cancel of a second one (Ask First: live
  SEC and model; both cases and their combined cost ceiling are named in the request).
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
| A replay is taken for a live result | Medium | none (trust) | The "Replay" badge with the recorded date and model on the run page (the catalog has neither, so the card only says "Open replay") | None known |
| Text from a filing or the model runs as markup or leads to a foreign site | Medium | none (security) | Plain-text rendering, no `dangerouslySetInnerHTML` (lint rule); links only to `https://www.sec.gov/` | None known |
| The generated types drift from the API | Medium | any (a field read from the wrong place) | `openapi.json` equality test in `pytest`; `pnpm gen:api` must leave no diff in CI | The free `summary` object of an event is not typed |
| The mocked browser tests pass while the real API or SSE is broken | Medium | none (availability) | The API has its own tests (SPEC-005); the manual check of 7.2 on the real stack | Not repeated in CI (Q6) |
| Repeated "Run live" clicks spend money | Low | none (cost) | One request per click with an idempotency key, the button disabled while open; the server's rate limits | Accepted in SPEC-005 Q7 |

## Done Criteria

- From `backend/`: `uv run pytest -q` green with PostgreSQL and Redis (state skips), `ruff check`, `ruff format
  --check`, `mypy` clean, and the offline replay and `regops evaluate` of the Validation Commands run with a scratch
  `--results-dir` and `--out`, scores unchanged; `git diff --stat main -- backend/app/pipeline backend/app/agent`
  is empty.
- From `frontend/`: `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build` and `pnpm e2e` green; the CI job
  `frontend` green.
- The manual check of Phase 7.2 is recorded with its date: six replays, the history, the benchmarks page, one live
  run and one cancel.
- `AGENTS.md`, `README.md` and the `PRODUCT.md` status notes are updated.

## Implementation Status

| Phase | State | Notes |
|---|---|---|
| 1 Typed report, `openapi.json` | Done | 15 new backend tests; `exclude_unset` checked by removing it (3 tests fail) |
| 2 Frontend scaffold | Done | TypeScript pinned to 5.9 (see Changelog) |
| 3 Home page | Done | 11 Vitest tests |
| 4 Run page, events, graph | Done | 4.1 result: SSE stub server for the browser tests |
| 5 Report panel | Done | 11 Vitest tests |
| 6 Benchmarks page | Done | 4 Vitest tests |
| 7.1 Browser tests | Done | 6 Playwright tests, CI steps added |
| 7.2 Manual check | Done | Six replays and three live runs; cancel not checked by hand (product-owner decision) |
| 7.3 Docs, close | Partly | `AGENTS.md`, `README.md`, `frontend/AGENTS.md` and the `PRODUCT.md` §5 status note (v1.8) done; spec moved to `implemented/` |

### Manual check (7.2), 2026-12-11

Real stack: Docker PostgreSQL and Redis, `alembic upgrade head`, `regops demo seed` (6 replays), `regops serve`
(on port 8001: port 8000 was taken by an unrelated local container, so `pnpm dev` ran with
`API_URL=http://127.0.0.1:8001`), `pnpm dev`; pages opened in headless Chromium by a throwaway script, screenshots
reviewed. Home: 6 cards, empty "Your runs". Each replay reached "all steps received" and showed its report:

| Case | Steps | Graph nodes visited | Result | Delta | Evidence |
|---|---|---|---|---|---|
| P01_FILED | 14 | 8 | `confirmed_correction` | 359,000 USD | 6 |
| P01_PRE | 21 | 8 | `insufficient_evidence` | not available | 1 |
| P02 | 15 | 8 | `confirmed_correction` | 18,950,000 USD | 9 |
| E65 | 11 | 8 | `confirmed_correction` | 1,435,000 USD | 5 |
| N01 | 4 | 4 | `no_correction_found` | 0 USD | 0 |
| N01_TRAP | 4 | 4 | `not_comparable` | not available | 0 |

Benchmarks: 8 rows, C run 1 correct 21. Unknown run id: not-found (its 404 is the only console error).

Live part, run by the product owner on their machine with `regops worker` and `regops serve` on port 8000; the rows
below are read from the `investigations` and `run_events` tables afterwards:

| Case | Execution | Result | Steps | Duration | Cost (USD) |
|---|---|---|---|---|---|
| P01_FILED | `completed` | `confirmed_correction` | 12 | 13.6 s | 0.021032 |
| N01 | `completed` | `no_correction_found` | 4 | 0.8 s | 0.000000 |
| E65 | `completed` | `confirmed_correction` | 14 | 10.9 s | 0.021453 |

Total cost 0.042485 USD. The cancel of a live run was not checked by hand: the product owner closed the spec
without it. Cancel is covered by the Vitest run-page tests (queued and running cancel on a mocked API) and by the
SPEC-005 API and worker tests.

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
- Readiness audit (`pre-implement-spec`): 2 High, 5 Medium, 5 Low, all fixed here. Event models declared in
  OpenAPI; the report route returns only stored fields; the benchmarks test uses the real summary; an early check
  of `EventSource` under Playwright with an SSE stub as the fallback; graph state as a pure function tested in
  Vitest, the drawn graph in the browser tests; no guessed "current node"; the Replay badge only on the run page;
  direct dependencies, the repository link, fixture access and the Chromium install named
- Cross-check by Codex (independent readiness review; its concrete numbers for the six replays matched the spec):
  5 High, 6 Medium, 2 Low, verified against the code and fixed here; the `unknown` cause label changed from
  "Cause not disclosed" to "Cause unknown" with the product owner's approval (Q5). Schema export through a helper with
  placeholder settings (`create_app`
  needs settings CI does not have); status types taken from the generated property; separate kept and removed
  claim models with graph-built test reports; the run polled while live; connection and report error states;
  cancel transitions; one idempotency key per start attempt, reused on a network retry; typed fixture-to-response
  adapters; resumed duration labelled; claims of a non-confirmed report shown as notes; the worker in the manual
  check; the full Validation Commands in Done Criteria
- Implementation, phases 1–7.1 and the replay part of 7.2. Departures and findings:
  - Phase 4.1: under Playwright, `page.route` delivers an `EventSource` response, but every reconnect reached the
    route without `Last-Event-ID`, so the stream restarted from the start. The fallback was taken: the events route
    in the browser tests comes from `e2e/sse-stub.mjs` through the `vite preview` proxy (`E2E_SSE_STUB`); the stub
    closes the stream without `end`, as the API does at `SSE_MAX_DURATION_S`, and the test checks that the second
    request carried `Last-Event-ID: 5`.
  - TypeScript is pinned to 5.9: the current 7.0 is outside the supported range of `typescript-eslint` (<6.1)
    and `openapi-typescript` (^5).
  - Dev dependencies beyond the Phase 2.1 list, all part of the named tools: `@types/react`, `@types/react-dom`,
    `@types/node`, `@testing-library/jest-dom`, `@testing-library/user-event`, `@eslint/js`,
    `eslint-plugin-react-hooks`, `globals`; the one Radix package is `@radix-ui/react-slot` (Button).
  - `server.fs.allow` was not needed: fixtures are read only by Vitest (through `@fixtures`) and by Node in
    Playwright, never served by the dev server. ESLint forbids importing `golden*`, `results/` or `logs/`.
  - The events route's OpenAPI entry also states its 404 and 422 answers as JSON (FastAPI listed them as
    `text/event-stream`).
  - The Vite proxy target can be overridden with `API_URL` (default `http://127.0.0.1:8000`).
  - Known cosmetic issue: the research-loop edge `verify -> plan` is drawn over the straight edges and is hard to see;
    the cycle count label and the step list carry the same information.
  - The drawn graph sometimes showed no edges at all (2 of 30 repeated browser runs): measured handles were lost
    when a re-render passed new node objects. Nodes now carry a fixed size and explicit handles and are memoised,
    so edges need no DOM measurement; 80 of 80 repeated browser runs passed after the fix. Edges now also render in
    jsdom, so the Vitest setup stubs SVG `getBBox` beside `ResizeObserver`.
- Live part of 7.2 by the product owner: P01_FILED, N01 and E65 completed (0.042485 USD); the cancel was not
  checked by hand (product-owner decision). Status Done; moved to `implemented/`
- Code-review fixes: a failed background poll keeps the run page and its event stream; an answer without the API's
  error body (a gateway 502 or 504) keeps the Idempotency-Key like a network failure; the "Run live" guard is a ref
  set on click, so two clicks before a re-render send one request; `agent.graph._drive` always records the full
  counters, which the typed `RunEventOut` requires.
- React review fixes: query keys get one root per kind (`list`, `detail`, `report`), so no key is a prefix of
  another; a run from the stream's `end` or a cancel's answer cancels the poll in flight before it is cached
  (`putRun`); an `ErrorBoundary` around the page keeps a render error from blanking the app, and the act summary's
  tool list is checked before it is rendered; Vitest renders under `StrictMode`, with new tests for moving between
  runs and for the poll race.
- UX review fixes: the run header carries the answer (both values, the difference and the revising filing, all
  from the report); the step list shows the time of day, opens tool arguments on demand, shows counters only when
  they change and stacks on narrow screens; the comparison row is named "Number comparison (before evidence)"; a
  running run shows its last finished step and counters; a missing fact is one line; "Open replay" is the primary
  action and the live-run note is shown once; "Your runs" shows case titles and short UTC times.
- 2026-12-11: Readability review, no behaviour change: removed dead code (the `lucide-react` dependency, `sseBody`,
  the `ghost` button variant, unused type aliases, `SUPPORT_LABELS`: a claim's support uses the cause labels and
  badge); one `isFinal` for "still running"; time helpers in `lib/time.ts`; `CaseInputsList` and a `Field` row in
  their own files; a shared link class and a `Labeled` label-with-code chip; the step list groups its steps in one
  pass; the live-run start keeps one `retryKey` instead of a key and a flag.
