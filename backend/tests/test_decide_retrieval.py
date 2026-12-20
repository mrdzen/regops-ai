"""Deterministic status decision, retrieval candidate selection, citation validation and table guards."""

from decimal import Decimal

import pytest

from app.pipeline.compare_facts import compare
from app.pipeline.html_tables import correction_table_rows
from app.pipeline.investigate import confirming_sources, decide, post_period_402
from app.pipeline.models import Evidence
from app.pipeline.retrieve_evidence import block_evidence, candidate_documents, invalid_citations
from tests.test_compare import fact

CASE = {
    "case_id": "X",
    "concept_hint": "total net sales",
    "as_of": "2025-11-01",
    "period": {"kind": "duration", "start": "2023-10-01", "end": "2024-09-28"},
}


def ev(text, acc="B", filed="2025-10-31", eid="ev-1"):
    return Evidence(
        evidence_id=eid,
        accession=acc,
        url="u",
        filed=filed,
        section="10-K text block 1",
        locator="x.htm#block=1;char=0",
        text=text,
        sha256="s",
    )


def _cmp(delta=1_000_000):
    o = fact(
        "391035000000",
        kind="duration",
        start="2023-10-01",
        end="2024-09-28",
        decimals=-6,
        entity="Apple Inc.",
        concept="us-gaap:Revenues",
    )
    r = fact(
        str(391035000000 + delta),
        kind="duration",
        start="2023-10-01",
        end="2024-09-28",
        decimals=-6,
        entity="Apple Inc.",
        concept="us-gaap:Revenues",
        acc="B",
        filed="2025-10-31",
    )
    return compare("X", o, r)


def test_clawback_boilerplate_does_not_confirm():
    """QA scenario: N01 with an injected +1M difference must not become confirmed_correction from 10-K cover text."""
    c = _cmp(10_000_000)
    assert c.status == "candidate_discrepancy"
    boiler = ev(
        "Indicate by check mark whether any of those error corrections are restatements that required a recovery "
        "analysis of incentive-based compensation (§240.10D-1(b)). Total net sales September 28, 2024."
    )
    legal = ev("Restated Articles of Incorporation; total net sales for September 28, 2024", eid="ev-2")
    status, lim, conf = decide(c, [boiler, legal], [], CASE)
    assert status == "insufficient_evidence" and conf == []


def test_correction_without_period_or_line_does_not_confirm():
    c = _cmp(10_000_000)
    e = ev("The Company restated previously issued financial statements to correct an error in inventory.")
    assert decide(c, [e], [], CASE)[0] == "insufficient_evidence"


def test_specific_disclosure_confirms():
    c = _cmp(10_000_000)
    e = ev(
        "As of September 28, 2024 | As Previously Reported Adjustment As Restated | Total net sales 391,035 10 391,045"
    )
    status, _, conf = decide(c, [e], [], CASE)
    assert status == "confirmed_correction" and conf == ["ev-1"]


def test_evidence_from_unrelated_filing_does_not_confirm():
    c = _cmp(10_000_000)
    e = ev("As of September 28, 2024 | As Previously Reported | Total net sales restated", acc="OTHER")
    assert decide(c, [e], [], CASE)[0] == "insufficient_evidence"


def test_single_version_is_insufficient_not_no_correction():
    from app.pipeline.models import Comparison

    c = Comparison(
        comparison_id="x",
        case_id="X",
        status="insufficient_evidence",
        reason="only one filing version of the fact is visible as of the cutoff",
    )
    assert decide(c, [], [], CASE)[0] == "insufficient_evidence"


def test_candidate_documents_cutoff_and_old_402():
    filings = [
        {"accession": "OLD402", "form": "8-K", "filed": "2023-04-19", "items": "4.02", "primary_doc": "a"},
        {"accession": "NEW402", "form": "8-K", "filed": "2025-04-07", "items": "2.02,4.02", "primary_doc": "b"},
        {"accession": "Q", "form": "10-Q", "filed": "2024-11-12", "items": "", "primary_doc": "c"},
    ]
    sel, exc = candidate_documents(filings, {"Q"}, "2024-09-30", "2025-04-02")
    assert [f["accession"] for f in sel] == ["Q"]
    assert [f["accession"] for f in exc] == ["NEW402"]
    sel, _ = candidate_documents(filings, {"Q"}, "2024-09-30", "2025-04-07")
    assert [f["accession"] for f in sel] == ["Q", "NEW402"]


