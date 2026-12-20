"""Offline replay (E6): sockets are blocked; the pipeline must reproduce the saved deterministic outputs
from checksummed fixtures. Requires fixtures/raw (created by a prior live run); skipped otherwise."""

import ast
import hashlib
import json

import pytest

from app.config import ROOT

PIPELINE = ROOT / "backend" / "app" / "pipeline"  # the modules that must never read golden files
RAW = ROOT / "fixtures" / "raw"
CASES = [c["case_id"] for c in json.loads((ROOT / "benchmarks" / "dev" / "cases.json").read_text())["cases"]]

needs_fixtures = pytest.mark.skipif(
    not (RAW / "index.json").exists(), reason="no cached fixtures; run a live pass first"
)


@needs_fixtures
def test_fixture_hashes():
    idx = json.loads((RAW / "index.json").read_text())
    for k, m in idx.items():
        if k == "_budget":
            continue
        assert hashlib.sha256((RAW / k).read_bytes()).hexdigest() == m["sha256"], m["url"]


@needs_fixtures
@pytest.mark.parametrize("case_id", CASES)
def test_offline_replay_matches_live(case_id, no_network, tmp_path):
    from app.pipeline import investigate

    out = investigate.run(case_id, "offline", out=tmp_path / "cases", results_dir=tmp_path / "results")
    assert out["report"]["run_mode"] == "offline"
    assert out["report"]["as_of_convention"] == investigate.AS_OF_CONVENTION == "sec_filing_date_inclusive"
    live = ROOT / "benchmarks" / "dev" / "results" / "cases" / f"{case_id}.live.json"
    if not live.exists():
        pytest.skip("no live result to compare")
    lv = json.loads(live.read_text())
    assert out["report"]["status"] == lv["report"]["status"]
    oc = [(c.comparison_id, c.status, None if c.delta is None else str(c.delta)) for c in out["comparisons"]]
    lc = [(c["comparison_id"], c["status"], c["delta"]) for c in lv["comparisons"]]
    assert oc == lc


@needs_fixtures
def test_cli_results_dir_receives_the_fetch_log(no_network, tmp_path):
    """`--results-dir` sends the CLI's fetch log and manifest to the given directory (default: gitignored var/fetch/)."""
    from tests.conftest import regops

    argv = ["--case", "P02", "--mode", "offline", "--out", str(tmp_path / "cases")]
    r = regops("investigate", *argv, "--results-dir", str(tmp_path / "results"))
    assert r.exit_code == 0, r.output
    assert (tmp_path / "cases" / "P02.offline.json").exists()
    assert (tmp_path / "results" / "fetch_log.jsonl").exists()
    assert (tmp_path / "results" / "fetch_manifest.json").exists()


def test_default_fetch_log_is_gitignored():
    """SPEC-012: the default fetch log lives under `var/`, which git ignores, so no run leaves noise in the tree."""
    from app.pipeline.sec_client import RESULTS

    assert RESULTS.relative_to(ROOT).parts[0] == "var"
    assert "/var/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_investigation_never_reads_golden():
    """No investigation module or command (SPEC-011) may reference the golden file in executable code or import the
    evaluator.
    Docstrings are excluded (they document the rule); every other string literal and import is checked."""
    commands = ROOT / "backend" / "app" / "commands"
    modules = sorted(PIPELINE.glob("*.py")) + sorted(commands.glob("*.py"))
    assert modules and any(p.parent == commands for p in modules)
    for p in modules:
        if p.name == "evaluate.py":  # pipeline/evaluate.py reads golden; commands/evaluate.py only calls it
            continue
        tree = ast.parse(p.read_text())
        docs = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
                and node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            ):
                docs.add(id(node.body[0].value))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                assert "expected.json" not in node.value and "golden" not in node.value.lower(), (
                    p.name,
                    node.value[:80],
                )
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module = getattr(node, "module", "") or ""
                names = [a.name for a in node.names] + [module]
                if p.parent == commands and not any("pipeline" in n for n in names):
                    continue  # `from . import evaluate` registers the command module, not the evaluator
                assert not any("evaluate" in n for n in names), p.name


def test_cases_json_has_no_answers():
    txt = (ROOT / "benchmarks" / "dev" / "cases.json").read_text()
    for forbidden in (
        "1666000",
        "2025000",
        "26148000",
        "7198000",
        "3321445",
        "3016516",
        "391035000000",
        "0001829126-25",
    ):
        assert forbidden not in txt
