---
name: review-gate
description: Review a RegOps AI diff (working tree, branch or commit range) against the project invariants - Decimal money, SecClient-only HTTP, pure compare, dimensions None vs {}, two-source numbers, deterministic decision, LLM explains only, as-of cutoff, golden-data leakage - plus tests. Runs the validation commands and reports findings by severity. Triggers on "review", "review gate", "check my diff", "is this safe to merge".
---

# Review Gate

Project-specific review. It complements Claude Code's built-in `/code-review` (generic bugs); this one checks the
rules a generic reviewer does not know.

## Workflow

1. **Scope.** Default target: `git diff HEAD` plus untracked files. Otherwise the branch or range the user gives.
   List changed files and classify each: pipeline stage (E1–E5, decide), models, evaluate, eval tooling, tests, docs,
   harness.
2. **Context.** Read `AGENTS.md`, `.ai/lessons.md`, and the active spec in `.ai/specs/` if one covers the change.
3. **Gate commands** (run; report real results):
   ```bash
   uv run pytest -q
   ls fixtures/raw/index.json >/dev/null 2>&1 && echo fixtures-present || echo fixtures-missing
   ```
   Report pass/fail/skip counts. Any failure is a Critical finding, whoever caused it.
4. **Mechanical scans** on the changed lines (`git diff -U0`), each hit is a lead to inspect, not an automatic finding:
   ```bash
   git diff -U0 HEAD -- backend/app eval* | grep -nE '^\+.*(float\(|numeric_value|requests\.|httpx\.|urllib|sec\.gov|golden|expected\.json)'
   git diff -U0 HEAD -- backend/app/pipeline/compare_facts.py | grep -nE '^\+.*(open\(|Path\(|SecClient|llm|import os)'
   ```
5. **Checklist.** Apply `references/review-checklist.md` to every changed hunk.
6. **Tests.** Changed behaviour needs a test, and a relaxation needs a negative test showing where it stops. Missing
   tests are High.
7. **Spec drift.** If a spec covers the change, flag behaviour that the spec does not describe (Medium) or that
   contradicts it (High).

## Severity

- **Critical:** can produce a wrong answer (false confirmation, wrong delta, false "no correction"), leaks golden or
  post-`as_of` data, bypasses `SecClient`, or tests fail.
- **High:** invariant weakened without a test, missing tests for new behaviour, spec contradiction, LLM can influence
  status or numbers.
- **Medium:** unclear limitations text, missing spec update, budget cost not stated.
- **Low:** naming, comments, nits.

## Output

```markdown
# Review: <scope>

## Gate
| Check | Result |
|---|---|
| pytest | N passed, M skipped, K failed |
| fixtures/raw | present / missing |

## Findings
### Critical
- `file:line` — problem — fix
### High
### Medium
### Low

Verdict: PASS | FAIL (any Critical or High = FAIL)
```

Do not claim PASS without the gate results in the report.
