"""SPEC-001 phase 2: business-combination guard (SPAC predecessor vs successor under one CIK)."""

from app.pipeline.compare_facts import compare
from app.pipeline.investigate import SPAC_NAME_RE, business_combination_signal, decide
from tests.test_compare import fact

PERIOD_END, AS_OF = "2024-09-30", "2026-06-30"
CASE = {
    "case_id": "X",
    "concept_hint": "net loss",
    "as_of": AS_OF,
    "period": {"kind": "duration", "start": "2024-01-01", "end": PERIOD_END},
}


def k8(filed, items, acc="8K"):
    return {"accession": acc, "form": "8-K", "filed": filed, "items": items}


def pair(acc_rev="B", independent=True):
    o = fact(
        "-1722675",
        kind="duration",
        start="2024-01-01",
        end=PERIOD_END,
        decimals=0,
        acc="A",
        filed="2024-11-26",
        entity="Abpro Holdings, Inc.",
        concept="us-gaap:NetIncomeLoss",
    )
    r = fact(
        "-2500000",
        kind="duration",
        start="2024-01-01",
        end=PERIOD_END,
        decimals=0,
        acc=acc_rev if independent else "A",
        filed="2025-04-15",
        entity="Abpro Holdings, Inc.",
        concept="us-gaap:NetIncomeLoss",
    )
    return compare("X", o, r)


def test_item_506_after_period_blocks_independent_pair():
    c = pair()
    assert c.independent_sources
    st, lim, conf = decide(c, [], [k8("2024-11-26", "1.01,2.01,5.06,9.01")], CASE)
    assert st == "not_comparable" and "business combination after the period" in lim[0] and conf == []


def test_item_506_before_period_does_not_block():
    assert business_combination_signal(PERIOD_END, AS_OF, [k8("2023-03-20", "2.01,5.06")], []) is None


def test_item_506_after_as_of_does_not_block():
    """No future data: a merger filed after the cutoff is invisible."""
    assert business_combination_signal(PERIOD_END, "2024-11-25", [k8("2024-11-26", "5.06")], []) is None


def test_item_506_on_as_of_counts():
    assert business_combination_signal(PERIOD_END, "2024-11-26", [k8("2024-11-26", "5.06")], [])


def test_other_8k_items_do_not_block():
    """Item 2.01 alone is an ordinary acquisition (Minim, 2025-07-02), not a change of reporting entity."""
    assert business_combination_signal(PERIOD_END, AS_OF, [k8("2025-07-02", "1.01,2.01,7.01,9.01")], []) is None


def test_table_only_pair_is_exempt():
    c = pair(independent=False)
    assert not c.independent_sources
    st, _, _ = decide(c, [], [k8("2024-11-26", "5.06")], CASE)
    assert st != "not_comparable"


def test_spac_former_name_after_period_blocks():
    fn = [
        {
            "name": "Atlantic Coastal Acquisition Corp. II",
            "from": "2021-12-02T05:00:00.000Z",
            "to": "2024-11-12T05:00:00.000Z",
        }
    ]
    st, lim, _ = decide(pair(), [], [], CASE, former_names=fn)
    assert st == "not_comparable" and "Atlantic Coastal Acquisition Corp. II" in lim[0]


def test_spac_former_name_after_as_of_is_ignored():
    fn = [{"name": "Atlantic Coastal Acquisition Corp. II", "to": "2024-11-12T05:00:00.000Z"}]
    assert business_combination_signal(PERIOD_END, "2024-11-11", [], fn) is None


def test_spac_former_name_before_period_is_ignored():
    fn = [{"name": "Northern Lights Acquisition Corp.", "to": "2022-09-28T04:00:00.000Z"}]
    assert business_combination_signal(PERIOD_END, AS_OF, [], fn) is None


def test_plain_rename_after_period_is_ignored():
    fn = [{"name": "MINIM, INC.", "to": "2025-02-25T05:00:00.000Z"}]
    assert business_combination_signal(PERIOD_END, AS_OF, [], fn) is None


def test_spac_name_pattern_on_seen_names():
    seen = [
        "Atlantic Coastal Acquisition Corp. II",
        "Swiftmerge Acquisition Corp.",
        "Northern Lights Acquisition Corp.",
        "Roth CH Acquisition II Co",
        "DIGITAL HEALTH ACQUISITION CORP.",
        "Murphy Canyon Acquisition Corp.",
        "Tailwind Acquisition Corp.",
    ]
    assert all(SPAC_NAME_RE.search(n) for n in seen)
    assert not any(
        SPAC_NAME_RE.search(n)
        for n in ["MINIM, INC.", "Zoom Telephonics, Inc.", "CONDUIT PHARMACEUTICALS INC.", "Acquisitions Holdings Inc."]
    )


def test_decide_without_former_names_keeps_working():
    """Existing call sites pass four arguments."""
    st, _, _ = decide(pair(), [], [], CASE)
    assert st == "insufficient_evidence"


def test_submissions_returns_former_names_without_extra_request(monkeypatch):
    import json
    from types import SimpleNamespace

    import app.pipeline.fetch_filings as ff

    data = {
        "formerNames": [{"name": "Atlantic Coastal Acquisition Corp. II", "to": "2024-11-12T05:00:00.000Z"}],
        "filings": {"recent": {"accessionNumber": ["A"], "form": ["10-Q"], "filingDate": ["2024-11-26"]}},
    }
    calls = []

    class Client:
        run_case = None  # SecClient field read by fetch_filings._rc

        def get(self, url):
            calls.append(url)
            return SimpleNamespace(content=json.dumps(data).encode())

    monkeypatch.setattr(ff, "record", lambda *a, **k: None)
    meta = {}
    rows = ff.submissions(Client(), "1893219", "T", meta=meta)
    assert len(calls) == 1 and rows[0]["accession"] == "A"
    assert meta["former_names"][0]["name"] == "Atlantic Coastal Acquisition Corp. II"
    assert ff.submissions(Client(), "1893219", "T")[0]["form"] == "10-Q"  # old call shape still works
