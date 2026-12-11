// One catalog case: its public inputs, "Open replay" and "Run live".
import { useRef, useState } from "react";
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
  // Set synchronously on click: `start.isPending` only changes on the next render, so two clicks handled before it
  // would both pass a check on it.
  const inFlight = useRef(false);

  function runLive() {
    if (inFlight.current) return;
    inFlight.current = true;
    // A new key only after the API itself answered. After a network failure, or an answer without the API's error
    // body (a 502 or 504 from the web server in front), the same key is sent again, so a run the API did create is
    // returned instead of a second one being started.
    const key = state.networkFailed && state.key ? state.key : crypto.randomUUID();
    setState({ key, error: null, networkFailed: false });
    start.mutate(
      { caseId: item.case_id, key },
      {
        onSuccess: (run) => navigate(`/runs/${run.id}`),
        onError: (e) => {
          if (isApiError(e) && e.fromApi) setState({ key: null, error: e.message, networkFailed: false });
          else if (isApiError(e))
            setState({ key, error: `${e.message}; the run may have started.`, networkFailed: true });
          else setState({ key, error: "The request did not reach the server.", networkFailed: true });
        },
        onSettled: () => {
          inFlight.current = false;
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
