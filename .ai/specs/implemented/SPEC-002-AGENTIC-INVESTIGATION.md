# SPEC-002: Agentic Investigation

Status: Done
Date: 2026-12-09

Product spec: `.ai/specs/PRODUCT.md` §4 (workflow), §7 (strategies A/B/C), §9
Builds on: Git tag `baseline-a-v1.1` (frozen deterministic pipeline, strategy A, after SPEC-000; same answers as
`baseline-a-v1`)

## TLDR

Add one researcher agent (strategy C) on top of the frozen pipeline. Baseline A runs first and stays the only source
of numbers, pairs and status rules. When it refuses for lack of a confirming disclosure, or confirms without a
cause, a budgeted LangGraph loop lets a model choose read-only tools to find more passages; `investigate.decide`
is then re-run unchanged on the larger evidence registry. On the 69 seen cases only 4 refusals (E10, E13, E16, E45)
can change status, to `confirmed_correction`; every other status, every delta and every pair must stay identical to
`baseline-a-v1.1`.

## Decisions

- **Agent authority: wider evidence, same rules.** The agent fetches more documents and passages;
  `investigate.decide` is re-run unchanged on the larger evidence registry. The agent never sets a status. Seen
  refusals of baseline A (69 seen cases, offline replay of `baseline-a-v1.1`): 12 Item 4.02 rule, 5 single filing
  version, 4 tagging-error flag, 4 strict confirmation, 3 rounding in "previously reported", 2 renames, 1 deliberate
  trap; only the 4 strict-confirmation cases are in reach. New gated rules (e.g. an Item 4.02 notice scoped to other
  periods) are SPEC-003, one at a time, so the state and gate must allow adding them — user (2026-12-10).
- **Framework: LangGraph plus LangChain for the model and tools**, as PRODUCT §4 says. LangGraph owns the graph,
  state and checkpointing; LangChain's chat-model interface (`langchain-openai`) owns model calls, tool binding and
  structured output, so the provider is swapped in one place and CI uses LangChain's fake chat model. Retrieval stays
  our own code over `SecClient` (no LangChain loaders or retrievers). A dry run resolves `langgraph` 1.3.0 and `langchain-openai` 1.8.8 on the repo's Python 3.15.2 —
  user (2026-12-10; replaces the same-day "no LangChain wrappers" choice).
- **Checkpointer: PostgreSQL from the start**, as PRODUCT §4 asks (the SQLite interim was rejected). This spec
  adds `langgraph-checkpoint-postgres`, a `docker-compose.yml` with one PostgreSQL service for local work and a
  PostgreSQL service container in CI. Only LangGraph's checkpoint tables are created here; the application schema
  (investigations, events, reports) stays in SPEC-005 — user (2026-12-10).
- **Model: OpenAI** through `langchain-openai`, with `OPENAI_API_KEY` and `LLM_MODEL` from `.env` as today —
  user (2026-12-10).
- **`src/llm.py` is rewritten onto the same LangChain chat-model interface, as its own phase.** Behaviour must not
  change: same prompt, `LLMReport` schema, one retry, pre-send budget check, `results/llm_runs.jsonl` record,
  `validate_citations`, labelled stub, refusal of `--mode offline --llm`. It is the explanation step only, so
  `--no-llm` output (strategy A) is untouched by construction — user (2026-12-10).
- **Search: keyword only in this spec.** `search_filing_sections` scores blocks from the existing block splitter by
  terms. Embeddings and pgvector are decided in SPEC-003 from run traces that show keyword search missing a
  passage; the tool's signature must not change when vector search is added behind it — user (2026-12-10).
- **Document scope:** the agent may read any filing of the case's CIK filed in `[period end, as_of]` (the same bounds as baseline `candidate_documents`), primary
  document and exhibits, only through `SecClient`. Filings after `as_of` are removed before the agent sees the
  list. No other CIK, no free-form URL. At most 15 extra SEC requests per case on top of baseline A (seen replay:
  6–26 per case, median 12), inside the existing 60 per case / 200 per run budgets — user (2026-12-10).
- **Routing after baseline A:** `insufficient_evidence` → full agent loop, then `decide` again;
  `confirmed_correction` → agent searches for the cause only, status and numbers locked; `no_correction_found` and
  `not_comparable` → no agent, report says `routing: deterministic` and that no model was called. A forced mode
  runs the agent on every case for the SPEC-004 comparison — user (2026-12-10).
- **Run budgets (configurable defaults, PRODUCT §4):** 6 research cycles, 20 tool calls, 60k tokens, 120 s wall
  clock, $0.20 per run. Checked before every model and tool call. On any limit the loop stops, a partial report is
  saved with the stop reason (`budget_exhausted`, `no_progress`, `timeout`) and the status stays as baseline A
  gave it — user (2026-12-10).
