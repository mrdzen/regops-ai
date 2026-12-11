// One run: the header, the graph and the steps on the left, the report on the right once the run is completed.
import { useMemo } from "react";
import { useParams } from "react-router";
import { isApiError } from "@/api/client";
import { type Connection, useRunEvents } from "@/api/events";
import { isFinal, useCancelRun, useCases, useReport, useRun } from "@/api/queries";
import type { DemoCase, Investigation, Report } from "@/api/types";
import { CaseInputsList } from "@/components/CaseCard";
import { ReportPanel } from "@/components/ReportPanel";
import { RunGraph } from "@/components/RunGraph";
import { ErrorNote, Loading } from "@/components/States";
import { ExecutionBadge, ResultBadge } from "@/components/StatusBadge";
import { StepList } from "@/components/StepList";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { graphState } from "@/lib/graph";
import { NotFoundPage } from "./NotFoundPage";

const CONNECTION_TEXT: Record<Connection, string> = {
  connecting: "connecting",
  live: "live",
  reconnecting: "reconnecting",
  closed: "all steps received",
  unavailable: "updates unavailable",
};

function day(ts: string | null): string {
  return ts ? ts.slice(0, 10) : "unknown date";
}

function Header({
  run,
  item,
  report,
  connection,
  onRetry,
}: {
  run: Investigation;
  item: DemoCase | undefined;
  report: Report | undefined;
  connection: Connection;
  onRetry: () => void;
}) {
  const cancel = useCancelRun(run.id);
  const active = run.execution_status === "queued" || run.execution_status === "running";
  return (
    <header className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-lg font-semibold">{item?.title ?? run.case_id}</h1>
        {run.is_replay ? (
          <Badge tone="dark" data-testid="replay-badge">
            Replay · recorded {day(run.finished_at ?? run.created_at)} · model{" "}
            {report?.versions.model ?? run.model_label ?? "unknown"}
          </Badge>
        ) : (
          <Badge tone="info">Live</Badge>
        )}
        <ExecutionBadge status={run.execution_status} />
        {run.execution_status === "completed" && run.result_status && <ResultBadge status={run.result_status} />}
        {run.attempts > 1 && <Badge>attempts: {run.attempts}</Badge>}
        <span className="ml-auto flex items-center gap-2 text-xs text-slate-500" data-testid="connection">
          {CONNECTION_TEXT[connection]}
          {connection === "unavailable" && (
            <Button size="sm" variant="outline" onClick={onRetry}>
              Retry
            </Button>
          )}
        </span>
      </div>
      {item && <p className="text-sm text-slate-600">{item.description}</p>}
      {item && <CaseInputsList inputs={item.inputs} />}
      {active && !run.is_replay && (
        <div className="flex items-center gap-3">
          {run.cancel_requested ? (
            <Button variant="destructive" size="sm" disabled>
              Cancellation requested
            </Button>
          ) : (
            <Button variant="destructive" size="sm" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
              Cancel
            </Button>
          )}
          {cancel.isError && !isApiError(cancel.error, 409) && (
            <span role="alert" className="text-sm text-red-700">
              {cancel.error.message}
            </span>
          )}
        </div>
      )}
    </header>
  );
}

export function RunPage() {
  const { id = "" } = useParams();
  const run = useRun(id);
  const cases = useCases();
  const r = run.data;
  // A failed background poll keeps the run it already has (TanStack Query keeps `data` and sets `isError`), so the
  // page and the event stream stay up; only a run that never loaded shows an error.
  const { steps, connection, retry } = useRunEvents(id, r !== undefined);
  const completed = r?.execution_status === "completed";
  const report = useReport(id, completed);
  const graph = useMemo(() => graphState(steps), [steps]);

  if (!r && run.isError && (isApiError(run.error, 404) || isApiError(run.error, 422)))
    return <NotFoundPage what="run" />;
  if (!r && run.isError) return <ErrorNote message={run.error.message} onRetry={() => void run.refetch()} />;
  if (!r) return <Loading what="the run" />;

  const item = cases.data?.find((c) => c.case_id === r.case_id);
  const running = !isFinal(r);
  return (
    <div className="space-y-4">
      <Header
        run={r}
        item={item}
        report={report.data}
        connection={connection}
        onRetry={() => {
          retry();
          void run.refetch();
        }}
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className="space-y-4">
          <h2 className="text-sm font-semibold">Trace</h2>
          <RunGraph graph={graph} running={running} />
          <StepList steps={steps} deterministic={graph.deterministic} />
        </div>
        <div className="space-y-4">
          <h2 className="text-sm font-semibold">Report</h2>
          {running && <p className="text-sm text-slate-500">The report appears when the run is completed.</p>}
          {r.execution_status === "failed" && (
            <ErrorNote message="Run failed (technical). This is not a finding: the run stopped before it could answer." />
          )}
          {r.execution_status === "cancelled" && (
            <p className="text-sm text-slate-600">The run was cancelled; there is no report.</p>
          )}
          {completed && report.isPending && <Loading what="the report" />}
          {completed && report.isError && (
            <ErrorNote message="Report unavailable." onRetry={() => void report.refetch()} />
          )}
          {completed && report.data && <ReportPanel report={report.data} inputs={item?.inputs} />}
        </div>
      </div>
    </div>
  );
}
