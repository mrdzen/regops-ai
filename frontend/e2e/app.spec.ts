import { expect, test } from "@playwright/test";
import { mockApi, replays } from "./mock-api";

const STUB = "http://127.0.0.1:4175";

test.beforeEach(async ({ page, request }) => {
  await request.post(`${STUB}/__reset`);
  await mockApi(page);
});

test("the catalog lists the six cases", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId(/^case-/)).toHaveCount(6);
  await expect(page.getByTestId("case-E65").getByRole("link", { name: "Open replay" })).toBeVisible();
});

test("the E65 replay shows its graph path, steps, values and SEC links", async ({ page }) => {
  await page.goto(`/runs/${replays.E65.run.id}`);
  await expect(page.getByTestId("step")).toHaveCount(11);
  await expect(page.getByTestId("connection")).toHaveText("all steps received");
  const graph = page.getByTestId("run-graph");
  await expect(graph.locator(".react-flow__node.rg-visited")).toHaveCount(8);
  await expect(graph.locator(".react-flow__node.rg-last")).toHaveText("Save report");
  await expect(graph.locator(".react-flow__edge.rg-edge-taken")).toHaveCount(8);
  await expect(graph.getByText("cycles: 2")).toBeVisible();
  await expect(page.getByTestId("fact-original")).toContainText("264,000 USD");
  await expect(page.getByTestId("fact-revised")).toContainText("1,699,000 USD");
  await expect(page.getByTestId("delta")).toHaveText("1,435,000 USD");
  const link = page.getByTestId("values").getByRole("link", { name: "0001654954-25-012381" });
  await expect(link).toHaveAttribute("href", /^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/1141197\//);
  await expect(page.getByTestId("replay-badge")).toContainText("Replay · recorded 2026-12-11");
});

test("the N01_TRAP replay shows the deterministic path with no model call", async ({ page }) => {
  await page.goto(`/runs/${replays.N01_TRAP.run.id}`);
  await expect(page.getByTestId("step")).toHaveCount(4);
  await expect(page.getByText(/No model call was made/)).toBeVisible();
  const graph = page.getByTestId("run-graph");
  await expect(graph.locator(".react-flow__node.rg-visited")).toHaveCount(4);
  for (const idle of ["Plan", "Read filings", "Verify", "Write report"]) {
    await expect(graph.locator(".react-flow__node.rg-idle", { hasText: idle })).toHaveCount(1);
  }
  await expect(graph.locator(".react-flow__edge.rg-edge-taken")).toHaveCount(3);
  await expect(page.getByTestId("delta")).toHaveText("not available");
});

test("the benchmarks page shows the eval4 counts", async ({ page }) => {
  await page.goto("/benchmarks");
  const c1 = page.getByTestId("run-c-run1").getByRole("cell");
  await expect(c1.nth(3)).toHaveText("21");
  await expect(c1.nth(5)).toHaveText("0");
  await expect(page.getByTestId("run-a").getByRole("cell").nth(3)).toHaveText("20");
  await expect(page.getByTestId("criterion")).toContainText("One case is not a statistical claim.");
});

test("an unknown run id shows the not-found state", async ({ page }) => {
  await page.goto("/runs/00000000-0000-4000-8000-000000000000");
  await expect(page.getByTestId("not-found")).toBeVisible();
});

test("a dropped event stream resumes after Last-Event-ID", async ({ page, request }) => {
  await request.post(`${STUB}/__control`, { data: { dropAfter: 5 } });
  await page.goto(`/runs/${replays.E65.run.id}`);
  await expect(page.getByTestId("step")).toHaveCount(11);
  await expect(page.getByTestId("connection")).toHaveText("all steps received");
  const seen = (await (await request.get(`${STUB}/__seen`)).json()) as string[];
  expect(seen).toEqual(["", "5"]); // the second request resumed after step 5 and nothing was repeated
});
