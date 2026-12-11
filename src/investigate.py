"""Investigation pipeline / CLI (E1-E5). Never imports golden/expected.json.

How it works for one case:
1. Load the public case from cases.json.
2. Extract versioned facts (src/extract_facts.py): Company Facts + filing XBRL, cutoff-filtered.
3. Compare (src/compare_facts.select_pairs). If XBRL gives no usable pair, try the narrow HTML
   correction-table fallback (src/html_tables.py) on discovered filings, and look for an independently
   filed original whose value equals the table's "previously reported" cell.
4. Retrieve evidence (src/retrieve_evidence.py) from cutoff-filtered candidate documents.
5. Decide status deterministically: a candidate discrepancy becomes `confirmed_correction` only if
   retrieved evidence from the revising filing or an Item 4.02 8-K contains correction language.
6. Optional LLM explanation (src/llm.py), validated against the evidence registry.
Output: results/cases/<case_id>.<mode>[.<variant>].json, labeled with run mode (live|offline) and llm label.

Usage:
  uv run python -m src.investigate --case P01 --mode live --no-llm
  uv run python -m src.investigate --all --mode offline --no-llm
  uv run python -m src.investigate --all --mode offline --no-llm --out /tmp/x/cases --results-dir /tmp/x/results
  uv run python -m src.investigate --case P01_FILED --mode live --llm [--withhold-evidence]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from .compare_facts import compare, select_pairs
from .extract_facts import CONCEPT_CANDIDATES, extract_case, html_row_nci_flags
from .fetch_filings import fetch_doc, filing_index
from .html_tables import correction_table_rows, period_from_phrase, statement_row
from .models import (
    Case,
    CasePeriod,
    Comparison,
    Evidence,
    FilingRow,
    FinancialFact,
    Period,
    Role,
    Source,
    Status,
    fetch_case_id,
    is_item_402,
    require_iso_date,
)
from .retrieve_evidence import retrieve
from .sec_client import RESULTS, OfflineMiss, SecClient, write_atomic

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "cases"
ROW_LABELS = {
    "net loss": ["Net loss"],
    "net income (loss)": ["Net income (loss)", "Net loss"],
    "accrued liabilities": ["Accrued liabilities", "Accrued expenses"],
    "total net sales": ["Total net sales"],
}


CASES_FILE = ROOT / "cases.json"
# A document is visible when its EDGAR filingDate (SEC calendar date, US Eastern) <= as_of, inclusive (SPEC-001).
AS_OF_CONVENTION = "sec_filing_date_inclusive"


def load_case(case_id: str, cases_file: Path = CASES_FILE) -> Case:
    """The public case `case_id` from `cases_file`. Its dates must be ISO (YYYY-MM-DD): the as-of cutoff compares
    them as strings, so any other format would compare wrongly."""
    for c in json.loads(cases_file.read_text(encoding="utf-8"))["cases"]:
        if c["case_id"] == case_id:
            require_iso_date(c["as_of"], f"{case_id}: as_of")
            for key in ("period", "compare_against_period"):
                if key in c:
                    if c[key]["start"] is not None:
                        require_iso_date(c[key]["start"], f"{case_id}: {key}.start")
                    require_iso_date(c[key]["end"], f"{case_id}: {key}.end")
            return c
    raise SystemExit(f"unknown case {case_id}")


def _html_fact(
    case: Case,
    filing: FilingRow,
    doc: str,
    value: Decimal,
    role: Role,
    locator: str,
    sha: str,
    scope: str | None,
    period: CasePeriod,
    entity: str | None,
) -> FinancialFact:
    # accounting_basis is not stated by an HTML table; leave it unknown (None) rather than defaulting
    return FinancialFact(
        cik=case["cik"],
        entity=entity,
        concept=f"html-row:{case['concept_hint']}",
        period=Period(**period),
        unit="USD",
        scope=scope,
        dimensions={},
        accounting_basis=None,
        value=value,
        raw_value=str(value),
        role=role,
        source=Source(
            accession=filing["accession"],
            form=filing["form"],
            filed=filing["filed"],
            url=f"https://www.sec.gov/Archives/edgar/data/{int(case['cik'])}/{filing['accession'].replace('-', '')}/{doc}",
            locator=locator,
            sha256=sha,
            method="html_table",
        ),
    )


MONTH = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]


def _end_phrase(end: str) -> str:
    y, m, d = end.split("-")
    return f"{MONTH[int(m) - 1]} {int(d)}"


# Correction-table cell -> fact role and column role, in the order previously reported, adjustment, as corrected.
CORRECTION_TABLE_COLUMNS: tuple[tuple[str, Role, str], ...] = (
    ("previously_reported", "as_previously_reported", "prev"),
    ("adjustment", "adjustment", "adj"),
    ("as_corrected", "as_reported", "corr"),
)


def html_fallback(
    client: SecClient,
    case: Case,
    filings: list[FilingRow],
    facts: list[FinancialFact],
    trace: dict[str, Any],
    nci_by_accession: dict[str, Decimal] | None = None,
) -> tuple[list[FinancialFact], Comparison | None]:
    """Correction-table fallback. The table alone yields a `correction_table_only` pair. An earlier filing whose
    statement row equals the 'previously reported' cell is recorded as corroboration; it becomes the original
    of an independent pair only if its reporting entity matches the revised filing's registrant.
    Row facts from a filing whose XBRL reports a nonzero noncontrolling interest are flagged (`html_row_nci`): the
    matched row may be the group total rather than the parent's share (SPEC-001)."""
    nci_by_accession = nci_by_accession or {}
    period, as_of, cid = case["period"], case["as_of"], fetch_case_id(case)
    labels = ROW_LABELS.get(case["concept_hint"], [])
    periodic = sorted(
        [
            f
            for f in filings
            if f["form"] in ("10-K", "10-K/A", "10-Q", "10-Q/A") and period["end"] <= f["filed"] <= as_of
        ],
        key=lambda f: f["filed"],
        reverse=True,
    )
    reg = {f.source.accession: f.entity for f in facts if f.source.method == "filing_xbrl" and f.entity}
    log = trace.setdefault("html_fallback", [])
    for f in periodic[:4]:
        res = fetch_doc(client, case["cik"], f, f["primary_doc"], cid, kind="primary_doc")
        for lab in labels:
            for row in correction_table_rows(res.content, lab):
                p = period_from_phrase(row["period_phrase"] or "")
                log.append(
                    {
                        "accession": f["accession"],
                        "table": row["table_index"],
                        "row": row["row_index"],
                        "period_phrase": row["period_phrase"],
                        "derived_period": p,
                        "cells": row["cells"],
                        "column_roles": row["column_roles"],
                        "scale": row["scale"],
                        "foots": row["foots"],
                    }
                )
                if p != period or not row["foots"]:
                    continue  # wrong period, or previously + correction != corrected: never use
                scope = "consolidated" if "consolidated" in row["header"].lower() else None
                ent = reg.get(f["accession"])  # registrant of the revising filing (dei:EntityRegistrantName)
                loc = f"{f['primary_doc']}#table={row['table_index']};row={row['row_index']}"
                roles = row["column_roles"]
                # One fact per correction-table column; every argument is passed explicitly (no closure over the loop).
                pr, adj, rv = (
                    _html_fact(
                        case,
                        f,
                        f["primary_doc"],
                        row[cell],
                        role,
                        f"{loc};col={roles.index(column) + 1}",
                        res.sha256,
                        scope,
                        period,
                        ent,
                    )
                    for cell, role, column in CORRECTION_TABLE_COLUMNS
                )
                row_flags = html_row_nci_flags(lab, nci_by_accession.get(f["accession"]))
                for hf in (pr, adj, rv):
                    hf.quality_flags = list(row_flags)
                cmp = compare(case["case_id"], pr, rv)
                orig = find_original(client, case, filings, f, lab, pr.value, period, trace)
                extra = []
                if orig is not None:
                    o = orig.model_copy(
                        update={"quality_flags": html_row_nci_flags(lab, nci_by_accession.get(orig.source.accession))}
                    )
                    ic = compare(case["case_id"], o, rv)
                    if ic.status in ("candidate_discrepancy", "no_correction_found"):
                        ic.reason += (
                            f"; original row value equals the correction table's previously-reported cell ({pr.value})"
                        )
                        cmp = ic
                    else:
                        cmp.notes.append(
                            f"previously-reported value {pr.value} is corroborated by {o.source.accession} "
                            f"({o.source.locator}), but that document is not comparable as the original: {ic.reason}"
                        )
                    extra = [o]
                else:
                    cmp.notes.append("no earlier filing row matched the previously-reported value")
                return [pr, adj, rv] + extra, cmp
    return [], None


