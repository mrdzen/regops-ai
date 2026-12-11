// Result and execution badges: a label looked up from the API's value, with the raw value beside it as a code chip.
// A result badge is rendered only from `result_status`; a technical failure has its own badge and no result.
import type { CauseLabel, ExecutionStatus, ResultStatus } from "@/api/types";
import { CAUSE_LABELS, EXECUTION_LABELS, RESULT_LABELS } from "@/lib/labels";
import { Badge, type BadgeProps } from "./ui/badge";

const RESULT_TONES: Record<ResultStatus, BadgeProps["tone"]> = {
  confirmed_correction: "positive",
  candidate_discrepancy: "caution",
  no_correction_found: "neutral",
  not_comparable: "neutral",
  insufficient_evidence: "caution",
  error: "negative",
};

const EXECUTION_TONES: Record<ExecutionStatus, BadgeProps["tone"]> = {
  queued: "info",
  running: "info",
  completed: "neutral",
  failed: "negative",
  cancelled: "neutral",
};

export function Code({ children }: { children: string }) {
  return <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">{children}</code>;
}

export function ResultBadge({ status }: { status: ResultStatus }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5" data-testid="result-badge">
      <Badge tone={RESULT_TONES[status]}>{RESULT_LABELS[status]}</Badge>
      <Code>{status}</Code>
    </span>
  );
}

export function ExecutionBadge({ status }: { status: ExecutionStatus }) {
  return (
    <Badge tone={EXECUTION_TONES[status]} data-testid="execution-badge">
      {EXECUTION_LABELS[status]}
    </Badge>
  );
}

export function CauseBadge({ label }: { label: CauseLabel }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <Badge tone={label === "quoted" ? "info" : "neutral"}>{CAUSE_LABELS[label]}</Badge>
      <Code>{label}</Code>
    </span>
  );
}
