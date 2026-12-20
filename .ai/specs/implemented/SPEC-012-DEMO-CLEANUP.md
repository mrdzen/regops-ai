# SPEC-012: Demo Cleanup

Status: Done
Date: 2026-12-20

Product spec: `.ai/specs/PRODUCT.md` §3 (data layer), §9

## TLDR

RegOps AI is a public demo: strategy A (`regops investigate`) and strategy C (the agent behind the API and UI). Three
paths left over from the spike are run by nothing in the demo and are removed: the strategy-A LLM explanation step
(E5, `--llm`), the own XBRL parser as a selectable backend (`XBRL_BACKEND=own`) with the `XBRL_FULL` linkbase fetch,
and the committed SEC fetch logs that grow on every run. No decision rule, status or number changes.

## Decisions

- Keep the frozen eval records (`spikes/`, `golden/`, `benchmarks/eval4/`), closed specs, skills, the
  `regops evaluate --results` mode with `results/cases/` and its aggregates, and `backend/scripts/eval3_erratum.py`
  (ERRATUM-001 cites it) — user (2026-12-20).
- Remove E5: the agent replaced it; eval4 strategy A ran without it — user (2026-12-20).
- Remove the own parser as a backend and supersede that clause of ADR-001 with ADR-003; edit the one PRODUCT.md
  line that names the fallback — user (2026-12-20). `RawFact` and `registrant_name` (lxml) stay.
- Move the default SEC fetch log and manifest from the tracked `results/` to the gitignored `var/fetch/` and stop
  tracking the two files — user (2026-12-20).

## Approach

1. **E5.** Delete `backend/app/pipeline/llm.py`, `LLMReport`/`Claim` in `models.py`, the `--llm`, `--no-llm`,
   `--stub-llm` and `--withhold-evidence` options and the `withhold` parameter of `baseline` and `retrieve`.
   `invalid_citations` (used by the agent's final gate) moves to `retrieve_evidence.py`, next to the evidence
   registry. `evaluate_results` drops its `llm_runs` section. `results/llm_runs.jsonl` is deleted.
2. **EdgarTools only.** `extract_facts` calls `xbrl_edgartools.parse_instance` directly; `xbrl_instance.py` keeps
   `RawFact` and `registrant_name`. `Settings.xbrl_backend` and `Settings.xbrl_full` are removed and only the
   instance (`_htm.xml`) is fetched, which was already the default. ADR-003 records the decision.
3. **Fetch logs.** `SecClient`'s default `results_dir` becomes `var/fetch/`. `evaluate_results` reads the manifest
   there and leaves `results/acquisition.json` unchanged when none exists.
4. **Docs.** `AGENTS.md`, `docs/DEVELOPMENT.md`, `.env.example`, the two skill files that name `--llm`, and the
   lesson about replay noise in `results/`.

## Eval Predictions

No behaviour change for any case: no E-number may move. Offline replay of `cases.json` gives the same statuses as
the committed `results/cases/*.offline.json`; `regops evaluate --score benchmarks/eval4` leaves `benchmarks/`
unchanged.

## Risks

- EdgarTools regression with no in-repo fallback: restore the parser from git history (ADR-003 review trigger).
- Old fixtures hold linkbase files fetched under `XBRL_FULL=1`; they are simply no longer read.

## Phases

| Phase | Scope | Status | Date |
|---|---|---|---|
| 1 | Remove E5 | Done | 2026-12-20 |
| 2 | EdgarTools only, ADR-003 | Done | 2026-12-20 |
| 3 | Fetch logs out of `results/` | Done | 2026-12-20 |
| 4 | Docs in sync | Done | 2026-12-20 |

## Changelog

- 2026-12-20: spec written and implemented.
