"""The demo catalog (SPEC-005, Q10): the only cases a visitor may run live.

`datasets/demo/catalog.json` holds, per entry, a title and description for the UI, the full public case input
(validated by `CASE`, so only public keys and ISO dates), and the id of its seeded replay run, if any. The catalog
never holds golden answers. A live run stores the entry's case as its inputs, so it does not depend on which cases
file the case came from.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..pipeline.models import CASE, Case


@dataclass(frozen=True)
class CatalogEntry:
    case_id: str
    title: str
    description: str
    case: Case
    replay_run_id: uuid.UUID | None


def load_catalog(path: Path) -> dict[str, CatalogEntry]:
    """The catalog by case id, in file order. A malformed entry or a duplicate id is an error, never skipped."""
    entries: dict[str, CatalogEntry] = {}
    for raw in json.loads(path.read_text(encoding="utf-8"))["cases"]:
        case = CASE.validate_python(raw["case"])
        cid = case["case_id"]
        if cid in entries:
            raise ValueError(f"duplicate catalog case {cid}")
        replay = raw.get("replay_run_id")
        entries[cid] = CatalogEntry(
            case_id=cid,
            title=str(raw["title"]),
            description=str(raw["description"]),
            case=case,
            replay_run_id=uuid.UUID(replay) if replay else None,
        )
    return entries
