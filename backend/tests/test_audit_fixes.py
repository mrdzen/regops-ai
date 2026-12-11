"""SPEC-000 phase 3: audit fixes. Synthetic data only; no SEC, no OpenAI, no golden files."""

import json
import os
from decimal import Decimal

import httpx
import openai
import pytest
from pydantic import ValidationError

from app.pipeline.models import Comparison, Period, Source

CASE = {
    "case_id": "T1",
    "cik": "1",
    "concept_hint": "net loss",
    "period": {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"},
    "unit": "USD",
    "as_of": "2025-04-30",
}


# --- 3.1 as-of guard ---------------------------------------------------------------------------------------------


def test_retrieve_refuses_a_document_filed_after_as_of(monkeypatch):
    from app.pipeline import retrieve_evidence as re_

    future = {"accession": "F", "form": "10-K", "filed": "2025-05-01", "why": "x", "primary_doc": "f.htm"}
    monkeypatch.setattr(re_, "candidate_documents", lambda *a, **k: ([future], []))
    with pytest.raises(re_.LeakageError, match="2025-05-01"):
        re_.retrieve(None, "1", CASE, [], set())  # raises before any fetch: no client needed


# --- 3.2 narrow except -------------------------------------------------------------------------------------------


def test_xbrl_non_numeric_fact_text_is_skipped(tmp_path):
    from app.pipeline.xbrl_instance import parse_instance

    inst = tmp_path / "x_htm.xml"
    inst.write_text(
        '<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:us-gaap="http://fasb.org/us-gaap/2024">'
        '<xbrli:context id="c1"><xbrli:entity/><xbrli:period><xbrli:instant>2024-12-31</xbrli:instant>'
        "</xbrli:period></xbrli:context>"
        '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
        '<us-gaap:Assets contextRef="c1" unitRef="usd" decimals="0">100</us-gaap:Assets>'
        '<us-gaap:Liabilities contextRef="c1" unitRef="usd" decimals="0">n/a</us-gaap:Liabilities>'
        "</xbrli:xbrl>",
        encoding="utf-8",
    )
    assert [(f.qname, f.value) for f in parse_instance(inst)] == [("us-gaap:Assets", Decimal(100))]


def _fake_llm(tmp_path, monkeypatch, exc):
    from app.agent.fake import ScriptedChatModel
    from app.pipeline import llm

    monkeypatch.setattr(llm, "RUNS", tmp_path / "llm_runs.jsonl")
    calls = []

    def fail(messages):
        calls.append(messages)
        raise exc

    # a scripted chat model whose every call raises: no API key, no network
    return llm.OpenAILLM(chat=ScriptedChatModel(script=[fail, fail, fail])), calls


CMP = Comparison(comparison_id="T1:x", case_id="T1", status="candidate_discrepancy", reason="r")


def test_llm_api_error_is_retried_once(tmp_path, monkeypatch):
    err = openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/responses"))
    model, calls = _fake_llm(tmp_path, monkeypatch, err)
    report, meta = model.explain(CASE, CMP, [])
    assert report is None and len(calls) == 2
    assert meta["error"].startswith("APIConnectionError")


def test_llm_programming_error_propagates_without_a_second_call(tmp_path, monkeypatch):
    model, calls = _fake_llm(tmp_path, monkeypatch, TypeError("bug"))
    with pytest.raises(TypeError, match="bug"):
        model.explain(CASE, CMP, [])
    assert len(calls) == 1


# --- 3.3 ISO dates -----------------------------------------------------------------------------------------------


def _source(filed: str) -> Source:
    return Source(accession="A", filed=filed, url="u", locator="l", sha256="s", method="filing_xbrl")


def test_iso_date_accepted():
    assert _source("2025-04-07").filed == "2025-04-07"
    assert Period(kind="instant", end="2024-12-31").end == "2024-12-31"


@pytest.mark.parametrize("bad", ["2025-4-7", "2025-04-07T00:00", "04/07/2025", ""])
def test_non_iso_dates_refused(bad):
    with pytest.raises(ValidationError):
        _source(bad)
    with pytest.raises(ValidationError):
        Period(kind="instant", end=bad)


def test_load_case_refuses_a_non_iso_as_of(tmp_path):
    from app.pipeline.investigate import load_case

    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps({"cases": [{**CASE, "as_of": "2025-4-30"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="as_of"):
        load_case("T1", cases)


def test_load_case_reads_a_given_cases_file(tmp_path):
    from app.pipeline.investigate import load_case

    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps({"cases": [CASE]}), encoding="utf-8")
    assert load_case("T1", cases)["as_of"] == "2025-04-30"


# --- 3.4 explicit state ------------------------------------------------------------------------------------------


def test_sec_client_writes_only_under_its_own_directories(tmp_path):
    from app.pipeline.sec_client import OfflineMiss, SecClient

    client = SecClient(offline=True, case_id="T1", raw_dir=tmp_path / "raw", results_dir=tmp_path / "res")
    with pytest.raises(OfflineMiss):
        client.get("https://www.sec.gov/Archives/edgar/data/1/x.htm")
    log = (tmp_path / "res" / "fetch_log.jsonl").read_text(encoding="utf-8")
    assert json.loads(log)["cache"] == "miss-offline"


def test_total_budget_is_read_when_the_client_is_built(tmp_path, monkeypatch):
    from app.pipeline.sec_client import SecClient

    monkeypatch.setenv("SEC_TOTAL_BUDGET", "5")
    client = SecClient(offline=True, raw_dir=tmp_path / "raw", results_dir=tmp_path / "res")
    assert client.total_budget == 5


def test_xbrl_suffixes_follow_the_environment_at_call_time(monkeypatch):
    from app.pipeline.fetch_filings import xbrl_suffixes

    monkeypatch.delenv("XBRL_FULL", raising=False)
    assert xbrl_suffixes() == ("_htm.xml",)
    monkeypatch.setenv("XBRL_FULL", "1")
    assert ".xsd" in xbrl_suffixes()


# --- 3.5 atomic writes -------------------------------------------------------------------------------------------


def test_atomic_write_replaces_the_file(tmp_path):
    from app.pipeline.sec_client import write_atomic

    p = tmp_path / "index.json"
    p.write_text("old", encoding="utf-8")
    write_atomic(p, "new")
    assert p.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["index.json"]


def test_atomic_write_keeps_the_old_file_when_the_write_fails(tmp_path, monkeypatch):
    from app.pipeline import sec_client

    p = tmp_path / "index.json"
    p.write_text("old", encoding="utf-8")

    def broken_replace(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(sec_client.os, "replace", broken_replace)
    with pytest.raises(OSError):
        sec_client.write_atomic(p, "new")
    assert p.read_text(encoding="utf-8") == "old"
    assert os.listdir(tmp_path) == ["index.json"]  # no temporary file left behind


# --- 3.6 LLM cost as Decimal -------------------------------------------------------------------------------------


def test_spent_so_far_sums_old_float_and_new_string_costs_exactly(tmp_path, monkeypatch):
    from app.pipeline import llm

    runs = tmp_path / "llm_runs.jsonl"
    rows = [{"estimated_cost_usd": 0.1}, {"estimated_cost_usd": "0.2"}, {"estimated_cost_usd": None}, {}]
    runs.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(llm, "RUNS", runs)
    assert llm.spent_so_far() == Decimal("0.3")


# --- 3.7 evaluate split ------------------------------------------------------------------------------------------


def _output(status="confirmed_correction", delta="-5", orig_acc="O", rev_acc="R", evidence_acc="R"):
    comp = {
        "comparison_id": "T1:O->R",
        "status": "candidate_discrepancy",
        "original": {"value": "10", "source": {"accession": orig_acc}},
        "revised": {"value": "5", "source": {"accession": rev_acc}},
        "delta": delta,
    }
    return {
        "report": {"case_id": "T1", "status": status, "comparison_id": "T1:O->R"},
        "comparisons": [comp],
        "facts": [{"source": {"accession": orig_acc}}, {"source": {"accession": rev_acc}}],
        "evidence": [{"accession": evidence_acc}],
    }


GOLD = {
    "status": "confirmed_correction",
    "original": "10",
    "revised": "5",
    "delta": "-5",
    "accessions": {"original": "O", "revised": "R"},
}


def test_score_case_passes_an_exact_match():
    from app.pipeline.evaluate import score_case

    checks = score_case(_output(), GOLD)
    assert checks and all(checks.values())


def test_score_case_fails_a_wrong_delta():
    from app.pipeline.evaluate import score_case

    checks = score_case(_output(delta="-6"), GOLD)
    assert checks["delta"] is False and checks["status"] is True


def test_score_case_accepts_any_listed_status():
    from app.pipeline.evaluate import score_case

    assert score_case(_output(status="insufficient_evidence"), {"status_any_of": ["insufficient_evidence"]}) == {
        "status": True
    }


def test_score_case_flags_a_forbidden_future_accession():
    from app.pipeline.evaluate import score_case

    checks = score_case(_output(evidence_acc="FUTURE"), {"forbidden_accessions": ["FUTURE"]})
    assert checks["no_future_filings_used"] is False