- **Development data and spend:** develop only on the 69 seen cases; golden files stay readable only by
  `src/evaluate.py`; tests and CI use a fake chat model and cached fixtures (no network, no cost); every live model
  batch is asked for first with its cases and a cost ceiling; seen results are labelled "seen" and never quoted
  as accuracy — user (2026-12-10).
- **Strategy B (one-shot RAG) is not built here.** With "wider evidence, same rules" a fixed search plus one
  generation cannot move a status beyond baseline A, so it would differ only in the explanation text. This spec
  records the cycle number of every finding and keeps the cycle limit configurable (1 gives a single-pass agent
  run). Whether a classical one-shot baseline is still needed, and the matching PRODUCT §7 edit, is decided in
  SPEC-004 — user (2026-12-10).
- **Derived from "same rules" (code facts, `baseline-a-v1.1`):**
  - `confirming_evidence` accepts a passage only from the revising filing, the correction-table filing or a
    post-period Item 4.02 8-K. Agent passages from other filings can support a cause claim but can never confirm.
  - Baseline retrieval reads only the primary document of those filings and keeps the 12 best-scored blocks
    (`MAX_CHUNKS`); E10 and E45 both hit that cap. The agent's reach is therefore: blocks beyond the top 12 and
    exhibits of the same accessions — `src/retrieve_evidence.py`, `src/investigate.py`.
  - The compared pair is never changed by the agent. `get_financial_facts` and `compare_facts` are read-only views
    over the facts baseline A extracted; `compare_facts` returns the pure `compare` result for the model's
    information and does not feed the decision. Extracting facts from more filings changes which numbers are
    compared, so it is a SPEC-003 candidate, not part of this spec.
  - Status can move only when baseline A's comparison is `candidate_discrepancy` with no quality flag and no
    business-combination signal. For the other refusals (Item 4.02 block, single version, tagging flag) the loop
    runs for explanation and for traces that SPEC-003 rules will be designed from; `decide` returns the same status
    whatever is added.
- **Cause label:** a cause claim whose citations pass the ID / date / locator check is `cited_unverified`, never
  `supported`; `supported` (PRODUCT §5) is reserved for the semantic check of SPEC-003. No cause or a failed
  citation → `unknown`.
- One researcher agent; deterministic nodes own numbers, comparability, the as-of filter and budget transitions —
  PRODUCT §4.
- Baseline A behaviour is not modified: the agent reuses `extract_case`, `select_pairs`, `compare`, `retrieve` and
  `decide` as they are at `baseline-a-v1.1`; the only edit to `src/investigate.py` is the behaviour-neutral
  extraction of `baseline()` (Approach), approved by the user (2026-12-10) — `AGENTS.md` Ask First, SPEC-001.
- Agent code lives in a new package `src/agent/`; restructuring into `backend/` stays in SPEC-005 — PRODUCT §3.1.
- Semantic support of a cited claim (does the passage really say it) is SPEC-003; SPEC-002 only checks that citations
  exist, are filed ≤ `as_of` and resolve locally (`llm.validate_citations`) — PRODUCT §9.
- A/B/C measurement on unseen cases is SPEC-004; this spec makes no accuracy claim — PRODUCT §3.1.

## Problem

Baseline A refuses 31 of the 69 seen cases and never states a cause. It reads a fixed document set once, with fixed
search terms and a 12-block cap, and cannot react to what it found. PRODUCT §1 states the hypothesis that an adaptive
search raises confirmed coverage without adding wrong answers; nothing in the repo can test it yet: there is no
graph, no tool layer, no run budget, no persisted run state.

## Approach

New package `src/agent/`. Two baseline files are touched, both without a status or number change: `src/llm.py` (Phase 5; its run
record's cost accounting is now the agent's, see Phase 5)
and `src/investigate.py`, where the body of `run()` up to the report dict is extracted into
`baseline(case, client, withhold) -> dict` and `run()` calls it (Phase 2.1). The agent's `baseline` node calls the
same function, so strategies A and C cannot drift apart. Accepted only if the offline replay of the four seen case
files is identical to `baseline-a-v1.1`.

```text
baseline ──► route ──► plan ──► act ──► verify ──► (plan | report) ──► final_gate ──► persist
                └────────────────────────────────────► report (deterministic path)
```