def find_original(
    client: SecClient,
    case: Case,
    filings: list[FilingRow],
    corr_filing: FilingRow,
    label: str,
    prev_value: Decimal,
    period: CasePeriod,
    trace: dict[str, Any],
) -> FinancialFact | None:
    """Search earlier filings (periodic primary docs; EX-99 exhibits of 8-Ks reporting Item 2.01 completion of an
    acquisition) for a statement row with the same label whose column header names the same period end date
    and length. Returns the matching fact (entity parsed from the document title, None if not parsed)."""
    cid = fetch_case_id(case)
    year = period["end"][:4]
    phrase = {9: "nine months ended", 6: "six months ended", 3: "three months ended"}
    months = None
    if period["kind"] == "duration":
        if period["start"] is None:
            raise ValueError(f"duration period without a start date: {period}")
        months = int(period["end"][5:7]) - int(period["start"][5:7]) + 1
    must = ([phrase[months]] if months in phrase else []) + [_end_phrase(period["end"])]
    cands = []
    for f in filings:
        if not (period["end"] <= f["filed"] < corr_filing["filed"]):
            continue
        if f["form"] in ("10-K", "10-Q"):
            cands.append((f, f["primary_doc"]))
        elif f["form"].startswith("8-K") and "2.01" in (f.get("items") or ""):
            for it in filing_index(client, case["cik"], f, cid):
                if re.search(r"ex-?99", it["name"], re.I) and it["name"].endswith(".htm"):
                    cands.append((f, it["name"]))
    tried: list[dict[str, Any]] = []
    trace["original_search"] = tried
    for f, doc in cands[:8]:
        res = fetch_doc(client, case["cik"], f, doc, cid, kind="original_candidate")
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", res.content[:20000].decode("utf-8", "ignore")))
        for row in statement_row(res.content, label, must):
            years = list(dict.fromkeys(re.findall(r"20\d\d", row["header"])))
            if year not in years or len(row["values"]) < len(years):
                continue
            v = row["values"][years.index(year)]
            em = re.search(
                r"(?i)(?:statements|information) of ([A-Z][A-Za-z0-9 ,.&'-]+?(?:LLC|Inc\.?|Corp\.?|Corporation|Ltd\.?))",
                title,
            )
            ent = em.group(1).strip() if em else None
            tried.append(
                {
                    "accession": f["accession"],
                    "form": f["form"],
                    "doc": doc,
                    "table": row["table_index"],
                    "value": str(v),
                    "entity_parsed": ent,
                    "matches_previously_reported": v == prev_value,
                }
            )
            if v == prev_value and v != 0:
                scope = "consolidated" if "consolidated" in title.lower() else None
                return _html_fact(
                    case,
                    f,
                    doc,
                    v,
                    "as_reported",
                    f"{doc}#table={row['table_index']};row={row['row_index']};col={years.index(year) + 1}",
                    res.sha256,
                    scope,
                    period,
                    ent,
                )
    return None