def test_invalid_citations_rejects_unknown_and_future():
    reg = {e.evidence_id: e for e in [ev("x", eid="ev-ok"), ev("y", filed="2026-01-01", eid="ev-future")]}
    assert invalid_citations(["ev-ok", "ev-made-up", "ev-future"], reg, "2025-11-01") == ["ev-made-up", "ev-future"]


def test_table_columns_follow_header_order_and_scale():
    html = """<table><tr><td>Nine Months Ended September 30, 2024 (in thousands)</td></tr>
    <tr><td></td><td>As Restated</td><td>Previously Reported</td><td>Adjustment</td></tr>
    <tr><td>Net loss</td><td>(3,016)</td><td>(3,321)</td><td>305</td></tr></table>"""
    r = correction_table_rows(html, "Net loss")[0]
    assert r["column_roles"] == ["corr", "prev", "adj"] and r["scale"] == 3
    assert r["previously_reported"] == Decimal("-3321000") and r["as_corrected"] == Decimal("-3016000") and r["foots"]


def test_table_that_does_not_foot_is_flagged():
    html = """<table><tr><td>Nine Months Ended September 30, 2024</td></tr>
    <tr><td></td><td>Previously Reported</td><td>Correction</td><td>As Corrected</td></tr>
    <tr><td>Net loss</td><td>(100)</td><td>5</td><td>(90)</td></tr></table>"""
    assert correction_table_rows(html, "Net loss")[0]["foots"] is False


def test_non_reliance_notice_blocks_no_correction():
    o = fact("100000", decimals=0)
    r = fact("100000", decimals=0, acc="B", filed="2025-10-31")
    c = compare("X", o, r)
    assert c.status == "no_correction_found"
    notice = [{"accession": "N", "form": "8-K", "filed": "2025-05-01", "items": "4.02"}]
    case = {**CASE, "period": {"kind": "instant", "start": None, "end": "2024-09-30"}}
    assert decide(c, [], notice, case)[0] == "insufficient_evidence"
    assert decide(c, [], [], case)[0] == "no_correction_found"


PERIOD_END = "2024-12-31"
CASE_402 = {**CASE, "as_of": "2026-06-30", "period": {"kind": "instant", "start": None, "end": PERIOD_END}}


def _unchanged(form, filed, orig_acc="ORIG"):
    """An unchanged pair whose revised fact comes from `form` filed on `filed` (SPEC-014)."""
    o = fact("100000", decimals=0, end=PERIOD_END, acc=orig_acc, filed="2025-03-01")
    r = fact("100000", decimals=0, end=PERIOD_END, acc="AMD", filed=filed)
    r.source.form = form
    c = compare("X", o, r)
    assert c.status == "no_correction_found"
    return c


def _notice(filed, acc="N", accepted=None):
    accepted = accepted or f"{filed}T16:00:00.000Z"
    return {"accession": acc, "form": "8-K", "filed": filed, "accepted": accepted, "items": "4.02", "report_date": None}


def _row(form, filed, report_date=PERIOD_END, accepted=None):
    accepted = accepted or f"{filed}T21:00:00.000Z"
    return {
        "accession": "AMD",
        "form": form,
        "filed": filed,
        "accepted": accepted,
        "items": "",
        "report_date": report_date,
    }


def test_amended_filing_after_notice_allows_no_correction():
    c = _unchanged("10-K/A", "2025-07-17")
    status, lim, conf = decide(c, [], [_notice("2025-07-16"), _row("10-K/A", "2025-07-17")], CASE_402)
    assert status == "no_correction_found" and conf == []
    assert len(lim) == 1 and "N" in lim[0] and "2025-07-16" in lim[0] and "10-K/A AMD" in lim[0]


