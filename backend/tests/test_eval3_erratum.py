"""SPEC-001 3.2: the erratum aggregates count exact and within-tolerance confirmations separately."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "eval3_erratum", Path(__file__).resolve().parents[1] / "scripts/eval3_erratum.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_aggregates_split_exact_and_tolerance():
    cases = {
        "A": {"expected": "confirmed_correction", "outcome": "correct", "golden_delta": "5", "system_delta": "5"},
        "B": {
            "expected": "confirmed_correction",
            "outcome": "correct",
            "golden_delta": "75858",
            "system_delta": "75857",
        },
        "C": {"expected": "confirmed_correction", "outcome": "safe_miss", "golden_delta": "1", "system_delta": None},
        "D": {"expected": "no_correction_found", "outcome": "correct", "golden_delta": "0", "system_delta": "0"},
    }
    a = mod.aggregates(cases)
    assert (a["expected_confirmed_correction"], a["confirmed_correct"], a["confirmed_exact_delta"]) == (3, 2, 1)
    assert a["confirmed_within_tolerance_only"] == ["B"] and a["expected_confirmed_but_missed"] == ["C"]
    assert a["outcomes"] == {"correct": 3, "safe_miss": 1}
