// Timestamps as the API sends them (ISO 8601, UTC), shortened as text; nothing is converted to the local time zone.

/** "2026-12-11T09:43:13.177135+00:00" -> "2026-12-11 09:43 UTC". */
export function shortTime(ts: string): string {
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/.exec(ts);
  return m ? `${m[1]} ${m[2]} UTC` : ts;
}

/** "2026-12-11T09:43:26.329183+00:00" -> "09:43:26". */
export function clockTime(ts: string): string {
  return /T(\d{2}:\d{2}:\d{2})/.exec(ts)?.[1] ?? ts;
}

/** "2026-12-11T09:43:26+00:00" -> "2026-12-11"; null -> "unknown date". */
export function day(ts: string | null): string {
  return ts ? ts.slice(0, 10) : "unknown date";
}
