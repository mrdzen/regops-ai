// The events route for the Playwright tests (SPEC-006 Phase 4.1): page.route intercepts an EventSource but its
// reconnect does not carry Last-Event-ID there, so the stream is served by this small server instead. `vite preview`
// proxies /api to it (E2E_SSE_STUB); every JSON route is fulfilled by page.route before it reaches the network.
//
// GET  /api/v1/investigations/<id>/events   the recorded replay's steps after Last-Event-ID, then `end`
// POST /__control {"dropAfter": n}          the next stream sends n steps and closes without `end`
// GET  /__seen                              the Last-Event-ID header of every stream request ("" when absent)
// POST /__reset                             forget the above
import { readdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";

const PORT = Number(process.env.SSE_STUB_PORT ?? 4175);
const runsDir = path.resolve(import.meta.dirname, "../../datasets/demo/runs");
const docs = new Map(
  readdirSync(runsDir)
    .filter((f) => f.endsWith(".json"))
    .map((f) => JSON.parse(readFileSync(path.join(runsDir, f), "utf-8")))
    .map((d) => [d.run.id, d]),
);

let dropAfter = null;
let seen = [];

function runOut(doc) {
  const { report: _r, inputs: _i, ...run } = doc.run;
  return { ...run, is_replay: true, cancel_requested: false };
}

createServer((req, res) => {
  const url = new URL(req.url ?? "/", "http://stub");
  if (req.method === "POST" && url.pathname === "/__reset") {
    dropAfter = null;
    seen = [];
    return res.writeHead(204).end();
  }
  if (req.method === "POST" && url.pathname === "/__control") {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      dropAfter = JSON.parse(body).dropAfter ?? null;
      res.writeHead(204).end();
    });
    return;
  }
  if (url.pathname === "/__seen") {
    return res.writeHead(200, { "content-type": "application/json" }).end(JSON.stringify(seen));
  }
  const m = /^\/api\/v1\/investigations\/([^/]+)\/events$/.exec(url.pathname);
  const doc = m && docs.get(m[1]);
  if (!doc) {
    return res
      .writeHead(404, { "content-type": "application/json" })
      .end(JSON.stringify({ error: { code: "not_found", message: "no investigation" } }));
  }
  const last = req.headers["last-event-id"];
  seen.push(typeof last === "string" ? last : "");
  const after = typeof last === "string" && last !== "" ? Number(last) : -1;
  res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache", connection: "keep-alive" });
  res.write("retry: 200\n\n");
  const events = doc.events.filter((e) => e.seq > after);
  const limit = dropAfter;
  dropAfter = null;
  for (const [i, e] of events.entries()) {
    if (limit !== null && i >= limit) {
      // Closed without `end`, as the API closes a stream at SSE_MAX_DURATION_S: the browser reconnects with
      // Last-Event-ID.
      res.end();
      return;
    }
    res.write(`id: ${e.seq}\nevent: step\ndata: ${JSON.stringify(e)}\n\n`);
  }
  res.end(`event: end\ndata: ${JSON.stringify(runOut(doc))}\n\n`);
}).listen(PORT, "127.0.0.1", () => console.log(`sse stub on ${PORT}`));
