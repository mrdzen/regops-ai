# Lessons

Rules learned from corrections. Read at session start. After a user corrects you, append one entry here.

Format (English; keep each entry short, technical, about the repo or the workflow; no personal notes):

```markdown
## <Problem and rule in one line>

**Context**: what happened.
**Rule**: what to do from now on (imperative).
**Applies to**: files, modules or workflows.
```

---

## Report skipped fixture-backed tests as skipped, not as passing

**Context**: Without `fixtures/raw/`, `test_offline_replay.py` and `test_edgartools_backend.py` skip instead of failing,
so `pytest -q` can look green while the replay path was never exercised.
**Rule**: When reporting test results, state the skip count and whether `fixtures/raw/` was present.
**Applies to**: every Validation Commands run, `review-gate`, `check-and-commit`.

## Score a changed pipeline only on unseen cases

**Context**: eval, eval2 and eval3 were each run once on frozen code. Re-running them after fixes inflates the score
because the fixes were designed from those very failures.
**Rule**: Old eval sets are regression checks only; quote them as "post-fix, seen", never as unseen accuracy. Unseen
accuracy comes only from a fresh eval run with `fresh-eval`.
**Applies to**: `eval*/`, `FINDINGS.md`, any accuracy claim.

## Restore `results/fetch_log.jsonl` after running tests

**Context**: `uv run pytest -q` (offline replay tests) appends cache-hit entries to the tracked `results/fetch_log.jsonl`
(~138 lines per run), so every test run dirties the tree.
**Rule**: After test runs, `git checkout -- results/fetch_log.jsonl` unless the change is a deliberate live pass; never
commit test-run noise in it.
**Applies to**: `check-and-commit`, `implement-spec`, `review-gate`.

## Do not enforce the English-only rule with a test

**Context**: `test_no_russian_text_in_repo` scanned the whole repo for Cyrillic; the product owner removed it as
redundant noise when CI was added.
**Rule**: The English-only rule lives in `AGENTS.md` (Always 13) as an instruction only; do not add tests or CI checks for it.
**Applies to**: `tests/test_harness.py`, `.github/workflows/`.
