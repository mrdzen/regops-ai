import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { Investigation, RunEvent } from "../api/types";
import { FakeEventSource } from "../test/eventsource";
import { replays } from "../test/fixtures";
import { renderApp } from "../test/render";
import { eventsOf, reportOf, runOf, type ReplayDoc } from "../test/responses";
import { apiError, server } from "../test/server";

beforeEach(() => FakeEventSource.reset());

/** Serve one run whose state the test changes, and count the requests per route. */
function serveRun(initial: Investigation, doc: ReplayDoc) {
  const calls = { run: 0, report: 0, cancel: 0 };
  let current = initial;
  server.use(
    http.get(`*/api/v1/investigations/${initial.id}`, () => {
      calls.run += 1;
      return HttpResponse.json(current);
    }),
    http.get(`*/api/v1/investigations/${initial.id}/report`, () => {
      calls.report += 1;
      return HttpResponse.json(reportOf(doc));
    }),
  );
  return {
    calls,
    set(patch: Partial<Investigation>) {
      current = { ...current, ...patch };
    },
    get current() {
      return current;
    },
  };
}

async function stream(): Promise<FakeEventSource> {
  await waitFor(() => expect(FakeEventSource.all.length).toBeGreaterThan(0));
  const src = FakeEventSource.last();
  act(() => src.open());
  return src;
}

function push(src: FakeEventSource, events: RunEvent[], end?: Investigation) {
  act(() => {
    src.steps(events);
    if (end) src.end(end);
  });
}

const liveOf = (doc: ReplayDoc, patch: Partial<Investigation>) =>
  runOf(doc, { is_replay: false, result_status: null, finished_at: null, ...patch });

describe("RunPage: trace", () => {
  it("shows the eleven E65 steps in order, then the report, and closes the stream at the end", async () => {
    const run = runOf(replays.E65);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    expect(src.url).toBe(`/api/v1/investigations/${run.id}/events`);
    push(src, eventsOf(replays.E65), run);
    const steps = await screen.findAllByTestId("step");
    expect(steps).toHaveLength(11);
    expect(steps.map((s) => s.textContent?.match(/^#(\d+)/)?.[1])).toEqual([
      "1",
      "2",
      "3",
      "4",
      "5",
      "6",
      "7",
      "8",
      "9",
      "10",
      "11",
    ]);
    expect(screen.getByText("Research cycle 2")).toBeInTheDocument();
    expect(within(steps[0]!).getByText("09:43:26")).toHaveAttribute("dateTime", eventsOf(replays.E65)[0]!.created_at);
    // Counters are shown only when they changed: #2 (Route) repeats #1's.
    expect(within(steps[0]!).queryByTestId("counters")).not.toBeNull();
    expect(within(steps[1]!).queryByTestId("counters")).toBeNull();
    // A tool call is one line; its arguments are inside a closed <details>.
    const tool = within(steps[3]!).getAllByTestId("tool")[0]!;
    expect(tool.querySelector("details")?.open).toBe(false);
    expect(tool.querySelector("summary")).toHaveTextContent("search_filing_sections");
    expect(src.closed).toBe(true);
    expect(await screen.findByTestId("report")).toBeInTheDocument();
    expect(screen.getByTestId("replay-badge")).toHaveTextContent("Replay · recorded 2026-12-11 · model gpt-5.4-mini");
  });

  it("says no model call was made on the deterministic path (N01_TRAP)", async () => {
    const run = runOf(replays.N01_TRAP);
    renderApp(`/runs/${run.id}`);
    push(await stream(), eventsOf(replays.N01_TRAP), run);
    expect(await screen.findByText(/No model call was made/)).toBeInTheDocument();
    expect(screen.getAllByTestId("step")).toHaveLength(4);
  });

  it("ignores a repeated step", async () => {
    const run = runOf(replays.N01);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    const evs = eventsOf(replays.N01);
    push(src, evs);
    push(src, evs.slice(0, 2));
    expect(await screen.findAllByTestId("step")).toHaveLength(evs.length);
  });

  it("shows an unknown node and summary shape as plain text", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const odd = { ...eventsOf(replays.N01)[0]!, seq: 7, node: "future_node", summary: { nested: { a: [1, 2] } } };
    push(await stream(), [odd]);
    expect(await screen.findByText("future_node")).toBeInTheDocument();
    expect(screen.getByText('{"a":[1,2]}')).toBeInTheDocument();
  });

  it("shows a tool list with an entry that is not an object as plain text", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const odd = { ...eventsOf(replays.N01)[0]!, seq: 7, node: "act", summary: { tools: [null, "x"] } };
    push(await stream(), [odd]);
    expect(await screen.findByText('[null,"x"]')).toBeInTheDocument();
  });
});

