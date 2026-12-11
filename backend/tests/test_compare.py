from decimal import Decimal

from app.pipeline.compare_facts import compare, filter_as_of
from app.pipeline.models import FinancialFact, Period, Source


def fact(
    value,
    *,
    end="2024-09-30",
    start=None,
    kind="instant",
    unit="USD",
    dims=None,
    scope="consolidated",
    concept="us-gaap:AccruedLiabilitiesCurrent",
    acc="A1",
    filed="2024-11-14",
    decimals=-3,
    cik="0001820875",
    entity="CXApp Inc.",
    role="as_reported",
):
    return FinancialFact(
        cik=cik,
        entity=entity,
        role=role,
        concept=concept,
        period=Period(kind=kind, start=start, end=end),
        unit=unit,
        scope=scope,
        dimensions={} if dims is None else dims,
        accounting_basis="US-GAAP",
        value=Decimal(value),
        raw_value=str(value),
        decimals=decimals,
        source=Source(accession=acc, filed=filed, url="u", locator="l", sha256="s", method="filing_xbrl"),
    )


def test_signed_delta_exact():
    c = compare("t", fact("1666000"), fact("2025000", acc="B", filed="2025-04-04"))
    assert c.status == "candidate_discrepancy"
    assert c.delta == Decimal("359000")
    assert c.pair_label == "independent"


def test_negative_values_sign():
    o = fact("-26148000", kind="duration", start="2024-01-01", end="2024-12-31")
    r = fact("-7198000", kind="duration", start="2024-01-01", end="2024-12-31", acc="B", filed="2025-08-19")
    assert compare("t", o, r).delta == Decimal("18950000")


def test_identical_is_no_correction():
    c = compare("t", fact("391035000000"), fact("391035000000", acc="B", filed="2025-10-31"))
    assert c.status == "no_correction_found" and c.delta == 0


def test_wrong_period_rejected():
    o = fact("391035000000", kind="duration", start="2023-10-01", end="2024-09-28")
    r = fact("416161000000", kind="duration", start="2024-09-29", end="2025-09-27", acc="B", filed="2025-10-31")
    c = compare("t", o, r)
    assert c.status == "not_comparable" and "period" in c.reason and c.delta is None


def test_quarter_vs_ytd_rejected():
    o = fact("1", kind="duration", start="2024-07-01", end="2024-09-30")
    r = fact("2", kind="duration", start="2024-01-01", end="2024-09-30", acc="B", filed="2025-01-01")
    assert compare("t", o, r).status == "not_comparable"


def test_wrong_unit_rejected():
    assert compare("t", fact("1"), fact("1", unit="EUR", acc="B", filed="2025-01-01")).status == "not_comparable"


def test_wrong_dimension_rejected():
    c = compare("t", fact("1"), fact("2", dims={"srt:ConsolidationItemsAxis": "X"}, acc="B", filed="2025-01-01"))
    assert c.status == "not_comparable" and "dimensions" in c.reason


def test_unknown_dimensions_not_equal_empty():
    c = compare("t", fact("1"), fact("2", acc="B", filed="2025-01-01").model_copy(update={"dimensions": None}))
    assert c.status == "not_comparable" and "unknown" in c.reason


def test_unknown_scope_rejected():
    assert compare("t", fact("1", scope=None), fact("2", acc="B", filed="2025-01-01")).status == "not_comparable"


def test_ambiguous_concept_mapping_rejected():
    c = compare(
        "t", fact("1"), fact("2", concept="us-gaap:AccruedLiabilitiesAndOtherLiabilities", acc="B", filed="2025-01-01")
    )
    assert c.status == "not_comparable" and "concept" in c.reason


def test_rounding_only_flagged():
    c = compare("t", fact("1666000", decimals=-6), fact("1666400", decimals=-6, acc="B", filed="2025-01-01"))
    assert c.status == "no_correction_found" and "rounding" in c.reason


