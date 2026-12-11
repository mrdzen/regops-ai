/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const repo = path.resolve(import.meta.dirname, "..");

// The API runs on 127.0.0.1:8000 (`uv run regops serve`; API_URL overrides it). In development Vite proxies /api and
// /health to it, so the browser sees one origin: the visitor cookie works and the API needs no CORS (SPEC-006 Q7).
const api = process.env.API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "src"),
      // Test fixtures only: the recorded replays, the catalog and the published eval4 summary (public inputs and
      // scores). ESLint forbids importing golden answers or eval results/logs through it.
      "@fixtures": repo,
    },
  },
  server: {
    proxy: {
      "/api": { target: api, changeOrigin: false },
      "/health": { target: api, changeOrigin: false },
    },
  },
  // The Playwright tests serve the events route from a stub (e2e/sse-stub.mjs); see playwright.config.ts.
  preview: process.env.E2E_SSE_STUB ? { proxy: { "/api": { target: process.env.E2E_SSE_STUB } } } : {},
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
