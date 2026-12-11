"""Shared command-line pieces of the batch tools `regops investigate` and `regops agent` (SPEC-005 phase 2).

- `case_options` is the parent parser for the options both tools take: which cases, from which file, in which mode,
  and where the SEC fetch log and manifest go. Paths are resolved from the repository root.
- `case_ids` turns those options into a list of case ids; an unknown id is a usage error, before anything runs.
- `run_cases` runs one case at a time: one broken case never stops the batch. An offline cache miss is reported and
  skipped; any other failure is reported and recorded in an error file.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from ..config import ROOT
from .sec_client import OfflineMiss, write_atomic


def case_options() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--case", action="append", default=[], help="case id; repeat for several")
    p.add_argument("--all", action="store_true", help="every case in --cases-file")
    p.add_argument("--cases-file", default="cases.json")
    p.add_argument("--mode", choices=["live", "offline"], default="offline")
    p.add_argument(
        "--results-dir",
        default="results",
        help="where the SEC fetch log and manifest go; point it away from results/ for a replay that needs no cleanup",
    )
    return p


def case_ids(ap: argparse.ArgumentParser, a: argparse.Namespace) -> list[str]:
    known = [c["case_id"] for c in json.loads((ROOT / a.cases_file).read_text(encoding="utf-8"))["cases"]]
    if a.all:
        return known
    if not a.case:
        ap.error("give --case or --all")
    unknown = [c for c in a.case if c not in known]
    if unknown:
        ap.error(f"unknown case {', '.join(unknown)} in {a.cases_file}")
    return list(a.case)


def write_case_error(path: Path, case_id: str, e: Exception) -> None:
    """Record a case that failed inside a batch run (the batch goes on)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps({"case_id": case_id, "error": f"{type(e).__name__}: {e}"}))


def run_cases(ids: list[str], run_one: Callable[[str], None], error_path: Callable[[str], Path]) -> None:
    for cid in ids:
        try:
            run_one(cid)
        except OfflineMiss as e:
            print(f"{cid}: OFFLINE MISS (fixture not cached): {e}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001 - one broken case must not stop the batch; recorded as error
            print(f"{cid}: ERROR {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
            write_case_error(error_path(cid), cid, e)
