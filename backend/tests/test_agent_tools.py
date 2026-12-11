"""SPEC-002 phase 1: the agent's read-only tools. Synthetic SEC data served by a fake client; sockets blocked."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.agent.tools import AGENT_SEC_REQUEST_LIMIT, ToolContext, call_tool
from app.pipeline.fetch_filings import filing_doc_url
from app.pipeline.models import Case, FinancialFact, Period, Source
from app.pipeline.retrieve_evidence import retrieve
from app.pipeline.sec_client import FetchResult, OfflineMiss, SecClient

CIK = "0000012345"
CASE: Case = {
    "case_id": "T01",
    "cik": CIK,
    "concept_hint": "net income (loss)",
    "period": {"kind": "duration", "start": "2023-01-01", "end": "2023-12-31"},
    "unit": "USD",
    "as_of": "2025-06-30",
}


def row(acc: str, form: str, filed: str, doc: str = "main.htm", items: str = "") -> dict[str, Any]:
    return {
        "accession": acc,
        "form": form,
        "filed": filed,
        "accepted": None,
        "report_date": None,
        "primary_doc": doc,
        "items": items,
        "is_xbrl": 1,
    }


FILINGS = [
    row("0000012345-23-000001", "10-Q", "2023-11-10"),  # before the period end: hidden
    row("0000012345-24-000001", "10-K", "2024-03-01"),  # original annual report
    row("0000012345-24-000002", "8-K", "2024-09-01", items="4.02,9.01"),
    row("0000012345-25-000001", "10-K/A", "2025-02-01"),  # the revising filing
    row("0000012345-25-000009", "10-K", "2025-07-15"),  # after as_of: hidden
]

RESTATED = (
    b"<html><body><p>Intro.</p>"
    b"<p>We restated our financial statements to correct an error in warrant accounting for the year ended "
    b"December 31, 2023.</p>"
    b"<table><tr><td>Net income (loss)</td><td>As previously reported</td><td>(267,236)</td></tr>"
    b"<tr><td>Net income (loss)</td><td>As restated</td><td>(1,176,568)</td></tr></table>"
    b"<p>Other matters unrelated to the correction.</p></body></html>"
)
EXHIBIT = b"<html><body><p>Press release.</p><p>Net income was restated for 2023.</p></body></html>"


def url(acc: str, doc: str) -> str:
    return filing_doc_url(CIK, acc, doc)


def index_json(*names: str) -> bytes:
    return json.dumps({"directory": {"item": [{"name": n, "size": 1} for n in names]}}).encode()


class FakeSec(SecClient):
    """Serves synthetic documents; `cached` urls count as cache hits, the rest as network requests."""

    docs: dict[str, bytes]
    cached: set[str]

    def get(self, url: str) -> FetchResult:
        if url not in self.docs:
            raise OfflineMiss(url)
        hit = url in self.cached
        self.stats["cache_hit" if hit else "network"] += 1
        content = self.docs[url]
        return FetchResult(url, 200, content, hashlib.sha256(content).hexdigest(), "t", hit, self.raw_dir / "x")


pytestmark = pytest.mark.usefixtures("no_network")


def make_client(tmp_path: Path, cached: bool = True) -> FakeSec:
    c = FakeSec(offline=True, case_id="T01", raw_dir=tmp_path / "raw", results_dir=tmp_path / "results")
    amend = "0000012345-25-000001"
    c.docs = {
        url(amend, "main.htm"): RESTATED,
        url(amend, "index.json"): index_json(
            "main.htm",
            "ex99-1.htm",
            "R1.htm",
            "img.jpg",
            "main_htm.xml",
            f"{amend}-index.html",
            f"{amend}.txt",
        ),
        url(amend, "ex99-1.htm"): EXHIBIT,
        url("0000012345-24-000002", "main.htm"): EXHIBIT,
        url("0000012345-24-000002", "index.json"): index_json("main.htm"),
    }
    c.cached = set(c.docs) if cached else set()
    return c


def fact(acc: str, filed: str, value: str, role: str = "as_reported") -> FinancialFact:
    return FinancialFact(
        cik=CIK,
        entity="Test Corp",
        scope="consolidated",
        accounting_basis="US-GAAP",
        decimals=0,
        concept="us-gaap:NetIncomeLoss",
        period=Period(kind="duration", start="2023-01-01", end="2023-12-31"),
        unit="USD",
        dimensions={},
        value=Decimal(value),
        raw_value=value,
        role=role,  # type: ignore[arg-type]
        source=Source(
            accession=acc, form="10-K", filed=filed, url="u", locator="i#f1", sha256="s", method="filing_xbrl"
        ),
    )


def ctx(tmp_path: Path, cached: bool = True) -> ToolContext:
    facts = [
        fact("0000012345-24-000001", "2024-03-01", "-267236"),
        fact("0000012345-25-000001", "2025-02-01", "-1176568"),
    ]
    return ToolContext(case=CASE, client=make_client(tmp_path, cached), filings=FILINGS, facts=facts)


# --- list_filings ---------------------------------------------------------------------------------------------------


def test_list_filings_hides_before_period_end_and_after_as_of(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "list_filings", {})
    assert r.ok
    accs = [f["accession"] for f in r.data["filings"]]
    assert accs == ["0000012345-24-000001", "0000012345-24-000002", "0000012345-25-000001"]


def test_list_filings_filters_cannot_widen_the_window(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "list_filings", {"filed_from": "2020-01-01", "filed_to": "2030-01-01"})
    assert {f["filed"] for f in r.data["filings"]} == {"2024-03-01", "2024-09-01", "2025-02-01"}
    r = call_tool(ctx(tmp_path), "list_filings", {"forms": ["8-K"]})
    assert [f["form"] for f in r.data["filings"]] == ["8-K"]


def test_list_filings_form_filter_includes_amendments(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "list_filings", {"forms": ["10-K"]})
    assert [f["form"] for f in r.data["filings"]] == ["10-K", "10-K/A"]
    r = call_tool(ctx(tmp_path), "list_filings", {"forms": ["10-K/A"]})
    assert [f["form"] for f in r.data["filings"]] == ["10-K/A"]
    r = call_tool(ctx(tmp_path), "list_filings", {"forms": ["10"]})  # a prefix is not a form
    assert r.data["filings"] == []


# --- search_filing_sections -----------------------------------------------------------------------------------------


def test_search_scores_blocks_by_terms_and_lists_documents(tmp_path: Path) -> None:
    r = call_tool(
        ctx(tmp_path),
        "search_filing_sections",
        {"accession": "0000012345-25-000001", "terms": ["as previously reported", "restated"], "top_k": 2},
    )
    assert r.ok, r.message
    assert r.data["documents"] == ["main.htm", "ex99-1.htm"]  # viewer pages, images and XBRL files dropped
    hits = r.data["hits"]
    assert hits[0]["kind"] == "table" and hits[0]["score"] >= 2
    assert all(len(h["excerpt"]) <= 300 for h in hits)
    assert r.evidence == []  # search never registers evidence


@pytest.mark.parametrize(
    "accession",
    [
        "0000012345-23-000001",  # filed before the period end
        "0000012345-25-000009",  # filed after as_of
        "0000099999-25-000001",  # another company's filing
        "../../etc/passwd",
    ],
)
def test_search_refuses_accessions_outside_the_visible_list(tmp_path: Path, accession: str) -> None:
    r = call_tool(ctx(tmp_path), "search_filing_sections", {"accession": accession, "terms": ["restated"]})
    assert not r.ok and r.error in ("unknown_accession", "invalid_argument")


@pytest.mark.parametrize(
    "document",
    [
        "other.htm",
        "img.jpg",
        "R1.htm",
        "../main.htm",
        "main_htm.xml",
        "0000012345-25-000001-index.html",
        "0000012345-25-000001.txt",
    ],
)
def test_search_refuses_documents_not_in_the_filing_index(tmp_path: Path, document: str) -> None:
    r = call_tool(
        ctx(tmp_path),
        "search_filing_sections",
        {"accession": "0000012345-25-000001", "document": document, "terms": ["restated"]},
    )
    assert not r.ok and r.error in ("unknown_document", "invalid_argument")


@pytest.mark.parametrize(
    "args",
    [
        {"accession": "0000012345-25-000001", "terms": []},
        {"accession": "0000012345-25-000001", "terms": ["t"] * 9},
        {"accession": "0000012345-25-000001", "terms": ["x" * 61]},
        {"accession": "0000012345-25-000001", "terms": ["restated"], "top_k": 9},
        {"accession": "0000012345-25-000001", "terms": ["restated"], "url": "https://evil.example/"},
    ],
)
def test_search_refuses_oversized_or_unknown_arguments(tmp_path: Path, args: dict[str, Any]) -> None:
    r = call_tool(ctx(tmp_path), "search_filing_sections", args)
    assert not r.ok and r.error == "invalid_argument"


def test_unknown_tool_is_a_typed_error(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "fetch_url", {"url": "https://www.sec.gov/"})
    assert not r.ok and r.error == "unknown_tool"


def test_offline_miss_becomes_a_typed_error(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "search_filing_sections", {"accession": "0000012345-24-000001", "terms": ["restated"]})
    assert not r.ok and r.error == "not_cached"


def test_sixteenth_sec_request_is_refused(tmp_path: Path) -> None:
    c = ctx(tmp_path, cached=False)
    c.sec_requests_used = AGENT_SEC_REQUEST_LIMIT - 1
    first = call_tool(c, "get_evidence", {"blocks": [{"accession": "0000012345-25-000001", "block": 0}]})
    assert first.ok  # the 15th request is allowed
    assert c.sec_requests_used == AGENT_SEC_REQUEST_LIMIT
    second = call_tool(c, "search_filing_sections", {"accession": "0000012345-24-000002", "terms": ["restated"]})
    assert not second.ok and second.error == "budget_exhausted"
    assert c.sec_requests_used == AGENT_SEC_REQUEST_LIMIT


def test_cache_hits_do_not_count_against_the_agent_budget(tmp_path: Path) -> None:
    c = ctx(tmp_path, cached=True)
    call_tool(c, "search_filing_sections", {"accession": "0000012345-25-000001", "terms": ["restated"]})
    assert c.sec_requests_used == 0


# --- get_evidence ---------------------------------------------------------------------------------------------------


def test_get_evidence_registers_full_blocks_with_baseline_locators(tmp_path: Path) -> None:
    r = call_tool(ctx(tmp_path), "get_evidence", {"blocks": [{"accession": "0000012345-25-000001", "block": 1}]})
    assert r.ok, r.message
    (e,) = r.evidence
    assert e.filed == "2025-02-01" and e.accession == "0000012345-25-000001"
    assert e.locator == "main.htm#block=1;char=124"
    assert "As previously reported" in e.text and len(e.text) <= 1500
    assert e.url == url("0000012345-25-000001", "main.htm")


def test_get_evidence_refuses_more_than_four_blocks_and_missing_blocks(tmp_path: Path) -> None:
    refs = [{"accession": "0000012345-25-000001", "block": i} for i in range(5)]
    assert call_tool(ctx(tmp_path), "get_evidence", {"blocks": refs}).error == "invalid_argument"
    r = call_tool(ctx(tmp_path), "get_evidence", {"blocks": [{"accession": "0000012345-25-000001", "block": 999}]})
    assert not r.ok and r.error == "unknown_block"


def test_evidence_id_matches_baseline(tmp_path: Path) -> None:
    c = ctx(tmp_path)
    baseline, _ = retrieve(c.client, CIK, CASE, FILINGS, {"0000012345-25-000001"})
    assert baseline
    for b in baseline:
        block = int(b.locator.split("#block=")[1].split(";")[0])
        r = call_tool(c, "get_evidence", {"blocks": [{"accession": b.accession, "block": block}]})
        (e,) = r.evidence
        assert (e.evidence_id, e.locator, e.url, e.text) == (b.evidence_id, b.locator, b.url, b.text)


def test_exhibit_id_does_not_collide(tmp_path: Path) -> None:
    acc = "0000012345-25-000001"
    r = call_tool(
        ctx(tmp_path),
        "get_evidence",
        {"blocks": [{"accession": acc, "block": 0}, {"accession": acc, "document": "ex99-1.htm", "block": 0}]},
    )
    assert r.ok, r.message
    primary, exhibit = r.evidence
    assert primary.evidence_id != exhibit.evidence_id
    assert exhibit.locator == "ex99-1.htm#block=0;char=0" and exhibit.url == url(acc, "ex99-1.htm")


# --- facts and compare ----------------------------------------------------------------------------------------------


def test_facts_and_compare_are_read_only_views(tmp_path: Path) -> None:
    c = ctx(tmp_path)
    facts = call_tool(c, "get_financial_facts", {}).data["facts"]
    assert [f["value"] for f in facts] == ["-267236", "-1176568"]  # strings, never floats
    r = call_tool(c, "compare_facts", {"original_fact_id": facts[0]["fact_id"], "revised_fact_id": facts[1]["fact_id"]})
    assert r.ok and r.data["delta"] == "-909332" and r.data["status"] == "candidate_discrepancy"
    assert len(c.facts) == 2  # nothing added to the baseline facts
    bad = call_tool(c, "compare_facts", {"original_fact_id": "f-nope", "revised_fact_id": facts[1]["fact_id"]})
    assert not bad.ok and bad.error == "unknown_fact"


@pytest.mark.parametrize("body", [b"<html>Not Found</html>", b"{}", b'{"directory": {"item": "x"}}'])
def test_a_broken_filing_index_is_a_typed_error_not_a_crash(tmp_path: Path, body: bytes) -> None:
    c = ctx(tmp_path)
    amend = "0000012345-25-000001"
    c.client.docs[url(amend, "index.json")] = body  # type: ignore[attr-defined]
    r = call_tool(c, "search_filing_sections", {"accession": amend, "document": "ex99-1.htm", "terms": ["restated"]})
    assert not r.ok and r.error == "not_found"
    r = call_tool(c, "get_evidence", {"blocks": [{"accession": amend, "document": "ex99-1.htm", "block": 0}]})
    assert not r.ok and r.error == "not_found"
    r = call_tool(c, "search_filing_sections", {"accession": amend, "terms": ["restated"]})
    assert r.ok and r.data["documents"] is None  # the primary document is still searchable
