"""Typed records shared across the spike. All money values are Decimal; never float.

`dimensions=None` means "unknown" and is deliberately NOT equal to `{}` (known: no dimensions).
`scope` / `accounting_basis` may be None when the source does not establish them.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Method = Literal["companyfacts", "filing_xbrl", "html_table"]
Status = Literal[
    "confirmed_correction",
    "candidate_discrepancy",
    "no_correction_found",
    "not_comparable",
    "insufficient_evidence",
    "error",
]


class Period(BaseModel):
    kind: Literal["instant", "duration"]
    start: str | None = None
    end: str


class Source(BaseModel):
    accession: str
    form: str | None = None
    filed: str
    url: str
    locator: str
    sha256: str
    method: Method


class FinancialFact(BaseModel):
    cik: str
    entity: str | None = None  # reporting entity name (dei:EntityRegistrantName or statement title); None = unknown
    concept: str
    period: Period
    unit: str
    scope: str | None = None
    dimensions: dict[str, str] | None = None
    accounting_basis: str | None = None
    value: Decimal
    raw_value: str
    scale: int = 0
    decimals: int | None = None
    role: Literal["as_reported", "as_previously_reported", "as_restated", "adjustment"] = "as_reported"
    source: Source
    quality_flags: list[str] = []  # tagging inconsistencies detected in the source filing (see extract_facts)


class Comparison(BaseModel):
    comparison_id: str
    case_id: str
    status: Status
    reason: str
    original: FinancialFact | None = None
    revised: FinancialFact | None = None
    delta: Decimal | None = None
    independent_sources: bool = False
    pair_label: Literal["independent", "correction_table_only", "n/a"] = "n/a"
    notes: list[str] = []
    correction_source: str | None = None  # accession of the filing that tags/presents the correction table


class Evidence(BaseModel):
    evidence_id: str
    accession: str
    url: str
    filed: str
    section: str
    locator: str
    text: str
    sha256: str


class Claim(BaseModel):
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class LLMReport(BaseModel):
    """Schema the LLM must fill. Values/deltas/sources stay owned by Python."""

    status: Literal["confirmed_correction", "no_correction_found", "not_comparable", "insufficient_evidence"]
    claims: list[Claim]
    missing_evidence: list[str]
    limitations: list[str]
