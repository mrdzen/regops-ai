"""The `RawFact` shape of one XBRL fact, and the registrant name read from an instance (lxml).

Facts themselves come from EdgarTools (`xbrl_edgartools.py`; ADR-003 removed the own fact parser). A fact carries
QName, context id, period, explicit dimensions, unit, decimals, raw value and fact id; values are in base units.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from lxml import etree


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


def registrant_name(path: Path) -> str | None:
    tree = etree.parse(str(path), etree.XMLParser(huge_tree=True, resolve_entities=False, no_network=True))
    for el in tree.getroot():
        if isinstance(el.tag, str) and el.tag.endswith("}EntityRegistrantName") and el.text:
            return el.text.strip()
    return None
