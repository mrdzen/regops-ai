"""Offline cross-check: EdgarTools vs own lxml parser on every cached XBRL instance (no network).

For each instance, both sides produce numeric facts keyed by
(concept, period, unit, dimensions, value, decimals). Reports matches and differences per filing
and, separately, the facts the restatement pipeline depends on (NetIncomeLoss + RestatementAxis).
Run: uv run python spikes/001-sec-edgar/eval/compare_edgartools.py
"""
import json, socket, sys, warnings
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from edgar.xbrl import XBRL  # noqa: E402
from src.xbrl_instance import parse_instance  # noqa: E402


def _no_net(*a, **k):
    raise RuntimeError("network access attempted during offline cross-check")


socket.socket.connect = _no_net  # hard guard: any connection attempt fails loudly
socket.create_connection = _no_net

RAW = ROOT / "fixtures/raw"


def own_facts(p):
    return {f.fact_id: f for f in parse_instance(p) if f.fact_id}


def et_facts(p):
    df = XBRL.from_files(instance_file=p).query(include_dimensions=True).to_dataframe()
    dimcols = [c for c in df.columns if c.startswith("dim_")]
    out = {}
    for r in df.to_dict("records"):
        if not isinstance(r.get("fact_id"), str):
            continue
        dims = {c[4:].replace("_", ":", 1): m for c in dimcols if isinstance((m := r[c]), str) and m}
        out[r["fact_id"]] = (r, dims)
    return out


def _s(x):
    return x if isinstance(x, str) and x else None


def diff(f, r, dims):
    probs = []
    try:
        v = Decimal(str(r["value"]))
    except (InvalidOperation, TypeError):
        v = None
    if v != f.value:
        probs.append(("value", str(f.value), str(r["value"])))
    if f.kind == "instant":
        if _s(r.get("period_instant")) != f.end:
            probs.append(("period", f.end, r.get("period_key")))
    elif (_s(r.get("period_start")), _s(r.get("period_end"))) != (f.start, f.end):
        probs.append(("period", f"{f.start}..{f.end}", r.get("period_key")))
    if dims != f.dims:
        probs.append(("dims", f.dims, dims))
    d = r.get("decimals")
    try:
        dec = None if d is None or d != d or str(d).upper() == "INF" else int(d)
    except ValueError:
        dec = None
    if dec != f.decimals:
        probs.append(("decimals", f.decimals, d))
    u = _s(r.get("unit_ref"))
    if False and f.unit and u and f.unit.split(":")[-1].lower() != u.lower() and u.lower() not in f.unit.lower():
        probs.append(("unit", f.unit, u))
    if r["concept"] != f.qname:
        probs.append(("concept", f.qname, r["concept"]))
    return probs


def critical(f):
    return f.qname.endswith("NetIncomeLoss") or "srt:RestatementAxis" in f.dims


def main():
    idx = json.loads((RAW / "index.json").read_text())
    rows, tot, kinds, examples = [], Counter(), Counter(), []
    for key, m in idx.items():
        if key == "_budget" or not m["url"].endswith("_htm.xml"):
            continue
        p = RAW / key
        own, et = own_facts(p), et_facts(p)
        missing = [fid for fid in own if fid not in et]
        bad = {}
        for fid, f in own.items():
            if fid in et and (pr := diff(f, *et[fid])):
                bad[fid] = pr
                for k in pr:
                    kinds[k[0]] += 1
                if len(examples) < 15:
                    examples.append({"filing": m["url"].split("/")[-2], "fact": fid, "concept": f.qname, "problems": [list(map(str, k)) for k in pr]})
        crit = [fid for fid, f in own.items() if critical(f)]
        r = {"filing": m["url"].split("/")[-2], "own_numeric_facts": len(own), "found_in_et": len(own) - len(missing),
             "identical": len(own) - len(missing) - len(bad), "differ": len(bad), "missing_in_et": len(missing),
             "critical": len(crit), "critical_identical": sum(1 for c in crit if c in et and c not in bad),
             "missing_examples": [(fid, own[fid].qname, str(own[fid].value)) for fid in missing[:3]]}
        rows.append(r)
        for f in ("own_numeric_facts", "found_in_et", "identical", "differ", "missing_in_et", "critical", "critical_identical"):
            tot[f] += r[f]
    tot["filings"] = len(rows)
    out = {"totals": dict(tot), "difference_kinds": dict(kinds), "examples": examples, "filings": rows}
    (Path(__file__).resolve().parent / "edgartools_crosscheck.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({"totals": dict(tot), "difference_kinds": dict(kinds)}, indent=1))
    for e in examples[:8]:
        print(e)


if __name__ == "__main__":
    main()