STRONG = re.compile(
    r"(?i)restat(e|ed|ement)|previously reported|non-reliance|should no longer be relied|"
    r"item 4\.02|as corrected|correction of (an |the )?(error|misstatement)|immaterial (error|correction)"
)


# corporate-law phrases ("Amended and Restated Bylaws") are not accounting restatements
LEGAL_RESTATE = re.compile(r"(?i)amend(ed)? and restat(ed?|ement)\b")


BOILERPLATE = re.compile(
    r"(?i)check mark|clawback|240\.10D-1|recovery of erroneously awarded|"
    r"articles of incorporation|certificate of incorporation|bylaws"
)


def _period_terms(period: CasePeriod) -> list[str]:
    y, m, d = period["end"].split("-")
    month = MONTH[int(m) - 1]
    return [f"{month} {int(d)}, {y}", f"{month} {int(d)} {y}", f"{month[:3]}. {int(d)}, {y}"]


def post_period_402(filings: list[FilingRow], period_end: str, as_of: str) -> list[FilingRow]:
    """Item 4.02 8-Ks filed on or after the period end and on or before `as_of`, in input order."""
    return [f for f in filings if is_item_402(f) and period_end <= f["filed"] <= as_of]


def confirming_sources(cmp: Comparison, filings: list[FilingRow], case: Case) -> set[str]:
    """Accessions whose passages can confirm a correction: the revising filing, the correction table's filing and
    every post-period Item 4.02 8-K."""
    out = {f["accession"] for f in post_period_402(filings, case["period"]["end"], case["as_of"])}
    if cmp.revised:
        out.add(cmp.revised.source.accession)
    if cmp.correction_source:
        out.add(cmp.correction_source)
    return out


