---
name: check-and-commit
description: Verify the RegOps AI working tree (tests, harness checks, secret and fixture hygiene), fix straightforward failures, and commit only when everything passes and the user asked for a commit. Never adds a Co-Authored-By trailer. Triggers on "check and commit", "verify and commit", "commit this".
---

# Check and Commit

Commit only a verified tree, and only when the user asked for a commit in this request.

## Workflow

1. **Scope.** `git status --short` and `git diff --stat`. Do not touch unrelated user changes.
2. **Gates** (in order; report real output):
   ```bash
   uv run pytest -q                     # all green; state skips and whether fixtures/raw/ exists
   uv run ruff check .                  # clean
   uv run ruff format --check .         # clean; run `uv run ruff format .` to fix
   uv run mypy                          # clean
   uv run pytest tests/test_harness.py -q
   git status --short benchmarks/dev/results/               # tests leave results/ untouched; a CLI replay does not (see .ai/lessons.md)
   ```
3. **Hygiene** (each must print nothing):
   ```bash
   git status --short | grep -E '(^|/)\.env($|\.)|fixtures/raw/' | grep -v '.env.example'
   git diff --cached -U0 | grep -E '^\+.*(sk-[A-Za-z0-9]{20,}|OPENAI_API_KEY=.+)'
   ```
4. **Fix** straightforward failures with minimal changes and re-run the failed gate. If a fix would expand scope, stop
   and report the blocker.
5. **Branch.** If on `main`, create a branch first (`git switch -c <type>/<slug>`) unless the user said otherwise.
6. **Commit.** Stage explicit paths (no `git add -A`), review `git diff --cached`, commit non-interactively with an
   English message: subject ≤ 72 chars, body says what and why. **Never add a `Co-Authored-By` trailer** in this repo.
   Do not amend unless asked.
7. **Push** only if the user asked for it.

## Output

- Gates with pass/fail/skip counts.
- What was fixed.
- Branch and commit SHA (and push target, if pushed).

If any gate fails, stop and report the exact blocker instead of committing.
