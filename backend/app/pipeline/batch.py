"""The batch loop of `regops investigate` and `regops agent` (SPEC-005 phase 2; their options are in
`app/commands/cases.py` since SPEC-011).

- `run_cases` runs one case at a time: one broken case never stops the batch. An offline cache miss is reported and
  skipped; any other failure is reported and recorded in an error file.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

from .sec_client import OfflineMiss, write_atomic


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
