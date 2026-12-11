// MSW: the API answered from the recorded fixtures. Tests override single routes with `server.use(...)`.
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import type { Investigation } from "../api/types";
import { catalog, replays, summary } from "./fixtures";
import { reportOf, runOf } from "./responses";

const byId = new Map(Object.values(replays).map((d) => [d.run.id, d]));

export function notFound() {
  return HttpResponse.json({ error: { code: "not_found", message: "no investigation" } }, { status: 404 });
}

export function apiError(status: number, code: string, message: string) {
  return HttpResponse.json({ error: { code, message } }, { status });
}

export const handlers = [
  http.get("*/api/v1/demo-cases", () => HttpResponse.json({ items: catalog })),
  http.get("*/api/v1/investigations", () => HttpResponse.json({ items: [] as Investigation[] })),
  http.get("*/api/v1/investigations/:id", ({ params }) => {
    const doc = byId.get(String(params.id));
    return doc ? HttpResponse.json(runOf(doc)) : notFound();
  }),
  http.get("*/api/v1/investigations/:id/report", ({ params }) => {
    const doc = byId.get(String(params.id));
    return doc ? HttpResponse.json(reportOf(doc)) : notFound();
  }),
  http.get("*/api/v1/benchmarks", () => HttpResponse.json(summary)),
];

export const server = setupServer(...handlers);
