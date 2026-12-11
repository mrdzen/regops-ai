// The agent report as the API returned it. Nothing here computes a status, a number, a delta or a cause label:
// values are the report's decimal strings, formatted as text; filing and model text is rendered as plain text.
import type { CaseInputs, Claim, Evidence, FactSummary, Report } from "@/api/types";
import { PAIR_LABELS, STOP_REASON_LABELS } from "@/lib/labels";
import { formatCost, formatMoney, NOT_AVAILABLE, orNotAvailable } from "@/lib/money";
import { filingUrl } from "@/lib/sec";
import { cn, LINK } from "@/lib/utils";
import { Field } from "./Field";
import { SecLink } from "./SecLink";
import { CauseBadge, Code, Labeled, ResultBadge } from "./StatusBadge";

function Section({ title, children, testId }: { title: string; children: React.ReactNode; testId?: string }) {
  return (
    <section className="space-y-2" data-testid={testId}>
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {children}
    </section>
  );
}

function Accession({ cik, accession }: { cik: string | undefined; accession: string }) {
  if (!cik) return <span className="font-mono text-xs">{accession}</span>;
  return (
    <SecLink href={filingUrl(cik, accession)}>
      <span className="font-mono text-xs">{accession}</span>
    </SecLink>
  );
}

function Fact({ title, fact, inputs }: { title: string; fact: FactSummary | null; inputs: CaseInputs | undefined }) {
  const testId = `fact-${title.toLowerCase()}`;
  if (!fact)
    return (
      <div className="rounded-md border border-dashed border-slate-300 p-3" data-testid={testId}>
        <p className="text-xs text-slate-500">{title}</p>
        <p className="text-lg font-semibold text-slate-400">{NOT_AVAILABLE}</p>
        <p className="text-xs text-slate-500">No filing visible as of the cutoff gives this value.</p>
      </div>
    );
  return (
    <div className="rounded-md border border-slate-200 p-3" data-testid={testId}>
      <p className="text-xs text-slate-500">{title}</p>
      <p className="text-lg font-semibold tabular-nums">{formatMoney(fact.value, inputs?.unit)}</p>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-2 text-xs">
        <Field label="Form">{fact.form}</Field>
        <Field label="Filed">{fact.filed}</Field>
        <Field label="Accession">
          <Accession cik={inputs?.cik} accession={fact.accession} />
        </Field>
        <Field label="Concept" className="font-mono break-all">
          {fact.concept}
        </Field>
      </dl>
    </div>
  );
}

/**
 * The answer in one line for the page header (beside the result badge): the two values and their difference, and the
 * filing the revised value comes from. Every value is the report's own; nothing is computed here.
 */
export function AnswerSummary({ report, inputs }: { report: Report; inputs: CaseInputs | undefined }) {
  const { original, revised, delta } = report.comparison;
  return (
    <div
      className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2"
      data-testid="answer"
    >
      {original || revised ? (
        <p className="text-sm tabular-nums">
          <span className="text-slate-500">Original </span>
          <span className="font-semibold">{formatMoney(original?.value, inputs?.unit)}</span>
          <span className="px-2 text-slate-400">→</span>
          <span className="text-slate-500">revised </span>
          <span className="font-semibold">{formatMoney(revised?.value, inputs?.unit)}</span>
          {delta !== null && (
            <span className="text-slate-500">
              {" "}
              (difference <span className="font-semibold text-slate-900">{formatMoney(delta, inputs?.unit)}</span>)
            </span>
          )}
        </p>
      ) : (
        <p className="text-sm text-slate-500">No value was found.</p>
      )}
      {revised && (
        <p className="text-xs text-slate-600">
          revised in {revised.form} filed {revised.filed} <Accession cik={inputs?.cik} accession={revised.accession} />
        </p>
      )}
    </div>
  );
}

interface Dated {
  date: string;
  what: string;
  accession?: string;
}

