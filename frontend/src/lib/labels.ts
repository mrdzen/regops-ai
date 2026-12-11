// Display labels (SPEC-006 Q5). Each table is keyed by a generated union, so a status the API adds or drops fails the
// type check. The UI looks labels up; it never derives a status, a cause label or a stop reason.
import type { CauseLabel, ClaimSupport, ExecutionStatus, PairLabel, ResultStatus, StopReason } from "@/api/types";

export const RESULT_LABELS: Record<ResultStatus, string> = {
  confirmed_correction: "Correction confirmed",
  candidate_discrepancy: "Values differ, correction not confirmed",
  no_correction_found: "No correction found in the filings examined",
  not_comparable: "Not comparable",
  insufficient_evidence: "Not enough evidence",
  error: "Error",
};

// A technical failure is an execution status and is never shown beside a result label.
export const EXECUTION_LABELS: Record<ExecutionStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  failed: "Run failed (technical)",
  cancelled: "Cancelled",
};

export const CAUSE_LABELS: Record<CauseLabel, string> = {
  quoted: "Quoted from the filing (wording found, support not checked)",
  cited_unverified: "Cited, not verified",
  unknown: "Cause unknown",
};

export const SUPPORT_LABELS: Record<ClaimSupport, string> = {
  quoted: CAUSE_LABELS.quoted,
  cited_unverified: CAUSE_LABELS.cited_unverified,
};

export const STOP_REASON_LABELS: Record<StopReason, string> = {
  deterministic_path: "Deterministic path: no model call",
  evidence_sufficient: "Stopped: the evidence was sufficient",
  no_progress: "Stopped: no new evidence",
  model_stopped: "Stopped by the model",
  budget_exhausted: "Stopped: budget used up",
  timeout: "Stopped: time limit",
};

export const PAIR_LABELS: Record<PairLabel, string> = {
  independent: "Two independent filings",
  correction_table_only: "Correction table only",
  "n/a": "No pair of values",
};

// The agent graph's nodes (backend/app/agent/graph.py), in their fixed order.
export const NODES = ["baseline", "route", "plan", "act", "verify", "report", "final_gate", "persist"] as const;
export type NodeName = (typeof NODES)[number];

export const NODE_LABELS: Record<NodeName, string> = {
  baseline: "Baseline (strategy A)",
  route: "Route",
  plan: "Plan",
  act: "Read filings",
  verify: "Verify",
  report: "Write report",
  final_gate: "Citation check",
  persist: "Save report",
};

export function isNode(name: string): name is NodeName {
  return (NODES as readonly string[]).includes(name);
}

/** A node's label, or its raw name when the API sends a node this UI does not know. */
export function nodeLabel(name: string): string {
  return isNode(name) ? NODE_LABELS[name] : name;
}
