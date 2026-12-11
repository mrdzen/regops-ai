// The visitor's own runs.
import { Link } from "react-router";
import type { DemoCase, Investigation } from "@/api/types";
import { formatCost } from "@/lib/money";
import { shortTime } from "@/lib/time";
import { LINK } from "@/lib/utils";
import { ExecutionBadge, ResultBadge } from "./StatusBadge";

const COLUMNS = ["Case", "Run", "Result", "Cost", "Started"];

export function RunTable({ runs, cases }: { runs: Investigation[]; cases?: DemoCase[] }) {
  if (runs.length === 0) {
    return <p className="text-sm text-slate-500">You have not started a live run yet.</p>;
  }
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs text-slate-500">
        <tr>
          {COLUMNS.map((c) => (
            <th key={c} className="py-2 pr-4 font-medium last:pr-0">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {runs.map((r) => {
          const started = r.started_at ?? r.created_at;
          return (
            <tr key={r.id} className="border-t border-slate-100">
              <td className="py-2 pr-4">
                <Link to={`/runs/${r.id}`} className={LINK}>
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
                <time dateTime={started} title={started}>
                  {shortTime(started)}
                </time>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