def test_same_accession_marked_table_only():
    c = compare("t", fact("1"), fact("2"))
    assert c.pair_label == "correction_table_only" and not c.independent_sources


def test_as_of_inclusive():
    items = [{"filed": "2025-04-02"}, {"filed": "2025-04-03"}, {"filed": "2025-04-04"}]
    assert filter_as_of(items, "2025-04-03") == items[:2]


def test_predecessor_entity_rejected_same_cik():
    """Same CIK, different reporting entity (SPAC registrant vs post-merger company) must not compare."""
    o = fact(
        "-523757",
        kind="duration",
        start="2024-01-01",
        end="2024-09-30",
        entity="Swiftmerge Acquisition Corp.",
        concept="us-gaap:NetIncomeLoss",
    )
    r = fact(
        "-3016516",
        kind="duration",
        start="2024-01-01",
        end="2024-09-30",
        entity="AleAnna, Inc.",
        acc="B",
        filed="2025-11-12",
        concept="us-gaap:NetIncomeLoss",
    )
    c = compare("t", o, r)
    assert c.status == "not_comparable" and "entity" in c.reason


def test_unknown_entity_rejected():
    assert compare("t", fact("1", entity=None), fact("2", acc="B", filed="2025-01-01")).status == "not_comparable"


def test_entity_name_punctuation_normalized():
    assert (
        compare("t", fact("1", entity="CXApp Inc."), fact("1", entity="CXAPP INC", acc="B", filed="2025-01-01")).status
        == "no_correction_found"
    )


from app.pipeline.compare_facts import select_pairs  # noqa: E402

C = [
    "us-gaap:AccruedLiabilitiesCurrent",
    "us-gaap:AccountsPayableAndAccruedLiabilitiesCurrent",
    "us-gaap:AccruedLiabilitiesCurrentAndNoncurrent",
]
D = {"srt:StatementScenarioAxis": "x:Successor"}


def _k(concept, value, role, dims=D):
    return fact(value, concept=concept, role=role, dims=dims, acc="K", filed="2025-04-07")


def test_select_pairs_verified_mapping_by_previously_reported():
    q = fact("1666000", dims=D)
    facts = [
        q,
        _k(C[1], "1666000", "as_previously_reported"),
        _k(C[1], "359000", "adjustment"),
        _k(C[1], "2025000", "as_reported"),
    ]
    c = select_pairs("t", facts, C)[0]
    assert (
        c.status == "candidate_discrepancy"
        and c.delta == 359000
        and c.pair_label == "independent"
        and "mapping" in c.reason
    )


def test_select_pairs_ambiguous_mapping_rejected():
    facts = [
        fact("1666000", dims=D),
        fact("1666000", concept=C[2], dims=D),
        _k(C[1], "1666000", "as_previously_reported"),
        _k(C[1], "2025000", "as_reported"),
    ]
    assert select_pairs("t", facts, C)[0].status == "not_comparable"


def test_select_pairs_zero_never_maps():
    facts = [fact("0", dims=D), _k(C[1], "0", "as_previously_reported"), _k(C[1], "5", "as_reported")]
    c = select_pairs("t", facts, C)[0]
    assert c.pair_label == "correction_table_only"


def test_select_pairs_same_concept_must_equal_previously_reported():
    facts = [
        fact("100000", concept=C[1], dims=D),
        _k(C[1], "90000", "as_previously_reported"),
        _k(C[1], "120000", "as_reported"),
    ]
    assert select_pairs("t", facts, C)[0].status == "not_comparable"


def test_select_pairs_never_drifts_to_dimensional_facts():
    facts = [
        fact("5", dims={"srt:ProductOrServiceAxis": "P"}),
        fact("6", dims={"srt:ProductOrServiceAxis": "P"}, acc="B", filed="2025-01-01"),
        fact("100"),
    ]
    c = select_pairs("t", facts, C)[0]
    assert c.status == "insufficient_evidence"
