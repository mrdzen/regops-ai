// What the run graph shows, as one pure function of the received steps. An event reports a node that has finished;
// the API does not say which node runs next, so nothing here guesses it.
import type { RunEvent } from "@/api/types";
import { isNode, type NodeName } from "./labels";

export type EdgeId = `${NodeName}->${NodeName}`;

// The agent graph's edges (backend/app/agent/graph.py). `route->final_gate` is the deterministic path (no model
// call); `verify->plan` is the research loop.
export const EDGES: readonly EdgeId[] = [
  "baseline->route",
  "route->plan",
  "route->final_gate",
  "plan->act",
  "plan->report",
  "act->verify",
  "verify->plan",
  "verify->report",
  "report->final_gate",
  "final_gate->persist",
];

export interface GraphState {
  visited: NodeName[]; // in order of first visit
  edges: EdgeId[]; // edges taken, in order of first use
  last: NodeName | null; // the last finished node
  cycles: number; // research cycles, from the counters of the last step
  deterministic: boolean; // the run took route -> final_gate: no model call was made
  unknown: string[]; // node names this UI does not know, shown as text elsewhere
}

export function graphState(steps: readonly RunEvent[]): GraphState {
  const visited: NodeName[] = [];
  const edges: EdgeId[] = [];
  const unknown: string[] = [];
  let prev: NodeName | null = null;
  for (const s of steps) {
    if (!isNode(s.node)) {
      if (!unknown.includes(s.node)) unknown.push(s.node);
      continue;
    }
    if (!visited.includes(s.node)) visited.push(s.node);
    if (prev) {
      const e = `${prev}->${s.node}` as EdgeId;
      if (EDGES.includes(e) && !edges.includes(e)) edges.push(e);
    }
    prev = s.node;
  }
  const lastStep = steps.at(-1);
  return {
    visited,
    edges,
    last: prev,
    cycles: lastStep ? lastStep.counters.cycles : 0,
    deterministic: edges.includes("route->final_gate"),
    unknown,
  };
}
