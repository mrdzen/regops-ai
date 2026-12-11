"""`regops demo export <run_id>` and `regops demo seed`: recorded demo runs (SPEC-005, `app.services.demo`)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy.orm import Session

from ..config import ROOT
from .cases import fail

RUNS_DIR = ROOT / "datasets" / "demo" / "runs"

demo = typer.Typer(
    no_args_is_help=True,
    rich_markup_mode=None,
    help="Export a finished run as a replay, or seed the replays.",
)

Dir = Annotated[Path, typer.Option("--dir", help="Folder of the recorded runs.")]


@contextmanager
def _session() -> Iterator[Session]:
    from ..config import get_settings
    from ..db.session import make_engine, make_sessionmaker

    url = get_settings().database_url
    if not url:
        fail("DATABASE_URL is not set")
    engine = make_engine(url)
    try:
        with make_sessionmaker(engine)() as session:
            yield session
    finally:
        engine.dispose()


@demo.command(help="Write a completed run and its events to datasets/demo/runs/<case_id>.json.")
def export(run_id: uuid.UUID, dir: Dir = RUNS_DIR) -> None:
    from ..services import demo as svc

    with _session() as session:
        try:
            typer.echo(svc.export_run(session, run_id, dir))
        except svc.NotExportable as e:
            fail(str(e))


@demo.command(help="Load every export as a replay run (idempotent).")
def seed(dir: Dir = RUNS_DIR) -> None:
    from ..services import demo as svc

    with _session() as session:
        ids = svc.seed(session, dir)
        typer.echo(f"seeded {len(ids)} replay run(s) from {dir}")