describe("RunPage: live status", () => {
  it("takes the status from the polled run, not from the steps", async () => {
    const run = liveOf(replays.N01, { execution_status: "queued", started_at: null });
    const api = serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    expect(await screen.findByTestId("execution-badge")).toHaveTextContent("Queued");
    push(src, eventsOf(replays.N01).slice(0, 1));
    expect(screen.getByTestId("execution-badge")).toHaveTextContent("Queued");
    api.set({ execution_status: "running" });
    await waitFor(() => expect(screen.getByTestId("execution-badge")).toHaveTextContent("Running"), { timeout: 5000 });
    expect(screen.getByText("running…")).toBeInTheDocument();
    expect(screen.getByTestId("progress")).toHaveTextContent("Last finished step: Baseline (strategy A) · at");
    expect(api.calls.report).toBe(0);
    api.set({ execution_status: "completed", result_status: "no_correction_found" });
    await waitFor(() => expect(screen.getByTestId("execution-badge")).toHaveTextContent("Completed"), {
      timeout: 5000,
    });
    expect(await screen.findByTestId("report")).toBeInTheDocument();
  }, 15000);

  it("cancels a queued run at once: no steps, no report request", async () => {
    const run = liveOf(replays.N01, { execution_status: "queued" });
    const api = serveRun(run, replays.N01);
    server.use(
      http.post(`*/api/v1/investigations/${run.id}/cancel`, () => {
        api.set({ execution_status: "cancelled", finished_at: "2026-12-11T10:00:00Z" });
        return HttpResponse.json(api.current, { status: 202 });
      }),
    );
    renderApp(`/runs/${run.id}`);
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("The run was cancelled; there is no report.")).toBeInTheDocument();
    expect(screen.getByTestId("execution-badge")).toHaveTextContent("Cancelled");
    expect(screen.queryAllByTestId("step")).toHaveLength(0);
    expect(api.calls.report).toBe(0);
  });

  it("shows a running run's cancellation as requested until the end event", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    const api = serveRun(run, replays.N01);
    server.use(
      http.post(`*/api/v1/investigations/${run.id}/cancel`, () => {
        api.set({ cancel_requested: true });
        return HttpResponse.json(api.current, { status: 202 });
      }),
    );
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(await screen.findByRole("button", { name: "Cancellation requested" })).toBeDisabled();
    api.set({ execution_status: "cancelled" });
    push(src, eventsOf(replays.N01).slice(0, 2), { ...api.current, execution_status: "cancelled" });
    expect(await screen.findByText("The run was cancelled; there is no report.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Cancel/ })).toBeNull();
    expect(screen.getAllByTestId("step")).toHaveLength(2);
  });

  it("does not let a poll that was in flight undo a cancel's answer", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    let release: () => void = () => {};
    let polled = 0;
    let stale = false;
    server.use(
      http.get(`*/api/v1/investigations/${run.id}`, async () => {
        polled += 1;
        if (polled === 2) {
          stale = true; // this poll answers only after the cancel, with the run as it was before
          await new Promise<void>((r) => (release = r));
        }
        return HttpResponse.json(run);
      }),
      http.post(`*/api/v1/investigations/${run.id}/cancel`, () =>
        HttpResponse.json({ ...run, cancel_requested: true }, { status: 202 }),
      ),
    );
    renderApp(`/runs/${run.id}`);
    const cancel = await screen.findByRole("button", { name: "Cancel" });
    await waitFor(() => expect(stale).toBe(true), { timeout: 5000 });
    await userEvent.click(cancel);
    expect(await screen.findByRole("button", { name: "Cancellation requested" })).toBeDisabled();
    await act(async () => {
      release();
      await new Promise((r) => setTimeout(r, 100));
    });
    expect(screen.getByRole("button", { name: "Cancellation requested" })).toBeDisabled();
  }, 15000);

  it("reads the run again after a 409 on cancel", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    const api = serveRun(run, replays.N01);
    server.use(
      http.post(`*/api/v1/investigations/${run.id}/cancel`, () => {
        api.set({ execution_status: "completed", result_status: "no_correction_found" });
        return apiError(409, "conflict", "the run is finished");
      }),
    );
    renderApp(`/runs/${run.id}`);
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.getByTestId("execution-badge")).toHaveTextContent("Completed"));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the page and the stream when a background poll of a running run fails", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    push(src, eventsOf(replays.N01).slice(0, 2));
    let failed = 0;
    server.use(
      http.get(`*/api/v1/investigations/${run.id}`, () => {
        failed += 1;
        return new HttpResponse("Bad Gateway", { status: 502 });
      }),
    );
    // One poll and its two retries fail; TanStack Query then marks the query as errored but keeps the run.
    await waitFor(() => expect(failed).toBeGreaterThanOrEqual(3), { timeout: 10000 });
    await act(() => new Promise((r) => setTimeout(r, 50)));
    expect(screen.getAllByTestId("step")).toHaveLength(2);
    expect(screen.getByTestId("execution-badge")).toHaveTextContent("Running");
    expect(src.closed).toBe(false);
    expect(FakeEventSource.all.filter((s) => !s.closed)).toEqual([src]);
  }, 15000);

  it("moves from one run to another on the same page: the old stream closes and its steps go", async () => {
    const a = liveOf(replays.N01, { execution_status: "running" });
    serveRun(a, replays.N01);
    const b = runOf(replays.E65);
    const { navigate } = renderApp(`/runs/${a.id}`);
    const srcA = await stream();
    push(srcA, eventsOf(replays.N01).slice(0, 2));
    expect(await screen.findAllByTestId("step")).toHaveLength(2);
    await act(() => navigate(`/runs/${b.id}`));
    await waitFor(() => expect(FakeEventSource.last().url).toBe(`/api/v1/investigations/${b.id}/events`));
    expect(srcA.closed).toBe(true);
    expect(screen.queryAllByTestId("step")).toHaveLength(0);
    const srcB = await stream();
    push(srcB, eventsOf(replays.E65).slice(0, 3));
    expect(await screen.findAllByTestId("step")).toHaveLength(3);
    expect(FakeEventSource.all.filter((s) => !s.closed)).toEqual([srcB]);
  });

  it("never takes the cached list of runs for a run whose id is 'mine'", async () => {
    server.use(http.get("*/api/v1/investigations", () => HttpResponse.json({ items: [runOf(replays.E65)] })));
    const { navigate } = renderApp("/");
    expect(await screen.findByText("Correction confirmed")).toBeInTheDocument();
    await act(() => navigate("/runs/mine"));
    expect(await screen.findByTestId("not-found")).toBeInTheDocument();
    expect(FakeEventSource.all).toHaveLength(0);
  });

  it("closes the stream when the visitor leaves the page", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    expect(src.closed).toBe(false);
    await userEvent.click(screen.getByRole("link", { name: "Benchmarks" }));
    await waitFor(() => expect(src.closed).toBe(true));
  });

  it("keeps the steps when the stream drops, and says updates are unavailable when it closes for good", async () => {
    const run = liveOf(replays.N01, { execution_status: "running" });
    const api = serveRun(run, replays.N01);
    renderApp(`/runs/${run.id}`);
    const src = await stream();
    push(src, eventsOf(replays.N01).slice(0, 2));
    act(() => src.fail(false));
    expect(screen.getByTestId("connection")).toHaveTextContent("reconnecting");
    const before = api.calls.run;
    act(() => src.fail(true));
    expect(screen.getByTestId("connection")).toHaveTextContent("updates unavailable");
    expect(screen.getAllByTestId("step")).toHaveLength(2);
    await waitFor(() => expect(api.calls.run).toBeGreaterThan(before));
    await userEvent.click(within(screen.getByTestId("connection")).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(FakeEventSource.all).toHaveLength(2));
    expect(screen.getAllByTestId("step")).toHaveLength(2);
  });
});

describe("RunPage: failures", () => {
  it("shows a technical failure without a result and requests no report", async () => {
    // Even with a result status present, a failed run shows no result: a failure is never a finding.
    const run = liveOf(replays.P02, { execution_status: "failed", result_status: "no_correction_found" });
    const api = serveRun(run, replays.P02);
    renderApp(`/runs/${run.id}`);
    expect(await screen.findByText(/Run failed \(technical\)\. This is not a finding/)).toBeInTheDocument();
    expect(screen.queryByTestId("result-badge")).toBeNull();
    expect(api.calls.report).toBe(0);
  });

  it("shows not-found for an unknown id and opens no stream", async () => {
    renderApp("/runs/00000000-0000-4000-8000-000000000000");
    expect(await screen.findByTestId("not-found")).toBeInTheDocument();
    expect(FakeEventSource.all).toHaveLength(0);
  });
});
