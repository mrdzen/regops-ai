"""EdgarTools-backed alternative to `xbrl_instance.parse_instance` (same RawFact output).

Select with XBRL_BACKEND=edgartools. Reads the cached instance offline via XBRL.from_files.
Values come from the string `value` field into Decimal (never `numeric_value`, which is float).
Units are resolved from the instance's unit definitions to measures (e.g. iso4217:USD), as the own
parser does; the dataframe's `unit_ref` is only the filer-chosen unit id.
"""

from __future__ import annotations

import warnings
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .xbrl_instance import RawFact


def _s(x: object) -> str | None:
    return x if isinstance(x, str) and x else None


def _measure(units: dict[str, Any], ref: object) -> str | None:
    ref = _s(ref)
    if not ref:
        return None
    u = units.get(ref) or units.get(f"Unit_{ref}")
    if not u:
        return ref
    if u.get("type") == "divide":
        d = u.get("definition") or {}
        num = " ".join(x.split("}")[-1] for x in d.get("numerator", []))
        den = " ".join(x.split("}")[-1] for x in d.get("denominator", []))
        return f"{u.get('measure') or num}/{den}" if den else u.get("measure") or num
    return u.get("measure")


def parse_instance(path: Path) -> list[RawFact]:
    from edgar.xbrl import XBRL

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        x = XBRL.from_files(instance_file=path)
        df = x.query(include_dimensions=True).to_dataframe()
    units = getattr(x, "units", {}) or {}
    dimcols = [c for c in df.columns if c.startswith("dim_")]
    out = []
    for r in df.to_dict("records"):
        raw = r.get("value")
        try:
            v = Decimal(str(raw))
        except (InvalidOperation, TypeError):
            continue
        if not v.is_finite() or not _s(r.get("unit_ref")):
            continue  # non-numeric (text/dei) facts carry no unit
        dims = {c[4:].replace("_", ":", 1): m for c in dimcols if isinstance((m := r[c]), str) and m}
        d = r.get("decimals")
        try:
            dec = None if d is None or d != d or str(d).upper() == "INF" else int(d)
        except ValueError:
            dec = None
        inst = _s(r.get("period_instant"))
        out.append(
            RawFact(
                qname=r["concept"],
                context=f"{r.get('period_key')}|{sorted(dims.items())}",
                kind="instant" if inst else "duration",
                start=None if inst else _s(r.get("period_start")),
                end=inst or _s(r.get("period_end")),
                dims=dims,
                unit=_measure(units, r.get("unit_ref")),
                decimals=dec,
                raw=str(raw),
                value=v,
                fact_id=_s(r.get("fact_id")),
            )
        )
    return out