/** The filings involved and the cutoff, ordered by their date strings (ISO dates order as text). */
function timeline(report: Report): Dated[] {
  const out: Dated[] = [];
  const { original, revised } = report.comparison;
  if (original)
    out.push({ date: original.filed, what: `Original value (${original.form})`, accession: original.accession });
  if (revised) out.push({ date: revised.filed, what: `Revised value (${revised.form})`, accession: revised.accession });
  const seen = new Set(out.map((d) => d.accession));
  for (const e of report.evidence) {
    if (seen.has(e.accession)) continue;
    seen.add(e.accession);
    out.push({ date: e.filed, what: "Evidence filing", accession: e.accession });
  }
  out.push({ date: report.as_of, what: "Cutoff: filings filed on or before this date" });
  return out.sort((a, b) => a.date.localeCompare(b.date));
}

function ClaimItem({ claim }: { claim: Claim }) {
  return (
    <li className="space-y-1 rounded-md border border-slate-200 p-3 text-sm" data-testid="claim">
      <p>{claim.statement}</p>
      {claim.quote && (
        <blockquote className="border-l-2 border-sky-300 pl-2 text-xs text-slate-700 italic">{claim.quote}</blockquote>
      )}
      {claim.quote_check && (
        <p className="text-xs text-amber-800">
          Quote not found in a cited passage (<Code>{claim.quote_check}</Code>)
          {claim.rejected_quote ? <>: the model's text was “{claim.rejected_quote}”</> : null}
        </p>
      )}
      <p className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
        <CauseBadge label={claim.support} />
        cites {claim.evidence_ids.join(", ")}
      </p>
    </li>
  );
}

function EvidenceItem({ e }: { e: Evidence }) {
  return (
    <li className="space-y-1 rounded-md border border-slate-200 p-3 text-xs" data-testid="evidence">
      <p className="flex flex-wrap items-center gap-2">
        <Code>{e.evidence_id}</Code>
        <span className="text-slate-600">{e.section}</span>
        <span className="text-slate-500">filed {e.filed}</span>
        <SecLink href={e.url}>open on SEC</SecLink>
      </p>
      <p className="font-mono break-all text-slate-500">
        {e.accession} · {e.locator}
      </p>
      <p className="max-h-40 overflow-auto whitespace-pre-wrap text-slate-800">{e.text}</p>
      <details className="text-[10px] text-slate-400">
        <summary className="cursor-pointer">checksum</summary>
        <p className="font-mono break-all">sha256 {e.sha256}</p>
      </details>
    </li>
  );
}

/** A list of texts under an optional title. Empty, it shows `empty`, or nothing when there is none. */
function List({ items, title, empty }: { items: string[]; title?: string; empty?: string }) {
  if (items.length === 0) return empty ? <p className="text-sm text-slate-500">{empty}</p> : null;
  return (
    <>
      {title && <p className="text-xs font-medium text-slate-600">{title}</p>}
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {items.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </>
  );
}

function downloadHref(report: Report): string {
  return `data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(report, null, 1))}`;
}

export function ReportPanel({ report, inputs }: { report: Report; inputs: CaseInputs | undefined }) {
  const confirmed = report.status === "confirmed_correction";
  const c = report.comparison;
  const cause = report.cause;
  const a = report.agent;
  return (
    <div className="space-y-6" data-testid="report">
      <Section title="Result">
        <ResultBadge status={report.status} />
        <p className="text-sm text-slate-600">
          Baseline (strategy A): <Code>{report.baseline_status}</Code>
          {report.status_changed_by ? (
            <>
              {" "}
              · changed by <Code>{report.status_changed_by}</Code> (passages the agent registered)
            </>
          ) : (
            " · unchanged by the agent"
          )}
        </p>
      </Section>

      <Section title="Values" testId="values">
        <div className="grid gap-3 sm:grid-cols-2">
          <Fact title="Original" fact={c.original} inputs={inputs} />
          <Fact title="Revised" fact={c.revised} inputs={inputs} />
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <Field label="Difference (revised − original)" className="font-semibold tabular-nums">
            <span data-testid="delta">{formatMoney(c.delta, inputs?.unit)}</span>
          </Field>
          <Field label="Sources">
            <Labeled label={PAIR_LABELS[c.pair_label]} code={c.pair_label} />
          </Field>
          <Field label="Number comparison (before evidence)">
            <Code>{c.status}</Code> {c.reason}
          </Field>
        </dl>
      </Section>

      <Section title="Filings and cutoff">
        <ol className="space-y-1 text-sm">
          {timeline(report).map((d, i) => (
            <li key={i} className="grid grid-cols-[6.5rem_1fr] gap-2">
              <span className="font-mono text-xs text-slate-600">{d.date}</span>
              <span>
                {d.what}
                {d.accession && (
                  <>
                    {" "}
                    <Accession cik={inputs?.cik} accession={d.accession} />
                  </>
                )}
              </span>
            </li>
          ))}
        </ol>
      </Section>

      <Section title={confirmed ? "Cause" : "What the agent found"} testId="cause">
        {confirmed ? (
          <CauseBadge label={cause.label} />
        ) : (
          <p className="text-sm text-slate-600">
            These are notes on the evidence, not the cause of a confirmed correction.
          </p>
        )}
        {cause.summary && <p className="text-sm">{cause.summary}</p>}
        {cause.claims.length > 0 ? (
          <ul className="space-y-2">
            {cause.claims.map((cl, i) => (
              <ClaimItem key={i} claim={cl} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No claim passed the citation check.</p>
        )}
        {cause.note && <p className="text-xs text-slate-500">Note: {cause.note}</p>}
      </Section>

      <Section title={`Evidence (${report.evidence.length})`}>
        {report.evidence.length ? (
          <ul className="space-y-2">
            {report.evidence.map((e) => (
              <EvidenceItem key={e.evidence_id} e={e} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No passage was used.</p>
        )}
      </Section>

      <Section title="Limits of this answer">
        <List items={report.limitations} empty="No limitation recorded." />
        <List items={cause.missing_evidence} title="Missing evidence (as the model listed it)" />
        <List items={cause.model_limitations} title="Limitations (as the model listed them)" />
        {cause.removed_claims.length > 0 && (
          <div data-testid="removed-claims">
            <p className="text-xs font-medium text-slate-600">Removed claims</p>
            <ul className="space-y-1 text-sm">
              {cause.removed_claims.map((r, i) => (
                <li key={i}>
                  <span className="line-through decoration-slate-400">{r.statement}</span>{" "}
                  <span className="text-xs text-red-700">removed: {r.removed_because}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-sm" data-testid="stop-reason">
          Stop reason:{" "}
          {report.stop_reason ? (
            <Labeled label={STOP_REASON_LABELS[report.stop_reason]} code={report.stop_reason} />
          ) : (
            NOT_AVAILABLE
          )}
        </p>
        {report.stop_detail && <p className="text-xs whitespace-pre-wrap text-slate-600">{report.stop_detail}</p>}
      </Section>

      <Section title="Run">
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <Field label="Model calls">{a.model_calls_made ? "yes" : "none (deterministic path)"}</Field>
          <Field label="Research cycles">{a.cycles}</Field>
          <Field label="Tool calls">{a.tool_calls}</Field>
          <Field label="SEC requests by the agent">{a.sec_requests}</Field>
          <Field label="Tokens in / out">
            {a.input_tokens} / {a.output_tokens}
          </Field>
          <Field label="Model cost">
            {formatCost(a.cost_usd)}
            {!a.prices_known && " (at ceiling prices)"}
          </Field>
          <Field label={report.resumed ? "Last attempt duration" : "Duration"}>
            <span data-testid="duration">{orNotAvailable(report.duration_s, " s")}</span>
          </Field>
          <Field label="Versions" className="font-mono text-xs">
            graph {report.versions.graph} · prompt {report.versions.prompt} · model {report.versions.model}
          </Field>
        </dl>
        <a
          href={downloadHref(report)}
          download={`${report.case_id}-${report.run_id}.json`}
          className={cn("inline-block text-sm", LINK)}
        >
          Download JSON
        </a>
      </Section>
    </div>
  );
}