def test_amended_filing_on_the_notice_date_allows_no_correction():
    c = _unchanged("10-Q/A", "2025-08-18")
    filings = [_notice("2025-08-18"), _row("10-Q/A", "2025-08-18")]
    assert decide(c, [], filings, CASE_402)[0] == "no_correction_found"


def test_amended_filing_before_notice_stays_blocked():
    c = _unchanged("10-K/A", "2025-04-03")
    filings = [_notice("2025-08-05"), _row("10-K/A", "2025-04-03")]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_plain_later_filing_stays_blocked():
    c = _unchanged("10-Q", "2025-11-14")
    filings = [_notice("2025-06-26"), _row("10-Q", "2025-11-14", report_date="2025-09-30")]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_amended_filing_for_a_later_period_stays_blocked():
    c = _unchanged("10-K/A", "2025-06-11")
    filings = [_notice("2025-06-11"), _row("10-K/A", "2025-06-11", report_date="2025-12-31")]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_notice_after_the_amended_filing_blocks_again():
    c = _unchanged("10-K/A", "2025-07-17")
    filings = [_notice("2025-07-16"), _row("10-K/A", "2025-07-17"), _notice("2025-09-01", acc="N2")]
    status, lim, _ = decide(c, [], filings, CASE_402)
    assert status == "insufficient_evidence" and "unchanged values do not show" in lim[0]


def test_amended_filing_without_report_date_stays_blocked():
    c = _unchanged("10-K/A", "2025-07-17")
    filings = [_notice("2025-07-16"), _row("10-K/A", "2025-07-17", report_date="")]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_same_day_amended_filing_accepted_before_the_notice_stays_blocked():
    c = _unchanged("10-Q/A", "2025-08-18")
    filings = [
        _notice("2025-08-18", accepted="2025-08-18T20:00:00.000Z"),
        _row("10-Q/A", "2025-08-18", accepted="2025-08-18T13:00:00.000Z"),
    ]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_same_day_tie_without_acceptance_times_stays_blocked():
    c = _unchanged("10-Q/A", "2025-08-18")
    notice, row = _notice("2025-08-18"), _row("10-Q/A", "2025-08-18")
    notice["accepted"] = None
    assert decide(c, [], [notice, row], CASE_402)[0] == "insufficient_evidence"
    notice["accepted"], row["accepted"] = "2025-08-18T16:00:00.000Z", None
    assert decide(c, [], [notice, row], CASE_402)[0] == "insufficient_evidence"


def test_later_day_amended_filing_needs_no_acceptance_times():
    c = _unchanged("10-K/A", "2025-07-17")
    notice, row = _notice("2025-07-16"), _row("10-K/A", "2025-07-17")
    notice["accepted"] = row["accepted"] = None
    assert decide(c, [], [notice, row], CASE_402)[0] == "no_correction_found"


def test_amended_filing_compared_with_itself_stays_blocked():
    c = _unchanged("10-K/A", "2025-07-17", orig_acc="AMD")
    assert not c.independent_sources
    filings = [_notice("2025-07-16"), _row("10-K/A", "2025-07-17")]
    assert decide(c, [], filings, CASE_402)[0] == "insufficient_evidence"


def test_custom_restated_member_is_corrected_total():
    from app.pipeline.extract_facts import _role

    assert _role({"srt:RestatementAxis": "bntc:AsRestatedMember"}) == "as_reported"
    assert _role({"srt:RestatementAxis": "anna:AsCorrectedMember"}) == "as_reported"
    assert _role({"srt:RestatementAxis": "srt:RestatementAdjustmentMember"}) == "adjustment"
    assert _role({"srt:RestatementAxis": "cxai:AdjustmentsToAccruedLegalFeesMember"}) == "adjustment"
    assert _role({"srt:RestatementAxis": "srt:ScenarioPreviouslyReportedMember"}) == "as_previously_reported"


def test_nci_tag_conflict_flag():
    from decimal import Decimal as D

    from app.pipeline.extract_facts import nci_tag_conflict

    assert nci_tag_conflict(D("-64891096"), D("-64891096"), D("-1220148"))  # Camber: group total tagged as parent
    assert nci_tag_conflict(D("-63670948"), D("-64891096"), D("-1220148")) is None  # correct tagging
    assert nci_tag_conflict(D("-100"), D("-100"), D("0")) is None  # no NCI: equality is expected
    assert nci_tag_conflict(D("-100"), None, D("-5")) is None  # no ProfitLoss tagged: cannot check