VALUE_BEFORE = re.compile(r"\b(?:previously|as reported|as originally|as initially|as filed)\b")
# "adjusted" and "correctly" are left out on purpose: they head non-GAAP and narrative tables, not corrections
VALUE_AFTER = re.compile(r"\b(?:restat\w*|revis(?:ed|ion|ions)\b|correction|corrections|corrected|adjustments?\b)")
NON_GAAP = re.compile(r"non-gaap|\bebitda\b")
TABLE_SECTION = re.compile(r"\btable block \d+$")
NUMBER = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\d|,\d)")
VALUE_MIN_SIG_DIGITS = 4


def _sig_digits(printed: str) -> int:
    """Significant digits of a printed number: separators, leading zeros and trailing zeros removed."""
    return len(re.sub(r"\D", "", printed).strip("0"))


def _table_scale(low: str) -> Decimal | None:
    """The block's stated scale; None when it states both thousands and millions (ambiguous)."""
    thousands, millions = "in thousands" in low, "in millions" in low
    if thousands and millions:
        return None
    return Decimal(1000) if thousands else Decimal(1_000_000) if millions else Decimal(1)


def _screened(e: Evidence, period: CasePeriod) -> tuple[str, str] | None:
    """The filter both confirmation rules share: the block text with corporate-law "amended and restated" removed,
    no clawback or charter boilerplate, naming the period end date -> (text, lower-case whitespace-normalised
    text); else None."""
    t = LEGAL_RESTATE.sub(" ", e.text)
    if BOILERPLATE.search(t):
        return None
    low = " ".join(t.lower().split())
    if not any(pt.lower() in low for pt in _period_terms(period)):
        return None
    return t, low


def value_confirms(cmp: Comparison, e: Evidence, case: Case) -> bool:
    """SPEC-003 value rule; pure, exact `Decimal` arithmetic, no tolerance. A table block confirms when it names the
    case period end date, has a correction-table header (a "before" word and an "after" word, after the word rule's
    corporate-law and boilerplate filters, never a non-GAAP or EBITDA table), and one row (a ` | ` segment) holds
    three consecutive number tokens that read, after the block's stated scale, the absolute original value, the
    absolute difference and the absolute revised value in that order (before | adjustment | after); the printed
    original and revised each have at least 4 significant digits. The source and `as_of` bounds are checked by the
    caller."""
    if not (cmp.original and cmp.revised) or cmp.original.value == cmp.revised.value:
        return False
    screened = _screened(e, case["period"]) if TABLE_SECTION.search(e.section) else None
    if screened is None:
        return False
    low = screened[1]
    if NON_GAAP.search(low) or not (VALUE_BEFORE.search(low) and VALUE_AFTER.search(low)):
        return False
    scale = _table_scale(low)
    if scale is None:
        return False
    want_o, want_r = abs(cmp.original.value), abs(cmp.revised.value)
    want_d = abs(cmp.revised.value - cmp.original.value)
    for row in e.text.split(" | "):
        nums = [(abs(Decimal(m.replace(",", ""))) * scale, m) for m in NUMBER.findall(row)]
        for (o, om), (d, _), (r, rm) in zip(nums, nums[1:], nums[2:], strict=False):
            if (o, d, r) == (want_o, want_d, want_r) and min(_sig_digits(om), _sig_digits(rm)) >= VALUE_MIN_SIG_DIGITS:
                return True
    return False


