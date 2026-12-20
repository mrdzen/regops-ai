# Benchmarks

Every evaluation set of RegOps AI lives here (SPEC-013). Each set was unseen once, when it was first run on frozen
code; after that it is a seen set, useful only as a regression check. Unseen accuracy comes only from a fresh eval
(`.ai/skills/fresh-eval/SKILL.md`).

| Set | Date | Cases | Protocol | Result when unseen | Findings |
|---|---|---|---|---|---|
| `dev/` | spike | 7 | hand-picked development cases (P01, P01_FILED, N01_TRAP, ...) | never unseen: the pipeline was built on them | `docs/spikes/SPIKE-001-FINDINGS.md` |
| `eval1/` | 2026-12-09 | 12 | seeded Item 4.02 pool and controls; golden drafted by the author | 8 of 12 correct, **2 wrong** | `eval1/EVAL_FINDINGS.md` |
| `eval2/` | 2026-12-09 | 25 | frozen code (`freeze.json`), blind annotator golden | 13 of 25 correct, 1 wrong | `eval2/EVAL2_FINDINGS.md` |
| `eval3/` | 2026-12-09 | 25 | as eval2, plus the NCI guard | 18 of 25 correct, 0 wrong (counts: `docs/errata/ERRATUM-001-EVAL3-COUNTS.md`) | `eval3/EVAL3_FINDINGS.md` |
| `eval4/` | 2026-12-11 | 38 | A/B/C strategies, 3 runs of B and C (SPEC-004) | 0 wrong in every run; A 20 of 38, C 21 of 38 | `eval4/RESULTS.md`, `eval4/EVAL4_FINDINGS.md` |

`tools/doc_tool.py` is the read-only document tool the blind annotators use to draft golden answers.

## Layout of one eval set

- `cases_eval*.json`: public inputs only (company, concept, period, `as_of`).
- `golden.json`, `golden_parts/`: golden answers, read only by `backend/app/pipeline/evaluate.py`.
- `freeze.json`: code hashes checked before the run; `selection.json`, `controls.json`, `candidate_pool.json`: how the
  cases were picked (the pool in `eval1/` feeds every later set; the latest `selection.json` lists the reserve).
- `GOLDEN_BRIEF.md`: the annotators' instructions.
- `results/`, `score.json` or `score/`, `*_FINDINGS.md`: system output, its score, and the analysis.

`dev/` keeps the older shape: `cases.json`, `golden/expected.json`, and `results/` (per-case outputs in `results/cases/`
and the aggregates written by `regops evaluate --results benchmarks/dev/results/`).

## Paths quoted in frozen records

`eval1/` to `eval4/`, `docs/spikes/SPIKE-001-FINDINGS.md`, Done specs, ADRs and errata are frozen and still quote the
paths from before SPEC-013 and the move of the spike findings:

| Quoted | Now |
|---|---|
| `cases.json`, `golden/expected.json`, `results/` | `benchmarks/dev/cases.json`, `benchmarks/dev/golden/expected.json`, `benchmarks/dev/results/` |
| `spikes/001-sec-edgar/eval/` (or `eval/` inside the spike records) | `benchmarks/eval1/` |
| `spikes/001-sec-edgar/eval2/`, `eval3/` | `benchmarks/eval2/`, `benchmarks/eval3/` |
| `spikes/001-sec-edgar/eval2/doc_tool.py` | `benchmarks/tools/doc_tool.py` |
| `spikes/001-sec-edgar/FINDINGS.md` | `docs/spikes/SPIKE-001-FINDINGS.md` |
