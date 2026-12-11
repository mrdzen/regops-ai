"""Batch runs of strategy C, the agent (SPEC-002); the command is `app/commands/agent.py` (SPEC-011).

    uv run regops agent --case <id> --mode live|offline --model live|fake [--max-cycles N]
        [--force-agent] [--run-id ID] [--batch-usd X]

- `--mode offline` reads SEC documents from the cache only and never calls the model provider: `--model live` is
  refused with it, as `--mode offline --llm` is in baseline A.
- `--model fake` is the do-nothing scripted model (no network, no cost); its reports are labelled `fake`.
- A live model batch is refused before anything runs when its worst case (cases x the per-run cost limit) exceeds
  `--batch-usd` (default: one run's limit). Each run's own limits are checked before every call.
- With `DATABASE_URL` set, runs are checkpointed in PostgreSQL and `--run-id` resumes or replays one run.
"""

from __future__ import annotations

from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.postgres import PostgresSaver

from ..pipeline.batch import run_cases
from ..pipeline.chat_model import make_chat_model
from ..pipeline.investigate import load_case
from ..pipeline.models import fetch_case_id
from ..pipeline.sec_client import SecClient
from .budget import Limits, Prices
from .fake import stop_immediately
from .graph import Runtime, report_path, run_agent


def _model(kind: str, limits: Limits) -> tuple[BaseChatModel, str]:
    if kind == "fake":
        return stop_immediately(), "fake"
    return make_chat_model(limits.max_output_tokens), "live"


def worst_case_usd(n_cases: int, limits: Limits) -> Decimal:
    """The most a live batch can cost: every case at its per-run cost limit."""
    return n_cases * limits.max_cost_usd


def run_batch(
    ids: list[str],
    *,
    mode: str,
    model: str,
    limits: Limits,
    run_id: str | None,
    force_agent: bool,
    database_url: str,
    cases_file: Path,
    out: Path,
    results_dir: Path,
) -> None:
    """Run the agent on `ids` one at a time and print one line per case (`regops agent`; the option checks are in
    `app/commands/agent.py`). With `database_url` runs are checkpointed; empty means no checkpoints."""
    prices = Prices.from_env() if model == "live" else Prices(Decimal(0), Decimal(0), True)  # a fake model is free
    spent = Decimal(0)
    with ExitStack() as stack:
        saver = None
        if database_url:
            saver = stack.enter_context(PostgresSaver.from_conn_string(database_url))
            saver.setup()  # the CLI also runs on a database that Alembic never migrated
        else:
            print("note: no checkpoints (DATABASE_URL unset or --no-checkpoint); a crashed run starts over")
        label = _model(model, limits)[1]  # a live model without its settings fails here, before any case

        def one(cid: str) -> None:
            nonlocal spent
            chat = _model(model, limits)[0]
            case = load_case(cid, cases_file)
            client = SecClient(
                offline=(mode == "offline"),
                case_id=fetch_case_id(case),
                run_case=cid,
                results_dir=results_dir,
            )
            rt = Runtime(
                client=client,
                model=chat,
                mode=mode,
                out_dir=out,
                limits=limits,
                prices=prices,
                model_label=label,
            )
            rep = run_agent(case, rt, run_id=run_id, force_agent=force_agent, checkpointer=saver)
            ag = rep["agent"]
            spent += Decimal(ag["cost_usd"])
            print(
                f"{cid} [{mode}/{label}] run_id={rep['run_id']} baseline={rep['baseline_status']} "
                f"status={rep['status']} stop={rep['stop_reason']} cycles={ag['cycles']} tools={ag['tool_calls']} "
                f"sec={ag['sec_requests']} cost={ag['cost_usd']}{'' if ag['prices_known'] else ' (ceiling prices)'}"
            )

        run_cases(ids, one, lambda cid: report_path(out, cid, mode, label).with_suffix(".error.json"))
    if model == "live":
        print(f"batch cost {spent} USD")