def _word_confirms(e: Evidence, terms: list[str], period: CasePeriod) -> bool:
    """The word rule: correction language (not corporate-law or clawback boilerplate), the period end date, and the
    concept hint or a correction-table row with 'previously reported'."""
    screened = _screened(e, period)
    if screened is None or not STRONG.search(screened[0]):
        return False
    t, low = screened
    return all(w in low for w in terms) or ("previously reported" in low and "|" in t)


def confirming_evidence(
    cmp: Comparison, evidence: list[Evidence], filings: list[FilingRow], case: Case
) -> list[Evidence]:
    """Evidence that confirms a correction for THIS line and period, from one of the `confirming_sources` filed
    <= `as_of`: correction language naming the period and the line (the word rule), or a footing correction-table
    row under a before/after header (the value rule, `value_confirms`)."""
    src = confirming_sources(cmp, filings, case)
    terms = [w for w in re.findall(r"[a-z]+", case["concept_hint"].lower()) if len(w) > 3]
    return [
        e
        for e in evidence
        if e.accession in src
        and e.filed <= case["as_of"]
        and (_word_confirms(e, terms, case["period"]) or value_confirms(cmp, e, case))
    ]


SPAC_NAME_RE = re.compile(r"(?i)\bacquisition\b")


def business_combination_signal(
    period_end: str, as_of: str, filings: list[FilingRow], former_names: Iterable[dict[str, Any]] | None
) -> str | None:
    """Evidence that the reporting entity behind this CIK changed after the period (SPEC-001): an Item 5.06 8-K
    (change in shell company status) or the end of a SPAC-like former name, dated after `period_end` and on or before
    `as_of`. Facts for the period may then come from the SPAC in one filing and from the operating company in another.
    Pure; dates after `as_of` are ignored (no future data)."""
    shell = [
        f
        for f in filings
        if f["form"].startswith("8-K")
        and "5.06" in (f.get("items") or "").split(",")
        and period_end < f["filed"] <= as_of
    ]
    if shell:
        f = min(shell, key=lambda f: f["filed"])
        return f"Item 5.06 8-K {f['accession']} filed {f['filed']}"
    for n in former_names or []:
        to = (n.get("to") or "")[:10]
        if to and SPAC_NAME_RE.search(n.get("name") or "") and period_end < to <= as_of:
            return f"former name {n['name']!r} used until {to}"
    return None


def decide(
    cmp: Comparison,
    evidence: list[Evidence],
    filings: list[FilingRow],
    case: Case,
    former_names: Iterable[dict[str, Any]] = (),
) -> tuple[Status, list[str], list[str]]:
    """-> (status, limitations, confirming evidence ids). Deterministic; no LLM."""
    lim: list[str] = []
    if cmp.independent_sources and cmp.status != "not_comparable":
        sig = business_combination_signal(case["period"]["end"], case["as_of"], filings, former_names)
        if sig:
            lim.append(
                f"business combination after the period ({sig}): the original and revised filings may report "
                "different entities"
            )
            return "not_comparable", lim, []
    flags = [fl for f in (cmp.original, cmp.revised) if f for fl in f.quality_flags]
    if flags and cmp.status != "not_comparable":
        lim.append(
            "possible XBRL tagging error in a compared filing, so the value may not be the requested line: "
            + "; ".join(flags)
        )
        return "insufficient_evidence", lim, []
    if cmp.status == "candidate_discrepancy":
        conf = confirming_evidence(cmp, evidence, filings, case)
        if conf:
            return "confirmed_correction", lim, [e.evidence_id for e in conf]
        lim.append("values differ but no retrieved disclosure names this line, period and a correction")
        return "insufficient_evidence", lim, []
    notices = post_period_402(filings, case["period"]["end"], case["as_of"])
    if cmp.status == "no_correction_found" and notices:
        lim.append(
            f"an Item 4.02 non-reliance notice was filed after the period end ({notices[0]['accession']}, "
            f"{notices[0]['filed']}); unchanged values do not show that no correction applies"
        )
        return "insufficient_evidence", lim, []
    if cmp.status == "insufficient_evidence":
        lim.append(
            "a single visible filing version cannot establish that no correction occurred; "
            "searched scope: periodic filings and post-period Item 4.02 8-Ks filed <= as_of"
        )
        return "insufficient_evidence", lim, []
    return cmp.status, lim, []


