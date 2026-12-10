"""E3: deterministic comparison and point-in-time filtering. No LLM, no I/O.

`compare(a, b)` checks that two fact versions describe the same thing (entity, concept,
period boundaries, unit, scope, dimensions, accounting basis) before computing
`revised - original` with Decimal. Anything ambiguous -> `not_comparable` with a reason.
A difference is only a `candidate_discrepancy`; the caller upgrades it to
`confirmed_correction` once an authoritative disclosure is found.
Rounding-only differences (within the coarser `decimals` precision) are flagged, not reported
as corrections.

`filter_as_of(items, as_of)` keeps only items whose filing date is <= as_of (inclusive).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

from .models import Comparison, FinancialFact, PairLabel, Status


def _ent(name: str) -> str:
    return " ".join(name.lower().replace(",", " ").replace(".", " ").split())


def _ctx_mismatch(a: FinancialFact, b: FinancialFact, mapping_verified: bool = False) -> str | None:
    if a.cik != b.cik:
        return f"entity differs ({a.cik} vs {b.cik})"
    if a.entity is None or b.entity is None:
        return "reporting entity unknown for at least one fact"
    if _ent(a.entity) != _ent(b.entity):
        return f"reporting entity differs ({a.entity!r} vs {b.entity!r}); e.g. predecessor/successor or pre-merger registrant"
    if a.concept != b.concept and not mapping_verified:
        return f"concept differs ({a.concept} vs {b.concept}); no verified mapping"
    if a.period.kind != b.period.kind:
        return f"period kind differs ({a.period.kind} vs {b.period.kind})"
    if (a.period.start, a.period.end) != (b.period.start, b.period.end):
        return f"period differs ({a.period.start}..{a.period.end} vs {b.period.start}..{b.period.end})"
    if a.unit != b.unit:
        return f"unit differs ({a.unit} vs {b.unit})"
    if a.dimensions is None or b.dimensions is None:
        return "dimensions unknown for at least one fact"
    if a.dimensions != b.dimensions:
        return f"dimensions differ ({a.dimensions} vs {b.dimensions})"
    if a.scope is None or b.scope is None:
        return "scope unknown for at least one fact"
    if a.scope != b.scope:
        return f"scope differs ({a.scope} vs {b.scope})"
    if a.accounting_basis != b.accounting_basis:
        return f"accounting basis differs ({a.accounting_basis} vs {b.accounting_basis})"
    return None


def _rounding_only(a: FinancialFact, b: FinancialFact, delta: Decimal) -> bool:
    ds = [d for d in (a.decimals, b.decimals) if d is not None]
    if not ds:
        return False
    tol = Decimal(10) ** (-min(ds)) / 2
    return abs(delta) <= tol


def compare(
    case_id: str, original: FinancialFact, revised: FinancialFact, mapping_verified: str | None = None
) -> Comparison:
    """`mapping_verified`: a human-readable justification that two different QNames denote the same
    line (e.g. the corrected filing's own 'previously reported' fact equals the original filing's fact
    for the same entity, period and dimensions). None means concepts must be identical."""
    cid = f"{case_id}:{original.source.accession}->{revised.source.accession}"
    reason = _ctx_mismatch(original, revised, bool(mapping_verified))
    if reason:
        return Comparison(
            comparison_id=cid,
            case_id=case_id,
            status="not_comparable",
            reason=reason,
            original=original,
            revised=revised,
        )
    if original.source.filed > revised.source.filed:
        return Comparison(
            comparison_id=cid,
            case_id=case_id,
            status="not_comparable",
            reason="'original' was filed after 'revised'",
            original=original,
            revised=revised,
        )
    delta = revised.value - original.value
    independent = original.source.accession != revised.source.accession
    label: PairLabel = "independent" if independent else "correction_table_only"
    status: Status
    if delta == 0:
        status, why = "no_correction_found", "values identical for comparable context"
    elif _rounding_only(original, revised, delta):
        status, why = "no_correction_found", f"difference {delta} within rounding precision"
    else:
        status, why = "candidate_discrepancy", "values differ for comparable context; cause not yet confirmed"
    if mapping_verified:
        why += f"; mapping {original.concept} -> {revised.concept} verified: {mapping_verified}"
    return Comparison(
        comparison_id=cid,
        case_id=case_id,
        status=status,
        reason=why,
        original=original,
        revised=revised,
        delta=delta,
        independent_sources=independent,
        pair_label=label,
    )


def _filed(x: Any) -> str:
    return x["filed"]


def filter_as_of[T](items: Iterable[T], as_of: str, key: Callable[[T], str] = _filed) -> list[T]:
    return [x for x in items if key(x) <= as_of]


def _dkey(d: dict[str, str] | None) -> tuple[tuple[str, str], ...]:
    return tuple(sorted((d or {}).items()))


def select_pairs(case_id: str, facts: list[FinancialFact], concept_order: list[str]) -> list[Comparison]:
    """Choose comparable version pairs from filing-level XBRL facts (pure; no I/O).

    1. If a later filing tags `as_previously_reported` values (restatement table), the revised value is
       that filing's as-reported fact with the same concept and dimensions. The original is searched in
       EARLIER filings: same concept+dimensions first; otherwise a different candidate concept with the
       same dimensions whose value equals the previously-reported value (verified mapping). If none is
       found, the pair is taken from the correction table alone and labeled `correction_table_only`.
    2. Otherwise compare the earliest and latest as-reported facts with identical concept and dimensions.
    """
    xf = [f for f in facts if f.source.method in ("filing_xbrl", "html_table")]
    rank = {c: i for i, c in enumerate(concept_order)}
    out: list[Comparison] = []
    prev = sorted(
        [f for f in xf if f.role == "as_previously_reported"],
        key=lambda f: (len(f.dimensions or {}), rank.get(f.concept, 99)),
    )
    if prev:
        pr = prev[0]
        revised = [
            f
            for f in xf
            if f.role == "as_reported"
            and f.source.accession == pr.source.accession
            and f.concept == pr.concept
            and _dkey(f.dimensions) == _dkey(pr.dimensions)
        ]
        notes = []
        if not revised:
            # filer may mis-tag the corrected total; use a LATER filing's as-reported value for the same concept/dims
            later = [
                f
                for f in xf
                if f.role == "as_reported"
                and f.source.filed > pr.source.filed
                and f.concept == pr.concept
                and _dkey(f.dimensions) == _dkey(pr.dimensions)
            ]
            if not later:
                return [
                    Comparison(
                        comparison_id=f"{case_id}:no-revised",
                        case_id=case_id,
                        status="insufficient_evidence",
                        reason="previously-reported value tagged but no restated value found",
                    )
                ]
            revised = sorted(later, key=lambda f: (f.source.filed, -(f.decimals if f.decimals is not None else 99)))
            notes.append(
                f"restated value not tagged as such in {pr.source.accession}; taken from later filing {revised[0].source.accession}"
            )
        rv = (
            sorted(revised, key=lambda f: -(f.decimals if f.decimals is not None else 99))[0]
            if len({f.source.accession for f in revised}) == 1
            else revised[0]
        )
        earlier = [
            f
            for f in xf
            if f.role == "as_reported"
            and f.source.filed < pr.source.filed
            and _dkey(f.dimensions) == _dkey(pr.dimensions)
        ]
        same = [f for f in earlier if f.concept == pr.concept]
        if same:
            # prefer the earliest filing; within it the fact equal to previously-reported, else the most precise
            first = min(f.source.filed for f in same)
            cands = [f for f in same if f.source.filed == first]
            o = sorted(cands, key=lambda f: (f.value != pr.value, -(f.decimals if f.decimals is not None else 99)))[0]
            c = compare(case_id, o, rv)
            if o.value != pr.value:
                c.notes.append(
                    f"original filing value {o.value} differs from the corrected filing's 'previously reported' {pr.value}"
                )
                c.status, c.reason, c.delta = "not_comparable", c.reason + "; original != previously reported", None
            c.notes += notes
            out.append(c)
        else:
            mapped = [f for f in earlier if f.value == pr.value and pr.value != 0]  # zero never proves a mapping
            concepts = {f.concept for f in mapped}
            if len(concepts) == 1:
                o = sorted(mapped, key=lambda f: f.source.filed)[0]
                out.append(
                    compare(
                        case_id,
                        o,
                        rv,
                        mapping_verified=(
                            f"{pr.source.accession} tags {pr.concept}{pr.dimensions} as previously reported = {pr.value}, "
                            f"equal to {o.concept}{o.dimensions} in original filing {o.source.accession}"
                        ),
                    )
                )
            elif len(concepts) > 1:
                out.append(
                    Comparison(
                        comparison_id=f"{case_id}:ambiguous",
                        case_id=case_id,
                        status="not_comparable",
                        reason=f"ambiguous original concept mapping: {sorted(concepts)}",
                    )
                )
            else:
                out.append(compare(case_id, pr, rv))  # same accession -> correction_table_only
        for c in out:
            c.correction_source = pr.source.accession
        return out
    by_key: dict[tuple[str, tuple[tuple[str, str], ...]], list[FinancialFact]] = {}
    for f in xf:
        if f.role == "as_reported" and f.dimensions == {}:  # never drift to segment/member facts
            by_key.setdefault((f.concept, _dkey(f.dimensions)), []).append(f)
    keys = sorted(by_key, key=lambda k: (len(k[1]), rank.get(k[0], 99)))
    for k in keys:
        vs = sorted(by_key[k], key=lambda f: f.source.filed)
        if len({v.source.accession for v in vs}) >= 2:
            out.append(compare(case_id, vs[0], vs[-1]))
            return out
    if keys:
        return [
            Comparison(
                comparison_id=f"{case_id}:single-version",
                case_id=case_id,
                status="insufficient_evidence",
                reason="only one filing version of the fact is visible as of the cutoff",
                original=by_key[keys[0]][0],
            )
        ]
    return [
        Comparison(
            comparison_id=f"{case_id}:none",
            case_id=case_id,
            status="insufficient_evidence",
            reason="no candidate fact found for the requested concept/period",
        )
    ]
