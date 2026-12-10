"""Minimal, transparent XBRL instance parser (lxml).

Why it exists: Company Facts drops dimensional facts (e.g. srt:RestatementAxis rows in a correction
note) and keeps no context IDs. This reads the filing's extracted instance (`*_htm.xml`) and returns
every numeric fact with: QName, context id, period, explicit dimensions, unit, decimals, raw value
and fact id. No values are scaled: XBRL instance values are already in base units.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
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
    end: str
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


def parse_instance(path: Path) -> list[RawFact]:
    tree = etree.parse(str(path), etree.XMLParser(huge_tree=True, resolve_entities=False, no_network=True))
    root = tree.getroot()
    nsmap_rev = {v: k for k, v in root.nsmap.items() if k}

    def qn(tag: str) -> str:
        ns, local = tag[1:].split("}")
        return f"{nsmap_rev.get(ns, ns)}:{local}"

    contexts: dict[str, tuple[str, str | None, str, dict[str, str]]] = {}
    for ctx in root.iter(f"{{{XBRLI}}}context"):
        per = ctx.find(f"{{{XBRLI}}}period")
        inst = per.find(f"{{{XBRLI}}}instant")
        if inst is not None:
            kind, start, end = "instant", None, inst.text.strip()
        else:
            kind = "duration"
            start = per.find(f"{{{XBRLI}}}startDate").text.strip()
            end = per.find(f"{{{XBRLI}}}endDate").text.strip()
        dims: dict[str, str] = {}
        for m in ctx.iter(f"{{{XBRLDI}}}explicitMember"):
            dims[m.get("dimension")] = m.text.strip()
        for m in ctx.iter(f"{{{XBRLDI}}}typedMember"):
            dims[m.get("dimension")] = "typed:" + "".join(m.itertext()).strip()
        contexts[ctx.get("id")] = (kind, start, end, dims)

    units: dict[str, str] = {}
    for u in root.iter(f"{{{XBRLI}}}unit"):
        units[u.get("id")] = " ".join(x.strip() for x in u.itertext() if x.strip())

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
        except Exception:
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
