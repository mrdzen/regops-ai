"""The agent's five read-only tools (SPEC-002, PRODUCT §4).

How it works:
- `call_tool(ctx, name, args)` validates `args` against a pydantic model (unknown keys and oversized values are
  refused), runs the tool and returns a `ToolResult`. Expected failures (bad argument, unknown accession or document,
  cache miss offline, request budget) come back as typed errors for the model; SEC blocking and transport failures
  propagate, because they are execution failures, not findings.
- Only filings of the case's own CIK filed in [period end, as_of] are visible (the baseline `candidate_documents`
  bounds). Every accession argument is resolved against that list, so a later or foreign filing cannot be reached,
  and there is no URL argument at all. All HTTP goes through `SecClient` (`fetch_doc`, `filing_index`).
- At most `AGENT_SEC_REQUEST_LIMIT` network requests per run on top of the baseline, counted from the client's own
  network counter; cache hits are free. The per-case and total `SecClient` budgets still apply underneath.
- `get_financial_facts` and `compare_facts` are views over the facts baseline A extracted: the agent adds no facts and
  its comparisons never feed the decision. Values are strings, never floats.
- Only `get_evidence` registers `Evidence`; search returns short excerpts.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from ..compare_facts import compare, filter_as_of
from ..fetch_filings import fetch_doc, filing_doc_url, filing_index
from ..models import Case, Evidence, FilingRow, FinancialFact, IsoDate
from ..retrieve_evidence import _blocks
from ..sec_client import BudgetExceeded, FetchResult, OfflineMiss, SecClient
from .search import evidence_id, score_blocks

AGENT_SEC_REQUEST_LIMIT = 15
MAX_LIST_ROWS = 60
MAX_TERMS = 8
MAX_TERM_CHARS = 60
MAX_FACTS = 60
MAX_DOCUMENTS = 30
EXCERPT_CHARS = 300
BLOCK_CHARS = 1500  # same cap as baseline evidence
TEXT_DOC = re.compile(r"(?i)^[\w.-]+\.(htm|html|txt)$")
VIEWER_PAGE = re.compile(r"(?i)^R\d+\.htm$")  # EDGAR's rendered XBRL viewer pages, not filing text

Accession = Annotated[str, StringConstraints(pattern=r"^\d{10}-\d{2}-\d{6}$")]
DocName = Annotated[str, StringConstraints(max_length=120)]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListFilingsArgs(_Args):
    forms: list[Annotated[str, StringConstraints(max_length=12)]] | None = Field(default=None, max_length=10)
    filed_from: IsoDate | None = None
    filed_to: IsoDate | None = None


class GetFinancialFactsArgs(_Args):
    accession: Accession | None = None


class CompareFactsArgs(_Args):
    original_fact_id: Annotated[str, StringConstraints(max_length=20)]
    revised_fact_id: Annotated[str, StringConstraints(max_length=20)]


class SearchArgs(_Args):
    accession: Accession
    document: DocName | None = None  # default: the filing's primary document
    terms: list[Annotated[str, StringConstraints(min_length=2, max_length=MAX_TERM_CHARS)]] = Field(
        min_length=1, max_length=MAX_TERMS
    )
    top_k: int = Field(default=5, ge=1, le=8)


class BlockRef(_Args):
    accession: Accession
    document: DocName | None = None
    block: int = Field(ge=0, le=100_000)


class GetEvidenceArgs(_Args):
    blocks: list[BlockRef] = Field(min_length=1, max_length=4)


class ToolResult(BaseModel):
    ok: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    message: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)  # registered by get_evidence only


class ToolError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


@dataclass
class DocCache:
    """Documents and filing indexes already read in one run; only successful reads are kept, so a cached entry never
    hides a request the limit would have counted (a repeated read of a cached SEC file is free anyway)."""

    blocks: dict[tuple[str, str], tuple[FetchResult, list[tuple[str, str, int]]]] = field(default_factory=dict)
    documents: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class ToolContext:
    case: Case
    client: SecClient
    filings: list[FilingRow]  # submissions rows from baseline A (all dates; filtered here)
    facts: list[FinancialFact]  # facts baseline A extracted
    sec_requests_used: int = 0
    sec_request_limit: int = AGENT_SEC_REQUEST_LIMIT
    cache: DocCache = field(default_factory=DocCache)

    @property
    def fetch_case_id(self) -> str:
        """The case id the SEC cache is keyed by (a variant case reads its base case's documents)."""
        return str(self.case.get("base_case", self.case["case_id"]))

    def visible(self) -> dict[str, FilingRow]:
        return visible_filings(self.case, self.filings)


def visible_filings(case: Case, filings: list[FilingRow]) -> dict[str, FilingRow]:
    """Filings of this CIK with period end <= filed <= as_of, by accession."""
    end = case["period"]["end"]
    return {f["accession"]: f for f in filter_as_of(filings, case["as_of"]) if f["filed"] >= end}


def filing_row(f: FilingRow) -> dict[str, Any]:
    """The fields of a filing the model sees."""
    return {k: f.get(k) for k in ("accession", "form", "filed", "items", "primary_doc")}


def _charged[T](ctx: ToolContext, fetch: Callable[[], T]) -> T:
    """Run one SEC fetch under the agent's request limit; only network requests are counted."""
    if ctx.sec_requests_used >= ctx.sec_request_limit:
        raise ToolError("budget_exhausted", f"agent SEC request limit {ctx.sec_request_limit} reached")
    before = ctx.client.stats["network"]
    try:
        return fetch()
    finally:
        ctx.sec_requests_used += ctx.client.stats["network"] - before


def _filing(ctx: ToolContext, accession: str) -> FilingRow:
    f = ctx.visible().get(accession)
    if f is None:
        raise ToolError(
            "unknown_accession",
            f"{accession} is not a filing of this company filed between the period end and as_of; use list_filings",
        )
    return f


def _documents(ctx: ToolContext, filing: FilingRow) -> list[str]:
    """Text documents of a filing from its index (primary document first)."""
    if (cached := ctx.cache.documents.get(filing["accession"])) is not None:
        return cached
    try:
        items = _charged(ctx, lambda: filing_index(ctx.client, ctx.case["cik"], filing, ctx.fetch_case_id))
        listed = [str(it["name"]) for it in items]
    except (ValueError, KeyError, TypeError) as e:  # a 404 page or another non-index body
        raise ToolError("not_found", f"the index of {filing['accession']} is unavailable ({type(e).__name__})") from e
    names = [
        n
        for n in listed
        if TEXT_DOC.match(n)
        and not VIEWER_PAGE.match(n)
        and not n.startswith(filing["accession"])  # EDGAR index pages and the full submission .txt
        and n != filing["primary_doc"]
    ]
    docs = ctx.cache.documents[filing["accession"]] = [filing["primary_doc"], *names][:MAX_DOCUMENTS]
    return docs


def _check_listed(filing: FilingRow, doc: str, documents: list[str]) -> None:
    if doc != filing["primary_doc"] and doc not in documents:
        raise ToolError("unknown_document", f"{doc} is not a text document of {filing['accession']}")


def _resolve_document(ctx: ToolContext, filing: FilingRow, document: str | None) -> str:
    doc = str(document or filing["primary_doc"])
    if doc != filing["primary_doc"]:
        _check_listed(filing, doc, _documents(ctx, filing))
    return doc


def _doc_blocks(ctx: ToolContext, filing: FilingRow, doc: str) -> tuple[FetchResult, list[tuple[str, str, int]]]:
    key = (filing["accession"], doc)
    if key not in ctx.cache.blocks:
        res = _charged(
            ctx,
            lambda: fetch_doc(
                ctx.client, ctx.case["cik"], filing, doc, ctx.fetch_case_id, kind="agent_doc", method="agent"
            ),
        )
        if res.status != 200:
            raise ToolError("not_found", f"{doc} of {filing['accession']} returned HTTP {res.status}")
        ctx.cache.blocks[key] = (res, _blocks(res.content))
    return ctx.cache.blocks[key]


def _fact_id(f: FinancialFact) -> str:
    key = json.dumps(
        [f.source.accession, f.source.locator, f.concept, f.period.start, f.period.end, f.dimensions, f.role, f.value],
        default=str,
    )
    return "f-" + hashlib.sha1(key.encode()).hexdigest()[:10]


# --- tools ----------------------------------------------------------------------------------------------------------


def list_filings(ctx: ToolContext, a: ListFilingsArgs) -> dict[str, Any]:
    rows = sorted(ctx.visible().values(), key=lambda f: (f["filed"], f["accession"]))
    if a.forms:
        wanted = set(a.forms) | {f"{x}/A" for x in a.forms}  # an amendment is where a restatement often is
        rows = [f for f in rows if f["form"] in wanted]
    if a.filed_from:
        rows = [f for f in rows if f["filed"] >= a.filed_from]
    if a.filed_to:
        rows = [f for f in rows if f["filed"] <= a.filed_to]
    out = [filing_row(f) for f in rows]
    return {"filings": out[-MAX_LIST_ROWS:], "truncated": len(out) > MAX_LIST_ROWS}


def get_financial_facts(ctx: ToolContext, a: GetFinancialFactsArgs) -> dict[str, Any]:
    facts = [f for f in ctx.facts if a.accession is None or f.source.accession == a.accession]
    out = [
        {
            "fact_id": _fact_id(f),
            "concept": f.concept,
            "value": str(f.value),
            "unit": f.unit,
            "period": f.period.model_dump(),
            "dimensions": f.dimensions,
            "role": f.role,
            "decimals": f.decimals,
            "accession": f.source.accession,
            "form": f.source.form,
            "filed": f.source.filed,
            "method": f.source.method,
            "quality_flags": f.quality_flags,
        }
        for f in facts
    ]
    return {"facts": out[:MAX_FACTS], "truncated": len(out) > MAX_FACTS}


def compare_facts(ctx: ToolContext, a: CompareFactsArgs) -> dict[str, Any]:
    by_id = {_fact_id(f): f for f in ctx.facts}
    missing = [i for i in (a.original_fact_id, a.revised_fact_id) if i not in by_id]
    if missing:
        raise ToolError("unknown_fact", f"unknown fact ids {missing}; use get_financial_facts")
    c = compare(f"{ctx.case['case_id']}:agent", by_id[a.original_fact_id], by_id[a.revised_fact_id])
    return {
        "status": c.status,
        "reason": c.reason,
        "delta": None if c.delta is None else str(c.delta),
        "pair_label": c.pair_label,
        "independent_sources": c.independent_sources,
        "notes": c.notes,
        "note": "informational only: the decision uses baseline A's comparison",
    }


def search_filing_sections(ctx: ToolContext, a: SearchArgs) -> dict[str, Any]:
    filing = _filing(ctx, a.accession)
    index_error: ToolError | None = None
    try:
        documents: list[str] | None = _documents(ctx, filing)
    except OfflineMiss:
        documents = None  # index not cached; the primary document can still be searched
    except ToolError as e:
        if e.code != "not_found":
            raise
        documents, index_error = None, e  # index unavailable; the primary document can still be searched
    doc = a.document or filing["primary_doc"]
    if doc != filing["primary_doc"] and index_error:
        raise index_error
    _check_listed(filing, doc, documents or [])
    _, blocks = _doc_blocks(ctx, filing, doc)
    hits = [
        {
            "evidence_id": evidence_id(filing["accession"], doc, filing["primary_doc"], bi),
            "block": bi,
            "kind": blocks[bi][0],
            "score": score,
            "excerpt": blocks[bi][1][:EXCERPT_CHARS],
        }
        for score, bi in score_blocks(blocks, a.terms)[: a.top_k]
    ]
    return {
        "accession": filing["accession"],
        "document": doc,
        "documents": documents,
        "blocks_total": len(blocks),
        "hits": hits,
    }


def get_evidence(ctx: ToolContext, a: GetEvidenceArgs) -> tuple[dict[str, Any], list[Evidence]]:
    evidence = []
    for ref in a.blocks:
        filing = _filing(ctx, ref.accession)
        doc = _resolve_document(ctx, filing, ref.document)
        res, blocks = _doc_blocks(ctx, filing, doc)
        if ref.block >= len(blocks):
            raise ToolError("unknown_block", f"{doc} of {filing['accession']} has {len(blocks)} blocks")
        kind, text, off = blocks[ref.block]
        where = "" if doc == filing["primary_doc"] else f"{doc} "
        evidence.append(
            Evidence(
                evidence_id=evidence_id(filing["accession"], doc, filing["primary_doc"], ref.block),
                accession=filing["accession"],
                url=filing_doc_url(ctx.case["cik"], filing["accession"], doc),
                filed=filing["filed"],
                section=f"{filing['form']} {where}{kind} block {ref.block}",
                locator=f"{doc}#block={ref.block};char={off}",
                text=text[:BLOCK_CHARS],
                sha256=res.sha256,
            )
        )
    data = {
        "evidence": [
            {"evidence_id": e.evidence_id, "accession": e.accession, "section": e.section, "text": e.text}
            for e in evidence
        ]
    }
    return data, evidence


type _Tool = Callable[[ToolContext, Any], tuple[dict[str, Any], list[Evidence]]]


def _no_evidence(fn: Callable[[ToolContext, Any], dict[str, Any]]) -> _Tool:
    return lambda ctx, a: (fn(ctx, a), [])


TOOLS: dict[str, tuple[type[_Args], _Tool]] = {
    "list_filings": (ListFilingsArgs, _no_evidence(list_filings)),
    "get_financial_facts": (GetFinancialFactsArgs, _no_evidence(get_financial_facts)),
    "compare_facts": (CompareFactsArgs, _no_evidence(compare_facts)),
    "search_filing_sections": (SearchArgs, _no_evidence(search_filing_sections)),
    "get_evidence": (GetEvidenceArgs, get_evidence),
}
TOOL_ARGS: dict[str, type[_Args]] = {name: args for name, (args, _) in TOOLS.items()}


def call_tool(ctx: ToolContext, name: str, args: dict[str, Any]) -> ToolResult:
    """Validate and run one tool call. Never raises for an expected failure; see the module docstring."""
    if name not in TOOLS:
        return ToolResult(ok=False, error="unknown_tool", message=f"unknown tool {name!r}")
    model, run = TOOLS[name]
    try:
        parsed = model.model_validate(args)
    except ValidationError as e:
        return ToolResult(ok=False, error="invalid_argument", message=str(e)[:500])
    try:
        data, evidence = run(ctx, parsed)
    except ToolError as e:
        return ToolResult(ok=False, error=e.code, message=e.message)
    except OfflineMiss as e:
        return ToolResult(ok=False, error="not_cached", message=f"document not in the offline cache: {e}"[:500])
    except BudgetExceeded as e:
        return ToolResult(ok=False, error="budget_exhausted", message=str(e)[:500])
    return ToolResult(ok=True, data=data, evidence=evidence)
