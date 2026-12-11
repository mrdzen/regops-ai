import { useCases, useMyRuns } from "@/api/queries";
import { CaseCard } from "@/components/CaseCard";
import { RunTable } from "@/components/RunTable";
import { ErrorNote, Loading } from "@/components/States";

export function HomePage() {
  const cases = useCases();
  const mine = useMyRuns();
  return (
    <div className="space-y-8">
      <section className="space-y-3">
        <div>
          <h1 className="text-xl font-semibold">Cases</h1>
          <p className="max-w-3xl text-sm text-slate-600">
            Each case asks whether a company corrected one reported number for one period, using only the SEC filings
            filed by a cutoff date. Open the recorded run to see how the answer was reached, or start a live run.
          </p>
          <p className="max-w-3xl text-xs text-slate-500">
            A replay is free and instant. A live run calls SEC EDGAR and a language model; it is rate-limited and takes
            a few minutes.
          </p>
        </div>
        {cases.isPending && <Loading what="the cases" />}
        {cases.isError && <ErrorNote message={cases.error.message} onRetry={() => void cases.refetch()} />}
        {cases.data && (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {cases.data.map((c) => (
              <CaseCard key={c.case_id} item={c} />
            ))}
          </div>
        )}
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Your runs</h2>
        {mine.isPending && <Loading what="your runs" />}
        {mine.isError && <ErrorNote message={mine.error.message} onRetry={() => void mine.refetch()} />}
        {mine.data && <RunTable runs={mine.data} cases={cases.data} />}
      </section>
    </div>
  );
}
