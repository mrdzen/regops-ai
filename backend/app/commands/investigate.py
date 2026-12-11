"""`regops investigate`: strategy A, the deterministic pipeline (`app.pipeline.investigate.run_batch`).

regops investigate --case P01 --mode live --no-llm
regops investigate --all --mode offline --no-llm --out /tmp/x/cases --results-dir /tmp/x/results
"""

from __future__ import annotations

from typing import Annotated

import typer

from .cases import AllCases, Cases, CasesFile, Mode, ModeOption, ResultsDir, at_root, case_ids, fail


def investigate(
    case: Cases = None,
    all_cases: AllCases = False,
    cases_file: CasesFile = "cases.json",
    mode: ModeOption = Mode.offline,
    results_dir: ResultsDir = "results",
    llm: Annotated[bool, typer.Option("--llm/--no-llm", help="Add the E5 model explanation (live mode only).")] = False,
    stub_llm: Annotated[bool, typer.Option("--stub-llm", help="Labeled stub; plumbing only.")] = False,
    withhold_evidence: Annotated[bool, typer.Option("--withhold-evidence")] = False,
    out: Annotated[str, typer.Option("--out", help="Per-case output folder.")] = "results/cases",
) -> None:
    """Strategy A: the deterministic pipeline (offline replay or live SEC)."""
    if mode is Mode.offline and llm:
        fail("--mode offline never calls the model provider; use --stub-llm (labeled stub) or --mode live --llm")
    ids = case_ids(case, all_cases, cases_file)

    from ..pipeline.investigate import run_batch

    run_batch(
        ids,
        mode=mode.value,
        llm=llm,
        stub_llm=stub_llm,
        withhold_evidence=withhold_evidence,
        cases_file=at_root(cases_file),
        out=at_root(out),
        results_dir=at_root(results_dir),
    )
