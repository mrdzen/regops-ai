"""Minimal, transparent XBRL instance parser (lxml).

Why it exists: Company Facts drops dimensional facts (e.g. srt:RestatementAxis rows in a correction
note) and keeps no context IDs. This reads the filing's extracted instance (`*_htm.xml`) and returns
every numeric fact with: QName, context id, period, explicit dimensions, unit, decimals, raw value
and fact id. No values are scaled: XBRL instance values are already in base units.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from lxml import etree

XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"


@dataclass
class RawFact:
    qname: str
    context: str
    kind: str
    start: str | None
    end: str | None  # None when the EdgarTools backend reports no period end; never matches a case
    dims: dict[str, str]
    unit: str | None
    decimals: int | None
    raw: str
    value: Decimal
    fact_id: str | None


def _prefixed(el: etree._Element, qn: str) -> str:
    return qn


def registrant_name(path: Path) -> str | None:
    tree = etree.parse(str(path), etree.XMLParser(huge_tree=True, resolve_entities=False, no_network=True))
    for el in tree.getroot():
        if isinstance(el.tag, str) and el.tag.endswith("}EntityRegistrantName") and el.text:
            return el.text.strip()
    return None


def _child_text(parent: etree._Element, local: str, ctx_id: str) -> str:
    """Stripped text of the required XBRLI child `local`; a malformed context raises ValueError naming it."""
    el = parent.find(f"{{{XBRLI}}}{local}")
    if el is None or el.text is None:
        raise ValueError(f"XBRL context {ctx_id!r}: missing {local}")
    return el.text.strip()


def _attr(el: etree._Element, name: str, ctx_id: str) -> str:
    value = el.get(name)
    if value is None:
        raise ValueError(f"XBRL context {ctx_id!r}: missing attribute {name}")
    return value


def parse_instance(path: Path) -> list[RawFact]:
    tree = etree.parse(str(path), etree.XMLParser(huge_tree=True, resolve_entities=False, no_network=True))
    root = tree.getroot()
    nsmap_rev = {v: k for k, v in root.nsmap.items() if k}

    def qn(tag: str) -> str:
        ns, local = tag[1:].split("}")
        return f"{nsmap_rev.get(ns, ns)}:{local}"

    contexts: dict[str, tuple[str, str | None, str, dict[str, str]]] = {}
    for ctx in root.iter(f"{{{XBRLI}}}context"):
        ctx_id = ctx.get("id")
        if ctx_id is None:
            raise ValueError("XBRL context without id")
        per = ctx.find(f"{{{XBRLI}}}period")
        if per is None:
            raise ValueError(f"XBRL context {ctx_id!r}: missing period")
        start: str | None
        if per.find(f"{{{XBRLI}}}instant") is not None:
            kind, start, end = "instant", None, _child_text(per, "instant", ctx_id)
        else:
            kind = "duration"
            start = _child_text(per, "startDate", ctx_id)
            end = _child_text(per, "endDate", ctx_id)
        dims: dict[str, str] = {}
        for m in ctx.iter(f"{{{XBRLDI}}}explicitMember"):
            if m.text is None:
                raise ValueError(f"XBRL context {ctx_id!r}: empty explicitMember")
            dims[_attr(m, "dimension", ctx_id)] = m.text.strip()
        for m in ctx.iter(f"{{{XBRLDI}}}typedMember"):
            dims[_attr(m, "dimension", ctx_id)] = "typed:" + "".join(str(t) for t in m.itertext()).strip()
        contexts[ctx_id] = (kind, start, end, dims)

    units: dict[str, str] = {}
    for u in root.iter(f"{{{XBRLI}}}unit"):
        unit_id = u.get("id")
        if unit_id is not None:  # an id-less unit can never be referenced by a fact
            units[unit_id] = " ".join(str(x).strip() for x in u.itertext() if str(x).strip())

    out: list[RawFact] = []
    for el in root:
        if not isinstance(el.tag, str):
            continue
        cref = el.get("contextRef")
        uref = el.get("unitRef")
        if not cref or not uref or el.text is None:
            continue
        txt = el.text.strip()
        try:
            val = Decimal(txt)
        except InvalidOperation:  # non-numeric fact text (e.g. a footnote or 'n/a')
            continue
        kind, start, end, dims = contexts[cref]
        dec = el.get("decimals")
        out.append(
            RawFact(
                qname=qn(el.tag),
                context=cref,
                kind=kind,
                start=start,
                end=end,
                dims=dims,
                unit=units.get(uref, uref),
                decimals=None if dec in (None, "INF") else int(dec),
                raw=txt,
                value=val,
                fact_id=el.get("id"),
            )
        )
    return out
