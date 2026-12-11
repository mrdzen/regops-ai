// Browser tests against the built app (`vite preview`) with the API mocked: page.route answers every JSON route from
// the recorded fixtures, and the events route comes from e2e/sse-stub.mjs through the preview server's proxy, because
// page.route does not let the browser resume an EventSource with Last-Event-ID (SPEC-006 Phase 4.1).
import { defineConfig, devices } from "@playwright/test";

const STUB = "http://127.0.0.1:4175";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1, // the stub keeps per-test state
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? "list" : "line",
  use: { baseURL: "http://127.0.0.1:4173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: "node e2e/sse-stub.mjs", url: `${STUB}/__seen`, reuseExistingServer: !process.env.CI },
    {
      command: "pnpm exec vite preview --host 127.0.0.1 --port 4173 --strictPort",
      url: "http://127.0.0.1:4173",
      env: { E2E_SSE_STUB: STUB },
      reuseExistingServer: !process.env.CI,
    },
  ],
});
