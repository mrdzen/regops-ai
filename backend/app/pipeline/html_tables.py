"""Narrow HTML table parser for correction tables and statement rows (method=html_table).

How it works:
- `iter_tables(html)` yields each <table> as a list of rows; each row is a list of non-empty cell texts
  with split parenthesis cells ("$ (", "3,321,445", ")") merged into "(3,321,445)".
- `parse_number` turns "(3,321,445)" / "$ 304,929" / "-" into Decimal (parentheses -> negative,
  dash -> 0). No scaling is applied; callers must detect an "in thousands" style caption themselves.
- `find_row(table, label)` returns the FIRST row whose label equals `label` (case-insensitive,
  exact after whitespace normalization), so "Net loss attributable to ..." never matches "Net loss".
- `correction_table_rows(html, label)` looks for tables whose header contains both a
  "previously reported" and an "as corrected|as restated|restated" column, and returns the matched
  row with the column headers and the nearest period phrase from the table header text.
- `statement_row(html, label, header_must)` returns the labeled row of every table whose first header rows contain
  all `header_must` phrases (case-insensitive); used for the original, pre-correction statement.
Nothing here invents numbers: only cells present in the source are returned, with table index and row
index as the locator.
"""

from __future__ import annotations

import re
import warnings
from collections.abc import Iterator
from decimal import Decimal

from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

NUM = re.compile(r"^\(?-?\$?\s*\(?[\d,]+(\.\d+)?\)?$")
PERIOD = re.compile(
    r"(?i)(three|six|nine|twelve)\s+months\s+ended\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})|"
    r"(year)\s+ended\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})"
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def _row_cells(tr: Tag) -> list[str]:
    raw = [_norm(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
    raw = [c for c in raw if c and c != "$"]
    out: list[str] = []
    for c in raw:
        c = c.replace("$", "").strip()
        if not c:
            continue
        if c == ")" and out:
            out[-1] = out[-1] + ")"
        elif out and out[-1] == "(":
            out[-1] = "(" + c
        else:
            out.append(c)
    return [re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", c)) for c in out]


def iter_tables(html: bytes | str) -> Iterator[tuple[int, Tag, list[list[str]]]]:
    soup = BeautifulSoup(html, "lxml")
    for ti, t in enumerate(soup.find_all("table")):
        rows = [_row_cells(tr) for tr in t.find_all("tr")]
        yield ti, t, [r for r in rows if r]


def parse_number(cell: str) -> Decimal | None:
    c = cell.replace(" ", "")
    if c in ("-", "—", "–"):
        return Decimal(0)
    if not NUM.match(c):
        return None
    neg = c.startswith("(") or c.startswith("-")
    digits = re.sub(r"[^\d.]", "", c)
    return -Decimal(digits) if neg else Decimal(digits)


def find_row(rows: list[list[str]], label: str) -> tuple[int, list[str]] | None:
    want = label.lower()
    for i, r in enumerate(rows):
        if r and r[0].lower().rstrip(":") == want:
            return i, r
    return None


def _header_text(t: Tag) -> str:
    return _norm(" ".join(tr.get_text(" ") for tr in t.find_all("tr")[:4]))


def correction_table_rows(html: bytes | str, label: str) -> list[dict]:
    soup_tables = list(iter_tables(html))
    out = []
    for ti, t, rows in soup_tables:
        head = _header_text(t).lower()
        if "previously reported" not in head or not re.search(r"as corrected|as restated|restated|as revised", head):
            continue
        hit = find_row(rows, label)
        if not hit:
            continue
        ri, r = hit
        nums = [parse_number(c) for c in r[1:]]
        cols = [
            c.lower()
            for c in re.findall(
                r"(?i)previously reported|originally reported|correction|adjustments?|as corrected|as restated|restated|as revised",
                head,
            )
        ]
        role_of = []
        for c in cols:
            role = (
                "prev"
                if ("previously" in c or "originally" in c)
                else "adj"
                if c.startswith(("correction", "adjust"))
                else "corr"
            )
            if role not in role_of:
                role_of.append(role)
        first3 = [n for n in nums[:3] if n is not None]  # fewer than 3 means a missing or non-numeric cell
        if len(first3) < 3 or sorted(role_of[:3]) != ["adj", "corr", "prev"]:
            continue
        scale = 3 if re.search(r"in thousands", head) else 6 if re.search(r"in millions", head) else 0
        vals = {role_of[i]: first3[i] * (Decimal(10) ** scale) for i in range(3)}
        m = PERIOD.search(_header_text(t))
        out.append(
            {
                "table_index": ti,
                "row_index": ri,
                "row_label": r[0],
                "cells": r[1:4],
                "previously_reported": vals["prev"],
                "adjustment": vals["adj"],
                "as_corrected": vals["corr"],
                "column_roles": role_of[:3],
                "scale": scale,
                "foots": vals["prev"] + vals["adj"] == vals["corr"],
                "period_phrase": m.group(0) if m else None,
                "header": _header_text(t)[:300],
            }
        )
    return out


def statement_row(html: bytes | str, label: str, header_must: list[str]) -> list[dict]:
    """Rows labeled `label` in tables whose header contains all `header_must` phrases (case-insensitive)."""
    out = []
    for ti, t, rows in iter_tables(html):
        head = _header_text(t).lower()
        if not all(h.lower() in head for h in header_must):
            continue
        hit = find_row(rows, label)
        if not hit:
            continue
        ri, r = hit
        vals = [parse_number(c) for c in r[1:]]
        out.append(
            {
                "table_index": ti,
                "row_index": ri,
                "row_label": r[0],
                "cells": r[1:],
                "values": vals,
                "header": _header_text(t)[:300],
            }
        )
    return out


PERIOD_START = {"three": 3, "six": 6, "nine": 9, "twelve": 12, "year": 12}
MONTHS = {
    m: i
    for i, m in enumerate(
        [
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
        ],
        1,
    )
}


def period_from_phrase(phrase: str) -> dict | None:
    """'Nine Months Ended September 30, 2024' -> duration 2024-01-01..2024-09-30 (assumes the period
    ends on a month end and starts on the first day of the month N-1 months earlier)."""
    m = re.match(
        r"(?i)(three|six|nine|twelve|year)\s+(?:months\s+)?ended\s+([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", phrase
    )
    if not m:
        return None
    n = PERIOD_START[m.group(1).lower()]
    month = MONTHS[m.group(2).lower()]
    y, d = int(m.group(4)), int(m.group(3))
    sm = month - n + 1
    sy = y
    while sm <= 0:
        sm += 12
        sy -= 1
    return {"kind": "duration", "start": f"{sy:04d}-{sm:02d}-01", "end": f"{y:04d}-{month:02d}-{d:02d}"}
