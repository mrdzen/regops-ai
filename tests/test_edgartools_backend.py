"""EdgarTools adapter must yield the same distinct facts as the own parser on every cached instance."""

import json
from pathlib import Path

import pytest

from src.xbrl_edgartools import parse_instance as et_parse
from src.xbrl_instance import parse_instance as own_parse

RAW = Path(__file__).resolve().parents[1] / "fixtures/raw"
INDEX = RAW / "index.json"
FILES = (
    [RAW / k for k, m in json.loads(INDEX.read_text()).items() if k != "_budget" and m["url"].endswith("_htm.xml")]
    if INDEX.exists()
    else []
)


def _unit(u):
    # own parser writes divide units as "iso4217:USD shares", EdgarTools as "USD/shares"; compare local names
    return None if u is None else tuple(x.split(":")[-1] for x in u.replace("/", " ").split())


def _key(f):
    dims = {a: m.removeprefix("typed:") for a, m in f.dims.items()}
    return (f.qname, f.kind, f.start, f.end, _unit(f.unit), tuple(sorted(dims.items())), f.value, f.decimals)


@pytest.mark.skipif(not FILES, reason="cached SEC fixtures not present (gitignored)")
@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name[:12])
def test_same_distinct_facts(path):
    own = {_key(f) for f in own_parse(path)}
    et = {_key(f) for f in et_parse(path)}
    assert own == et, (sorted(own - et)[:3], sorted(et - own)[:3])
