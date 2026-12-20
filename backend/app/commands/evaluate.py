"""`regops evaluate`: score results against golden answers. The golden files are read only inside
`app.pipeline.evaluate`; this command passes paths.

    regops evaluate --results benchmarks/dev/results/
    regops evaluate --score benchmarks/eval4
"""

from __future__ import annotations

from typing import Annotated

import typer

from .cases import at_root


def evaluate(
    results: Annotated[
        str, typer.Option("--results", help="Results folder with cases/*.json.")
    ] = "benchmarks/dev/results/",
    score: Annotated[
        str | None,
        typer.Option("--score", metavar="EVAL_DIR", help="Score every run under EVAL_DIR/results/ (SPEC-004)."),
    ] = None,
    baseline: Annotated[str, typer.Option("--baseline", help="Label of the baseline run (strategy A).")] = "a",
    pre_rule: Annotated[
        str, typer.Option("--pre-rule", help="Label of the baseline run before the value rule.")
    ] = "a-1.2",
    candidate: Annotated[
        str, typer.Option("--candidate", help="Strategy the hypothesis criterion is evaluated for.")
    ] = "c",
) -> None:
    """Score results against golden answers (the evaluator is the only reader of golden files)."""
    from ..pipeline import evaluate as ev

    if score:
        ev.score_eval_dir(at_root(score), baseline=baseline, pre_rule=pre_rule, candidate=candidate)
    else:
        ev.evaluate_results(at_root(results))
