"""`regops agent`: strategy C, the LangGraph agent (`app.agent.run.run_batch`).

- `--mode offline` never calls the model provider: `--model live` is refused with it.
- A live-model batch is refused before anything runs when its worst case (cases x the per-run cost limit) exceeds
  `--batch-usd` (default: one run's limit).
- `--run-id` resumes or replays one run and needs `DATABASE_URL` (checkpoints).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated

import typer

from .cases import AllCases, Cases, CasesFile, Mode, ModeOption, ResultsDir, at_root, case_ids, fail


def usd(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation:
        raise typer.BadParameter(f"not an amount: {value!r}") from None


class Model(StrEnum):
    live = "live"
    fake = "fake"


def agent(
    case: Cases = None,
    all_cases: AllCases = False,
    cases_file: CasesFile = "benchmarks/dev/cases.json",
    mode: ModeOption = Mode.offline,
    results_dir: ResultsDir = "var/fetch",
    model: Annotated[
        Model, typer.Option("--model", help="live: the provider (costs money); fake: scripted, free.")
    ] = Model.fake,
    max_cycles: Annotated[int | None, typer.Option("--max-cycles")] = None,
    force_agent: Annotated[bool, typer.Option("--force-agent")] = False,
    run_id: Annotated[
        str | None,
        typer.Option("--run-id", help="Resume or replay this run (needs exactly one case and DATABASE_URL)."),
    ] = None,
    batch_usd: Annotated[
        Decimal | None,
        typer.Option("--batch-usd", parser=usd, help="Cost ceiling for the whole batch (live model only)."),
    ] = None,
    no_checkpoint: Annotated[bool, typer.Option("--no-checkpoint", help="Run without PostgreSQL checkpoints.")] = False,
    out: Annotated[str, typer.Option("--out", help="Report folder.")] = "benchmarks/dev/results/agent",
) -> None:
    """Strategy C: the LangGraph agent."""
    from ..agent.budget import Limits
    from ..agent.run import run_batch, worst_case_usd
    from ..config import get_settings

    if mode is Mode.offline and model is Model.live:
        fail("--mode offline never calls the model provider; use --model fake or --mode live --model live")
    ids = case_ids(case, all_cases, cases_file)
    if run_id and len(ids) != 1:
        fail("--run-id needs exactly one case")
    limits = Limits() if max_cycles is None else replace(Limits(), max_cycles=max_cycles)
    if model is Model.live:
        ceiling = batch_usd if batch_usd is not None else limits.max_cost_usd
        worst = worst_case_usd(len(ids), limits)
        if worst > ceiling:
            fail(f"worst case {worst:.2f} USD exceeds --batch-usd {ceiling:.2f}; raise it explicitly")
    database_url = "" if no_checkpoint else get_settings().database_url.strip()
    if run_id and not database_url:
        fail("--run-id needs DATABASE_URL (checkpoints) and no --no-checkpoint")
    run_batch(
        ids,
        mode=mode.value,
        model=model.value,
        limits=limits,
        run_id=run_id,
        force_agent=force_agent,
        database_url=database_url,
        cases_file=at_root(cases_file),
        out=at_root(out),
        results_dir=at_root(results_dir),
    )