def test_flagged_fact_blocks_confirmation():
    o = fact("-63944509", decimals=0)
    r = fact("-64891096", decimals=0, acc="B", filed="2025-04-30")
    r.quality_flags = ["nci_tag_conflict: test"]
    c = compare("X", o, r)
    st, lim, conf = decide(c, [], [], CASE)
    assert st == "insufficient_evidence" and "tagging error" in lim[0] and conf == []


def test_profitloss_pair_with_nci_flag_is_insufficient():
    """SPEC-001 1.2: a pair built on the ProfitLoss fallback while NCI is nonzero never yields a delta answer."""
    from app.pipeline.extract_facts import nci_flags

    o = fact("-63944509", decimals=0, concept="us-gaap:ProfitLoss")
    r = fact("-64891096", decimals=0, concept="us-gaap:ProfitLoss", acc="B", filed="2025-04-30")
    r.quality_flags = nci_flags("us-gaap:ProfitLoss", r.value, r.value, Decimal("-1220148"))
    st, lim, conf = decide(compare("X", o, r), [ev("restated net loss", acc="B")], [], CASE)
    assert st == "insufficient_evidence" and "profitloss_includes_nci" in lim[0] and conf == []


def test_post_period_402_keeps_8k_item_402_from_period_end_to_as_of_inclusive_in_input_order():
    rows = [
        {"accession": "after", "form": "8-K", "items": "4.02", "filed": "2025-11-02"},
        {"accession": "as_of", "form": "8-K/A", "items": "2.02,4.02,9.01", "filed": "2025-11-01"},
        {"accession": "before", "form": "8-K", "items": "4.02", "filed": "2024-09-27"},
        {"accession": "end", "form": "8-K", "items": "4.02", "filed": "2024-09-28"},
        {"accession": "not8k", "form": "10-K", "items": "4.02", "filed": "2025-01-01"},
        {"accession": "other", "form": "8-K", "items": "5.02", "filed": "2025-01-01"},
        {"accession": "noitems", "form": "8-K", "filed": "2025-01-01"},
    ]
    assert [f["accession"] for f in post_period_402(rows, "2024-09-28", "2025-11-01")] == ["as_of", "end"]


def test_confirming_sources_are_the_revising_filing_the_table_filing_and_post_period_402_notices():
    cmp = _cmp()
    rows = [{"accession": "N", "form": "8-K", "items": "4.02", "filed": "2025-01-01"}]
    assert confirming_sources(cmp, rows, CASE) == {cmp.revised.source.accession, "N"}
    table = cmp.model_copy(update={"correction_source": "T"})
    assert confirming_sources(table, [], CASE) == {cmp.revised.source.accession, "T"}


def test_block_evidence_keeps_the_baseline_id_section_and_locator_for_a_primary_document():
    filing = {"accession": "0000950170-25-000001", "form": "10-K", "filed": "2025-01-02", "primary_doc": "main.htm"}
    e = block_evidence("320193", filing, "main.htm", 7, "table", "x" * 2000, 42, "sha")
    assert (e.evidence_id, e.section, e.locator, len(e.text)) == (
        "ev-d7b5dd125b",
        "10-K table block 7",
        "main.htm#block=7;char=42",
        1500,
    )
    assert e.url.endswith("/000095017025000001/main.htm")
    o = block_evidence("320193", filing, "ex99.htm", 7, "text", "y", 0, "sha")
    assert (o.evidence_id, o.section, o.locator) == (
        "ev-e7166ae599",
        "10-K ex99.htm text block 7",
        "ex99.htm#block=7;char=0",
    )


# --- SPEC-003 Phase 1: value rule (a footing correction-table row confirms) ---

# The E45 header: the word rule refuses it ("previously stated", no concept words), so only the value rule can accept.
HEAD = "Year Ended September 28, 2024 | As Previously Stated Restatement Adjustments As Restated"
# the E45 footing row: 3,154,207 - 1,392,298 = 1,761,909
ROW = " | Net income 3,154,207 ( 1,392,298 1,761,909"


