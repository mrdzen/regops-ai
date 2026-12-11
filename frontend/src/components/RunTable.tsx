// The visitor's own runs.
import { Link } from "react-router";
import type { DemoCase, Investigation } from "@/api/types";
import { formatCost } from "@/lib/money";
import { ExecutionBadge, ResultBadge } from "./StatusBadge";

/** "2026-12-11T09:43:13.177135+00:00" -> "2026-12-11 09:43 UTC"; the full timestamp stays in the tooltip. */
function shortTime(ts: string): string {
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/.exec(ts);
  return m ? `${m[1]} ${m[2]} UTC` : ts;
}

export function RunTable({ runs, cases }: { runs: Investigation[]; cases?: DemoCase[] }) {
  if (runs.length === 0) {
    return <p className="text-sm text-slate-500">You have not started a live run yet.</p>;
  }
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-slate-500">
        <tr>
          <th className="py-2 pr-4 font-medium">Case</th>
          <th className="py-2 pr-4 font-medium">Run</th>
          <th className="py-2 pr-4 font-medium">Result</th>
          <th className="py-2 pr-4 font-medium">Cost</th>
          <th className="py-2 font-medium">Started</th>
        </tr>
      </thead>
      <tbody>
        {runs.map((r) => (
          <tr key={r.id} className="border-t border-slate-100">
            <td className="py-2 pr-4">
              <Link to={`/runs/${r.id}`} className="text-sky-700 underline underline-offset-2">
                {cases?.find((c) => c.case_id === r.case_id)?.title ?? r.case_id}
              </Link>{" "}
              <span className="font-mono text-xs text-slate-400">{r.case_id}</span>
            </td>
            <td className="py-2 pr-4">
              <ExecutionBadge status={r.execution_status} />
            </td>
            <td className="py-2 pr-4">{r.result_status ? <ResultBadge status={r.result_status} /> : "—"}</td>
            <td className="py-2 pr-4 font-mono text-xs">{formatCost(r.cost_usd)}</td>
            <td className="py-2 text-xs text-slate-600">
              <time dateTime={r.started_at ?? r.created_at} title={r.started_at ?? r.created_at}>
                {shortTime(r.started_at ?? r.created_at)}
              </time>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
