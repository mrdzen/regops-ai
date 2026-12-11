// One row per received step: the node, its allowlisted summary, the counters after it and the time, grouped by
// research cycle. The summary's shape depends on the node; a shape this UI does not know is shown as key and value.
import type { RunEvent } from "@/api/types";
import { isNode, nodeLabel } from "@/lib/labels";
import { formatCost } from "@/lib/money";

const CYCLE_NODES = new Set(["plan", "act", "verify"]);

function text(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string") return v;
  if (Array.isArray(v) && v.every((x) => typeof x === "string")) return v.length ? v.join(", ") : "none";
  return JSON.stringify(v);
}

interface ToolEntry {
  tool?: unknown;
  args?: unknown;
  ok?: unknown;
  error?: unknown;
}

/** The summary comes from the API with a shape this UI does not own: render the tool list only when every entry is
 * an object, otherwise fall back to the generic text. */
function isToolList(v: unknown): v is ToolEntry[] {
  return Array.isArray(v) && v.every((t) => typeof t === "object" && t !== null && !Array.isArray(t));
}

/** One line per tool call; its arguments (often long JSON) open on demand. */
function Tools({ tools }: { tools: ToolEntry[] }) {
  return (
    <ul className="space-y-1">
      {tools.map((t, i) => (
        <li key={i} className="font-mono text-xs" data-testid="tool">
          <details>
            <summary className="cursor-pointer">
              <span className={t.ok === false ? "text-red-700" : "text-slate-800"}>{text(t.tool)}</span>
              {t.ok === false && <span className="text-red-700"> — {text(t.error)}</span>}
            </summary>
            <p className="mt-0.5 pl-3 break-all text-slate-500">{text(t.args)}</p>
          </details>
        </li>
      ))}
    </ul>
  );
}

export function Summary({ node, summary }: { node: string; summary: Record<string, unknown> }) {
  const entries = Object.entries(summary);
  if (entries.length === 0) return <span className="text-slate-500">—</span>;
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5 text-xs">
      {entries.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-slate-500">{k.replaceAll("_", " ")}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">
            {node === "act" && k === "tools" && isToolList(v) ? <Tools tools={v} /> : text(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** "2026-12-11T09:43:26.329183+00:00" -> "09:43:26"; the full timestamp stays in the tooltip. */
export function clockTime(ts: string): string {
  return /T(\d{2}:\d{2}:\d{2})/.exec(ts)?.[1] ?? ts;
}

function sameCounters(a: RunEvent["counters"], b: RunEvent["counters"]): boolean {
  return (
    a.cycles === b.cycles &&
    a.tool_calls === b.tool_calls &&
    a.sec_requests === b.sec_requests &&
    a.input_tokens === b.input_tokens &&
    a.output_tokens === b.output_tokens &&
    a.cost_usd === b.cost_usd
  );
}

function groupOf(s: RunEvent, seenCycle: boolean): string {
  if (CYCLE_NODES.has(s.node)) return `Research cycle ${s.counters.cycles}`;
  return seenCycle ? "Report" : "Baseline and routing";
}

export function StepList({ steps, deterministic }: { steps: RunEvent[]; deterministic: boolean }) {
  if (steps.length === 0) return <p className="text-sm text-slate-500">No steps received yet.</p>;
  const groups: { title: string; steps: RunEvent[] }[] = [];
  let seenCycle = false;
  for (const s of steps) {
    if (CYCLE_NODES.has(s.node)) seenCycle = true;
    const title = groupOf(s, seenCycle);
    const g = groups.at(-1);
    if (g && g.title === title) g.steps.push(s);
    else groups.push({ title, steps: [s] });
  }
  return (
    <div className="space-y-4" data-testid="step-list">
      {deterministic && (
        <p className="rounded-md bg-slate-100 px-3 py-2 text-sm text-slate-700">
          No model call was made: the baseline result cannot be changed by new passages, so the run took the
          deterministic path.
        </p>
      )}
      {groups.map((g) => (
        <section key={`${g.title}-${g.steps[0]?.seq}`}>
          <h3 className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">{g.title}</h3>
          <ol className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
            {g.steps.map((s) => {
              const before = steps[steps.indexOf(s) - 1];
              const changed = !before || !sameCounters(before.counters, s.counters);
              return (
                <li
                  key={s.seq}
                  className="grid grid-cols-[2.5rem_1fr] gap-x-2 gap-y-1 p-2 text-sm sm:grid-cols-[2.5rem_9rem_1fr]"
                  data-testid="step"
                >
                  <span className="font-mono text-xs text-slate-400">#{s.seq}</span>
                  <span className={isNode(s.node) ? "font-medium" : "font-mono text-xs"}>
                    {nodeLabel(s.node)}{" "}
                    <time
                      className="text-[11px] font-normal text-slate-400"
                      dateTime={s.created_at}
                      title={s.created_at}
                    >
                      {clockTime(s.created_at)}
                    </time>
                  </span>
                  <div className="col-span-2 min-w-0 space-y-1 sm:col-span-1">
                    <Summary node={s.node} summary={s.summary} />
                    {changed && (
                      <p className="text-[11px] text-slate-400" data-testid="counters">
                        cycles {s.counters.cycles} · tools {s.counters.tool_calls} · SEC {s.counters.sec_requests} ·
                        tokens {s.counters.input_tokens}/{s.counters.output_tokens} · {formatCost(s.counters.cost_usd)}
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </div>
  );
}
