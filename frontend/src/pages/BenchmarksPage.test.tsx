import { screen, within } from "@testing-library/react";
import { http } from "msw";
import { describe, expect, it } from "vitest";
import { summary } from "../test/fixtures";
import { renderApp } from "../test/render";
import { apiError, server } from "../test/server";

function cells(label: string): string[] {
  return within(screen.getByTestId(`run-${label}`))
    .getAllByRole("cell")
    .map((c) => c.textContent ?? "");
}

describe("BenchmarksPage", () => {
  it("shows the published counts of every A, B and C run", async () => {
    renderApp("/benchmarks");
    await screen.findByTestId("run-c-run1");
    for (const [strategy, labels] of Object.entries(summary.strategies)) {
      for (const label of labels) {
        const run = summary.runs[label]!;
        const row = cells(label);
        expect(row.slice(1, 7), `${strategy} ${label}`).toEqual([
          label,
          String(run.n),
          String(run.correct),
          String(run.safe_miss),
          String(run.wrong),
          String(run.exact),
        ]);
      }
    }
    expect(cells("c-run2")[3]).toBe("21");
    expect(cells("a")[3]).toBe("20");
  });

  it("shows strategy A's missing cost and duration as not available, never 0", async () => {
    renderApp("/benchmarks");
    await screen.findByTestId("run-a");
    expect(cells("a")[7]).toBe("not available");
    expect(cells("a")[8]).toBe("not available");
    expect(cells("c-run1")[7]).toBe("$0.72035925");
  });

  it("shows the E65 gain and the caveat", async () => {
    renderApp("/benchmarks");
    await screen.findByTestId("run-c-run1");
    expect(cells("c-run1")[9]).toBe("E65");
    expect(cells("b-run1")[9]).toBe("—");
    expect(screen.getByTestId("criterion")).toHaveTextContent("E65");
    expect(screen.getByTestId("criterion")).toHaveTextContent("One case is not a statistical claim.");
    expect(screen.getByText(/eval4 is now a seen set/)).toBeInTheDocument();
    expect(screen.getByTestId("adr-threshold")).toHaveTextContent("not triggered (15 of 38");
    expect(screen.getByRole("link", { name: "benchmarks/eval4/RESULTS.md" })).toHaveAttribute(
      "href",
      "https://github.com/mrdzen/regops-ai/blob/main/benchmarks/eval4/RESULTS.md",
    );
  });

  it("says there is no published benchmark on a 404", async () => {
    server.use(http.get("*/api/v1/benchmarks", () => apiError(404, "not_found", "no published benchmark")));
    renderApp("/benchmarks");
    expect(await screen.findByText("No published benchmark.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
