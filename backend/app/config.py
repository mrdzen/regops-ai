"""Application-wide locations (SPEC-005).

The only module that computes the repository root: the pipeline and the tests take `ROOT` from here, so the data
folders (`cases.json`, `fixtures/`, `golden/`, `results/`, `benchmarks/`, `spikes/`) stay at the repository root
while the code lives in `backend/app/`."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
