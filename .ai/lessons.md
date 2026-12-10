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
**Applies to**: `spikes/001-sec-edgar/eval*/`, `spikes/001-sec-edgar/FINDINGS.md`, any accuracy claim.

## Restore `results/fetch_log.jsonl` and `results/fetch_manifest.json` after a CLI replay

**Context**: Every `src.investigate` CLI run, live or offline and whatever `--out` is, appends to the tracked
`results/fetch_log.jsonl` and rewrites `results/fetch_manifest.json`. Since SPEC-000 the tests pass their own
`results_dir` and no longer touch either file (`test_offline_replay_leaves_tracked_results_untouched`).
**Rule**: After a CLI replay that is not a deliberate live pass, `git checkout -- results/fetch_log.jsonl
results/fetch_manifest.json`; never commit replay noise in them. In tests, always pass `results_dir=tmp_path`.
**Applies to**: `check-and-commit`, `implement-spec`, `review-gate`, any offline replay.

## Do not enforce the English-only rule with a test

**Context**: `test_no_russian_text_in_repo` scanned the whole repo for Cyrillic; the product owner removed it as
redundant noise when CI was added.
**Rule**: The English-only rule lives in `AGENTS.md` (Always 13) as an instruction only; do not add tests or CI checks for it.
**Applies to**: `tests/test_harness.py`, `.github/workflows/`.

## Treat PRODUCT.md as a proposal to challenge, not as ground truth

**Context**: While drafting SPEC-001, options were derived from PRODUCT.md taken literally (e.g. "migrate to
`backend/`, keep the spike frozen") without checking whether its assumptions hold; the product owner corrected this.
**Rule**: When a spec or decision leans on PRODUCT.md, verify its assumptions against the repo and the findings, point
out contradictions or weak requirements, and propose alternatives (including "drop it" or "do it later"). Changing
PRODUCT.md itself still needs product-owner approval.
**Applies to**: `spec-writing`, `pre-implement-spec`, every SPEC-NNN.
