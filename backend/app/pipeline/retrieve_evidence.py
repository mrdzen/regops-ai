"""E4: bounded keyword retrieval over candidate filings (no embeddings).

How it works:
- Candidate documents come only from metadata filtered by filed <= as_of and filed >= period end:
  8-Ks whose items include 4.02 (non-reliance), plus the primary documents of the periodic filings that
  supplied the compared facts. At most MAX_DOCS documents.
- Each document is converted to text blocks: every <table> becomes one block (rows joined with " | ")
  and the remaining text is split into paragraph-sized blocks (~900 chars, on sentence boundaries).
- Blocks are scored by keyword hits: correction vocabulary (restatement, restated, correction, error,
  previously reported, non-reliance, immaterial ...) plus words from the case concept hint. A block needs
  at least one correction keyword. Top MAX_CHUNKS are returned.
- Each evidence item has a stable id derived from accession + block index (sha1-based), the document URL,
  filing date, document sha256, block index and character offset: these are the local locators.
- `invalid_citations` checks cited ids against this registry (the agent's final gate).
- A candidate filed after `as_of` raises `LeakageError` before it is fetched (point-in-time guard).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from bs4 import BeautifulSoup

from .fetch_filings import fetch_doc, filing_doc_url
from .models import Case, Evidence, FilingRow, fetch_case_id, is_item_402
from .sec_client import SecClient

MAX_DOCS = 8
BLOCK_CHARS = 1500  # evidence text cap per block


class LeakageError(RuntimeError):
    """A document filed after the case's as-of date reached evidence retrieval. Never caught inside the pipeline."""


MAX_CHUNKS = 12
CORRECTION_TERMS = [
    r"restat\w*",
    r"correct(ion|ed|ing)?",
    r"\berrors?\b",
    r"previously reported",
    r"non-reliance",
    r"should no longer be relied",
    r"item 4\.02",
    r"immaterial",
    r"misstat\w*",
    r"as corrected",
    r"revision",
    r"adjustments? to",
]


def _blocks(html: bytes) -> list[tuple[str, str, int]]:
    """-> [(kind, text, char_offset)]"""
    soup = BeautifulSoup(html, "lxml")
    for s in soup(["script", "style"]):
        s.decompose()
    for h in soup.find_all(style=re.compile(r"display:\s*none")):
        h.decompose()  # hidden inline-XBRL header
    tables: list[str] = []
    for t in soup.find_all("table"):
        rows = []
        for tr in t.find_all("tr"):
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all(["td", "th"])]
            cells = [c for c in cells if c and c not in ("$", ")")]
            if cells:
                rows.append(" ".join(cells))
        txt = " | ".join(rows)
        t.replace_with(soup.new_string(f" [[TABLE{len(tables)}]] "))
        tables.append(txt)
    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    out: list[tuple[str, str, int]] = []
    pos = 0
    for part in re.split(r"(\[\[TABLE\d+\]\])", text):
        m = re.fullmatch(r"\[\[TABLE(\d+)\]\]", part)
        if m:
            out.append(("table", tables[int(m.group(1))], pos))
        else:
            buf, start = "", pos
            for sent in re.split(r"(?<=[.;:])\s+", part):
                if len(buf) + len(sent) > 900 and buf:
                    out.append(("text", buf.strip(), start))
                    start += len(buf)
                    buf = ""
                buf += sent + " "
            if buf.strip():
                out.append(("text", buf.strip(), start))
        pos += len(part)
    return out


def evidence_id(accession: str, document: str, primary_doc: str, block: int) -> str:
    """Stable evidence id. A block of the filing's primary document hashes accession + block index; a block of any
    other document of the filing also hashes the document name, so two documents of one accession never collide."""
    key = f"{accession}:{block}" if document == primary_doc else f"{accession}:{document}:{block}"
    return "ev-" + hashlib.sha1(key.encode()).hexdigest()[:10]


