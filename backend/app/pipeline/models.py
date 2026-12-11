"""Typed records shared across the spike. All money values are Decimal; never float.

`dimensions=None` means "unknown" and is deliberately NOT equal to `{}` (known: no dimensions).
`scope` / `accounting_basis` may be None when the source does not establish them.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, with_config

# Dates are kept as ISO strings (YYYY-MM-DD) and compared lexicographically, which is only correct for this exact
# format; the type refuses anything else (e.g. "2025-4-7" or a timestamp).
ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
IsoDate = Annotated[str, StringConstraints(pattern=ISO_DATE_PATTERN)]


Method = Literal["companyfacts", "filing_xbrl", "html_table"]
Role = Literal["as_reported", "as_previously_reported", "as_restated", "adjustment"]
PairLabel = Literal["independent", "correction_table_only", "n/a"]
Status = Literal[
    "confirmed_correction",
    "candidate_discrepancy",
    "no_correction_found",
    "not_comparable",
    "insufficient_evidence",
    "error",
]


@with_config(ConfigDict(extra="forbid"))
class CasePeriod(TypedDict):
    """Period of a public case input (`cases*.json`); `start` is None for an instant."""

    kind: Literal["instant", "duration"]
    start: IsoDate | None
    end: IsoDate


@with_config(ConfigDict(extra="forbid"))
class Case(TypedDict):
    """One public case input (`cases*.json`). Never holds golden answers. Validated by `CASE` (unknown keys refused, so
    nothing is silently dropped; dates must be ISO); a validated case equals its input."""

    case_id: str
    cik: str
    concept_hint: str
    period: CasePeriod
    unit: str
    as_of: IsoDate
    base_case: NotRequired[str]
    compare_against_period: NotRequired[CasePeriod]
    selection: NotRequired[dict[str, Any]]
    deviation: NotRequired[str]


CASE: TypeAdapter[Case] = TypeAdapter(Case)  # the one validator of a public case (CLI, catalog, API)


def fetch_case_id(case: Case) -> str:
    """The case id SEC fetches are cached and logged under: a variant case (`base_case`) shares its base's data."""
    return case.get("base_case", case["case_id"])


# A row of SEC submissions metadata (`fetch_filings._flatten`). Stages add keys such as `why` or
# `excluded_reason`, so it stays a plain dict rather than a TypedDict.
FilingRow = dict[str, Any]


def is_item_402(f: FilingRow) -> bool:
    """An 8-K whose items include 4.02 (non-reliance on previously issued financial statements)."""
    return bool(f["form"].startswith("8-K") and "4.02" in (f.get("items") or ""))


class Period(BaseModel):
    kind: Literal["instant", "duration"]
    start: IsoDate | None = None
    end: IsoDate


class Source(BaseModel):
    accession: str
    form: str | None = None
    filed: IsoDate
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
    role: Role = "as_reported"
    source: Source
    quality_flags: list[str] = Field(
        default_factory=list
    )  # tagging inconsistencies detected in the source filing (see extract_facts)


class Comparison(BaseModel):
    comparison_id: str
    case_id: str
    status: Status
    reason: str
    original: FinancialFact | None = None
    revised: FinancialFact | None = None
    delta: Decimal | None = None
    independent_sources: bool = False
    pair_label: PairLabel = "n/a"
    notes: list[str] = Field(default_factory=list)
    correction_source: str | None = None  # accession of the filing that tags/presents the correction table


class Evidence(BaseModel):
    evidence_id: str
    accession: str
    url: str
    filed: IsoDate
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
