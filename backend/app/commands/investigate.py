"""`regops investigate`: strategy A, the deterministic pipeline (`app.pipeline.investigate.run_batch`).

regops investigate --case P01 --mode live
regops investigate --all --mode offline --out /tmp/x/cases --results-dir /tmp/x/results
"""

from __future__ import annotations

from typing import Annotated

import typer

from .cases import AllCases, Cases, CasesFile, Mode, ModeOption, ResultsDir, at_root, case_ids


def investigate(
    case: Cases = None,
    all_cases: AllCases = False,
    cases_file: CasesFile = "benchmarks/dev/cases.json",
    mode: ModeOption = Mode.offline,
    results_dir: ResultsDir = "var/fetch",
    out: Annotated[str, typer.Option("--out", help="Per-case output folder.")] = "benchmarks/dev/results/cases",
) -> None:
    """Strategy A: the deterministic pipeline (offline replay or live SEC)."""
    ids = case_ids(case, all_cases, cases_file)

    from ..pipeline.investigate import run_batch

    run_batch(
        ids,
        mode=mode.value,
        cases_file=at_root(cases_file),
        out=at_root(out),
        results_dir=at_root(results_dir),
    )
