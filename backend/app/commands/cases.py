"""Options shared by the batch commands `investigate` and `agent`, and the usage-error helper (SPEC-011).

Paths are given relative to the repository root, where the data folders stay, and resolved by `at_root`."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from ..config import ROOT


class Mode(StrEnum):
    live = "live"
    offline = "offline"


Cases = Annotated[list[str] | None, typer.Option("--case", help="Case id; repeat for several.")]
AllCases = Annotated[bool, typer.Option("--all", help="Every case in --cases-file.")]
CasesFile = Annotated[str, typer.Option("--cases-file", help="Cases file, relative to the repository root.")]
ModeOption = Annotated[
    Mode, typer.Option("--mode", help="live: SEC through SecClient (cache first); offline: cache only.")
]
ResultsDir = Annotated[
    str,
    typer.Option(
        "--results-dir",
        help="Where the SEC fetch log and manifest go; point it away from results/ for a replay that needs no cleanup.",
    ),
]


def fail(message: str) -> NoReturn:
    """A usage error: plain text on stderr, exit code 2 (as argparse did)."""
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


def at_root(path: str) -> Path:
    return ROOT / path


def case_ids(cases: list[str] | None, all_cases: bool, cases_file: str) -> list[str]:
    """The selected case ids; an unknown id or no selection is a usage error, before anything runs."""
    known = [c["case_id"] for c in json.loads(at_root(cases_file).read_text(encoding="utf-8"))["cases"]]
    if all_cases:
        return known
    if not cases:
        fail("give --case or --all")
    unknown = [c for c in cases if c not in known]
    if unknown:
        fail(f"unknown case {', '.join(unknown)} in {cases_file}")
    return list(cases)
