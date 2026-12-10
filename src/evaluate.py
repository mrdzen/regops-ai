"""Evaluation (the ONLY module that reads golden/expected.json).

How it works:
- Reads results/cases/*.json produced by src.investigate (it never runs the investigation itself).
- Writes the aggregate artifacts required by the spike: results/facts.jsonl, comparisons.json,
  evidence.jsonl, reports.jsonl, extraction_matrix.json, acquisition.json and evaluation.json.
- Scores each case: status, original/revised/delta (exact Decimal equality), forbidden future accessions
  for cutoff controls, and, for the trap, that the alternative-period comparison is rejected.
Usage: uv run python -m src.evaluate --results results/
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def golden_entry(golden: dict[str, Any], report: dict[str, Any]) -> dict[str, Any] | None:
    """The golden answer for a run: by case id, then by its base case; P01_FILED is scored against P01."""
    cid = report["case_id"]
    return (
        golden.get(cid)
        or golden.get(report.get("base_case") or "", None)
        or (golden.get("P01") if cid == "P01_FILED" else None)
    )


def score_case(output: dict[str, Any], g: dict[str, Any]) -> dict[str, bool]:
    """Checks of one per-case output against its golden entry. Pure: no I/O. Values are compared as exact Decimals."""
    r = output["report"]
    cid = r["case_id"]
    main_c = next((c for c in output["comparisons"] if c["comparison_id"] == r["comparison_id"]), None)
    checks: dict[str, bool] = {}
    if "status" in g:
        checks["status"] = r["status"] == g["status"]
    if "status_any_of" in g:
        checks["status"] = r["status"] in g["status_any_of"]
    if main_c and "original" in g and r["status"] != "not_comparable":
        checks["original"] = bool(main_c["original"]) and Decimal(main_c["original"]["value"]) == Decimal(g["original"])
        checks["revised"] = bool(main_c["revised"]) and Decimal(main_c["revised"]["value"]) == Decimal(g["revised"])
        checks["delta"] = main_c["delta"] is not None and Decimal(main_c["delta"]) == Decimal(g["delta"])
        accs = g.get("accessions", {})
        if "original" in accs:
            checks["original_accession"] = (
                bool(main_c["original"]) and main_c["original"]["source"]["accession"] == accs["original"]
            )
        if "original_candidate" in accs:
            checks["original_accession"] = (
                bool(main_c["original"]) and main_c["original"]["source"]["accession"] == accs["original_candidate"]
            )
        if "revised" in accs:
            checks["revised_accession"] = (
                bool(main_c["revised"]) and main_c["revised"]["source"]["accession"] == accs["revised"]
            )
    if "forbidden_accessions" in g:
        seen = {f["source"]["accession"] for f in output["facts"]} | {e["accession"] for e in output["evidence"]}
        checks["no_future_filings_used"] = not (seen & set(g["forbidden_accessions"]))
    if cid == "N01_TRAP":
        checks["alt_period_rejected"] = (
            main_c is not None
            and main_c["status"] == "not_comparable"
            and Decimal(main_c["revised"]["value"]) == Decimal(g["other_value"])
        )
    return checks


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/")
    a = ap.parse_args(argv)
    res = ROOT / a.results
    golden = _load(ROOT / "golden" / "expected.json")
    case_files = sorted((res / "cases").glob("*.json"))
    facts, comps, evid, reps, matrix = [], [], [], [], {}
    evaluation = {}
    for p in case_files:
        o = _load(p)
        r = o["report"]
        run = p.name[:-5]
        reps.append({"run": run, **r})
        for f in o["facts"]:
            facts.append({"run": run, **f})
        for c in o["comparisons"]:
            comps.append(
                {
                    "run": run,
                    **{k: v for k, v in c.items() if k not in ("original", "revised")},
                    "original": c["original"]
                    and {k: c["original"][k] for k in ("concept", "value", "dimensions", "scope", "role")}
                    | {"source": c["original"]["source"]},
                    "revised": c["revised"]
                    and {k: c["revised"][k] for k in ("concept", "value", "dimensions", "scope", "role")}
                    | {"source": c["revised"]["source"]},
                }
            )
        for e in o["evidence"]:
            evid.append({"run": run, **e})
        if ".llm" in run or ".withheld" in run:
            continue
        main_c = next((c for c in o["comparisons"] if c["comparison_id"] == r["comparison_id"]), None)
        matrix[run] = {
            "methods": Counter(f["source"]["method"] for f in o["facts"]),
            "comparison_methods": main_c
            and [
                main_c["original"] and main_c["original"]["source"]["method"],
                main_c["revised"] and main_c["revised"]["source"]["method"],
            ],
            "pair_label": main_c and main_c["pair_label"],
            "reason": main_c and main_c["reason"],
            "html_fallback_used": bool(o["trace"]["extraction"].get("html_fallback")),
        }
        g = golden_entry(golden, r)
        if g is None:
            continue
        checks = score_case(o, g)
        evaluation[run] = {
            "pass": all(checks.values()),
            "checks": checks,
            "status": r["status"],
            "run_mode": r["run_mode"],
        }
    # LLM runs: status agreement + citation validity (semantic support is a manual review in FINDINGS.md)
    llm_eval = {}
    for p in case_files:
        if ".llm" not in p.name:
            continue
        r = _load(p)["report"]
        llm_eval[p.name[:-5]] = {
            "llm_label": r.get("llm_label"),
            "deterministic_status": r["status"],
            "llm_status": r.get("llm_status"),
            "citation_check": r.get("citation_check"),
            "metrics": r.get("metrics"),
            "withheld": r.get("evidence_withheld"),
        }
    (res / "facts.jsonl").write_text("\n".join(json.dumps(f) for f in facts) + "\n", encoding="utf-8")
    (res / "comparisons.json").write_text(json.dumps(comps, indent=1), encoding="utf-8")
    (res / "evidence.jsonl").write_text("\n".join(json.dumps(e) for e in evid) + "\n", encoding="utf-8")
    (res / "reports.jsonl").write_text("\n".join(json.dumps(x) for x in reps) + "\n", encoding="utf-8")
    (res / "extraction_matrix.json").write_text(json.dumps(matrix, indent=1), encoding="utf-8")
    manifest = _load(res / "fetch_manifest.json") if (res / "fetch_manifest.json").exists() else []
    acq = Counter((m["case_id"], m["kind"].split(".")[0], m["acquisition"]) for m in manifest)
    (res / "acquisition.json").write_text(
        json.dumps(
            {
                "note": "All documents were located from SEC metadata (submissions, filing index.json, FilingSummary.xml) at run time; "
                "no URL from the spec reference section is used by the code. No manual/seeded document list.",
                "mode": "discovery",
                "counts": [{"case": c, "kind": k, "method": m, "n": n} for (c, k, m), n in sorted(acq.items())],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    out = {
        "cases": evaluation,
        "llm_runs": llm_eval,
        "summary": {
            "deterministic_pass": sum(v["pass"] for v in evaluation.values()),
            "deterministic_total": len(evaluation),
        },
    }
    (res / "evaluation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for k, v in evaluation.items():
        print(f"{k:28s} {'PASS' if v['pass'] else 'FAIL'} {v['status']:22s} {v['checks']}")
    print(out["summary"])


if __name__ == "__main__":
    main()
