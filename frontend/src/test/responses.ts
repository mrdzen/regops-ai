// Recorded fixtures -> API responses, the way seeding and the routes produce them: a recorded run becomes an
// InvestigationOut (`is_replay`, `cancel_requested`; no `inputs` or `report`), a catalog entry becomes a DemoCase
// (`case` -> `inputs`, only the public fields the API returns). Plain functions over parsed JSON, so MSW (through the
// `@fixtures` alias) and Playwright (reading the files with Node) share them.
import type { DemoCase, Investigation, Report, RunEvent } from "../api/types";

export interface ReplayDoc {
  run: { id: string; report: unknown; inputs?: unknown } & Record<string, unknown>;
  events: unknown[];
}

export interface CatalogDoc {
  cases: { title: string; description: string; case: Record<string, unknown>; replay_run_id?: string | null }[];
}

export function runOf(doc: ReplayDoc, patch: Partial<Investigation> = {}): Investigation {
  const { report: _report, inputs: _inputs, ...run } = doc.run;
  return { ...run, is_replay: true, cancel_requested: false, ...patch } as Investigation;
}

export function reportOf(doc: ReplayDoc): Report {
  return doc.run.report as Report;
}

export function eventsOf(doc: ReplayDoc): RunEvent[] {
  return doc.events as RunEvent[];
}

export function catalogOf(doc: CatalogDoc): DemoCase[] {
  return doc.cases.map((c) => ({
    case_id: String(c.case.case_id),
    title: c.title,
    description: c.description,
    inputs: {
      cik: c.case.cik,
      concept_hint: c.case.concept_hint,
      period: c.case.period,
      unit: c.case.unit,
      as_of: c.case.as_of,
    } as DemoCase["inputs"],
    replay_run_id: c.replay_run_id ?? null,
  }));
}

/** The SSE body of a finished run: every step with its seq as id, then `end` with the run. */
export function sseBody(events: RunEvent[], run: Investigation | null, afterSeq = -1): string {
  const frames = events
    .filter((e) => e.seq > afterSeq)
    .map((e) => `id: ${e.seq}\nevent: step\ndata: ${JSON.stringify(e)}\n\n`);
  if (run) frames.push(`event: end\ndata: ${JSON.stringify(run)}\n\n`);
  return frames.join("");
}
