"""Recompute the eval3 aggregates from the frozen score artifact (read-only; SPEC-001 phase 3).

Run: uv run python scripts/eval3_erratum.py
Reads only spikes/001-sec-edgar/eval3/score.json (a seen, frozen eval record). Writes nothing.
"""

import json
from collections import Counter
from pathlib import Path

SCORE = Path(__file__).resolve().parents[1] / "spikes/001-sec-edgar/eval3/score.json"


def aggregates(cases: dict) -> dict:
    pos = {k: v for k, v in cases.items() if v["expected"] == "confirmed_correction"}
    confirmed = {k: v for k, v in pos.items() if v["outcome"] == "correct"}
    exact = {k for k, v in confirmed.items() if v["system_delta"] == v["golden_delta"]}
    return {
        "cases": len(cases),
        "outcomes": dict(sorted(Counter(v["outcome"] for v in cases.values()).items())),
        "expected": dict(sorted(Counter(v["expected"] for v in cases.values()).items())),
        "expected_confirmed_correction": len(pos),
        "confirmed_correct": len(confirmed),
        "confirmed_exact_delta": len(exact),
        "confirmed_within_tolerance_only": sorted(set(confirmed) - exact),
        "expected_confirmed_but_missed": sorted(set(pos) - set(confirmed)),
    }


if __name__ == "__main__":
    print(json.dumps(aggregates(json.loads(SCORE.read_text(encoding="utf-8"))["cases"]), indent=1))
