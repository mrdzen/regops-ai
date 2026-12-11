"""E2: extract versioned facts for a case from public inputs only.

How it works (per case):
1. Discovery: from SEC submissions metadata keep periodic XBRL filings with filed <= as_of whose
   report date is on/after the case period end (and within 15 months). Annual durations use only
   10-K/10-K/A; instants and shorter durations use 10-Q/10-K families. Max 8 filings.
2. Company Facts (method=companyfacts): every historical version of the candidate concepts for the
   exact period; used as a cross-check. Company Facts carries no dimensions/contexts, so these facts
   get `dimensions=None` (unknown) and `scope=None` and can never be compared on their own.
3. Filing XBRL (method=filing_xbrl): each candidate filing's instance is fetched through our limiter
   and parsed (xbrl_instance.py). Facts with `srt:RestatementAxis` are classified as
   as_previously_reported / adjustment; facts without it are as_reported (in a filing that also
   reports previously-reported values, as_reported == as restated).
   Scope is "consolidated" only when no segment/consolidation-items axis is present.
4. HTML correction tables (method=html_table) are handled in html_tables.py for cases without
   XBRL restatement tagging.
The concept hint is mapped to a small list of candidate us-gaap QNames (CONCEPT_CANDIDATES); this is
an explicit, documented limitation, not a general taxonomy mapper.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..config import get_settings
from .fetch_filings import company_facts, fetch_xbrl_files, submissions
from .models import Case, CasePeriod, FilingRow, FinancialFact, Period, Role, Source
from .sec_client import SecClient
from .xbrl_instance import RawFact, registrant_name
from .xbrl_instance import parse_instance as _own_parse_instance


def parse_instance(path: Path) -> list[RawFact]:
    """XBRL fact source; default EdgarTools adapter; XBRL_BACKEND=own uses the lxml parser (same RawFact output)."""
    if get_settings().xbrl_backend.lower() == "edgartools":
        from .xbrl_edgartools import parse_instance as et

        return et(path)
    return _own_parse_instance(path)


# MVP support matrix (SPEC-001): only net income (loss) is verified (NetIncomeLoss, with the ProfitLoss fallback
# guarded by `nci_flags`). The other entries are UNVERIFIED: kept for the spike cases, not offered in a catalog.
CONCEPT_CANDIDATES: dict[str, list[str]] = {
    "accrued liabilities": [
        "us-gaap:AccruedLiabilitiesCurrent",
        "us-gaap:AccountsPayableAndAccruedLiabilitiesCurrent",
        "us-gaap:AccruedLiabilitiesCurrentAndNoncurrent",
    ],
    "net income (loss)": ["us-gaap:NetIncomeLoss", "us-gaap:ProfitLoss"],
    "net loss": ["us-gaap:NetIncomeLoss", "us-gaap:ProfitLoss"],
    "total net sales": ["us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap:Revenues"],
    "revenue": ["us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap:Revenues"],
}
RESTATEMENT_AXIS = "srt:RestatementAxis"
SCOPE_AXES = (
    "ConsolidationItemsAxis",
    "StatementBusinessSegmentsAxis",
    "SegmentReportingInformation",
    "StatementGeographicalAxis",
    "ProductOrServiceAxis",
    "LegalEntityAxis",
    "StatementEquityComponentsAxis",
)
PERIODIC = {"10-K", "10-K/A", "10-Q", "10-Q/A"}


def _days(p: CasePeriod) -> int | None:
    if p["kind"] == "instant":
        return None
    if p["start"] is None:
        raise ValueError(f"duration period without a start date: {p}")
    return (date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days


def discover_filings(
    rows: list[FilingRow], period: CasePeriod, as_of: str, cap: int = 8
) -> tuple[list[FilingRow], list[FilingRow]]:
    """Return (selected, excluded_with_reason) using only metadata."""
    end = date.fromisoformat(period["end"])
    annual = (_days(period) or 0) > 300
    forms = {"10-K", "10-K/A"} if annual else PERIODIC
    selected: list[FilingRow] = []
    excluded: list[FilingRow] = []
    for r in rows:
        if r["form"] not in PERIODIC:
            continue
        why = None
        if r["filed"] > as_of:
            why = "filed after as_of"
        elif r["form"] not in forms:
            why = "form cannot carry an annual duration"
        elif not r["is_xbrl"]:
            why = "no XBRL"
        elif not r["report_date"] or date.fromisoformat(r["report_date"]) < end:
            why = "report date before period end"
        elif (date.fromisoformat(r["report_date"]) - end).days > 460:
            why = "report date >15 months after period end"
        (excluded if why else selected).append({**r, **({"excluded_reason": why} if why else {})})
    selected.sort(key=lambda r: r["filed"])
    if len(selected) > cap:
        excluded += [{**r, "excluded_reason": "cap"} for r in selected[cap:]]
        selected = selected[:cap]
    return selected, excluded


def from_companyfacts(
    cf: dict[str, Any], cik: str, concepts: list[str], period: CasePeriod, as_of: str, sha: str
) -> list[FinancialFact]:
    out = []
    for qn in concepts:
        ns, name = qn.split(":")
        node = cf["facts"].get(ns, {}).get(name)
        if not node:
            continue
        for unit, facts in node["units"].items():
            for f in facts:
                if f["end"] != period["end"] or f.get("start") != period.get("start"):
                    continue
                if f["filed"] > as_of:  # point-in-time: future versions are dropped before anything else
                    continue
                out.append(
                    FinancialFact(
                        cik=cik,
                        concept=qn,
                        period=Period(**period),
                        unit=unit,
                        scope=None,
                        dimensions=None,
                        accounting_basis="US-GAAP" if ns == "us-gaap" else None,
                        value=Decimal(str(f["val"])),
                        raw_value=str(f["val"]),
                        source=Source(
                            accession=f["accn"],
                            form=f["form"],
                            filed=f["filed"],
                            url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json",
                            locator=f"companyfacts:{qn}:{unit}:{f['accn']}:{f.get('frame')}",
                            sha256=sha,
                            method="companyfacts",
                        ),
                    )
                )
    return out


def _role(dims: dict[str, str]) -> Role:
    m = dims.get(RESTATEMENT_AXIS)
    if m is None:
        return "as_reported"
    if m.endswith("ScenarioPreviouslyReportedMember"):
        return "as_previously_reported"
    local = m.split(":")[-1].lower()
    # filer-specific "as restated/corrected/revised" members (e.g. anna:AsCorrectedMember) denote the corrected total;
    # anything mentioning adjustment/correction-of/error stays an adjustment.
    if any(k in local for k in ("restated", "ascorrected", "asrevised", "asadjusted")) and "adjustment" not in local:
        return "as_reported"
    return "adjustment"


def _scope(dims: dict[str, str]) -> str | None:
    if any(any(a in d for a in SCOPE_AXES) for d in dims):
        return None
    return "consolidated"


NCI_CONCEPTS = (
    "us-gaap:NetIncomeLossAttributableToNoncontrollingInterest",
    "us-gaap:IncomeLossAttributableToNoncontrollingInterest",
    "us-gaap:MinorityInterestInNetIncomeLossOfConsolidatedEntities",
)


def nci_tag_conflict(value: Decimal, profit_loss: Decimal | None, nci: Decimal | None) -> str | None:
    """Simplified check (eval2 E26): with a nonzero noncontrolling interest, net income attributable to the parent
    (NetIncomeLoss) cannot equal consolidated ProfitLoss. If it does, the filer tagged the group total as
    NetIncomeLoss and the 'parent' value is unreliable."""
    if nci is None or profit_loss is None or nci == 0:
        return None
    if value == profit_loss:
        return (
            f"nci_tag_conflict: NetIncomeLoss {value} equals consolidated ProfitLoss while noncontrolling interest is "
            f"{nci}; the tagged value likely includes the noncontrolling interest"
        )
    return None


def base_dims_key(dims: dict[str, str]) -> tuple[tuple[str, str], ...]:
    """Dimension key without the restatement axis: previously-reported, adjustment and restated facts of one line share
    it, so they are checked against the same NCI and ProfitLoss facts."""
    return tuple(sorted((k, v) for k, v in dims.items() if k != RESTATEMENT_AXIS))


def nci_flags(
    qname: str,
    value: Decimal,
    profit_loss: Decimal | None,
    nci: Decimal | None,
    profit_tagged: bool | None = None,
) -> list[str]:
    """Quality flags for net-income facts of a company with a nonzero noncontrolling interest (NCI). Pure.

    `profit_loss` is the ProfitLoss value in the fact's exact context (None if absent there); `profit_tagged` says
    whether ProfitLoss is tagged for the line at all (defaults to `profit_loss is not None`); `nci` is the NCI value
    for the line (None = unknown). With NCI zero or unknown nothing is flagged.
    - ProfitLoss is the group total including NCI, never net income attributable to the parent.
    - NetIncomeLoss with NCI but no ProfitLoss tagged cannot be checked against the group total.
    - NetIncomeLoss equal to ProfitLoss: see `nci_tag_conflict` (eval2 E26)."""
    if nci is None or nci == 0:
        return []
    if profit_tagged is None:
        profit_tagged = profit_loss is not None
    if qname == "us-gaap:ProfitLoss":
        return [
            f"profitloss_includes_nci: ProfitLoss {value} includes noncontrolling interest {nci}; it is not net "
            f"income attributable to the parent"
        ]
    if qname != "us-gaap:NetIncomeLoss":
        return []
    if not profit_tagged:
        return [
            f"nci_unverifiable: noncontrolling interest is {nci} but ProfitLoss is not tagged, so NetIncomeLoss "
            f"{value} cannot be checked against the group total"
        ]
    flag = nci_tag_conflict(value, profit_loss, nci)
    return [flag] if flag else []


def html_row_nci_flags(label: str, nci: Decimal | None) -> list[str]:
    """Flag for an HTML statement row taken from a filing whose XBRL reports a nonzero NCI for the period: the
    "Net loss" / "Net income (loss)" row may be the group total. `nci` None = filing not XBRL-parsed (unknown). Pure."""
    if nci is None or nci == 0:
        return []
    return [
        f'html_row_nci: the "{label}" row may include noncontrolling interest {nci}; it is not verified as net '
        f"income attributable to the parent"
    ]


def from_filing_xbrl(
    client: SecClient,
    cik: str,
    filing: FilingRow,
    concepts: list[str],
    period: CasePeriod,
    case_id: str,
    nci_out: dict[str, Decimal] | None = None,
) -> list[FinancialFact]:
    """`nci_out`, if given, receives {accession: NCI value of the period without dimensions} when the filing tags one."""
    files = fetch_xbrl_files(client, cik, filing, case_id)
    res = files.get("_htm.xml")
    if not res:
        return []
    inst, sha, inst_name = res.path, res.sha256, res.url.rsplit("/", 1)[-1]
    entity = registrant_name(inst)
    seen, out = set(), []
    raw = parse_instance(inst)
    same_period = [
        f
        for f in raw
        if f.kind == period["kind"]
        and f.end == period["end"]
        and f.start == period.get("start")
        and f.unit
        and "USD" in f.unit
        and "shares" not in f.unit
    ]
    # ProfitLoss and NCI of the period: by exact dimensions, and by base dimensions (without the restatement axis)
    DimKey = tuple[tuple[str, str], ...]
    profit: dict[DimKey, Decimal] = {}
    profit_lines: set[DimKey] = set()
    nci: dict[DimKey, Decimal] = {}
    nci_base: dict[DimKey, Decimal] = {}
    for f in same_period:
        dk, bk = tuple(sorted(f.dims.items())), base_dims_key(f.dims)
        if f.qname == "us-gaap:ProfitLoss":
            profit[dk] = f.value
            profit_lines.add(bk)
        elif f.qname in NCI_CONCEPTS:
            nci.setdefault(dk, f.value)
            nci_base.setdefault(bk, f.value)
    if nci_out is not None and nci.get(()) is not None:
        nci_out[filing["accession"]] = nci[()]
    for f in raw:
        if (
            f.qname not in concepts
            or f.kind != period["kind"]
            or f.end != period["end"]
            or f.start != period.get("start")
        ):
            continue
        if not f.unit or "USD" not in f.unit or "shares" in f.unit:
            continue
        key = (f.qname, tuple(sorted(f.dims.items())), f.value)
        if key in seen:
            continue
        seen.add(key)
        dk, bk = tuple(sorted(f.dims.items())), base_dims_key(f.dims)
        base = dict(bk)
        flags = nci_flags(
            f.qname, f.value, profit.get(dk), nci.get(dk, nci_base.get(bk)), profit_tagged=bk in profit_lines
        )
        out.append(
            FinancialFact(
                quality_flags=flags,
                cik=cik,
                entity=entity,
                concept=f.qname,
                period=Period(**period),
                unit="USD",
                scope=_scope(base),
                dimensions=base,
                accounting_basis="US-GAAP",
                value=f.value,
                raw_value=f.raw,
                decimals=f.decimals,
                role=_role(f.dims),
                source=Source(
                    accession=filing["accession"],
                    form=filing["form"],
                    filed=filing["filed"],
                    url=res.url,  # the XBRL instance actually parsed; sha256 below is of this file
                    locator=f"xbrl:{inst_name}#{f.fact_id or f.context}"
                    + (f"[{RESTATEMENT_AXIS}={f.dims[RESTATEMENT_AXIS]}]" if RESTATEMENT_AXIS in f.dims else ""),
                    sha256=sha,
                    method="filing_xbrl",
                ),
            )
        )
    return out


def extract_case(case: Case, client: SecClient) -> dict[str, Any]:
    cik, period, as_of = case["cik"], case["period"], case["as_of"]
    concepts = CONCEPT_CANDIDATES[case["concept_hint"]]
    meta: dict[str, Any] = {}
    rows = submissions(client, cik, case["case_id"], meta=meta)
    periods = [period] + ([case["compare_against_period"]] if case.get("compare_against_period") else [])
    facts: list[FinancialFact] = []
    nci_by_accession: dict[str, Decimal] = {}
    trace: dict[str, Any] = {"concept_candidates": concepts, "methods": {}, "discovery": []}
    cf, cf_sha = company_facts(client, cik, case["case_id"])
    for p in periods:
        cff = from_companyfacts(cf, cik, concepts, p, as_of, cf_sha)
        facts += cff
        trace["methods"].setdefault("companyfacts", 0)
        trace["methods"]["companyfacts"] += len(cff)
        sel, exc = discover_filings(rows, p, as_of)
        trace["discovery"].append(
            {
                "period": p,
                "selected": [s["accession"] + " " + s["form"] + " " + s["filed"] for s in sel],
                "excluded_count": len(exc),
                "excluded_sample": [
                    (e["accession"], e["form"], e["filed"], e["excluded_reason"])
                    for e in exc
                    if e["excluded_reason"] == "filed after as_of"
                ][:10],
            }
        )
        for filing in sel:
            ff = from_filing_xbrl(
                client, cik, filing, concepts, p, case["case_id"], nci_out=nci_by_accession if p == period else None
            )
            facts += ff
            trace["methods"].setdefault("filing_xbrl", 0)
            trace["methods"]["filing_xbrl"] += len(ff)
    return {
        "facts": facts,
        "trace": trace,
        "filings": rows,
        "nci_by_accession": nci_by_accession,
        "former_names": meta.get("former_names", []),
    }
