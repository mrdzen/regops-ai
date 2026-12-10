"""E1: fetch SEC metadata and filings with provenance.

How it works:
- `submissions(client, cik)` loads data.sec.gov/submissions/CIK##########.json and flattens
  `filings.recent` into a list of dicts (accession, form, filed, accepted, primary doc, report date).
- `company_facts(client, cik)` loads the XBRL Company Facts JSON.
- `filing_doc_url(cik, accession, doc)` builds an Archives URL from metadata (never from the golden file).
- `record(...)` appends a provenance row to results/fetch_manifest.json.
Discovery mode selects filings purely from metadata (form type + filed date <= as_of).
"""

from __future__ import annotations

import json
from pathlib import Path

from .sec_client import RESULTS, FetchResult, SecClient

MANIFEST = RESULTS / "fetch_manifest.json"


def _rc(client: SecClient, case_id: str) -> str:
    """Manifest rows use the run's own case id (e.g. P01_FILED), not the budget bucket (P01)."""
    return getattr(client, "run_case", None) or case_id


def cik10(cik: str) -> str:
    return str(int(cik)).zfill(10)


def _manifest() -> list[dict]:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []


def record(
    res: FetchResult,
    *,
    case_id: str,
    kind: str,
    accession: str | None = None,
    form: str | None = None,
    filed: str | None = None,
    accepted: str | None = None,
    method: str = "direct",
) -> None:
    rows = _manifest()
    key = (res.url, case_id)
    rows = [r for r in rows if (r["url"], r["case_id"]) != key]
    rows.append(
        {
            "case_id": case_id,
            "kind": kind,
            "url": res.url,
            "accession": accession,
            "form": form,
            "filed": filed,
            "accepted": accepted,
            "sha256": res.sha256,
            "retrieved_at": res.retrieved_at,
            "http_status": res.status,
            "from_cache": res.from_cache,
            "bytes": len(res.content),
            "local_path": str(res.path.relative_to(RESULTS.parent)),
            "acquisition": method,
        }
    )
    MANIFEST.write_text(json.dumps(sorted(rows, key=lambda r: (r["case_id"], r["url"])), indent=1))


def submissions(client: SecClient, cik: str, case_id: str, meta: dict | None = None) -> list[dict]:
    """Filing rows of the `recent` page. `meta`, if given, receives `former_names` (the registrant's `formerNames`
    entries as published today: callers must apply the as-of cutoff to their dates)."""
    url = f"https://data.sec.gov/submissions/CIK{cik10(cik)}.json"
    res = client.get(url)
    record(res, case_id=_rc(client, case_id), kind="submissions")
    data = json.loads(res.content)
    if meta is not None:
        meta["former_names"] = list(data.get("formerNames") or [])
    rows = _flatten(data["filings"]["recent"])
    for extra in data["filings"].get("files", []):
        # older metadata pages: only fetched when needed by caller (see `older=True`)
        pass
    return rows


def _flatten(recent: dict) -> list[dict]:
    n = len(recent["accessionNumber"])
    return [
        {
            "accession": recent["accessionNumber"][i],
            "form": recent["form"][i],
            "filed": recent["filingDate"][i],
            "accepted": recent.get("acceptanceDateTime", [None] * n)[i],
            "report_date": recent.get("reportDate", [None] * n)[i],
            "primary_doc": recent.get("primaryDocument", [None] * n)[i],
            "items": recent.get("items", [""] * n)[i],
            "is_xbrl": recent.get("isXBRL", [0] * n)[i],
        }
        for i in range(n)
    ]


def company_facts(client: SecClient, cik: str, case_id: str) -> tuple[dict, str]:
    """-> (parsed JSON, sha256 of the raw response bytes as stored in fixtures/raw)"""
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10(cik)}.json"
    res = client.get(url)
    record(res, case_id=_rc(client, case_id), kind="companyfacts")
    return json.loads(res.content), res.sha256


def filing_doc_url(cik: str, accession: str, doc: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}"


def fetch_doc(
    client: SecClient, cik: str, filing: dict, doc: str, case_id: str, kind: str, method: str = "discovery"
) -> FetchResult:
    res = client.get(filing_doc_url(cik, filing["accession"], doc))
    record(
        res,
        case_id=_rc(client, case_id),
        kind=kind,
        accession=filing["accession"],
        form=filing["form"],
        filed=filing["filed"],
        accepted=filing.get("accepted"),
        method=method,
    )
    return res


def filing_index(client: SecClient, cik: str, filing: dict, case_id: str) -> list[dict]:
    """Directory listing of a filing (index.json) -> list of {name, size, ...}."""
    url = filing_doc_url(cik, filing["accession"], "index.json")
    res = client.get(url)
    record(
        res,
        case_id=_rc(client, case_id),
        kind="filing_index",
        accession=filing["accession"],
        form=filing["form"],
        filed=filing["filed"],
        accepted=filing.get("accepted"),
    )
    return json.loads(res.content)["directory"]["item"]


import os

# Only the instance is needed by our parser; linkbases are fetched only when XBRL_FULL=1 (e.g. for EdgarTools).
XBRL_SUFFIXES = (
    ("_htm.xml", ".xsd", "_cal.xml", "_def.xml", "_lab.xml", "_pre.xml")
    if os.getenv("XBRL_FULL") == "1"
    else ("_htm.xml",)
)


def fetch_xbrl_files(client: SecClient, cik: str, filing: dict, case_id: str) -> dict[str, FetchResult]:
    """Fetch the inline-XBRL extracted instance + taxonomy extension files through our limiter.
    Returns {suffix: local_path}. EdgarTools then parses these offline (XBRL.from_files)."""
    items = filing_index(client, cik, filing, case_id)
    out: dict[str, FetchResult] = {}
    for it in items:
        name = it["name"]
        for suf in XBRL_SUFFIXES:
            if name.endswith(suf) and suf not in out and not name.startswith("Financial_Report"):
                res = fetch_doc(client, cik, filing, name, case_id, kind=f"xbrl{suf}")
                if res.status == 200:
                    out[suf] = res
    return out
