"""SPEC-005 phase 1: the code lives in `backend/app/`, takes the repository root from one place, and is run through
the `regops` command (a Typer app since SPEC-011)."""

import pytest

from app.config import ROOT
from tests.conftest import regops

APP = ROOT / "backend" / "app"


def test_repo_root_holds_the_data_folders():
    for name in ("AGENTS.md", "benchmarks/dev/cases.json", "benchmarks/dev/golden", "benchmarks/eval1", "docs/spikes"):
        assert (ROOT / name).exists(), name


def test_only_config_computes_the_repo_root():
    modules = sorted(APP.rglob("*.py"))
    assert len(modules) > 20
    offenders = [str(p.relative_to(APP)) for p in modules if p.name != "config.py" and "__file__" in p.read_text()]
    assert offenders == []


def test_regops_lists_every_command():
    r = regops("--help")
    assert r.exit_code == 0
    for name in ("investigate", "evaluate", "agent", "serve", "worker", "demo"):
        assert f" {name} " in r.stdout


def test_regops_rejects_an_unknown_command():
    r = regops("investigat")
    assert r.exit_code == 2
    assert "No such command" in r.stderr


@pytest.mark.parametrize(
    "argv,target,expected",
    [
        (
            ["investigate", "--case", "P02", "--mode", "offline"],
            "app.pipeline.investigate.run_batch",
            {
                "mode": "offline",
                "out": ROOT / "benchmarks" / "dev" / "results" / "cases",
                "results_dir": ROOT / "var" / "fetch",
            },
        ),
        (
            ["agent", "--case", "P02", "--no-checkpoint"],
            "app.agent.run.run_batch",
            {
                "mode": "offline",
                "model": "fake",
                "database_url": "",
                "out": ROOT / "benchmarks" / "dev" / "results" / "agent",
            },
        ),
    ],
)
def test_batch_commands_keep_their_defaults(monkeypatch, argv, target, expected):
    seen: list[tuple[list[str], dict[str, object]]] = []
    monkeypatch.setattr(target, lambda ids, **k: seen.append((ids, k)))
    r = regops(*argv)
    assert r.exit_code == 0, r.output
    [(ids, kwargs)] = seen
    assert ids == ["P02"]
    assert {k: kwargs[k] for k in expected} == expected
    assert kwargs["cases_file"] == ROOT / "benchmarks" / "dev" / "cases.json"


def test_evaluate_scores_an_eval_dir_or_the_results(monkeypatch):
    from app.pipeline import evaluate

    calls: list[object] = []
    monkeypatch.setattr(evaluate, "evaluate_results", calls.append)
    monkeypatch.setattr(evaluate, "score_eval_dir", lambda d, **k: calls.append((d, k)))
    assert regops("evaluate").exit_code == 0
    assert regops("evaluate", "--score", "benchmarks/eval4").exit_code == 0
    assert calls == [
        ROOT / "benchmarks" / "dev" / "results",
        (ROOT / "benchmarks" / "eval4", {"baseline": "a", "pre_rule": "a-1.2", "candidate": "c"}),
    ]


def test_regops_serve_runs_the_app_factory_with_the_logging_config(monkeypatch):
    import uvicorn

    from app.logs import LOGGING

    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    assert regops("serve", "--port", "8123").exit_code == 0
    assert calls == [
        (
            ("app.api.main:create_app",),
            {"factory": True, "host": "127.0.0.1", "port": 8123, "reload": False, "log_config": LOGGING},
        )
    ]


def test_regops_worker_passes_its_options_to_celery(monkeypatch):
    from app.worker.celery_app import celery_app

    calls: list[list[str]] = []
    monkeypatch.setattr(celery_app, "worker_main", calls.append)
    assert regops("worker", "--hostname", "w1", "-E").exit_code == 0
    assert calls == [["worker", "--loglevel=INFO", "--hostname", "w1", "-E"]]


def test_regops_demo_needs_an_action_and_a_run_id():
    assert regops("demo").exit_code == 2
    r = regops("demo", "export", "not-a-uuid")
    assert r.exit_code == 2
    assert "Invalid value for 'run_id'" in r.stderr


def test_the_golden_drafting_tool_imports_the_current_pipeline():
    """`benchmarks/tools/doc_tool.py` (blind golden drafting for fresh evals) loads from today's layout and
    reaches SEC only through the pipeline's `SecClient`."""
    import importlib.util

    from app.pipeline import fetch_filings, sec_client

    path = ROOT / "benchmarks" / "tools" / "doc_tool.py"
    spec = importlib.util.spec_from_file_location("doc_tool", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.SecClient is sec_client.SecClient
    assert mod.submissions is fetch_filings.submissions
    assert mod.ROOT == ROOT
    assert "import src" not in path.read_text() and "from src" not in path.read_text()
