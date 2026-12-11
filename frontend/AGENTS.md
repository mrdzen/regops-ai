# Frontend (SPEC-006) — Agent Guidelines

The UI over the SPEC-005 API: the case catalog, a run's trace and report, and the eval4 results. React 19, TypeScript
(strict), Vite, Tailwind CSS 4, shadcn/ui, React Router, React Flow, TanStack Query, openapi-fetch. The root
`AGENTS.md` applies here too; spec: `.ai/specs/implementation/SPEC-006-UI.md`.

## Always

1. **MUST show what the API returns and derive nothing**: no status, number, delta, percentage or cause label is
   computed in the browser — a derived value is an answer the system never gave. Look labels up in `src/lib/labels.ts`.
2. **MUST format money from the decimal string with `src/lib/money.ts`** — never through `Number`, `parseFloat` or
   arithmetic, which rounds values above 2^53. A missing value is "not available", never 0.
3. **MUST render filing and model text as plain text** (excerpts, quotes, claims, summaries, tool arguments) — it is
   untrusted. ESLint refuses `dangerouslySetInnerHTML` and `innerHTML`.
4. **MUST link only to `https://www.sec.gov/`**, through `SecLink` or `src/lib/sec.ts`; any other URL is shown as text.
5. **MUST keep a technical failure apart from a finding**: a result badge comes only from `result_status`; `failed`
   shows "Run failed (technical)" and requests no report.
6. **MUST take API types from the generated `src/api/schema.d.ts`** (aliases in `src/api/types.ts`). After an API
   change run `uv run regops openapi` (from `backend/`) and then `pnpm gen:api`, and commit both files.
7. **MUST test with the mocked API only**: Vitest + MSW in `src/**/*.test.tsx`, Playwright with `page.route` in
   `e2e/`. Fixtures are the recorded replays, the catalog and `benchmarks/eval4/summary.json`, read through
   `src/test/responses.ts`; no test needs the backend, SEC or a model.
8. **MUST write every UI text, comment and doc in English.**

## Ask First

- Ask before adding a dependency beyond those named in SPEC-006 (Q4 and Phase 2.1).
- Ask before a live run from the UI (`regops worker` running): it calls SEC and a paid model.

## Never

- Never import `golden*.json` or anything under an eval's `results/` or `logs/` (ESLint `no-restricted-imports`).
- Never add a state library, a chart library, i18n or a dark theme without a spec.
- Never call the API by absolute URL; the app uses relative paths on its own origin (Vite proxy in development).

## Validation Commands

Run from `frontend/` (Node 24, pnpm from `packageManager`):

```bash
pnpm install --frozen-lockfile
pnpm gen:api && git diff --exit-code -- src/api/schema.d.ts   # generated types match openapi.json
pnpm lint                                                       # ESLint + Prettier
pnpm typecheck
pnpm test                                                       # Vitest + MSW
pnpm build                                                      # static files in dist/
pnpm e2e                                                        # Playwright (Chromium), mocked API
```

## Layout

| Path | When to use |
|---|---|
| `src/api/` | Typed client, TanStack Query hooks, `useRunEvents` (SSE through the `EventSourceContext` seam) |
| `src/lib/` | Labels, money formatting, SEC links, `graphState` (pure; the graph component only draws it) |
| `src/components/`, `src/pages/` | UI; `components/ui/` holds copied shadcn/ui components |
| `src/test/` | MSW server, fixture adapters, fake EventSource, `renderApp` |
| `e2e/` | Playwright tests |

Development: `uv run regops serve` (from `backend/`) and `pnpm dev`; Vite proxies `/api` and `/health` to
`127.0.0.1:8000`.
