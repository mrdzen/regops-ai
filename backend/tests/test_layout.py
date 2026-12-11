"""SPEC-005 phase 1: the code lives in `backend/app/`, takes the repository root from one place, and is run through
the `regops` command."""

import pytest

from app import cli
from app.config import ROOT

APP = ROOT / "backend" / "app"


def test_repo_root_holds_the_data_folders():
    for name in ("AGENTS.md", "cases.json", "golden", "benchmarks", "spikes", "fixtures"):
        assert (ROOT / name).exists(), name


def test_only_config_computes_the_repo_root():
    modules = sorted(APP.rglob("*.py"))
    assert len(modules) > 20
    offenders = [str(p.relative_to(APP)) for p in modules if p.name != "config.py" and "__file__" in p.read_text()]
    assert offenders == []


def test_regops_lists_every_subcommand(capsys):
    cli.main([])
    out = capsys.readouterr().out
    for name in ("investigate", "evaluate", "agent", "serve", "worker", "demo"):
        assert f"  {name}" in out


def test_regops_rejects_an_unknown_subcommand(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["investigat"])
    assert e.value.code == 2
    assert "unknown command 'investigat'" in capsys.readouterr().err


@pytest.mark.parametrize(
    "command,target",
    [
        ("investigate", "app.pipeline.investigate.main"),
        ("evaluate", "app.pipeline.evaluate.main"),
        ("agent", "app.agent.run.main"),
    ],
)
def test_regops_passes_arguments_through_unchanged(monkeypatch, command, target):
    seen: list[list[str]] = []
    monkeypatch.setattr(target, seen.append)
    cli.main([command, "--case", "P02", "--mode", "offline"])
    assert seen == [["--case", "P02", "--mode", "offline"]]


def test_regops_serve_runs_the_app_factory(monkeypatch):
    import uvicorn

    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    cli.main(["serve", "--port", "8123"])
    assert calls == [
        (("app.api.main:create_app",), {"factory": True, "host": "127.0.0.1", "port": 8123, "reload": False})
    ]


def test_regops_worker_starts_one_celery_worker(monkeypatch):
    from app.worker.celery_app import celery_app

    calls: list[list[str]] = []
    monkeypatch.setattr(celery_app, "worker_main", calls.append)
    cli.main(["worker", "--hostname", "w1"])
    assert calls == [["worker", "--loglevel=INFO", "--concurrency=1", "--hostname", "w1"]]


def test_regops_demo_needs_an_action(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["demo"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli.main(["demo", "export", "not-a-uuid"])
    assert e.value.code == 2


def test_the_golden_drafting_tool_imports_the_current_pipeline():
    """`spikes/001-sec-edgar/eval2/doc_tool.py` (blind golden drafting for fresh evals) loads from today's layout and
    reaches SEC only through the pipeline's `SecClient`."""
    import importlib.util

    from app.pipeline import fetch_filings, sec_client

    path = ROOT / "spikes" / "001-sec-edgar" / "eval2" / "doc_tool.py"
    spec = importlib.util.spec_from_file_location("doc_tool", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.SecClient is sec_client.SecClient
    assert mod.submissions is fetch_filings.submissions
    assert mod.ROOT == ROOT
    assert "import src" not in path.read_text() and "from src" not in path.read_text()
