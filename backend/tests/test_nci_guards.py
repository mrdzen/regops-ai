"""SPEC-001 phase 1: noncontrolling-interest (NCI) guards against silent wrong-line comparisons."""

from decimal import Decimal as D
from types import SimpleNamespace

import app.pipeline.extract_facts as ef
import app.pipeline.investigate as inv
from app.pipeline.extract_facts import RESTATEMENT_AXIS, base_dims_key, html_row_nci_flags, nci_flags
from app.pipeline.xbrl_instance import RawFact
from tests.test_compare import fact

NI, PL = "us-gaap:NetIncomeLoss", "us-gaap:ProfitLoss"


def test_profitloss_with_nci_is_flagged():
    flags = nci_flags(PL, D("-64891096"), D("-64891096"), D("-1220148"))
    assert len(flags) == 1 and flags[0].startswith("profitloss_includes_nci")


def test_profitloss_without_nci_is_not_flagged():
    assert nci_flags(PL, D("-100"), D("-100"), D("0")) == []
    assert nci_flags(PL, D("-100"), D("-100"), None) == []


def test_netincome_with_nci_and_no_profitloss_is_flagged():
    flags = nci_flags(NI, D("-100"), None, D("-5"))
    assert len(flags) == 1 and flags[0].startswith("nci_unverifiable")


def test_netincome_with_nci_and_different_profitloss_is_not_flagged():
    """Correct tagging (Camber's later 10-Q): parent share differs from the group total."""
    assert nci_flags(NI, D("-63670948"), D("-64891096"), D("-1220148")) == []


def test_netincome_equal_to_profitloss_with_nci_keeps_existing_flag():
    flags = nci_flags(NI, D("-64891096"), D("-64891096"), D("-1220148"))
    assert len(flags) == 1 and flags[0].startswith("nci_tag_conflict")


def test_other_concepts_and_no_nci_are_not_flagged():
    assert nci_flags("us-gaap:Revenues", D("5"), D("1"), D("-5")) == []
    assert nci_flags(NI, D("-100"), None, None) == []  # NCI unknown: nothing to check
    assert nci_flags(NI, D("-100"), None, D("0")) == []  # NCI zero: ProfitLoss not needed


def test_base_dims_key_ignores_restatement_axis():
    """A previously-reported fact must find the NCI and ProfitLoss tagged without the restatement axis."""
    prev = {RESTATEMENT_AXIS: "srt:ScenarioPreviouslyReportedMember"}
    assert base_dims_key(prev) == base_dims_key({}) == ()
    seg = {"us-gaap:StatementBusinessSegmentsAxis": "x:A", RESTATEMENT_AXIS: "srt:RestatementAdjustmentMember"}
    assert base_dims_key(seg) == (("us-gaap:StatementBusinessSegmentsAxis", "x:A"),)


def test_html_row_flag_only_with_nonzero_nci():
    flags = html_row_nci_flags("Net loss", D("-846246"))
    assert len(flags) == 1 and flags[0].startswith("html_row_nci") and "Net loss" in flags[0]
    assert html_row_nci_flags("Net loss", D("0")) == []
    assert html_row_nci_flags("Net loss", None) == []  # filing not XBRL-parsed: unknown, no flag


# --- wiring: from_filing_xbrl and html_fallback, with I/O replaced by synthetic data (no SEC, no fixtures) ---

