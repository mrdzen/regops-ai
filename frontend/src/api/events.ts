// Live progress of a run over SSE (GET /api/v1/investigations/{id}/events): `step` events with `seq` as the SSE id,
// then one `end` event carrying the finished run. Reconnecting and Last-Event-ID are the browser's own behaviour.
// The EventSource is created through a seam (EventSourceContext) so tests can drive a fake one.
import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { keys, putRun } from "./queries";
import type { Investigation, RunEvent } from "./types";

export interface EventSourceLike {
  readonly readyState: number;
  onopen: ((ev: Event) => unknown) | null;
  onerror: ((ev: Event) => unknown) | null;
  addEventListener(type: "step" | "end", listener: (ev: MessageEvent<string>) => void): void;
  close(): void;
}

type EventSourceFactory = (url: string) => EventSourceLike;

export const EventSourceContext = createContext<EventSourceFactory>((url) => new EventSource(url));

/** connecting -> live; reconnecting while the browser retries; closed after `end`; unavailable when the source
 * closed for good (for example a 404 on the stream). */
export type Connection = "connecting" | "live" | "reconnecting" | "closed" | "unavailable";

const CLOSED = 2;

function eventsUrl(id: string): string {
  return `/api/v1/investigations/${encodeURIComponent(id)}/events`;
}

/** Insert a step in `seq` order; a repeated `seq` (a resent event) changes nothing. */
export function addStep(steps: RunEvent[], step: RunEvent): RunEvent[] {
  if (steps.some((s) => s.seq === step.seq)) return steps;
  return [...steps, step].sort((a, b) => a.seq - b.seq);
}

interface State {
  id: string | undefined;
  attempt: number;
  steps: RunEvent[];
  connection: Connection;
}

/**
 * The steps of run `id`, opened only when `enabled` (after the run was read, so an unknown id never opens a stream).
 * On `end` the final run goes into the query cache and the source is closed, so the browser does not reconnect to a
 * finished stream. Leaving the page or moving to another run closes the source.
 */
export function useRunEvents(id: string | undefined, enabled: boolean) {
  const open = useContext(EventSourceContext);
  const qc = useQueryClient();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>({ id, attempt, steps: [], connection: "connecting" });

  // A new run starts from an empty list; a retry of the same run keeps the steps already received.
  let current = state;
  if (state.id !== id || state.attempt !== attempt) {
    current = { id, attempt, steps: state.id === id ? state.steps : [], connection: "connecting" };
    setState(current);
  }

  useEffect(() => {
    if (!enabled || !id) return;
    // Changes only this run's and this attempt's state: a late event of a closed source changes nothing.
    const update = (change: (s: State) => Partial<State>) =>
      setState((s) => (s.id === id && s.attempt === attempt ? { ...s, ...change(s) } : s));
    const set = (patch: Partial<State>) => update(() => patch);
    const src = open(eventsUrl(id));
    src.onopen = () => set({ connection: "live" });
    src.onerror = () => {
      if (src.readyState === CLOSED) {
        set({ connection: "unavailable" });
        void qc.invalidateQueries({ queryKey: keys.run(id), exact: true });
      } else {
        set({ connection: "reconnecting" });
      }
    };
    src.addEventListener("step", (ev) => {
      const step = JSON.parse(ev.data) as RunEvent;
      update((s) => ({ steps: addStep(s.steps, step) }));
    });
    src.addEventListener("end", (ev) => {
      const run = JSON.parse(ev.data) as Investigation;
      putRun(qc, run);
      src.close();
      set({ connection: "closed" });
    });
    return () => src.close();
  }, [open, qc, id, enabled, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { steps: current.steps, connection: enabled ? current.connection : "connecting", retry };
}
