// Money and counts as the API sends them: decimal strings. Formatting works on the string only; the value never
// passes through Number, parseFloat or arithmetic, so nothing is rounded (AGENTS.md Always 3).

export const NOT_AVAILABLE = "not available";

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;

function group(digits: string): string {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/**
 * "1699000" -> "1,699,000"; "-909332.5" -> "-909,332.5"; null -> "not available". A string that is not a plain decimal
 * is shown as it is, never as NaN.
 */
export function formatDecimal(value: string | null | undefined): string {
  if (value === null || value === undefined) return NOT_AVAILABLE;
  const m = DECIMAL.exec(value);
  if (!m) return value;
  const [, sign, int = "", frac] = m;
  return `${sign}${group(int)}${frac === undefined ? "" : `.${frac}`}`;
}

/** A fact's value with its unit from the case inputs: "264,000 USD". */
export function formatMoney(value: string | null | undefined, unit: string | undefined): string {
  const v = formatDecimal(value);
  return v === NOT_AVAILABLE || !unit ? v : `${v} ${unit}`;
}

/** A run's model cost in USD, all digits kept: "$0.011". */
export function formatCost(value: string | null | undefined): string {
  const v = formatDecimal(value);
  if (v === NOT_AVAILABLE || !DECIMAL.test(value ?? "")) return v;
  return v.startsWith("-") ? `-$${v.slice(1)}` : `$${v}`;
}

/** A count or a duration that may be missing: null is "not available", never 0. */
export function orNotAvailable(value: number | string | null | undefined, suffix = ""): string {
  return value === null || value === undefined ? NOT_AVAILABLE : `${value}${suffix}`;
}
