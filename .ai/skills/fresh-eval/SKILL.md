---
name: fresh-eval
description: Run a fresh unseen RegOps AI evaluation with the frozen protocol - freeze code hashes, select cases by rule from the seeded pool, have blind annotator agents write golden answers through spikes/001-sec-edgar/eval2/doc_tool.py, run the system without viewing output, score, and get a human spot-check. Use only for a spec-approved evaluation (next: SPEC-004 A/B/C) on frozen code. Triggers on "fresh eval", "unseen eval", "eval4", "blind eval".
---

# Fresh Eval

Measure unseen accuracy once, honestly. The protocol is what makes the number quotable; a skipped step makes it a
"seen" number. Reference runs: `spikes/001-sec-edgar/eval2/`, `spikes/001-sec-edgar/eval3/` (`EVAL3_FINDINGS.md`, `GOLDEN_BRIEF.md`, `freeze.json`).

Work in a new directory `evalN/` (next free N) at the location the calling spec sets (SPEC-004: under `benchmarks/`). Write `evalN/EVALN_FINDINGS.md` in English as you go: each step below records what
was done and when.

## Gate (ask the user before starting)

- The spec that calls for the evaluation (next: SPEC-004) is `Ready` or `In progress`, the code under test is frozen
  (tagged), and `uv run pytest -q` is green. Otherwise stop.
- Confirm: case count (default 20 positives + 5 controls), `as_of` (default: same as eval3, 2026-06-30), SEC budget for
  the run, and who does the human spot-check.
- Write a spec for the run (`spec-writing`) if the user wants a different protocol from eval3; never change the
  protocol silently.

## Steps

1. **Freeze before selecting.** Write `evalN/freeze.json` = `{"frozen_at", "note", "files": {path: sha256}}` for every
   `src/*.py` (same shape as `spikes/001-sec-edgar/eval3/freeze.json`). From here until scoring, no change to `src/`. Re-check hashes right
   before the system run; a mismatch voids the run.
2. **Select by rule.**
   - Positives: next items of `spikes/001-sec-edgar/eval/candidate_pool.json` after the last index used (eval3 used 33–57); skip only
     companies already used in any eval, and log every skip with its rule. Period rule and `as_of` as in eval2/eval3
     (latest period the 4.02 notice names, year-to-date for quarters).
   - Controls: seeded sample as in `spikes/001-sec-edgar/eval3/controls.json` (new seed = date as `YYYYMMDD`), same pick rule, log every
     rejection.
   - Write `evalN/cases_evalN.json` (public inputs only, same shape as `spikes/001-sec-edgar/eval3/cases_eval3.json`, `selection` block per
     case) and `evalN/selection.json`. Freeze the case list before any system run.
3. **Blind golden.** Copy `spikes/001-sec-edgar/eval3/GOLDEN_BRIEF.md` to `evalN/`, update paths and the forbidden list (add `evalN/results/`,
   `evalN/run_live.log`, all earlier eval dirs). Split cases into 3 groups and launch 3 annotator agents in parallel, each
   with the brief and only its case list. They read SEC only via `uv run python eval2/doc_tool.py ... --case <ID>`
   (it enforces `AS_OF`; if the run's `as_of` differs from 2026-06-30, ask before changing the tool). Merge
   `golden_parts/*.json` into `evalN/golden.json`.
4. **Run the system blind.** Re-verify the freeze hashes, then:
   ```bash
   uv run python -m src.investigate --all --cases-file evalN/cases_evalN.json --out evalN/results \
     --mode live --no-llm > evalN/run_live.log 2>&1; echo "exit=$?"; ls evalN/results/cases | wc -l
   ```
   Look only at the exit code and file count. Do not open results or the log before scoring.
5. **Score.** Compare each case's system status and delta with golden and write `evalN/score.json` in the eval3 shape
   (`note`, `summary`, `cases[id] = {expected, system, golden_delta, system_delta, conf, outcome, reason, limits}`).
   Outcomes:
   - `correct`: status matches; for `confirmed_correction` the delta matches (tolerance ±$1 only for documented
     rounding differences, as in eval3).
   - `safe_miss`: the system abstained (`insufficient_evidence`, `not_comparable`, `candidate_discrepancy`) where golden
     has an answer.
   - `wrong`: false confirmation, wrong delta, or false `no_correction_found`.
6. **Human spot-check.** List the riskiest cases (every `wrong`, every confirmation on a former SPAC or renamed CIK,
   every low-confidence golden) and ask the user to check them against the filings. Record the result in findings.
7. **Report.** Findings: protocol, result table (correct / safe miss / wrong with case IDs), results by golden class,
   causes of misses, comparison with the spec's Eval Predictions, SEC request count. Headline = this eval only.

## Never

- Never edit `src/` between freeze and scoring, even for an obvious bug; record it as a finding instead.
- Never view system output or the run log before the score is written.
- Never let annotators see system output, earlier golden files or other annotators' parts.
- Never drop or re-select a case after the system run.
- Never re-run old eval sets and call the result unseen.
