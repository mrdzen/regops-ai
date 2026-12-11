"""Read-only SEC document tool for blind golden drafting (eval2).

All requests go through the project's SecClient (cache, User-Agent, budget) under an exclusive
cross-process file lock, so parallel callers never exceed ~2 requests/second in total and never
corrupt the shared cache index. It does NOT read system outputs.

Usage (from the repository root; the briefs of eval2-eval4 quote the earlier `uv run python spikes/...` form, which
worked while pyproject.toml was at the root, before SPEC-005):
  uv run --project backend python spikes/001-sec-edgar/eval2/doc_tool.py filings CIK [--forms 10-K,10-Q,8-K]          list filings filed <= 2026-06-30
  uv run --project backend python spikes/001-sec-edgar/eval2/doc_tool.py files CIK ACCESSION                          list documents in a filing
  uv run --project backend python spikes/001-sec-edgar/eval2/doc_tool.py grep CIK ACCESSION PATTERN [--doc NAME] [--ctx 300] [--max 8]
  uv run --project backend python spikes/001-sec-edgar/eval2/doc_tool.py text CIK ACCESSION [--doc NAME] [--start 0] [--len 4000]
  uv run --project backend python spikes/001-sec-edgar/eval2/doc_tool.py table CIK ACCESSION PATTERN [--doc NAME] [--max 2]   tables whose text matches
Use --case <ID> on any command so the request budget is charged to that case.
"""
import argparse
import fcntl
import json
import re
import sys
import time
import warnings
from contextlib import contextmanager
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))  # the `app` package (SPEC-005); before it, `src/` at the root

from bs4 import BeautifulSoup  # noqa: E402

from app.pipeline.fetch_filings import filing_doc_url, submissions  # noqa: E402
from app.pipeline.sec_client import SecClient  # noqa: E402

LOCK = ROOT / "fixtures/raw/.golden.lock"
AS_OF = "2026-06-30"


@contextmanager
def locked():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def get(url, case):
    with locked():
        c = SecClient(case_id=f"GOLD_{case}")  # fresh client: reloads cache index inside the lock
        r = c.get(url)
        if c.stats["network"]:
            time.sleep(0.55)  # global pacing across processes
        return r.content


def rows(cik, case):
    with locked():
        c = SecClient(case_id=f"GOLD_{case}")
        out = submissions(c, cik, f"GOLD_{case}")
        if c.stats["network"]:
            time.sleep(0.55)
        return [r for r in out if r["filed"] <= AS_OF]


def filing(cik, acc, case):
    for r in rows(cik, case):
        if r["accession"] == acc:
            return r
    raise SystemExit(f"accession {acc} not found for CIK {cik} (filed <= {AS_OF})")


def doc_text(cik, acc, doc, case):
    f = filing(cik, acc, case)
    html = get(filing_doc_url(cik, acc, doc or f["primary_doc"]), case)
    return BeautifulSoup(html, "lxml"), f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["filings", "files", "grep", "text", "table"])
    ap.add_argument("cik")
    ap.add_argument("acc", nargs="?")
    ap.add_argument("pattern", nargs="?")
    ap.add_argument("--doc")
    ap.add_argument("--forms")
    ap.add_argument("--ctx", type=int, default=300)
    ap.add_argument("--max", type=int, default=8)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--len", type=int, default=4000)
    ap.add_argument("--case", default="X")
    a = ap.parse_args()
    cik = a.cik.zfill(10)
    if a.cmd == "filings":
        forms = set(a.forms.split(",")) if a.forms else None
        for r in sorted(rows(cik, a.case), key=lambda r: r["filed"]):
            if forms and r["form"] not in forms:
                continue
            print(r["filed"], r["form"], r["accession"], "report:", r.get("report_date"), "items:", r.get("items"), r["primary_doc"])
        return
    if a.cmd == "files":
        f = filing(cik, a.acc, a.case)
        idx = json.loads(get(filing_doc_url(cik, a.acc, "index.json"), a.case))
        for it in idx["directory"]["item"]:
            print(it["name"], it.get("size"))
        return
    soup, f = doc_text(cik, a.acc, a.doc, a.case)
    print(f"# {f['form']} filed {f['filed']} report {f.get('report_date')} doc {a.doc or f['primary_doc']}")
    if a.cmd == "table":
        n = 0
        for t in soup.find_all("table"):
            rows_ = []
            for tr in t.find_all("tr"):
                cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in tr.find_all(["td", "th"])]
                cells = [c for c in cells if c and c not in ("$", ")")]
                if cells:
                    rows_.append(" | ".join(cells))
            body = "\n".join(rows_)
            if re.search(a.pattern, body, re.I):
                # include preceding heading text for context
                prev = t.find_previous(string=re.compile(r"\w"))
                print(f"\n--- table {n + 1} (preceded by: {re.sub(r'\s+', ' ', str(prev))[:150] if prev else ''})\n{body[:6000]}")
                n += 1
                if n >= a.max:
                    break
        if not n:
            print("no table matched")
        return
    text = re.sub(r"\s+", " ", soup.get_text(" "))
    if a.cmd == "text":
        print(text[a.start:a.start + a.len])
        print(f"\n[chars {a.start}-{a.start + a.len} of {len(text)}]")
        return
    ms = list(re.finditer(a.pattern, text, re.I))
    print(f"{len(ms)} matches")
    for m in ms[:a.max]:
        print(f"\n@{m.start()}: ...{text[max(0, m.start() - a.ctx):m.end() + a.ctx]}...")


if __name__ == "__main__":
    main()