def _dump(o: object) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if hasattr(o, "model_dump"):
        return o.model_dump(mode="json")
    raise TypeError(type(o))


def baseline(case: Case, client: SecClient, withhold: bool = False) -> dict[str, Any]:
    """Strategy A for one case, without writing anything: extraction, pair selection with the baseline's own
    fallbacks, retrieval and the deterministic decision. `run()` and the agent's `baseline` node (SPEC-002) both call
    this, so the two strategies cannot drift apart."""
    ex = extract_case(case, client)
    facts, trace, filings = ex["facts"], ex["trace"], ex["filings"]
    concepts = CONCEPT_CANDIDATES[case["concept_hint"]]
    main = [f for f in facts if (f.period.start, f.period.end) == (case["period"]["start"], case["period"]["end"])]
    comps = select_pairs(case["case_id"], main, concepts)
    cmp = comps[0]
    if cmp.status == "insufficient_evidence" and cmp.reason.startswith("only one filing version"):
        hf, hc = html_fallback(client, case, filings, facts, trace, ex["nci_by_accession"])
        if hc is not None:
            facts += hf
            comps.insert(0, hc)
            cmp = hc
    if case.get("compare_against_period"):
        other = [
            f
            for f in facts
            if f.source.method == "filing_xbrl"
            and f.dimensions == {}
            and f.period.end == case["compare_against_period"]["end"]
            and f.concept == (cmp.original.concept if cmp.original else None)
        ]
        if other and cmp.original:
            trap = compare(case["case_id"] + ":alt-period", cmp.original, other[0])
            comps.append(trap)
            cmp = trap
    fact_accs = {f.source.accession for f in facts if f.source.method != "companyfacts"}
    evidence, rtrace = retrieve(client, case["cik"], case, filings, fact_accs, withhold=withhold)
    status, limitations, confirming = decide(cmp, evidence, filings, case, ex["former_names"])
    return {
        "facts": facts,
        "filings": filings,
        "former_names": ex["former_names"],
        "comparisons": comps,
        "comparison": cmp,
        "evidence": evidence,
        "trace": {"extraction": trace, "retrieval": rtrace},
        "status": status,
        "limitations": limitations,
        "confirming_evidence_ids": confirming,
    }