PERIOD = {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"}
FILING = {"accession": "0000000000-25-000001", "form": "10-K", "filed": "2025-02-26"}


def _raw(qname, value, dims=None):
    return RawFact(
        qname=qname,
        context="c",
        kind="duration",
        start="2024-01-01",
        end="2024-12-31",
        dims=dims or {},
        unit="iso4217:USD",
        decimals=-3,
        raw=value,
        value=D(value),
        fact_id=f"f-{qname}-{value}",
    )


def _xbrl(monkeypatch, raws):
    res = SimpleNamespace(path="inst.xml", sha256="s", url="https://www.sec.gov/x/inst_htm.xml")
    monkeypatch.setattr(ef, "fetch_xbrl_files", lambda *a, **k: {"_htm.xml": res})
    monkeypatch.setattr(ef, "parse_instance", lambda path: raws)
    monkeypatch.setattr(ef, "registrant_name", lambda path: "Zevia PBC")


def test_from_filing_xbrl_flags_profitloss_and_records_nci(monkeypatch):
    nci = "us-gaap:NetIncomeLossAttributableToNoncontrollingInterest"
    _xbrl(monkeypatch, [_raw(PL, "-23783000"), _raw(NI, "-20005000"), _raw(nci, "-3778000")])
    out = {}
    facts = ef.from_filing_xbrl(None, "1", FILING, [NI, PL], PERIOD, "T", nci_out=out)
    by = {f.concept: f for f in facts}
    assert by[PL].quality_flags[0].startswith("profitloss_includes_nci")
    assert by[NI].quality_flags == []  # parent share differs from the group total: fine
    assert out == {FILING["accession"]: D("-3778000")}


def test_from_filing_xbrl_previously_reported_uses_base_dims(monkeypatch):
    """A previously-reported NetIncomeLoss equal to the previously-reported ProfitLoss is caught although the NCI is
    tagged without the restatement axis."""
    nci = "us-gaap:NetIncomeLossAttributableToNoncontrollingInterest"
    prev = {ef.RESTATEMENT_AXIS: "srt:ScenarioPreviouslyReportedMember"}
    _xbrl(monkeypatch, [_raw(NI, "-100", prev), _raw(PL, "-100", prev), _raw(nci, "-5")])
    facts = ef.from_filing_xbrl(None, "1", FILING, [NI], PERIOD, "T")
    assert facts[0].role == "as_previously_reported" and facts[0].quality_flags[0].startswith("nci_tag_conflict")


def test_from_filing_xbrl_without_nci_sets_no_flags(monkeypatch):
    _xbrl(monkeypatch, [_raw(PL, "-100"), _raw(NI, "-100")])
    out = {}
    facts = ef.from_filing_xbrl(None, "1", FILING, [NI, PL], PERIOD, "T", nci_out=out)
    assert all(f.quality_flags == [] for f in facts) and out == {}


def _html(monkeypatch):
    row = {
        "period_phrase": "year ended December 31, 2024",
        "table_index": 3,
        "row_index": 7,
        "cells": [],
        "column_roles": ["prev", "adj", "corr"],
        "scale": 0,
        "foots": True,
        "header": "Consolidated statements",
        "previously_reported": D("-100"),
        "adjustment": D("-10"),
        "as_corrected": D("-110"),
    }
    monkeypatch.setattr(inv, "fetch_doc", lambda *a, **k: SimpleNamespace(content=b"", sha256="s"))
    monkeypatch.setattr(inv, "correction_table_rows", lambda content, lab: [row] if lab == "Net loss" else [])
    monkeypatch.setattr(inv, "period_from_phrase", lambda phrase: PERIOD)
    monkeypatch.setattr(inv, "find_original", lambda *a, **k: None)
    case = {"case_id": "T", "cik": "1", "concept_hint": "net loss", "period": PERIOD, "as_of": "2026-06-30"}
    filings = [dict(FILING, form="10-K/A", filed="2025-06-01", primary_doc="a.htm")]
    return case, filings


def test_html_fallback_flags_rows_from_filing_with_nci(monkeypatch):
    case, filings = _html(monkeypatch)
    reg = [fact("-1", acc=FILING["accession"], entity="Zevia PBC")]  # registrant name comes from the filing's XBRL
    facts, cmp = inv.html_fallback(None, case, filings, reg, {}, {FILING["accession"]: D("-5")})
    assert cmp.status == "candidate_discrepancy"  # without the flag this pair would go on to confirmation
    assert all(f.quality_flags and f.quality_flags[0].startswith("html_row_nci") for f in facts)
    status, lim, _ = inv.decide(cmp, [], filings, case)
    assert status == "insufficient_evidence" and "html_row_nci" in lim[0]


def test_html_fallback_without_nci_info_sets_no_flags(monkeypatch):
    case, filings = _html(monkeypatch)
    facts, _ = inv.html_fallback(None, case, filings, [], {}, {})
    assert all(f.quality_flags == [] for f in facts)
