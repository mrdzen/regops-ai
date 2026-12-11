import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { Report } from "../api/types";
import { FakeEventSource } from "../test/eventsource";
import { replays } from "../test/fixtures";
import { renderApp } from "../test/render";
import { reportOf, runOf, type ReplayDoc } from "../test/responses";
import { apiError, server } from "../test/server";

beforeEach(() => FakeEventSource.reset());

async function openReport(doc: ReplayDoc, report?: Report) {
  if (report) {
    server.use(http.get(`*/api/v1/investigations/${doc.run.id}/report`, () => HttpResponse.json(report)));
  }
  renderApp(`/runs/${doc.run.id}`);
  return within(await screen.findByTestId("report"));
}

describe("ReportPanel", () => {
  it("shows E65's values, delta, SEC links, quoted cause, claims and evidence from the report strings", async () => {
    const r = await openReport(replays.E65);
    expect(r.getByTestId("fact-original")).toHaveTextContent("264,000 USD");
    expect(r.getByTestId("fact-revised")).toHaveTextContent("1,699,000 USD");
    expect(r.getByTestId("delta")).toHaveTextContent("1,435,000 USD");
    for (const acc of ["0001654954-24-003240", "0001654954-25-012381"]) {
      const link = within(r.getByTestId("values")).getByRole("link", { name: acc });
      expect(link.getAttribute("href")).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/1141197\//);
    }
    const cause = within(r.getByTestId("cause"));
    expect(cause.getByRole("heading", { name: "Cause" })).toBeInTheDocument();
    expect(cause.getAllByText("Quoted from the filing (wording found, support not checked)").length).toBeGreaterThan(0);
    expect(cause.getAllByTestId("claim")).toHaveLength(3);
    expect(r.getAllByTestId("evidence")).toHaveLength(5);
    for (const e of r.getAllByTestId("evidence")) {
      expect(within(e).getByRole("link", { name: "open on SEC" }).getAttribute("href")).toMatch(
        /^https:\/\/www\.sec\.gov\//,
      );
    }
  });

  it("puts E65's answer in the header: both values, the difference and the revising filing", async () => {
    await openReport(replays.E65);
    const answer = within(screen.getByTestId("answer"));
    expect(answer.getByText("264,000 USD")).toBeInTheDocument();
    expect(answer.getByText("1,699,000 USD")).toBeInTheDocument();
    expect(answer.getByText("1,435,000 USD")).toBeInTheDocument();
    expect(screen.getByTestId("answer")).toHaveTextContent("revised in 10-K/A filed 2025-10-31");
    expect(answer.getByRole("link", { name: "0001654954-25-012381" }).getAttribute("href")).toMatch(
      /^https:\/\/www\.sec\.gov\//,
    );
  });

  it("shows P01_PRE's stop reason, a missing revised value and its claim as a note, not a cause", async () => {
    const r = await openReport(replays.P01_PRE);
    expect(r.getByTestId("stop-reason")).toHaveTextContent("model_stopped");
    expect(r.getByTestId("fact-revised")).toHaveTextContent("No filing visible as of the cutoff gives this value.");
    expect(within(r.getByTestId("fact-revised")).queryByText("Form")).toBeNull();
    expect(r.getByTestId("delta")).toHaveTextContent("not available");
    expect(r.getByText("No pair of values")).toBeInTheDocument();
    expect(screen.getByTestId("answer")).toHaveTextContent("1,666,000 USD→revised not available");
    const cause = within(r.getByTestId("cause"));
    expect(cause.getByRole("heading", { name: "What the agent found" })).toBeInTheDocument();
    expect(cause.queryByRole("heading", { name: "Cause" })).toBeNull();
    expect(cause.getAllByTestId("claim")).toHaveLength(1);
    expect(cause.getByText(/not the cause of a confirmed correction/)).toBeInTheDocument();
  });

  it("shows N01_TRAP's comparison reason with no delta, and N01's zero delta as 0", async () => {
    const trap = await openReport(replays.N01_TRAP);
    expect(trap.getByTestId("delta")).toHaveTextContent("not available");
    expect(trap.getByText(/period differs/)).toBeInTheDocument();
    FakeEventSource.reset();
    cleanup();
    const n01 = await openReport(replays.N01);
    expect(n01.getByTestId("delta")).toHaveTextContent(/^0 USD$/);
  });

  it("labels the P02 claim whose quote was not found as cited, not verified", async () => {
    const r = await openReport(replays.P02);
    const claims = within(r.getByTestId("cause")).getAllByTestId("claim");
    const rejected = claims.find((c) => c.textContent?.includes("not_found"));
    expect(rejected).toBeDefined();
    expect(rejected).toHaveTextContent("Cited, not verified");
    expect(rejected).toHaveTextContent("cited_unverified");
    expect(rejected).not.toHaveTextContent("Quoted from the filing");
  });

  it("labels a resumed run's duration as the last attempt's", async () => {
    const r = await openReport(replays.N01, { ...reportOf(replays.N01), resumed: true });
    expect(r.getByText("Last attempt duration")).toBeInTheDocument();
    expect(r.getByTestId("duration")).toHaveTextContent("0.487 s");
  });

  it("shows a removed claim with its reason", async () => {
    const base = reportOf(replays.E65);
    const report: Report = {
      ...base,
      cause: {
        ...base.cause,
        removed_claims: [
          {
            statement: "A claim citing nothing real.",
            evidence_ids: ["ev-x"],
            quote: null,
            removed_because: "invalid citations ['ev-x']",
          },
        ],
      },
    };
    const r = await openReport(replays.E65, report);
    const removed = within(r.getByTestId("removed-claims"));
    expect(removed.getByText("A claim citing nothing real.")).toBeInTheDocument();
    expect(removed.getByText("removed: invalid citations ['ev-x']")).toBeInTheDocument();
  });

  it("shows filing text with HTML in it as text, and a non-SEC URL without a link", async () => {
    const base = reportOf(replays.N01_TRAP);
    const evil = '<img src=x onerror="alert(1)"><b>bold</b>';
    const report: Report = {
      ...base,
      evidence: [
        {
          evidence_id: "ev-html",
          accession: "0000320193-25-000079",
          url: "https://evil.example/phish",
          filed: "2025-10-31",
          section: "note",
          locator: "doc.htm#block=1;char=0",
          text: evil,
          sha256: "a".repeat(64),
        },
      ],
    };
    const r = await openReport(replays.N01_TRAP, report);
    const ev = r.getByTestId("evidence");
    expect(ev).toHaveTextContent(evil);
    expect(ev.querySelector("img")).toBeNull();
    expect(ev.querySelector("b")).toBeNull();
    expect(within(ev).queryByRole("link")).toBeNull();
  });

  it("offers the report as received for download", async () => {
    const r = await openReport(replays.E65);
    const href = r.getByRole("link", { name: "Download JSON" }).getAttribute("href") ?? "";
    const json = decodeURIComponent(href.replace(/^data:application\/json;charset=utf-8,/, ""));
    expect(JSON.parse(json)).toEqual(reportOf(replays.E65));
  });

  it("retries a report that is not ready yet (409)", async () => {
    let calls = 0;
    server.use(
      http.get(`*/api/v1/investigations/${replays.N01.run.id}/report`, () => {
        calls += 1;
        return calls === 1
          ? apiError(409, "conflict", "the run is not finished")
          : HttpResponse.json(reportOf(replays.N01));
      }),
    );
    renderApp(`/runs/${replays.N01.run.id}`);
    expect(await screen.findByTestId("report", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it("shows 'Report unavailable' and no result for a server error, and retries on request", async () => {
    let fail = true;
    server.use(
      http.get(`*/api/v1/investigations/${replays.N01.run.id}/report`, () =>
        fail ? apiError(500, "internal_error", "internal server error") : HttpResponse.json(reportOf(replays.N01)),
      ),
    );
    renderApp(`/runs/${replays.N01.run.id}`);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Report unavailable.");
    expect(screen.queryByTestId("report")).toBeNull();
    fail = false;
    within(alert).getByRole("button", { name: "Retry" }).click();
    await waitFor(() => expect(screen.getByTestId("report")).toBeInTheDocument());
  });
});

describe("RunPage header", () => {
  it("shows the live badge for a visitor's run", async () => {
    const run = runOf(replays.N01, { is_replay: false });
    server.use(http.get(`*/api/v1/investigations/${run.id}`, () => HttpResponse.json(run)));
    renderApp(`/runs/${run.id}`);
    expect(await screen.findByText("Live")).toBeInTheDocument();
    expect(screen.queryByTestId("replay-badge")).toBeNull();
  });
});
