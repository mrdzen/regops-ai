// page.route answers for every JSON route of the API, from the recorded fixtures read with Node (Vite's alias does
// not apply to the Playwright runner). The events route is left to the SSE stub.
import { readFileSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import { catalogOf, reportOf, runOf, type CatalogDoc, type ReplayDoc } from "../src/test/responses";

const repo = path.resolve(import.meta.dirname, "../..");
const read = <T>(rel: string): T => JSON.parse(readFileSync(path.join(repo, rel), "utf-8")) as T;

export const NAMES = ["E65", "N01", "N01_TRAP", "P01_FILED", "P01_PRE", "P02"] as const;
export const replays = Object.fromEntries(
  NAMES.map((n) => [n, read<ReplayDoc>(`datasets/demo/runs/${n}.json`)]),
) as Record<(typeof NAMES)[number], ReplayDoc>;
const catalog = catalogOf(read<CatalogDoc>("datasets/demo/catalog.json"));
const summary = read<unknown>("benchmarks/eval4/summary.json");
const byId = new Map(Object.values(replays).map((d) => [d.run.id, d]));

const notFound = { status: 404, json: { error: { code: "not_found", message: "no investigation" } } };

export async function mockApi(page: Page): Promise<void> {
  await page.route(/\/api\/v1\/(?!investigations\/[^/]+\/events$).*/, async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === "/api/v1/demo-cases") return route.fulfill({ json: { items: catalog } });
    if (p === "/api/v1/benchmarks") return route.fulfill({ json: summary });
    if (p === "/api/v1/investigations") return route.fulfill({ json: { items: [] } });
    const report = /^\/api\/v1\/investigations\/([^/]+)\/report$/.exec(p);
    if (report) {
      const doc = byId.get(report[1]!);
      return doc ? route.fulfill({ json: reportOf(doc) }) : route.fulfill(notFound);
    }
    const run = /^\/api\/v1\/investigations\/([^/]+)$/.exec(p);
    if (run) {
      const doc = byId.get(run[1]!);
      return doc ? route.fulfill({ json: runOf(doc) }) : route.fulfill(notFound);
    }
    return route.fulfill({ status: 500, json: { error: { code: "internal_error", message: `unmocked ${p}` } } });
  });
}