def tev(text, acc="B", filed="2025-10-31", eid="ev-t"):
    """A table block from the revising filing (`retrieve_evidence.block_evidence` section format)."""
    return ev(text, acc=acc, filed=filed, eid=eid).model_copy(update={"section": "10-K table block 9"})


def _pair(orig, rev, decimals=0):
    """A candidate discrepancy with exact values (decimals=0) between filing A1 and the revising filing B."""
    kw = dict(kind="duration", start="2023-10-01", end="2024-09-28", decimals=decimals, entity="Apple Inc.")
    c = compare("X", fact(orig, **kw), fact(rev, acc="B", filed="2025-10-31", **kw))
    assert c.status == "candidate_discrepancy"
    return c


def _status(c, e, filings=()):
    return decide(c, [e], list(filings), CASE)


def _e45():
    """The E45 pair, unscaled: 3,154,207 -> 1,761,909."""
    return _pair("3154207", "1761909")


def test_value_rule_confirms_a_footing_row_unscaled():
    c = _pair("-38001987", "-32326016")
    e = tev(HEAD + " | Other line 1,111 | Net loss ( 38,001,987 ( 5,675,971 ( 32,326,016 | Per share ( 2.10 ( 0.32")
    status, _, ids = _status(c, e)
    assert (status, ids) == ("confirmed_correction", ["ev-t"])


def test_value_rule_applies_the_stated_scale_in_thousands():
    c = _pair("3154207000", "1761909000")
    e = tev("(in thousands) | " + HEAD + ROW)
    assert _status(c, e)[0] == "confirmed_correction"


def test_value_rule_unscaled_numbers_do_not_match_a_scaled_table():
    c = _e45()
    e = tev("(in thousands) | " + HEAD + ROW)
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_difference_may_equal_the_revised_value():
    c = _pair("2468", "1234")
    e = tev(HEAD + " | Revenue 2,468 ( 1,234 1,234")
    assert _status(c, e)[0] == "confirmed_correction"


def test_value_rule_needs_the_difference_as_a_third_number():
    c = _e45()
    e = tev(HEAD + " | Net income 3,154,207 1,761,909")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_third_number_that_does_not_foot():
    c = _e45()
    e = tev(HEAD + " | Net income 3,154,207 ( 1,392,299 1,761,909")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_values_in_two_different_rows():
    c = _e45()
    e = tev(HEAD + " | Net income 3,154,207 1,392,298 | Other income 1,761,909")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_needs_four_significant_digits():
    c = _pair("12000", "11000")
    e = tev(HEAD + " | Net income 12,000 ( 1,000 11,000")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_accepts_an_as_initially_reported_header():
    # E62 (eval4, seen): a footing 10-Q/A row under "As initially reported" was refused for the header alone
    c = _pair("-687143", "-724119")
    e = tev("September 28, 2024 | As Initially Reported Adjustment As Restated | Net loss ( 687,143 ( 36,976 ( 724,119")
    assert _status(c, e)[0] == "confirmed_correction"


