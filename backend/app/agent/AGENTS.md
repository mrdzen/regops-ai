# Agent (strategy C) — Agent Guidelines

Use `app.agent` for the researcher loop on top of baseline A (SPEC-002, SPEC-003): it reads more filings to find
evidence and words the cause; it never produces a number or a status of its own. The root `AGENTS.md` applies here
too (Always 9 above all); the pipeline rules are in `backend/app/pipeline/AGENTS.md`.

## Always

1. **MUST take the status only from `investigate.decide`** — `verify` re-runs it unchanged on baseline plus registered
   evidence, and the only allowed move is `insufficient_evidence` → `confirmed_correction`. Any other change raises:
   keep that check, it is how a bug shows up.
2. **MUST start from `investigate.baseline`** (`Runtime.baseline_fn`), the same function strategy A runs, and send
   `no_correction_found` and `not_comparable` down the deterministic path with no model call (unless `force_agent`).
3. **MUST add a tool as a read-only function over `ToolContext`** with a pydantic `_Args` model (unknown keys
   refused, sizes capped), register it in `tools.TOOLS` and describe it in `prompts.TOOL_DESCRIPTIONS`. Resolve every
   accession through `tools._filing` (the case's own CIK, period end ≤ filed ≤ `as_of`) and fetch through
   `tools._charged`, which counts the request against `AGENT_SEC_REQUEST_LIMIT`.
4. **MUST return an expected failure as a typed `ToolResult` error** (`ToolError`, offline cache miss, request
   budget) and let `SecBlocked` and transport failures propagate: they are execution failures, not findings.
5. **MUST check a budget before every model and tool call** (`budget.check_model_call`, `check_tool_call`) and
   charge actual usage after it. Cost is `Decimal`; unset prices use the conservative ceiling and the report says so.
6. **MUST keep `InvestigationState` plain data** that a checkpoint can restore in a new process. The client, the
   model and the clock belong in `graph.Runtime`.
7. **MUST bump `GRAPH_VERSION` when nodes, edges or state keys change, and `PROMPT_VERSION` when a prompt or tool
   schema changes** — both are written into every report, and a stored checkpoint of the old shape must not be
   resumed as if nothing changed.
8. **MUST keep `events.summarize` an allowlist per node**: statuses, routing, tool names and arguments, evidence ids,
   counts and the stop reason. Model text (messages, drafts, claim wording) never enters a run event.
9. **MUST test with `fake.ScriptedChatModel` and synthetic SEC data** (`tests/test_agent_graph.py`); no test calls a
   model provider or sec.gov.

## Ask First

- Ask before changing `Limits` defaults (6 cycles, 20 tool calls, 60 000 tokens, 120 s, 0.20 USD) or
  `AGENT_SEC_REQUEST_LIMIT` (15): they bound the cost of every public demo run.
- Ask before changing `PLAN_SYSTEM`, `REPORT_SYSTEM` or a tool schema: prompt changes move eval scores (eval4 ran
  three C runs on one prompt version).
- Ask before changing `gate_claims`, `quote_check` or `cause_label`: they define the public `quoted` /
  `cited_unverified` contract.
- Ask before any run with `--model live`; name the cases and the `--batch-usd` ceiling.
- Ask before adding a sixth tool or a new graph node; that is spec work.

## Never

- Never give the model a URL argument, a write action, or a filing outside `tools.visible_filings`.
- Never put golden data, an expected outcome, or a number the comparison does not hold into a prompt.
- Never label a claim `supported`: a found quote shows the words are in the source, not that they prove the claim.
- Never keep a claim whose citation is not a registered block filed ≤ `as_of`; `final_gate` drops it and logs why.
- Never let the agent's wording override the deterministic status; on disagreement log it in the limitations.
- Never run `regops agent --mode offline --model live` (refused by design).
- Never import `app.api`, `app.services`, `app.db` or `app.worker` here.

## Validation Commands

From `backend/` (PostgreSQL from `docker compose up -d --wait postgres redis`, with `DATABASE_URL` set):

```bash
uv run pytest tests/test_agent_graph.py tests/test_agent_tools.py tests/test_agent_prompts.py -q
uv run pytest tests/test_agent_run.py tests/test_agent_stream.py -q
uv run pytest tests/test_agent_checkpoint.py tests/test_agent_recovery.py -q    # need DATABASE_URL; fail without it
uv run pytest tests/test_agent_replay.py -q -rs                                 # needs fixtures/raw/, else skips
uv run regops agent --case P02 --mode offline --model fake --out /tmp/regops/agent --results-dir /tmp/regops/results  # needs fixtures/raw/
```

Then run the full root Validation Commands.

## Key Files

| File | When to modify |
|---|---|
| `graph.py` | Nodes and edges, `Runtime`, the claim gate, the report shape, `run_agent` (resume and replay by `run_id`) |
| `tools.py` | The five tools (`list_filings`, `get_financial_facts`, `compare_facts`, `search_filing_sections`, `get_evidence`), argument limits, visibility |
| `prompts.py` | `PLAN_SYSTEM`, `REPORT_SYSTEM`, tool schemas, `ReportDraft` |
| `budget.py` | `Limits`, `Counters`, the checks and the charge |
| `state.py` | `InvestigationState` and its literals (`Routing`, `Goal`, `StopReason`) |
| `events.py` | `Step` and the public summary of a finished node (what the API stores as a run event) |
| `search.py` | Keyword scoring over the baseline's blocks |
| `fake.py` | Scripted models for tests and `--model fake` |
| `run.py` | The batch run behind `regops agent`, the `--batch-usd` refusal |

## Graph

```text
baseline -> route -> plan -> act -> verify -> (plan | report) -> final_gate -> persist
              \-> final_gate   (deterministic path, no model call)
```

- `route`: `insufficient_evidence` → `confirm_and_explain`; `confirmed_correction` → `explain_only` (status locked).
- `plan` is the only node where the model chooses actions; `act` runs them through `tools.call_tool`.
- Only blocks registered by `get_evidence` count for `decide` and may be cited.
- With a checkpointer (LangGraph `PostgresSaver`, tables from Alembic) `run_id` is the thread id: an unfinished run
  resumes from its last finished node, a finished one returns its stored report. A `run_id` is bound to its case.
- `run_agent(on_step=...)` calls back after every node; returning False cancels the run between nodes
  (`RunCancelled`). The worker uses it to write run events.
- On a budget limit or `NO_PROGRESS_CYCLES` empty cycles the loop stops with a reason and the report keeps the
  status `decide` gave.
