// A case's public inputs: the company, the metric, the period and the cutoff.
import type { CaseInputs } from "@/api/types";
import { companyUrl } from "@/lib/sec";
import { Field } from "./Field";
import { SecLink } from "./SecLink";

function formatPeriod(period: CaseInputs["period"]): string {
  const p = period as { kind?: string; start?: string | null; end?: string | null };
  if (p.kind === "instant" || !p.start) return `as of ${p.end ?? "?"}`;
  return `${p.start} to ${p.end ?? "?"}`;
}

export function CaseInputsList({ inputs }: { inputs: CaseInputs }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
      <Field label="Company (CIK)">
        <SecLink href={companyUrl(inputs.cik)}>{inputs.cik}</SecLink>
      </Field>
      <Field label="Metric">{inputs.concept_hint}</Field>
      <Field label="Period">{formatPeriod(inputs.period)}</Field>
      <Field label="Known as of">
        {inputs.as_of} <span className="text-xs text-slate-500">(filings filed on or before)</span>
      </Field>
    </dl>
  );
}
