"""SPEC-002 phase 0: the PostgreSQL checkpointer keeps Decimal and pydantic models intact across a save and a load.

A resumed run reads its state back from the checkpoint, so a lossy round trip (Decimal -> float, model -> dict)
would silently change a delta after recovery.
"""

from __future__ import annotations

import operator
import uuid
from decimal import Decimal
from typing import Annotated, TypedDict

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph

from app.pipeline.models import Comparison, Evidence
from tests.conftest import database_url


class _State(TypedDict):
    delta: Decimal
    comparison: Comparison
    evidence: Annotated[list[Evidence], operator.add]


def _graph() -> StateGraph[_State]:
    def add_evidence(state: _State) -> dict:
        ev = Evidence(
            evidence_id="ev-0000000001",
            accession="0000000000-25-000001",
            url="https://www.sec.gov/Archives/edgar/data/1/000000000025000001/doc.htm",
            filed="2025-03-01",
            section="10-K/A text block 3",
            locator="doc.htm#block=3;char=120",
            text="As previously reported ... as restated",
            sha256="0" * 64,
        )
        return {"evidence": [ev]}

    g = StateGraph(_State)
    g.add_node("add_evidence", add_evidence)
    g.add_edge(START, "add_evidence")
    g.add_edge("add_evidence", END)
    return g


def test_roundtrip_decimal_and_models(pg_checkpointer: PostgresSaver) -> None:
    cmp = Comparison(
        comparison_id="X:1",
        case_id="X",
        status="candidate_discrepancy",
        reason="values differ",
        delta=Decimal("-1176568.00"),
    )
    app = _graph().compile(checkpointer=pg_checkpointer)
    cfg: RunnableConfig = {"configurable": {"thread_id": f"test-{uuid.uuid4()}"}}
    app.invoke({"delta": Decimal("0.10"), "comparison": cmp, "evidence": []}, cfg)

    # Read back from PostgreSQL, not from the in-process result.
    state = app.get_state(cfg).values
    assert type(state["delta"]) is Decimal and state["delta"] == Decimal("0.10")
    assert str(state["delta"]) == "0.10"  # exponent kept, not re-rendered through float
    assert isinstance(state["comparison"], Comparison)
    assert state["comparison"].delta == Decimal("-1176568.00") and type(state["comparison"].delta) is Decimal
    assert [type(e) for e in state["evidence"]] == [Evidence]
    assert state["evidence"][0].locator == "doc.htm#block=3;char=120"


def test_missing_database_fails_instead_of_skipping(monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative: a missing DATABASE_URL fails the run, locally and in CI; PostgreSQL tests never turn into skips."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for ci in ("true", None):
        if ci:
            monkeypatch.setenv("CI", ci)
        else:
            monkeypatch.delenv("CI", raising=False)
        with pytest.raises(pytest.fail.Exception, match="docker compose up"):
            database_url()
