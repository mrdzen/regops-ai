from decimal import Decimal

from app.pipeline.extract_facts import discover_filings
from app.pipeline.html_tables import correction_table_rows, parse_number, period_from_phrase, statement_row
from app.pipeline.xbrl_edgartools import parse_instance

HTML = """<html><body>
<table>
<tr><td>Nine Months Ended September 30, 2024</td></tr>
<tr><td>CONSOLIDATED STATEMENT OF OPERATIONS</td><td>Previously Reported</td><td>Correction</td><td>As Corrected</td></tr>
<tr><td>Net loss attributable to Common Member Units</td><td>$ (</td><td>158,744,622</td><td>)</td><td>304,929</td><td>(158,439,693)</td></tr>
<tr><td>Net loss</td><td>$ (</td><td>3,321,445</td><td>)</td><td>304,929</td><td>$ (</td><td>3,016,516</td><td>)</td></tr>
</table>
<table><tr><td>Nine months ended September 30,</td><td>2024</td><td>2023</td></tr>
<tr><td>Net loss</td><td>(3,321,445)</td><td>(2,596,496)</td></tr></table>
</body></html>"""


def test_parse_number():
    assert parse_number("(3,321,445)") == Decimal("-3321445")
    assert parse_number("304,929") == Decimal("304929")
    assert parse_number("—") == 0
    assert parse_number("Net loss") is None


def test_correction_row_exact_label_and_parentheses():
    rows = correction_table_rows(HTML, "Net loss")
    assert len(rows) == 1
    r = rows[0]
    assert (r["previously_reported"], r["adjustment"], r["as_corrected"]) == (
        Decimal("-3321445"),
        Decimal("304929"),
        Decimal("-3016516"),
    )
    assert r["previously_reported"] + r["adjustment"] == r["as_corrected"]


def test_period_phrase_nine_months_is_ytd_not_quarter():
    assert period_from_phrase("Nine Months Ended September 30, 2024") == {
        "kind": "duration",
        "start": "2024-01-01",
        "end": "2024-09-30",
    }
    assert period_from_phrase("Three Months Ended September 30, 2024")["start"] == "2024-07-01"


def test_statement_row():
    rows = statement_row(HTML, "Net loss", ["nine months ended"])
    assert any(r["values"][:2] == [Decimal("-3321445"), Decimal("-2596496")] for r in rows)


def _f(acc, form, filed, rep):
    return {
        "accession": acc,
        "form": form,
        "filed": filed,
        "report_date": rep,
        "is_xbrl": 1,
        "primary_doc": "x.htm",
        "items": "",
    }


def test_discovery_excludes_post_cutoff_filings():
    rows = [_f("A", "10-Q", "2024-11-12", "2024-09-30"), _f("B", "10-K", "2025-04-07", "2024-12-31")]
    sel, exc = discover_filings(rows, {"kind": "instant", "start": None, "end": "2024-09-30"}, "2025-04-04")
    assert [s["accession"] for s in sel] == ["A"]
    assert exc[0]["accession"] == "B" and exc[0]["excluded_reason"] == "filed after as_of"
    sel, _ = discover_filings(rows, {"kind": "instant", "start": None, "end": "2024-09-30"}, "2025-04-07")
    assert [s["accession"] for s in sel] == ["A", "B"]  # inclusive cutoff


def test_discovery_annual_uses_only_annual_forms():
    rows = [_f("Q", "10-Q", "2025-05-01", "2025-03-31"), _f("K", "10-K", "2025-03-01", "2024-12-31")]
    sel, _ = discover_filings(rows, {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"}, "2025-12-31")
    assert [s["accession"] for s in sel] == ["K"]


def test_companyfacts_future_versions_dropped():
    from app.pipeline.extract_facts import from_companyfacts

    cf = {
        "facts": {
            "us-gaap": {
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            {
                                "end": "2024-12-31",
                                "start": "2024-01-01",
                                "val": -26148000,
                                "accn": "A",
                                "form": "10-K",
                                "filed": "2025-03-27",
                            },
                            {
                                "end": "2024-12-31",
                                "start": "2024-01-01",
                                "val": -7198000,
                                "accn": "B",
                                "form": "10-K/A",
                                "filed": "2025-08-19",
                            },
                        ]
                    }
                }
            }
        }
    }
    got = from_companyfacts(
        cf,
        "1",
        ["us-gaap:NetIncomeLoss"],
        {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"},
        "2025-08-18",
        "s",
    )
    assert [f.source.accession for f in got] == ["A"]
    assert got[0].dimensions is None and got[0].scope is None  # unknown, not empty


def test_xbrl_non_numeric_fact_text_is_skipped(tmp_path):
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
