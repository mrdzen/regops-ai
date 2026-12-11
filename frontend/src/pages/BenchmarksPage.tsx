// The published eval4 results (benchmarks/eval4/summary.json through GET /api/v1/benchmarks), shown as published.
import { isApiError } from "@/api/client";
import { useBenchmarks } from "@/api/queries";
import type { BenchmarkSummary } from "@/api/types";
import { ErrorNote, Loading } from "@/components/States";
import { Code } from "@/components/StatusBadge";
import { RESULTS_URL } from "@/lib/links";
import { formatCost, orNotAvailable } from "@/lib/money";

const STRATEGY_NAMES: Record<string, string> = {
  a: "A: deterministic pipeline",
  "a-1.2": "A (v1.2, before the value rule)",
  b: "B: pipeline + one model explanation",
  c: "C: adaptive agent",
};

function Rows({ summary }: { summary: BenchmarkSummary }) {
  return (
    <tbody>
      {Object.entries(summary.strategies).flatMap(([strategy, labels]) =>
        labels.map((label) => {
          const run = summary.runs[label];
          if (!run) return null;
          const m = run.metrics;
          const gained = summary.against_baseline[label]?.gained ?? [];
          return (
            <tr key={label} className="border-t border-slate-100" data-testid={`run-${label}`}>
              <td className="py-2 pr-3">{STRATEGY_NAMES[strategy] ?? strategy}</td>
              <td className="py-2 pr-3 font-mono text-xs">{label}</td>
              <td className="py-2 pr-3 tabular-nums">{run.n}</td>
              <td className="py-2 pr-3 tabular-nums">{run.correct}</td>
              <td className="py-2 pr-3 tabular-nums">{run.safe_miss}</td>
              <td className="py-2 pr-3 tabular-nums">{run.wrong}</td>
              <td className="py-2 pr-3 tabular-nums">{run.exact}</td>
              <td className="py-2 pr-3 font-mono text-xs">{formatCost(m.cost_usd)}</td>
              <td className="py-2 pr-3 tabular-nums">{orNotAvailable(m.duration_s?.median, " s")}</td>
              <td className="py-2 font-mono text-xs">{gained.length ? gained.join(", ") : "—"}</td>
            </tr>
          );
        }),
      )}
    </tbody>
  );
}

export function BenchmarksPage() {
  const q = useBenchmarks();
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Benchmarks: eval4</h1>
        <p className="max-w-3xl text-sm text-slate-600">
          38 unseen cases, scored once against answers written blind. A wrong answer is a wrong number or a false
          confirmation; a safe miss is an honest "not enough evidence" or "not comparable". eval4 is now a seen set: new
          accuracy claims need a fresh evaluation.
        </p>
      </div>
      {q.isPending && <Loading what="the benchmark" />}
      {q.isError &&
        (isApiError(q.error, 404) ? (
          <p className="text-sm text-slate-600">No published benchmark.</p>
        ) : (
          <ErrorNote message={q.error.message} onRetry={() => void q.refetch()} />
        ))}
      {q.data && (
        <>
          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white p-4">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr>
                  <th className="py-2 pr-3 font-medium">Strategy</th>
                  <th className="py-2 pr-3 font-medium">Run</th>
                  <th className="py-2 pr-3 font-medium">Cases</th>
                  <th className="py-2 pr-3 font-medium">Correct</th>
                  <th className="py-2 pr-3 font-medium">Safe miss</th>
                  <th className="py-2 pr-3 font-medium">Wrong</th>
                  <th className="py-2 pr-3 font-medium">Exact values</th>
                  <th className="py-2 pr-3 font-medium">Model cost</th>
                  <th className="py-2 pr-3 font-medium">Median time per case</th>
                  <th className="py-2 font-medium">Gained over A</th>
                </tr>
              </thead>
              <Rows summary={q.data} />
            </table>
          </div>
          <div className="space-y-2 text-sm text-slate-700">
            <p data-testid="criterion">
              Criterion: <Code>{q.data.criterion.verdict}</Code>. The agent (C) answered{" "}
              {q.data.criterion.cases.join(", ") || "no case"} beyond strategy A in every run, with no new wrong answer.
              One case is not a statistical claim.
            </p>
            <p data-testid="adr-threshold">
              ADR-001 threshold for strategy A: {q.data.adr_threshold.triggered ? "triggered" : "not triggered"} (
              {q.data.adr_threshold.insufficient_evidence} of {q.data.adr_threshold.n} cases "not enough evidence";
              false confirmations: {q.data.adr_threshold.false_confirmations.join(", ") || "none"}).
            </p>
            <p>
              Full results and method:{" "}
              <a
                href={RESULTS_URL}
                className="text-sky-700 underline underline-offset-2"
                target="_blank"
                rel="noreferrer"
              >
                benchmarks/eval4/RESULTS.md
              </a>
              .
            </p>
          </div>
        </>
      )}
    </div>
  );
}
