# Eval5 Findings

Fresh unseen evaluation of `main` after SPEC-014 (SPEC-015, `.ai/specs/implementation/SPEC-015-EVAL5.md`), with the
protocol of `.ai/skills/fresh-eval/SKILL.md`. Each step below is recorded when it is done.

## Log

### 2026-12-20: freeze (Phase 1)
- Tag `eval5-freeze` on `ca03fb7` (merge of PR #30, SPEC-014), pushed to GitHub. `pre_rule` for `a-pre014`:
  `f8282cb`, `main` before the SPEC-014 merge.
- `freeze.json`: sha256 of the 62 files `backend/app/**/*.py` and `backend/uv.lock`, each checked equal to the blob
  at the tag; the agent model `gpt-5.4-mini-2026-03-17`, prompt `agent-v4`, graph `spec-003-v1`, limits as on `main`
  (6 cycles, 20 tool calls, 60,000 tokens, 120 s, $0.20 per run, 1,500 output tokens per call), `--batch-usd 3` per C
  run, $5 hand cap; SEC budgets 3,000 total, 60 per case, 2 requests/s; the cumulative SEC counter at the freeze is
  1,668; `as_of` 2026-06-30.
- `uv run pytest -q` on the frozen code: 462 passed, 0 skipped (`fixtures/raw/` present). The hash re-check command of
  the spec prints `freeze ok`.