def run(
    case_id: str,
    mode: str,
    llm: bool,
    withhold: bool = False,
    stub: bool = False,
    *,
    cases_file: Path = CASES_FILE,
    out: Path = OUT,
    results_dir: Path = RESULTS,
) -> dict[str, Any]:
    """Investigate one case and write `out`/<case_id>.<mode>[.<variant>].json. `results_dir` receives the SEC fetch log
    and manifest (tests point it at a temporary directory)."""
    case = load_case(case_id, cases_file)
    client = SecClient(
        offline=(mode == "offline"),
        case_id=fetch_case_id(case),
        run_case=case_id,
        results_dir=results_dir,
    )
    started = datetime.now(UTC).isoformat(timespec="seconds")
    base = baseline(case, client, withhold=withhold)
    cmp, evidence, status = base["comparison"], base["evidence"], base["status"]
    limitations, confirming = base["limitations"], base["confirming_evidence_ids"]
    report: dict[str, Any] = {
        "case_id": case_id,
        "run_mode": mode,
        "seeded": False,
        "started": started,
        "as_of": case["as_of"],
        "as_of_convention": AS_OF_CONVENTION,
        "status": status,
        "comparison_id": cmp.comparison_id,
        "confirming_evidence_ids": confirming,
        "comparison_notes": cmp.notes,
        "limitations": limitations,
        "claims": [],
        "missing_evidence": [],
        "llm_label": None,
        "metrics": None,
        "evidence_withheld": withhold,
    }
    if llm:
        from .llm import OpenAILLM, StubLLM, validate_citations

        model = StubLLM() if stub else OpenAILLM()
        rep, meta = model.explain(case, cmp, evidence)
        report["llm_label"] = model.label
        report["metrics"] = {
            k: meta.get(k)
            for k in ("model", "input_tokens", "output_tokens", "latency_ms", "estimated_cost_usd", "prompt_hash")
        }
        if rep is not None:
            report["llm_status"] = rep.status
            report["claims"] = [c.model_dump() for c in rep.claims]
            report["missing_evidence"] = rep.missing_evidence
            report["limitations"] += rep.limitations
            report["citation_check"] = validate_citations(rep, evidence, case["as_of"])
            if rep.status != status:
                report["limitations"].append(
                    f"LLM status '{rep.status}' differs from deterministic status '{status}'; deterministic status kept"
                )
        else:
            report["llm_error"] = meta.get("error")
    result = {
        "report": report,
        "comparisons": base["comparisons"],
        "facts": base["facts"],
        "evidence": evidence,
        "trace": base["trace"],
        "sec_budget": client.budget(),
        "sec_requests_this_run": dict(client.stats),
    }
    out.mkdir(parents=True, exist_ok=True)
    variant = ("" if not llm else ".llm") + (".withheld" if withhold else "") + (".stub" if stub else "")
    write_atomic(out / f"{case_id}.{mode}{variant}.json", json.dumps(result, default=_dump, indent=1))
    return result


def write_case_error(path: Path, case_id: str, e: Exception) -> None:
    """Record a case that failed inside a batch run (the batch goes on)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps({"case_id": case_id, "error": f"{type(e).__name__}: {e}"}))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--mode", choices=["live", "offline"], default="offline")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--llm", action="store_true")
    g.add_argument("--no-llm", action="store_true")
    ap.add_argument("--stub-llm", action="store_true", help="labeled stub; plumbing only")
    ap.add_argument("--withhold-evidence", action="store_true")
    ap.add_argument("--cases-file", default="cases.json")
    ap.add_argument("--out", default="results/cases")
    ap.add_argument(
        "--results-dir",
        default="results",
        help="where the SEC fetch log and manifest go; point it away from results/ for a replay that needs no cleanup",
    )
    a = ap.parse_args(argv)
    cases_file, out, results_dir = ROOT / a.cases_file, ROOT / a.out, ROOT / a.results_dir
    if a.mode == "offline" and a.llm:
        ap.error("--mode offline never calls the model provider; use --stub-llm (labeled stub) or --mode live --llm")
    ids = [c["case_id"] for c in json.loads(cases_file.read_text(encoding="utf-8"))["cases"]] if a.all else [a.case]
    for cid in ids:
        try:
            o = run(
                cid,
                a.mode,
                a.llm or a.stub_llm,
                a.withhold_evidence,
                a.stub_llm,
                cases_file=cases_file,
                out=out,
                results_dir=results_dir,
            )
        except OfflineMiss as e:
            print(f"{cid}: OFFLINE MISS (fixture not cached): {e}", file=sys.stderr)
            continue
        except Exception as e:  # noqa: BLE001 - one broken case must not stop the batch; recorded as error
            print(f"{cid}: ERROR {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
            write_case_error(out / f"{cid}.{a.mode}.error.json", cid, e)
            continue
        r, c = o["report"], o["comparisons"][-1] if o["comparisons"] else None
        main_c = next((x for x in o["comparisons"] if x.comparison_id == r["comparison_id"]), c)
        print(
            f"{cid} [{a.mode}] status={r['status']} delta={main_c.delta if main_c else None} "
            f"pair={main_c.pair_label if main_c else None} evidence={len(o['evidence'])} llm={r['llm_label']} "
            f"budget={o['sec_budget']['total']}"
        )
        if r.get("llm_status"):
            print(
                f"   llm_status={r['llm_status']} citations_ok={r['citation_check']['ok']} cost={r['metrics']['estimated_cost_usd']}"
            )


if __name__ == "__main__":
    main()