def test_value_rule_refuses_initially_without_as():
    c = _pair("-687143", "-724119")
    e = tev("September 28, 2024 | Initially Recognized Adjustment As Restated | Net loss ( 687,143 ( 36,976 ( 724,119")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_text_block():
    c = _e45()
    e = ev(HEAD + ROW, eid="ev-t")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_needs_the_period_end_date():
    c = _e45()
    e = tev(HEAD.replace("September 28, 2024", "June 29, 2024") + ROW)
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_consolidating_table_without_correction_header():
    c = _e45()
    e = tev("September 28, 2024 | Parent Subsidiaries Consolidated | Net income 3,154,207 1,392,298 1,761,909")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_an_after_word_without_a_before_word():
    c = _e45()
    elim = tev(
        "September 28, 2024 | Parent Eliminations and adjustments Consolidated | "
        "Net income 3,154,207 ( 1,392,298 1,761,909"
    )
    non_gaap = tev("September 28, 2024 | GAAP Adjustments Adjusted" + ROW)
    assert _status(c, elim)[0] == "insufficient_evidence"
    assert _status(c, non_gaap)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_filing_outside_confirming_sources():
    c = _e45()
    e = tev(HEAD + ROW, acc="OTHER")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_evidence_filed_after_as_of():
    c = _e45()
    e = tev(HEAD + ROW, filed="2025-11-02")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_rounded_previously_reported_value():
    c = _pair("1234567000", "1334567000")
    e = tev("(in thousands) | " + HEAD + " | Net income 1,234,568 100,000 1,334,567")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_tagging_flag_and_business_combination_guard_return_before_the_value_rule():
    e = tev(HEAD + ROW)
    flagged = _e45()
    flagged.revised.quality_flags = ["nci_tag_conflict: test"]
    assert _status(flagged, e)[0] == "insufficient_evidence"
    c = _e45()
    assert c.independent_sources
    shell = [{"accession": "S", "form": "8-K", "items": "5.06", "filed": "2025-01-01"}]
    assert _status(c, e, filings=shell)[0] == "not_comparable"


def test_word_rule_confirmation_is_unchanged_by_the_value_rule():
    """The existing word-rule acceptance still confirms through a text block with no footing row."""
    c = _cmp(10_000_000)
    e = ev("Total net sales for September 28, 2024 were restated to correct an error.")
    assert decide(c, [e], [], CASE) == ("confirmed_correction", [], ["ev-1"])


def test_value_rule_refuses_a_block_with_two_stated_scales():
    c = _pair("3154207000", "1761909000")
    e = tev("(in thousands) (in millions) | " + HEAD + ROW)
    assert _status(c, e)[0] == "insufficient_evidence"


# --- SPEC-003 review fixes: the row must read before | adjustment | after, the header must be a correction header ---


def test_value_rule_refuses_a_two_column_table_whose_label_holds_the_difference():
    """A date in the row label (28) equals the difference; a two-column table never confirms."""
    c = _pair("12345", "12373")
    e = tev(
        "Year Ended September 28, 2024 | As Previously Stated As Restated | Net income at September 28, 2024 "
        "12,345 12,373"
    )
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_a_difference_from_another_period_column():
    """Comparative columns: the matching 300 belongs to the other year's adjustment, not to this period's row."""
    c = _pair("4123", "4423")
    e = tev(HEAD + " | Net loss 5,123 300 5,423 4,123 1,200 4,423")
    assert _status(c, e)[0] == "insufficient_evidence"


def test_value_rule_refuses_values_out_of_before_adjustment_after_order():
    c = _e45()
    e = tev(HEAD + " | Net income 1,761,909 ( 1,392,298 3,154,207")
    assert _status(c, e)[0] == "insufficient_evidence"


@pytest.mark.parametrize(
    "header",
    [
        "September 28, 2024 | GAAP as reported Adjustments Non-GAAP adjusted",
        "September 28, 2024 | Adjusted EBITDA as reported Adjustments",
        "September 28, 2024 | Amended and Restated Credit Agreement as filed",
        "September 28, 2024 | As reported Corrections to the Certificate of Incorporation",
        "September 28, 2024 | As reported correctly stated",
    ],
)
def test_value_rule_refuses_non_gaap_and_legal_restatement_headers(header):
    assert _status(_e45(), tev(header + ROW))[0] == "insufficient_evidence"


def test_retrieve_refuses_a_document_filed_after_as_of(monkeypatch):
    from app.pipeline import retrieve_evidence as re_

    case = {
        "case_id": "T1",
        "cik": "1",
        "concept_hint": "net loss",
        "period": {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"},
        "unit": "USD",
        "as_of": "2025-04-30",
    }
    future = {"accession": "F", "form": "10-K", "filed": "2025-05-01", "why": "x", "primary_doc": "f.htm"}
    monkeypatch.setattr(re_, "candidate_documents", lambda *a, **k: ([future], []))
    with pytest.raises(re_.LeakageError, match="2025-05-01"):
        re_.retrieve(None, "1", case, [], set())  # raises before any fetch: no client needed
