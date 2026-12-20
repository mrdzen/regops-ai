# SPEC-013: Benchmarks Layout

Status: Ready
Date: 2026-12-20

Product spec: `.ai/specs/PRODUCT.md` §9

## TLDR

Every evaluation set moves under one folder, `benchmarks/`. The 7 development cases leave the repository root
(`cases.json`, `golden/`, `results/` become `benchmarks/dev/`), the three spike evals leave the frozen spike
(`spikes/001-sec-edgar/eval`, `eval2`, `eval3` become `benchmarks/eval1`, `eval2`, `eval3`), and the golden drafting
tool becomes `benchmarks/tools/doc_tool.py`. `benchmarks/eval4/` stays where it is. Files are moved with `git mv`; no
file content of a frozen record changes. No decision rule, status or number changes.

## Decisions

- One folder for every eval set, `benchmarks/` — user (2026-12-20).
- Moving the frozen spike evals and `golden/` is allowed (Ask First in `AGENTS.md`); their contents stay unchanged —
  user (2026-12-20).
- `benchmarks/eval4/` does not move: the Benchmarks page links to its GitHub path, and `backend/Dockerfile` and
  `Settings.benchmark_summary` read its `summary.json`.
- `spikes/001-sec-edgar/eval` is renamed `eval1` so the series reads eval1 to eval4.
- `doc_tool.py` is a live tool (`fresh-eval` uses it), not an eval record, so it goes to `benchmarks/tools/`.
- Frozen records (`spikes/001-sec-edgar/FINDINGS.md`, every file in `benchmarks/eval1`–`eval4`, Done specs, accepted
  ADRs, `docs/errata/`) keep quoting the old paths. A path map in `AGENTS.md` and `benchmarks/README.md` resolves them,
  as the existing `src/` → `backend/app/` note does.
- The spike's `FINDINGS.md` moves to `docs/spikes/SPIKE-001-FINDINGS.md` (phase 2), so no `spikes/` folder is left
  in the root — user (2026-12-20).
- `fixtures/raw/` is a sha256 cache keyed by URL, not by case file location: unchanged.

## Approach

1. `git mv` the six paths above.
2. Code defaults: `investigate.CASES_FILE` and `OUT`, the golden path in `evaluate.evaluate_results`, the CLI defaults
   of `investigate`, `agent` and `evaluate`, `AgentConfig.out_dir`, `doc_tool.ROOT` (one folder level less),
   `eval3_erratum.SCORE`, the `cases.json` copy in `backend/Dockerfile` and `.dockerignore`.
3. Tests: path constants only.
4. Live docs and harness (`AGENTS.md`, `README.md`, `docs/`, skills, `PRODUCT.md`, `SPEC-007`, `.ai/lessons.md`):
   new paths, plus the path map.
5. `benchmarks/README.md`: one table of the five sets and the path map.

## Invariants touched

- Golden data is still read only by `backend/app/pipeline/evaluate.py` (`test_investigation_never_reads_golden`
  unchanged); the image still carries no golden answers or eval results (`.dockerignore` allowlist adds only
  `benchmarks/dev/cases.json`, `deploy/smoke.sh` checks it).

## Eval Predictions

No behaviour change: no E-number may move. Offline replay of the dev cases reproduces the committed
`benchmarks/dev/results/cases/*.offline.json`; `regops evaluate --score benchmarks/eval4` leaves `benchmarks/eval4/`
unchanged.

## Risks

- A stale path in a live doc or skill sends an agent to a missing file: the final `git grep` for the old paths must
  hit only frozen records.
- The production image's `cases.json` path changes: `deploy/smoke.sh` builds and checks it before merge.

## Phases

1. Spec, moves, code defaults, tests, docs, README (one phase; a pure move). Done when the Validation Commands pass,
   offline replay leaves no diff, the eval4 rescore leaves no diff and `deploy/smoke.sh` passes.
2. Move the last file of the spike, `spikes/001-sec-edgar/FINDINGS.md`, to `docs/spikes/SPIKE-001-FINDINGS.md` with
   `git mv`, contents unchanged; `spikes/` goes away. Live docs, skills, `PRODUCT.md` and the tests take the new
   path; the path maps in `AGENTS.md` and `benchmarks/README.md` gain a row for frozen records. Done when the
   Validation Commands pass and `git grep spikes/001-sec-edgar/FINDINGS` hits only frozen records and the path maps.

## Changelog

- 2026-12-20: Ready (decisions from chat with the user).
- 2026-12-20: phase 1 merged (PR #28).
- 2026-12-20: phase 2 added and implemented: spike findings moved to `docs/spikes/` (user).