| Node | Kind | Does |
|---|---|---|
| `baseline` | deterministic | Calls `investigate.baseline` (extraction, pair selection, the baseline's own fallbacks, `retrieve`, `decide`; no file write). Stores facts, comparison, evidence, filings visible at `as_of`, baseline status. |
| `route` | deterministic | Decisions → Routing. Sets `routing` (`deterministic` / `adaptive_agent`), `goal` (`confirm_and_explain` / `explain_only`) and `status_can_move`. |
| `plan` | model | Sees the comparison, the refusal reason, the visible filing list, evidence found so far (ids + excerpts) and the remaining budget. Returns tool calls or "stop". Never sees golden data. |
| `act` | deterministic | Validates and executes the tool calls, charges budgets, appends findings with the cycle number. |
| `verify` | deterministic | Adds new passages to the registry; if `status_can_move`, re-runs `decide(cmp, baseline_evidence + agent_evidence, …)`; detects no progress; picks the next edge from evidence and budget. |
| `report` | model (skipped on the deterministic path) | One structured call: cause claims with evidence ids, missing evidence, limitations. May not output numbers or a status. |
| `final_gate` | deterministic | Drops every claim with an unknown, post-`as_of` or unresolvable citation and every uncited claim; sets the cause label; copies numbers only from the `Comparison`. |
| `persist` | deterministic | Writes `results/agent/<case_id>.<mode>.json` (live model) or `<case_id>.<mode>.<label>.json` (other models, e.g. `fake`) once per `run_id` (atomic replace). |

**Tools** (pydantic arguments and results; all read-only; results size-capped):

| Tool | Arguments | Returns | Guards |
|---|---|---|---|
| `list_filings` | forms?, filed_from?, filed_to? | accession, form, filed, items, primary doc | only the case's CIK; only `period end ≤ filed ≤ as_of` |
| `get_financial_facts` | accession? | baseline facts with provenance | read-only view |
| `compare_facts` | two fact ids | pure `compare` result | does not feed the decision |
| `search_filing_sections` | accession, document?, query terms (≤ 8), top_k (≤ 8) | evidence id, block index, kind, score, 300-char excerpt; the filing's text documents | accession must be in the visible list; a non-primary document must be a text document in the filing's index (EDGAR index pages, viewer pages and the full submission `.txt` excluded); the primary document stays searchable when the index is not cached; counts against the 15-request budget |
| `get_evidence` | block references (≤ 4): accession, document?, block index — stateless, so a resumed run needs no in-memory map | full block (≤ 1,500 chars) registered as `Evidence` | same; stable id; locator keeps the baseline `<doc>#block=N;char=M` form that `validate_citations` checks. Only registered blocks reach `decide` |

- Search reuses the baseline block splitter (`retrieve_evidence._blocks`) and scores blocks by the supplied terms;
  no embeddings.
- Evidence ids: a block of a primary document keeps the baseline id formula, so the same block has one id; a block
  of another document adds the document name to the hash (the baseline formula would collide across documents of one
  accession).
- A tool error (bad argument, `OfflineMiss`, budget) is returned to the model as a typed error result, never raised
  into the graph; SEC transport failures stop the run with execution status `failed`, not a business status.
- State (`InvestigationState`, typed): `run_id`, case, `as_of`, visible filing ids, facts, comparison, evidence
  registry, findings (evidence id, cycle, tool, query), open questions, counters (cycles, tool calls, SEC requests,
  tokens, cost), errors, baseline status, status, routing, stop reason.
- Stop reasons: `evidence_sufficient`, `model_stopped`, `budget_exhausted`, `no_progress` (two consecutive cycles
  with no new evidence id, counting ids surfaced by search hits as well as registered blocks), `timeout`,
  `deterministic_path`.
- The report call returns its draft through a `submit_report` tool call (same mechanism as planning), so one fake
  model drives both calls in tests. Its schema has no status or number fields.
- `decide` is re-run only for goal `confirm_and_explain` (baseline `insufficient_evidence`); for every other goal the
  status is locked. The graph raises if `decide` ever returns something other than the baseline status or
  `confirmed_correction`.
- Runtime objects (SEC client, model, clock, limits, prices) live in `graph.Runtime`, never in the state, so a
  checkpoint holds data only.
- Report = the baseline report fields plus `baseline_status`, `status`, `status_changed_by` (`null` or
  `agent_evidence`), `routing`, `stop_reason`, `cause` (`cited_unverified` / `unknown` + claims), `agent` (cycles,
  tool calls, SEC requests, tokens, cost, findings), model / prompt / graph versions.
- Checkpointing: LangGraph `PostgresSaver`, `thread_id = run_id`. A re-run with the same `run_id` resumes after the
  last completed node. Node re-execution is safe: SEC reads are cache-first and `persist` is an atomic replace.
- CLI: `uv run python -m src.agent.run --case <id> --mode live|offline --model live|fake [--max-cycles N]
  [--force-agent] [--run-id ID]`. `--mode offline --model live` is refused, as in baseline A.

**Rejected alternative:** let the model emit the final status with the deterministic status as a "check" — rejected:
it turns a wrong model reading into a wrong published answer and breaks Always 8 and 9.

## Invariants Touched

| Invariant (AGENTS.md → Always) | How it stays intact |
|---|---|
| 3. Money is `Decimal` | The agent produces no numbers. State serialisation round-trips `Decimal` (Phase 0 test). |
| 4. SEC HTTP only through `SecClient` | Tools take a `SecClient`; the tool schema has no URL argument. Test: sockets blocked, offline. |
| 5. Pure compare | `compare_facts.py` untouched; the tool calls `compare` and returns its result. |
| 7. Two sources | The pair comes only from baseline A. |
| 8. Deterministic decision | `decide` is the only writer of the status; it is called with a larger evidence list, nothing else. |
| 9. LLM only explains | Widened deliberately: the model may also choose read-only tool calls. It still cannot change a number or a status and cannot cite outside the registry. `AGENTS.md` Always 9 is reworded in Phase 6 (ask first). |
| 10. As-of inclusive | The visible filing list is built once with `filter_as_of`; tools resolve accessions only against it; `validate_citations` re-checks dates. |

## Eval Predictions

Seen cases only (development set). No unseen prediction is scored here; SPEC-004 does that.

| Case | Today (`baseline-a-v1.1`) | Expected with the agent | Why |
|---|---|---|---|
| E10, E13, E16, E45 | `insufficient_evidence` (values differ, no confirming passage) | `confirmed_correction` or unchanged; no count predicted | Only cases where `decide` can change. Every flip is read against its passage by a person before it is accepted. |
| 12 Item 4.02 refusals (E02, E03, E07, E12, E19, E20, E24, E30, E31, E39, E44, E46) | `insufficient_evidence` | must not move | The 4.02 rule is unchanged. |
| P01, P01_PRE, E09, E28, E29 | `insufficient_evidence` (single version) | must not move | The agent adds no facts. |
| C08, E15, E26, E42 | `insufficient_evidence` (tagging flag) | must not move | The flag short-circuits `decide`. |
| 25 `confirmed_correction` | confirmed | must not move; same delta and pair | Status locked; cause only. |
| 13 `no_correction_found`, 6 `not_comparable` (incl. `N01_TRAP`) | as is | must not move; no model call | Deterministic path. |

## Phases

### Phase 0: Dependencies and PostgreSQL
- [x] 0.1 Add `langgraph`, `langchain-openai`, `langgraph-checkpoint-postgres`, `psycopg[binary]` to `pyproject.toml`;
  refresh `uv.lock`; confirm resolution on Python 3.12 (CI) and 3.15 (local) — tests: existing suite unchanged.
- [x] 0.2 `docker-compose.yml` with one PostgreSQL service; `DATABASE_URL` in `.env.example`; PostgreSQL service
  container and `DATABASE_URL` in `.github/workflows/ci.yml`.
- [x] 0.3 `tests/conftest.py` fixture `pg_checkpointer`: **fails** with the `docker compose` hint when `DATABASE_URL`
  is unset or PostgreSQL is unreachable, locally and in CI; never skips (user, 2026-12-10: Docker is always there,
  so the PostgreSQL tests always run; the first version skipped locally) — tests:
  `tests/test_agent_checkpoint.py::test_roundtrip_decimal_and_models`, `::test_missing_database_fails_instead_of_skipping`
  (negative).

### Phase 1: Tools and search (no model)
- [x] 1.1 `src/agent/tools.py`, `src/agent/search.py` — tests `tests/test_agent_tools.py`: listing hides filings after
  `as_of` and before the period end; unknown accession, other CIK's accession, document not in the index and
  oversized arguments are refused (negative); 16th SEC request refused; `OfflineMiss` becomes a typed error;
  sockets blocked.
- [x] 1.2 Evidence ids: primary-document block id equals the baseline id; exhibit block ids differ from primary ones —
  tests: `::test_evidence_id_matches_baseline`, `::test_exhibit_id_does_not_collide`.

### Phase 2: Graph with a fake model
- [x] 2.1 Extract `investigate.baseline` (pure move; offline replay of the four seen case files identical before any
  agent code uses it); `src/agent/state.py`, `src/agent/graph.py` — tests `tests/test_agent_graph.py`:
  routing table (four statuses); deterministic path makes zero model calls; `--force-agent` overrides.
- [x] 2.2 Budgets and stop reasons — tests: each limit (cycles, tool calls, tokens, cost, time with an injected clock)
  stops with its own reason and a partial report; `no_progress` after two empty cycles.
- [x] 2.3 Decision invariance — tests: with an adversarial fake model (cites every block, requests post-`as_of` and
  foreign accessions, returns numbers and a status in free text) the status is the baseline status or the allowed
  move, delta and pair are identical, and nothing invalid reaches the report; synthetic case where a 13th block
  satisfies `confirming_evidence` flips to `confirmed_correction`; the same block from a non-revising filing does
  not (negative).
- [x] 2.4 Final gate — tests: unknown id, post-`as_of` id and uncited claim are removed and the cause becomes
  `unknown`; prompt injection inside a block does not change tool validation.
- [x] 2.5 Fixture-backed replay — test `tests/test_agent_replay.py` (skips without `fixtures/raw/`): for every case in
  `cases.json`, the agent run with a "stop immediately" fake model reproduces the baseline status, delta and pair.

### Phase 3: Persistence and recovery
- [x] 3.1 `PostgresSaver`, `run_id` as thread id — tests `tests/test_agent_recovery.py`: a run interrupted after `act`
  resumes from the checkpoint, makes no repeated model call for completed nodes and writes one report; a second
  start with a finished `run_id` returns the stored result without model calls (negative: a different `run_id`
  starts fresh).
- Design details settled in phase 3: `run_agent` reads the thread's checkpoint first. No checkpoint: a fresh run.
  Unfinished: resume from the last completed node (`invoke(None)`); the interrupted node runs again, and a re-run
  `act` reads documents from the SEC cache, so no request is charged twice. Finished: the stored report, nothing runs.
  A `run_id` is bound to its case and `force_agent`; reuse with either changed raises. The time budget counts wall
  time from the run's start, so a run resumed after a long gap stops with `timeout` and still writes its report.

### Phase 4: Live model and the seen development batch
- [x] 4.1 `src/chat_model.py` (LangChain `ChatOpenAI` factory, token and cost accounting from response usage, pre-call
  budget check with the price ceiling), `src/agent/run.py` CLI — tests: cost accounting and the pre-call refusal
  with the fake model; `--mode offline --model live` refused.
- Design details settled in 4.1: `src/chat_model.py` builds `ChatOpenAI` (output capped at `max_output_tokens`,
  `store=False`, one retry, 60 s timeout) and reads token usage from the response (estimate when absent); the token
  estimate moved there from `budget.py` so phase 5 can share it. The CLI refuses a live-model batch whose worst case
  (cases x per-run cost limit) exceeds `--batch-usd` (default: one run's limit), refuses `--run-id` with several
  cases or without `DATABASE_URL`, and prices a fake model at zero. `--all`, repeated `--case`, `--no-checkpoint`,
  `--out` and `--results-dir` added; a failing case is written as `<case>.<mode>.error.json`, as in baseline A.
- [x] 4.2 Live batch 1, **asked for first**: E10, E13, E16, E45, two confirmed cases and two Item 4.02 refusals; ceiling
  $1.60 and 120 new SEC requests. Review each trace and each flip against its passage (never against golden files).
- Live batch 1 results (2026-12-10, `gpt-5.4-mini-2026-03-17`, **seen cases, not an accuracy figure**): $0.2126 of
  $1.60, 4 new SEC requests, no errors, no budget stop.
  - E16 flipped to `confirmed_correction` (stop `evidence_sufficient`, 3 cycles). Read against its passage: block 376
    of the revising 10-K is a restatement table for September 30, 2024 with "As Reported (14,384,526) / Adjustments
    (2,769,719) / As Restated (17,154,245)", the comparison's two values and its delta. Correct.
  - E11, E14 (`confirmed_correction`, status locked) and E12, E19 (Item 4.02 refusals) did not move, as predicted.
  - E45 did not flip although the agent registered the right passage: block 558 of the revising 10-K/A, "Year ended
    December 31, 2024 | As Previously Stated 3,154,207 | Restatement Adjustments (1,392,298) | As Restated 1,761,909".
    `confirming_evidence` refuses it on wording: the hint word "loss" is absent ("Net income") and the table says
    "previously stated", not "previously reported".
  - E10 did not flip: block 33 of the revising 10-Q is an "As reported / Correction / As revised" table for the period,
    but none of the `STRONG` correction phrases appears in it ("correction" alone is not one).
  - E13 did not flip: the agent registered only a footnote ("Also restated as presented in Note 1") without the line.
  - Tool errors the model caused: search terms over 60 characters (2), accessions outside the visible list (2), a
    block index past the document end (1); all returned as typed errors.
  - Finding: the wider search works (the right table was found in E16, E45 and E10); the word-based rule is now the
    limit. A value-based check (the comparison's values and delta appear in a correction table of an accepted
    source) would accept E45 and E10. It changes `decide` (Ask First).
  - Decision (product owner, 2026-12-10): the value-based check moves to SPEC-003. SPEC-002 keeps `decide`
    unchanged, so strategies A and C share one rule and A stays frozen as `baseline-a-v1.1` for SPEC-004.
- [x] 4.3 Prompt or tool fixes from 4.2 with tests; at most one more asked-for batch.
  - Prompt `agent-v2`: the plan prompt states the search limits (taken from the `SearchArgs` constants, so they
    cannot drift), forbids guessed accessions (E10 asked for an accession that exists nowhere in the case data) and
    says block numbers come from search hits of the same document (E14). The plan context lists the visible filings
    (period end <= filed <= as_of, earliest 40, with a truncation flag); `list_filings` and the context share one
    `visible_filings` helper. Tests `tests/test_agent_prompts.py` (limits match the schema; filings before the period
    end or after `as_of` never listed; cap). No second live batch: these errors did not change any outcome.

### Phase 5: `src/llm.py` on the LangChain interface
- [x] 5.1 Replace the direct OpenAI call with `src/chat_model.py` + structured output; keep prompt, schema, retry,
  budgets, run record, stub and labels — tests `tests/test_llm_step.py` with the fake model: valid output, one retry
  on a schema failure, second failure recorded, budget guard blocks the call (negative), run record fields unchanged.
- [x] 5.2 Offline replay of the four seen case files with `--no-llm` identical to `baseline-a-v1.1`.
- Design details settled in phase 5: `OpenAILLM(chat=None, runs=None)` builds the live model with
  `make_chat_model` unless a chat model is given, and uses `with_structured_output(LLMReport, include_raw=True)`
  (strict JSON schema for OpenAI, tool calling for the fake). Prompt, schema, the single retry, the budget guard and
  the run record keys are unchanged; the record's `status` now holds the provider's status or finish reason (it held
  the Responses API status). `RUNS` is resolved at call time. The three SPEC-000 tests that patched the old OpenAI
  client (`tests/test_audit_fixes.py`) now drive a scripted model that raises; the asserted behaviour is the same.
  The live structured-output call has not been run (no `--llm` run asked for).
- One cost accounting for E5 and the agent (user, 2026-12-10, after the cleanup review): `Prices`, the price ceiling
  and `usage_tokens` moved to `src/chat_model.py`, and `llm.py` uses them instead of its own copies. This changes the
  E5 run record on purpose, never a status or a number in the report: a reply without token usage is charged an
  estimate (`usage_reported: false`) instead of a null cost; unless both price variables are set, the ceiling prices
  the call (`prices_known: false`; one set price is no longer mixed with the ceiling); so every reply's cost counts
  against the spike budget in `results/llm_runs.jsonl`. The pre-send estimate rounds tokens up, as the agent does.
  Tests: `tests/test_llm_step.py` (no usage, unknown or partial prices, known prices).

### Phase 6: Documentation
- [x] 6.1 `AGENTS.md` (Task Router, Commands, Architecture, Always 9 wording), `.ai/skills/review-gate` checklist rows
  for the agent — asked for first where the file says so (approved 2026-12-10).
- [x] 6.2 List the `PRODUCT.md` differences for the product owner (cause label, vector search timing, strategy B); no
  edit without approval. See "PRODUCT.md Differences" below; the product owner approved status notes (PRODUCT.md v1.4).

## Code Review (2026-12-10)

A correctness review of the whole branch found five problems, fixed with tests:

- A filing index that is not JSON (a 404 page, an empty or malformed body) crashed the run; it is now the typed tool
  error `not_found`, and search still reads the primary document.
- The report context was cut at 24,000 characters as a string, which broke the JSON and dropped the agent's evidence
  first; it now puts agent evidence first, keeps whole items only and counts the rest in `evidence_omitted`.
- The pre-call token estimate left out the bound tool schemas, which are billed as input; `request_tokens` adds them
  (plan and report calls).
- A fake-model report overwrote a live one (same file name); a model other than `live` now writes
  `<case_id>.<mode>.<label>.json`, and the error file follows the same name.
- `list_filings(forms=["10-K"])` hid `10-K/A`; a form filter now also matches its `/A` amendment.

Known limitations kept (accepted, not fixed in SPEC-002):

- A failed case writes `<case>.<mode>.error.json` but leaves an earlier successful report next to it; read the error
  file before scoring.
- The CLI's printed batch cost adds the stored cost of a replayed finished run, and a resume does not check that
  `--model` or `--max-cycles` match the stored run.
- `list_filings` has no offset: with more than 100 visible filings the middle ones are reached only by date filters.
- `max_retries=1` in `make_chat_model`: a timed-out call can be retried once inside the provider client, beyond the
  pre-call time and cost checks, and the retried request is not charged.
- `model_calls_made` is derived from the routing, so it is true for an adaptive run whose first call was refused.

## PRODUCT.md Differences (status notes added to PRODUCT.md v1.4 with product-owner approval, 2026-12-10)

| PRODUCT.md | SPEC-002 as built | Where it is decided |
|---|---|---|
| §4 initial RAG with embeddings and pgvector | Keyword search over the baseline block splitter; no embeddings | SPEC-003, from run traces where keyword search missed |
| §4 a cause claim needs a source that actually supports it | Citations checked for registry, date and locator only; a kept cause is labelled `cited_unverified`, never `supported` | SPEC-003 (semantic check) |
| §7 strategy B, one-shot RAG | Not built | SPEC-004 |
| §4 completion condition, confirmed change | `decide` unchanged: word-based confirming rule; live batch 1 showed it refuses exact correction tables (E45, E10) | Value-based check in SPEC-003 (user, 2026-12-10) |
| §4 state: idempotent writes of the result and run events | Checkpoints and one atomically replaced report per run; no `run_events` | SPEC-005 (events) |

## Risks

| Scenario | Severity | Wrong-answer type | Mitigation | Residual risk |
|---|---|---|---|---|
| Wider search surfaces a block of the revising filing with correction words, the period date and the concept words that is about another matter; `confirming_evidence` accepts it | High | false confirmation (the delta itself is real: two comparable filings differ) | Rule unchanged, so no new class of error; the report marks `status_changed_by: agent_evidence`; every seen flip is read by a person; SPEC-004 scores these separately | The word-based rule is known to be brittle (SPEC-001). A "compared values appear in the passage" check is a SPEC-003 candidate |
| Model cites a passage that does not say what the claim says | Medium | unsupported cause | Label `cited_unverified`, never `supported`; numbers never come from the model | Readers may over-trust a cited cause until SPEC-003 |
| Instruction hidden in a filing steers the tool calls | Medium | none (wasted budget) | Tools validate every argument against the visible list; no URL argument; budgets | Search may be misdirected |
| Development on seen cases fits the prompts to them | Medium | inflated expectation | Seen results never quoted as accuracy; golden files unread; SPEC-004 uses new cases | Unknown until SPEC-004 |
| LangGraph serialisation alters `Decimal` or model objects on resume | Medium | wrong delta after recovery | Phase 0 round-trip test; numbers in the report are re-read from the `Comparison` object and compared with a fresh baseline run in the recovery test | Low |
| Live batch exceeds SEC or cost budgets | Low | none | Per-run and per-batch ceilings checked before each call; `SecClient` budgets unchanged | Low |
| PostgreSQL absent, tests silently skipped | Low | none | The fixture fails instead of skipping, locally and in CI, with the `docker compose` hint | None |

## Done Criteria

- `uv run pytest -q` green; skips stated; PostgreSQL-backed tests run locally (Docker) and in CI, never skipped.
- `ruff check .`, `ruff format --check .` and `mypy` clean with no new exceptions; `src/agent/` fully typed (SPEC-000).
- Offline replay of the four seen case files with `--no-llm` identical to `baseline-a-v1.1` (statuses, deltas, pairs,
  limitations).
- Agent run over `cases.json` with the "stop immediately" fake model reproduces every baseline status.
- One recovery scenario passes against PostgreSQL.
- Live batch 1 done and reviewed, or explicitly skipped by the user; results labelled "seen".
- `review-gate` PASS on each phase.

## Implementation Status

| Phase | Status | Date | Notes |
|---|---|---|---|
| 0. Dependencies and PostgreSQL | Done | 2026-12-10 | 4 direct deps (87 packages locked; imports checked on 3.12 and 3.15); `docker-compose.yml` (postgres:17 on 127.0.0.1:55432); CI service container; `Decimal` and pydantic models round-trip through `PostgresSaver` with no deserialization warnings; 439 passed, 0 skipped locally; without `DATABASE_URL` the round-trip test skips locally and fails in CI |
| 1. Tools and search | Done | 2026-12-10 | `src/agent/tools.py`, `src/agent/search.py`; 28 tests (synthetic SEC client, sockets blocked); 467 passed, 0 skipped. Offline check on seen case E45: all 12 baseline blocks reproduced with identical ids and text, search surfaced relevant blocks beyond the baseline top 12, 0 network requests |
| 2. Graph with a fake model | Done | 2026-12-10 | `investigate.baseline()` extracted: offline replay of all 69 seen cases byte-identical to the previous code (every output file except the start time). `src/agent/{budget,state,prompts,fake,graph}.py`; 17 graph tests + 7 fixture-backed replay tests (agent with a do-nothing model reproduces every `cases.json` status, delta and pair; zero model calls on the deterministic path); 491 passed, 0 skipped |
| 3. Persistence and recovery | Done | 2026-12-10 | `run_agent` resumes or replays by `run_id` through `PostgresSaver`; 3 tests in `tests/test_agent_recovery.py` (crash in the cycle-2 model call: resume makes no second baseline and no repeated cycle-1 call, writes one report with the fresh delta; finished `run_id` returns the stored report with 0 model calls; a new `run_id` starts fresh; reuse for another case or `force_agent` refused); no deserialization warnings (`-W error`); 494 passed, 0 skipped |
| 4. Live model and the seen batch | Done | 2026-12-10 | 4.1 done: `src/chat_model.py`, `src/agent/run.py`; 8 tests in `tests/test_agent_run.py` (factory needs key and model, caps output, no storage; usage from the response else estimated; Decimal cost from usage; unknown prices use the ceiling and refuse before the call; `--mode offline --model live` and an over-ceiling batch refused before any model is built; fixture-backed offline fake run). Offline fake CLI run on P02 and N01_TRAP with PostgreSQL checkpoints, then a replay by `--run-id`: same report, no warnings. 502 passed, 0 skipped. 4.2 done (seen, $0.21, 4 SEC requests): E16 flipped correctly; E45 and E10 found the right table but the word rule refused it; locked and 4.02 cases unchanged; 4.3 done: prompt `agent-v2` (search limits, visible filings, no guessed accessions), 3 tests; 505 passed, 0 skipped |
| 5. `src/llm.py` on LangChain | Done | 2026-12-10 | 6 tests in `tests/test_llm_step.py` (valid output, one retry after a schema failure, second failure recorded with no third call, budget guard blocks the call, record keys unchanged, live factory used by default); offline `--no-llm` replay of all 69 seen cases identical to `baseline-a-v1.1` (every file except the start time); `--stub-llm` path unchanged; 511 passed, 0 skipped |
| 6. Documentation | Done | 2026-12-10 | `AGENTS.md` (Always 9 reworded for the agent, Ask First / Never for `--model live`, Validation, Task Router, Commands, Environment, Architecture item 7); review checklist section 5a; PRODUCT.md differences listed in this spec; PostgreSQL tests now fail instead of skipping, locally too |

## Changelog

### 2026-12-09
- Skeleton with Open Questions

### 2026-12-10
- Status: Done; moved to `.ai/specs/implemented/` (user)
- One cost accounting for E5 and the agent (`chat_model.Prices`, `usage_tokens`); E5 run record gains
  `prices_known` and `usage_reported`, and its cost is never null for a reply
- Cleanup review (no behaviour change): documents and filing indexes read once per run, not once per cycle; one
  citation rule (`llm.invalid_citations`) for E5 and the agent; tool dispatch from one table; dead state removed
- Code review fixes: index errors, report context, token estimate, report file names, amendment forms
- PRODUCT.md v1.4: SPEC-002 status notes in §4, §7, §10 (product-owner approval)
- Phase 6 done: AGENTS.md, review checklist, PRODUCT.md differences; PostgreSQL tests never skip
- Phase 5 done: `src/llm.py` on the LangChain chat-model interface
- Phase 4.3 done: prompt agent-v2 and visible filings in the plan context; phase 4 done
- Value-based confirmation check moved to SPEC-003; `decide` unchanged in SPEC-002
- Phase 4.2 done: live batch 1 on 8 seen cases; one correct flip (E16); rule wording limits E45 and E10
- Phase 4.1 done: live chat-model factory and the agent CLI; live batch not run
- Phase 3 done: resume and replay by `run_id` with the PostgreSQL checkpointer
- Phase 2 done: graph, budgets, stop reasons, final gate, shared `investigate.baseline()`; shared `no_network` test fixture
- Phase 1 done: five read-only tools and keyword search; `get_evidence` takes block references; index pages excluded
- Phase 0 done: dependencies, PostgreSQL (local and CI), checkpoint round-trip tests
- Q1 resolved: wider evidence, same rules
- Q2 resolved: LangGraph plus LangChain for model and tools (first answer "no LangChain wrappers" revised)
- Q3 resolved: PostgreSQL checkpointer now
- Status: Ready; `investigate.baseline()` extraction approved
- Rebased on `baseline-a-v1.1` (SPEC-000 merged meanwhile); ruff / mypy added to Done Criteria
- Open Questions closed; design, predictions, phases and risks written
- Q10 resolved: strategy B not built here; decision moved to SPEC-004
- Q9 resolved: seen cases only, fake model in CI, live batches on request
- Q8 resolved: PRODUCT §4 budgets as defaults
- Q7 resolved: route by baseline status
- Q6 resolved: same-CIK filings after the period, exhibits included, +15 requests
- Q5 resolved: keyword search now, vector search in SPEC-003
- Q4 resolved: OpenAI via LangChain; `src/llm.py` migrated in a separate phase
