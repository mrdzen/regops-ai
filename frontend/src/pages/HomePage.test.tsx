import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { replays } from "../test/fixtures";
import { renderApp } from "../test/render";
import { runOf } from "../test/responses";
import { apiError, server } from "../test/server";

const P02 = "case-P02";
const started = runOf(replays.P02, { is_replay: false, execution_status: "queued", result_status: null });

function recordStarts(respond: () => Response | Promise<Response>) {
  const keys: (string | null)[] = [];
  server.use(
    http.post("*/api/v1/investigations", async ({ request }) => {
      keys.push(request.headers.get("idempotency-key"));
      return respond();
    }),
  );
  return keys;
}

describe("HomePage", () => {
  it("lists the six catalog cases with their inputs", async () => {
    renderApp("/");
    const cards = await screen.findAllByTestId(/^case-/);
    expect(cards.map((c) => c.dataset.testid)).toEqual([
      "case-P01_FILED",
      "case-P01_PRE",
      "case-P02",
      "case-E65",
      "case-N01",
      "case-N01_TRAP",
    ]);
    const e65 = within(screen.getByTestId("case-E65"));
    expect(e65.getByText(/^2026-06-30/)).toBeInTheDocument();
    expect(e65.getByText("net income (loss)")).toBeInTheDocument();
    expect(e65.getByRole("link", { name: "0001141197" })).toHaveAttribute(
      "href",
      "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001141197",
    );
    expect(e65.getByRole("link", { name: "Open replay" })).toHaveAttribute("href", `/runs/${replays.E65.run.id}`);
  });

  it("shows no replay link for a case without a replay", async () => {
    server.use(
      http.get("*/api/v1/demo-cases", async () => {
        const { catalog } = await import("../test/fixtures");
        return HttpResponse.json({ items: catalog.map((c, i) => (i === 0 ? { ...c, replay_run_id: null } : c)) });
      }),
    );
    renderApp("/");
    const first = within(await screen.findByTestId("case-P01_FILED"));
    expect(first.queryByRole("link", { name: "Open replay" })).toBeNull();
    expect(first.getByRole("button", { name: "Run live" })).toBeEnabled();
  });

  it("starts a live run with one Idempotency-Key and opens it", async () => {
    const keys = recordStarts(() => HttpResponse.json(started, { status: 202 }));
    renderApp("/");
    await userEvent.click(within(await screen.findByTestId(P02)).getByRole("button", { name: "Run live" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(`/runs/${started.id}`));
    expect(keys).toHaveLength(1);
    expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/);
  });

  it.each([
    [429, "rate_limited", "too many runs: try again in 40 minutes"],
    [503, "unavailable", "the queue is unavailable"],
    [422, "validation_error", "unknown catalog case"],
  ])("shows the API's message for %i and stays on the page", async (status, code, message) => {
    recordStarts(() => apiError(status, code, message));
    renderApp("/");
    await userEvent.click(within(await screen.findByTestId(P02)).getByRole("button", { name: "Run live" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByTestId("location")).toHaveTextContent(/^\/$/);
  });

  it("sends one request for a double click", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((r) => (release = r));
    const keys = recordStarts(async () => {
      await gate;
      return HttpResponse.json(started, { status: 202 });
    });
    renderApp("/");
    const button = within(await screen.findByTestId(P02)).getByRole("button", { name: "Run live" });
    await userEvent.dblClick(button);
    await userEvent.click(button);
    release();
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(`/runs/${started.id}`));
    expect(keys).toHaveLength(1);
  });

  it("retries a network failure with the same key and opens the run the server returns", async () => {
    let calls = 0;
    const keys = recordStarts(() => {
      calls += 1;
      return calls === 1 ? HttpResponse.error() : HttpResponse.json(started, { status: 200 });
    });
    renderApp("/");
    const card = within(await screen.findByTestId(P02));
    await userEvent.click(card.getByRole("button", { name: "Run live" }));
    await userEvent.click(await card.findByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(`/runs/${started.id}`));
    expect(keys).toHaveLength(2);
    expect(keys[1]).toBe(keys[0]);
  });

  it.each([502, 504])("keeps the key after a %i without the API's error body", async (status) => {
    let calls = 0;
    const keys = recordStarts(() => {
      calls += 1;
      return calls === 1 ? new HttpResponse("Gateway error", { status }) : HttpResponse.json(started, { status: 200 });
    });
    renderApp("/");
    const card = within(await screen.findByTestId(P02));
    await userEvent.click(card.getByRole("button", { name: "Run live" }));
    expect(await card.findByRole("alert")).toHaveTextContent(
      `the server answered ${status}; the run may have started.`,
    );
    await userEvent.click(card.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(`/runs/${started.id}`));
    expect(keys).toHaveLength(2);
    expect(keys[1]).toBe(keys[0]);
  });

  it("sends one request for two clicks handled before a re-render", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((r) => (release = r));
    const keys = recordStarts(async () => {
      await gate;
      return HttpResponse.json(started, { status: 202 });
    });
    renderApp("/");
    const button = within(await screen.findByTestId(P02)).getByRole("button", { name: "Run live" });
    // Two synchronous clicks in one task: React has not re-rendered in between, so `isPending` is still false.
    act(() => {
      button.click();
      button.click();
    });
    release();
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(`/runs/${started.id}`));
    expect(keys).toHaveLength(1);
  });

  it("makes a new key after an answer arrived", async () => {
    let calls = 0;
    const keys = recordStarts(() => {
      calls += 1;
      return calls === 1 ? apiError(503, "unavailable", "the queue is unavailable") : HttpResponse.json(started);
    });
    renderApp("/");
    const card = within(await screen.findByTestId(P02));
    await userEvent.click(card.getByRole("button", { name: "Run live" }));
    await card.findByRole("alert");
    await userEvent.click(card.getByRole("button", { name: "Run live" }));
    await waitFor(() => expect(keys).toHaveLength(2));
    expect(keys[1]).not.toBe(keys[0]);
  });

  it("shows the visitor's runs, and an empty state without any", async () => {
    renderApp("/");
    expect(await screen.findByText("You have not started a live run yet.")).toBeInTheDocument();
  });

  it("lists the visitor's runs with their status and cost", async () => {
    const done = runOf(replays.E65, { is_replay: false });
    const failed = runOf(replays.P02, { is_replay: false, execution_status: "failed", result_status: null });
    server.use(http.get("*/api/v1/investigations", () => HttpResponse.json({ items: [done, failed] })));
    renderApp("/");
    expect(await screen.findByText("Correction confirmed")).toBeInTheDocument();
    expect(screen.getByText("Run failed (technical)")).toBeInTheDocument();
    expect(screen.getByText("$0.015117")).toBeInTheDocument();
    const e65 = screen.getByRole("link", { name: "Net income (loss) for 2023, after an Item 4.02 notice" });
    expect(e65).toHaveAttribute("href", `/runs/${done.id}`);
    expect(screen.getAllByText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC$/)).toHaveLength(2);
  });
});
