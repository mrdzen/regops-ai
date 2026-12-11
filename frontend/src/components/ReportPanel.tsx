// The agent report as the API returned it. Nothing here computes a status, a number, a delta or a cause label:
// values are the report's decimal strings, formatted as text; filing and model text is rendered as plain text.
import type { CaseInputs, Claim, Evidence, FactSummary, Report } from "@/api/types";
import { PAIR_LABELS, STOP_REASON_LABELS, SUPPORT_LABELS } from "@/lib/labels";
import { formatCost, formatMoney, NOT_AVAILABLE, orNotAvailable } from "@/lib/money";
import { filingUrl } from "@/lib/sec";
import { SecLink } from "./SecLink";
import { CauseBadge, Code, ResultBadge } from "./StatusBadge";
import { Badge } from "./ui/badge";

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
        <dt className="text-slate-500">Form</dt>
        <dd>{fact.form}</dd>
        <dt className="text-slate-500">Filed</dt>
        <dd>{fact.filed}</dd>
        <dt className="text-slate-500">Accession</dt>
        <dd>
          <Accession cik={inputs?.cik} accession={fact.accession} />
        </dd>
        <dt className="text-slate-500">Concept</dt>
        <dd className="font-mono break-all">{fact.concept}</dd>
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
  return out.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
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
        <Badge tone={claim.support === "quoted" ? "info" : "neutral"}>{SUPPORT_LABELS[claim.support]}</Badge>
        <Code>{claim.support}</Code>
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

function List({ items, empty }: { items: string[]; empty: string }) {
  if (items.length === 0) return <p className="text-sm text-slate-500">{empty}</p>;
  return (
    <ul className="list-disc space-y-1 pl-5 text-sm">
      {items.map((x, i) => (
        <li key={i}>{x}</li>
      ))}
    </ul>
  );
}

export function downloadHref(report: Report): string {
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
          <dt className="text-slate-500">Difference (revised − original)</dt>
          <dd className="font-semibold tabular-nums" data-testid="delta">
            {formatMoney(c.delta, inputs?.unit)}
          </dd>
          <dt className="text-slate-500">Sources</dt>
          <dd>
            {PAIR_LABELS[c.pair_label]} <Code>{c.pair_label}</Code>
          </dd>
          <dt className="text-slate-500">Number comparison (before evidence)</dt>
          <dd>
            <Code>{c.status}</Code> {c.reason}
          </dd>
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
        {cause.missing_evidence.length > 0 && (
          <>
            <p className="text-xs font-medium text-slate-600">Missing evidence (as the model listed it)</p>
            <List items={cause.missing_evidence} empty="" />
          </>
        )}
        {cause.model_limitations.length > 0 && (
          <>
            <p className="text-xs font-medium text-slate-600">Limitations (as the model listed them)</p>
            <List items={cause.model_limitations} empty="" />
          </>
        )}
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
            <>
              {STOP_REASON_LABELS[report.stop_reason]} <Code>{report.stop_reason}</Code>
            </>
          ) : (
            NOT_AVAILABLE
          )}
        </p>
        {report.stop_detail && <p className="text-xs whitespace-pre-wrap text-slate-600">{report.stop_detail}</p>}
      </Section>

      <Section title="Run">
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          <dt className="text-slate-500">Model calls</dt>
          <dd>{a.model_calls_made ? "yes" : "none (deterministic path)"}</dd>
          <dt className="text-slate-500">Research cycles</dt>
          <dd>{a.cycles}</dd>
          <dt className="text-slate-500">Tool calls</dt>
          <dd>{a.tool_calls}</dd>
          <dt className="text-slate-500">SEC requests by the agent</dt>
          <dd>{a.sec_requests}</dd>
          <dt className="text-slate-500">Tokens in / out</dt>
          <dd>
            {a.input_tokens} / {a.output_tokens}
          </dd>
          <dt className="text-slate-500">Model cost</dt>
          <dd>
            {formatCost(a.cost_usd)}
            {!a.prices_known && " (at ceiling prices)"}
          </dd>
          <dt className="text-slate-500">{report.resumed ? "Last attempt duration" : "Duration"}</dt>
          <dd data-testid="duration">{orNotAvailable(report.duration_s, " s")}</dd>
          <dt className="text-slate-500">Versions</dt>
          <dd className="font-mono text-xs">
            graph {report.versions.graph} · prompt {report.versions.prompt} · model {report.versions.model}
          </dd>
        </dl>
        <a
          href={downloadHref(report)}
          download={`${report.case_id}-${report.run_id}.json`}
          className="inline-block text-sm text-sky-700 underline underline-offset-2"
        >
          Download JSON
        </a>
      </Section>
    </div>
  );
}
