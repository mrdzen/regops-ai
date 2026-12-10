"""CLI for strategy C, the agent (SPEC-002).

    uv run python -m src.agent.run --case <id> --mode live|offline --model live|fake [--max-cycles N]
        [--force-agent] [--run-id ID] [--batch-usd X]

- `--mode offline` reads SEC documents from the cache only and never calls the model provider: `--model live` is
  refused with it, as `--mode offline --llm` is in baseline A.
- `--model fake` is the do-nothing scripted model (no network, no cost); its reports are labelled `fake`.
- A live model batch is refused before anything runs when its worst case (cases x the per-run cost limit) exceeds
  `--batch-usd` (default: one run's limit). Each run's own limits are checked before every call.
- With `DATABASE_URL` set, runs are checkpointed in PostgreSQL and `--run-id` resumes or replays one run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import ExitStack
from dataclasses import replace
from decimal import Decimal
from typing import Any

from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.postgres import PostgresSaver

from ..chat_model import make_chat_model
from ..investigate import CASES_FILE, OUT, RESULTS, ROOT, load_case
from ..sec_client import OfflineMiss, SecClient, write_atomic
from .budget import Limits, Prices
from .fake import stop_immediately
from .graph import Runtime, report_path, run_agent

DEFAULT_OUT = OUT.parent / "agent"


def _model(kind: str, limits: Limits) -> tuple[BaseChatModel, str]:
    if kind == "fake":
        return stop_immediately(), "fake"
    return make_chat_model(limits.max_output_tokens), "live"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m src.agent.run")
    ap.add_argument("--case", action="append", default=[], help="case id; repeat for several")
    ap.add_argument("--all", action="store_true", help="every case in --cases-file")
    ap.add_argument("--cases-file", default=str(CASES_FILE.relative_to(ROOT)))
    ap.add_argument("--mode", choices=["live", "offline"], default="offline")
    ap.add_argument("--model", choices=["live", "fake"], default="fake")
    ap.add_argument("--max-cycles", type=int)
    ap.add_argument("--force-agent", action="store_true")
    ap.add_argument("--run-id", help="resume or replay this run (needs exactly one case and DATABASE_URL)")
    ap.add_argument("--batch-usd", type=Decimal, help="cost ceiling for the whole batch (live model only)")
    ap.add_argument("--no-checkpoint", action="store_true", help="run without PostgreSQL checkpoints")
    ap.add_argument("--out", default=str(DEFAULT_OUT.relative_to(ROOT)))
    ap.add_argument("--results-dir", default=str(RESULTS.relative_to(ROOT)), help="SEC fetch log and manifest")
    a = ap.parse_args(argv)

    if a.mode == "offline" and a.model == "live":
        ap.error("--mode offline never calls the model provider; use --model fake or --mode live --model live")
    cases_file, out, results_dir = ROOT / a.cases_file, ROOT / a.out, ROOT / a.results_dir
    ids: list[str] = (
        [c["case_id"] for c in json.loads(cases_file.read_text(encoding="utf-8"))["cases"]] if a.all else a.case
    )
    if not ids:
        ap.error("give --case or --all")
    if a.run_id and len(ids) != 1:
        ap.error("--run-id needs exactly one case")
    limits = Limits() if a.max_cycles is None else replace(Limits(), max_cycles=a.max_cycles)
    if a.model == "live":
        ceiling = a.batch_usd if a.batch_usd is not None else limits.max_cost_usd
        worst = len(ids) * limits.max_cost_usd
        if worst > ceiling:
            ap.error(f"worst case {worst:.2f} USD exceeds --batch-usd {ceiling:.2f}; raise it explicitly")

    load_dotenv(ROOT / ".env")
    prices = Prices.from_env() if a.model == "live" else Prices(Decimal(0), Decimal(0), True)  # a fake model is free
    db = "" if a.no_checkpoint else os.getenv("DATABASE_URL", "").strip()
    if a.run_id and not db:
        ap.error("--run-id needs DATABASE_URL (checkpoints) and no --no-checkpoint")
    spent = Decimal(0)
    with ExitStack() as stack:
        saver = None
        if db:
            saver = stack.enter_context(PostgresSaver.from_conn_string(db))
            saver.setup()
        else:
            print("note: no checkpoints (DATABASE_URL unset or --no-checkpoint); a crashed run starts over")
        for cid in ids:
            model, label = _model(a.model, limits)
            try:
                case = load_case(cid, cases_file)
                client = SecClient(
                    offline=(a.mode == "offline"),
                    case_id=case.get("base_case", cid),
                    run_case=cid,
                    results_dir=results_dir,
                )
                rt = Runtime(
                    client=client,
                    model=model,
                    mode=a.mode,
                    out_dir=out,
                    limits=limits,
                    prices=prices,
                    model_label=label,
                )
                rep = run_agent(case, rt, run_id=a.run_id, force_agent=a.force_agent, checkpointer=saver)
            except OfflineMiss as e:
                print(f"{cid}: OFFLINE MISS (fixture not cached): {e}", file=sys.stderr)
                continue
            except Exception as e:  # noqa: BLE001 - one broken case must not stop the batch; recorded as error
                print(f"{cid}: ERROR {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
                out.mkdir(parents=True, exist_ok=True)
                err: dict[str, Any] = {"case_id": cid, "error": f"{type(e).__name__}: {e}"}
                write_atomic(report_path(out, cid, a.mode, label).with_suffix(".error.json"), json.dumps(err))
                continue
            ag = rep["agent"]
            spent += Decimal(ag["cost_usd"])
            print(
                f"{cid} [{a.mode}/{label}] run_id={rep['run_id']} baseline={rep['baseline_status']} "
                f"status={rep['status']} stop={rep['stop_reason']} cycles={ag['cycles']} tools={ag['tool_calls']} "
                f"sec={ag['sec_requests']} cost={ag['cost_usd']}{'' if ag['prices_known'] else ' (ceiling prices)'}"
            )
    if a.model == "live":
        print(f"batch cost {spent} USD")


if __name__ == "__main__":
    main()
