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

## Replay with `--results-dir` outside `results/`, or restore the run logs

**Context**: A `regops investigate` run, live or offline and whatever `--out` is, appends to `fetch_log.jsonl` and
rewrites `fetch_manifest.json` in `--results-dir` (default `results/`, both files tracked). Tests pass their own
`results_dir` and never touch them (`test_offline_replay_leaves_tracked_results_untouched`).
**Rule**: For a replay that is not a deliberate live pass, pass `--results-dir` to a scratch directory together with
`--out`. If a run wrote to `results/` anyway, `git checkout -- results/fetch_log.jsonl results/fetch_manifest.json`;
never commit replay noise in them. In tests, always pass `results_dir=tmp_path`.
**Applies to**: `check-and-commit`, `implement-spec`, `review-gate`, any offline replay.

## Do not enforce the English-only rule with a test

**Context**: `test_no_russian_text_in_repo` scanned the whole repo for Cyrillic; the product owner removed it as
redundant noise when CI was added.
**Rule**: The English-only rule lives in `AGENTS.md` (Always 13) as an instruction only; do not add tests or CI checks for it.
**Applies to**: `backend/tests/test_harness.py`, `.github/workflows/`.

## Treat PRODUCT.md as a proposal to challenge, not as ground truth

**Context**: While drafting SPEC-001, options were derived from PRODUCT.md taken literally (e.g. "migrate to
`backend/`, keep the spike frozen") without checking whether its assumptions hold; the product owner corrected this.
**Rule**: When a spec or decision leans on PRODUCT.md, verify its assumptions against the repo and the findings, point
out contradictions or weak requirements, and propose alternatives (including "drop it" or "do it later"). Changing
PRODUCT.md itself still needs product-owner approval.
**Applies to**: `spec-writing`, `pre-implement-spec`, every SPEC-NNN.

## Name a spec branch by what it will hold, and do not rename a branch with an open PR

**Context**: The SPEC-002 branch started as `docs/spec-002-...` for the spec alone, then carried every implementation
phase; the user asked to rename it. Renaming the branch on GitHub closed its open PR (#13) instead of retargeting it,
so a replacement PR (#14) had to be opened.
**Rule**: A spec that will be implemented on the same branch gets a `feat/` (or `fix/`, `refactor/`) branch from the
start, not `docs/`. If a rename is still needed, expect the open PR to close: open a replacement PR with the same
body and link the two.
**Applies to**: `implement-spec`, `check-and-commit`, branch naming for every SPEC-NNN.
