"""What a run shows while it runs (SPEC-005): one `Step` per finished graph node, and its public `summarize`d form.

`run_agent(on_step=...)` calls the callback with a `Step` after each node; returning False stops the run between
nodes. The summary is an allowlist per node over the node's state update: statuses, routing, tool names and
arguments, evidence ids, counts and the stop reason. Model text (messages, drafts, claim wording) is never copied. It
lives next to the graph because it reads the shapes the nodes write.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Step:
    seq: int  # the checkpoint step: unique and increasing within a run, also across a resume
    node: str
    update: dict[str, Any]  # what the node wrote to the state (read only)
    counters: dict[str, Any]  # the public budget counters after the node


OnStep = Callable[[Step], bool]


def summarize(node: str, update: dict[str, Any]) -> dict[str, Any]:
    u = update
    out: dict[str, Any]
    if node == "baseline":
        out = {
            "baseline_status": u.get("baseline_status"),
            "filings": len(u.get("filings") or []),
            "evidence": len(u.get("baseline_evidence") or []),
        }
    elif node == "route":
        out = {k: u.get(k) for k in ("routing", "goal", "routing_reason")}
    elif node == "plan":
        msgs = u.get("messages") or []
        calls = (getattr(msgs[-1], "tool_calls", None) or []) if msgs else []
        out = {"requested_tools": [c.get("name") for c in calls]}
    elif node == "act":
        log = u.get("tool_log") or []
        cycle = log[-1].get("cycle") if log else None
        out = {
            "tools": [{k: t.get(k) for k in ("tool", "args", "ok", "error")} for t in log if t.get("cycle") == cycle],
            "new_evidence_ids": [f.get("evidence_id") for f in u.get("findings") or [] if f.get("cycle") == cycle],
        }
    elif node == "verify":
        out = {k: u.get(k) for k in ("status", "status_changed_by", "confirming_evidence_ids")}
    elif node == "final_gate":
        cause = u.get("cause") or {}
        out = {"cause_label": cause.get("label"), "claims_kept": len(cause.get("claims") or [])}
    elif node == "persist":
        rep = u.get("report") or {}
        out = {k: rep.get(k) for k in ("status", "baseline_status", "routing")}
    else:
        out = {}
    if u.get("stop_reason"):
        out["stop_reason"] = u["stop_reason"]
    result: dict[str, Any] = json.loads(json.dumps(out, default=str))
    return result
