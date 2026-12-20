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

**Context**: Without `fixtures/raw/`, the replay tests (`test_offline_replay.py` and the tests that import its
`needs_fixtures`) skip instead of failing, so `pytest -q` can look green while the replay path was never exercised.
**Rule**: When reporting test results, state the skip count and whether `fixtures/raw/` was present.
**Applies to**: every Validation Commands run, `review-gate`, `check-and-commit`.

## Score a changed pipeline only on unseen cases

**Context**: eval, eval2 and eval3 were each run once on frozen code. Re-running them after fixes inflates the score
because the fixes were designed from those very failures.
**Rule**: Old eval sets are regression checks only; quote them as "post-fix, seen", never as unseen accuracy. Unseen
accuracy comes only from a fresh eval run with `fresh-eval`.
**Applies to**: `spikes/001-sec-edgar/eval*/`, `spikes/001-sec-edgar/FINDINGS.md`, any accuracy claim.

## Keep run logs out of tracked folders

**Context**: Until SPEC-012, every `regops investigate` run appended to the tracked `results/fetch_log.jsonl` and
rewrote `results/fetch_manifest.json`, so replays left noise in the tree that had to be reverted by hand.
**Rule**: Send SEC fetch logs and other per-run logs to a gitignored folder (default `var/fetch/`); never add a
default that writes a run log under a tracked folder. In tests, always pass `results_dir=tmp_path`.
**Applies to**: `sec_client.py`, the `regops` commands, `check-and-commit`, `implement-spec`, `review-gate`.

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

## Run the suite in a clean checkout after moving or deleting tests

**Context**: SPEC-012 phase 5 moved the `SecClient` manifest tests out of `test_fetch_plumbing.py`. They had created
`fixtures/raw/` in the repository as a side effect, before `test_layout.py` checked that `fixtures` exists. After the
move CI failed, since a clean checkout has no `fixtures/`; locally the test passed because `fixtures/raw/` is present.
**Rule**: After moving, renaming or deleting tests, run `pytest` in a clean `git worktree` without `fixtures/raw/`
(as CI does). Tests must not write into the repository: pass `raw_dir` and `results_dir` under `tmp_path`.
**Applies to**: `backend/tests/`, `check-and-commit`, `review-gate`.