def block_evidence(
    cik: str, filing: FilingRow, document: str, block: int, kind: str, text: str, offset: int, sha256: str
) -> Evidence:
    """The registry entry for block `block` of `document` in `filing` (the baseline reads primary documents only;
    the agent may read others, which are named in the section)."""
    where = "" if document == filing["primary_doc"] else f"{document} "
    return Evidence(
        evidence_id=evidence_id(filing["accession"], document, filing["primary_doc"], block),
        accession=filing["accession"],
        url=filing_doc_url(cik, filing["accession"], document),
        filed=filing["filed"],
        section=f"{filing['form']} {where}{kind} block {block}",
        locator=f"{document}#block={block};char={offset}",
        text=text[:BLOCK_CHARS],
        sha256=sha256,
    )


def candidate_documents(
    filings: list[FilingRow], fact_accessions: set[str], period_end: str, as_of: str
) -> tuple[list[FilingRow], list[FilingRow]]:
    sel: list[FilingRow] = []
    exc: list[FilingRow] = []
    for f in filings:
        if f["filed"] < period_end:
            continue
        is402 = is_item_402(f)
        if not (is402 or f["accession"] in fact_accessions):
            continue
        if f["filed"] > as_of:
            exc.append({**f, "excluded_reason": "filed after as_of"})
            continue
        sel.append({**f, "why": "8-K Item 4.02" if is402 else "source of compared fact"})
    sel.sort(key=lambda f: f["filed"])
    if len(sel) > MAX_DOCS:
        exc += [{**f, "excluded_reason": "doc cap"} for f in sel[:-MAX_DOCS]]
        sel = sel[-MAX_DOCS:]
    return sel, exc


def retrieve(
    client: SecClient,
    cik: str,
    case: Case,
    filings: list[FilingRow],
    fact_accessions: set[str],
) -> tuple[list[Evidence], dict[str, Any]]:
    docs, excluded = candidate_documents(filings, fact_accessions, case["period"]["end"], case["as_of"])
    trace: dict[str, Any] = {
        "candidate_docs": [(d["accession"], d["form"], d["filed"], d["why"]) for d in docs],
        "excluded_docs": [(d["accession"], d["form"], d["filed"], d["excluded_reason"]) for d in excluded],
        "scored": [],
    }
    concept_terms = [w for w in re.findall(r"[a-z]+", case["concept_hint"].lower()) if len(w) > 3]
    scored = []
    for d in docs:
        if d["filed"] > case["as_of"]:  # point-in-time guard; an exception, so `python -O` cannot strip it
            raise LeakageError(f"{d['accession']} filed {d['filed']} is after as_of {case['as_of']}")
        res = fetch_doc(client, cik, d, d["primary_doc"], fetch_case_id(case), kind="evidence_doc")
        for bi, (kind, text, off) in enumerate(_blocks(res.content)):
            low = text.lower()
            corr = sum(len(re.findall(t, low)) for t in CORRECTION_TERMS)
            if corr == 0:
                continue
            conc = sum(low.count(t) for t in concept_terms)
            score = corr + 2 * conc + (3 if kind == "table" and "previously reported" in low else 0)
            scored.append((score, d, bi, kind, text, off, res.sha256))
    scored.sort(key=lambda x: (-x[0], x[1]["filed"], x[2]))
    ev = []
    for score, d, bi, kind, text, off, sha in scored[:MAX_CHUNKS]:
        e = block_evidence(cik, d, d["primary_doc"], bi, kind, text, off, sha)
        ev.append(e)
        trace["scored"].append(
            {"evidence_id": e.evidence_id, "score": score, "accession": d["accession"], "block": bi, "kind": kind}
        )
    return ev, trace


def invalid_citations(ids: list[str], registry: dict[str, Evidence], as_of: str) -> list[str]:
    """Cited ids that are not a registered block filed <= as_of with a local block locator."""
    return [i for i in ids if i not in registry or registry[i].filed > as_of or "#block=" not in registry[i].locator]
