// One catalog case: its public inputs, "Open replay" and "Run live".
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { isApiError } from "@/api/client";
import { useStartRun } from "@/api/queries";
import type { DemoCase } from "@/api/types";
import { CaseInputsList } from "./CaseInputsList";
import { Code } from "./StatusBadge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";

interface StartState {
  // The Idempotency-Key to send again: set only when the last attempt may have reached the API without its answer
  // reaching us (a network failure, or a 502 or 504 from the web server in front).
  retryKey: string | null;
  error: string | null;
}

export function CaseCard({ item }: { item: DemoCase }) {
  const navigate = useNavigate();
  const start = useStartRun();
  const [state, setState] = useState<StartState>({ retryKey: null, error: null });
  // Set synchronously on click: `start.isPending` only changes on the next render, so two clicks handled before it
  // would both pass a check on it.
  const inFlight = useRef(false);

  function runLive() {
    if (inFlight.current) return;
    inFlight.current = true;
    // Reusing the key returns a run the API did create instead of starting a second one.
    const key = state.retryKey ?? crypto.randomUUID();
    setState({ retryKey: null, error: null });
    start.mutate(
      { caseId: item.case_id, key },
      {
        onSuccess: (run) => navigate(`/runs/${run.id}`),
        onError: (e) => {
          if (isApiError(e) && e.fromApi) setState({ retryKey: null, error: e.message });
          else if (isApiError(e)) setState({ retryKey: key, error: `${e.message}; the run may have started.` });
          else setState({ retryKey: key, error: "The request did not reach the server." });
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
            <Button asChild size="sm">
              <Link to={`/runs/${item.replay_run_id}`}>Open replay</Link>
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={runLive} disabled={start.isPending}>
            {state.retryKey ? "Try again" : start.isPending ? "Starting…" : "Run live"}
          </Button>
        </div>
        {state.error && (
          <p role="alert" className="text-sm text-red-700">
            {state.error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
