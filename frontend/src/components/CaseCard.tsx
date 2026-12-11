// One catalog case: its public inputs, "Open replay" and "Run live".
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { isApiError } from "@/api/client";
import { useStartRun } from "@/api/queries";
import type { CaseInputs, DemoCase } from "@/api/types";
import { companyUrl } from "@/lib/sec";
import { SecLink } from "./SecLink";
import { Code } from "./StatusBadge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";

export function formatPeriod(period: CaseInputs["period"]): string {
  const p = period as { kind?: string; start?: string | null; end?: string | null };
  if (p.kind === "instant" || !p.start) return `as of ${p.end ?? "?"}`;
  return `${p.start} to ${p.end ?? "?"}`;
}

export function CaseInputsList({ inputs }: { inputs: CaseInputs }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
      <dt className="text-slate-500">Company (CIK)</dt>
      <dd>
        <SecLink href={companyUrl(inputs.cik)}>{inputs.cik}</SecLink>
      </dd>
      <dt className="text-slate-500">Metric</dt>
      <dd>{inputs.concept_hint}</dd>
      <dt className="text-slate-500">Period</dt>
      <dd>{formatPeriod(inputs.period)}</dd>
      <dt className="text-slate-500">Known as of</dt>
      <dd>
        {inputs.as_of} <span className="text-xs text-slate-500">(filings filed on or before)</span>
      </dd>
    </dl>
  );
}

interface StartState {
  key: string | null; // the Idempotency-Key of the current start attempt
  error: string | null;
  networkFailed: boolean;
}

export function CaseCard({ item }: { item: DemoCase }) {
  const navigate = useNavigate();
  const start = useStartRun();
  const [state, setState] = useState<StartState>({ key: null, error: null, networkFailed: false });

  function runLive() {
    if (start.isPending) return;
    // A new key only after an answer arrived; after a network failure the same key is sent again, so a run the
    // server did create is returned instead of a second one.
    const key = state.networkFailed && state.key ? state.key : crypto.randomUUID();
    setState({ key, error: null, networkFailed: false });
    start.mutate(
      { caseId: item.case_id, key },
      {
        onSuccess: (run) => navigate(`/runs/${run.id}`),
        onError: (e) => {
          if (isApiError(e)) setState({ key: null, error: e.message, networkFailed: false });
          else setState({ key, error: "The request did not reach the server.", networkFailed: true });
        },
      },
    );
  }

  return (
    <Card data-testid={`case-${item.case_id}`} className="flex flex-col">
      <CardHeader>
        <div className="flex items-start justify-between gap-2">
          <CardTitle>{item.title}</CardTitle>
          <Code>{item.case_id}</Code>
        </div>
        <p className="text-sm text-slate-600">{item.description}</p>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-3">
        <CaseInputsList inputs={item.inputs} />
        <div className="mt-auto flex flex-wrap items-center gap-2 pt-2">
          {item.replay_run_id && (
            <Button asChild variant="outline" size="sm">
              <Link to={`/runs/${item.replay_run_id}`}>Open replay</Link>
            </Button>
          )}
          <Button size="sm" onClick={runLive} disabled={start.isPending}>
            {state.networkFailed ? "Try again" : start.isPending ? "Starting…" : "Run live"}
          </Button>
        </div>
        <p className="text-xs text-slate-500">
          A live run calls SEC EDGAR and a language model; it is rate-limited and takes a few minutes.
        </p>
        {state.error && (
          <p role="alert" className="text-sm text-red-700">
            {state.error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
