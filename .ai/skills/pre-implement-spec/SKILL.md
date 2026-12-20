---
name: pre-implement-spec
description: Audit a RegOps AI spec before any code is written. Checks completeness, invariant safety, eval-leakage risk, SEC budget cost and test plan, then produces a readiness report (Ready / Blocked) with fixes. Triggers on "analyze spec", "pre-implement", "spec readiness", "is this spec ready", "gap analysis".
---

# Pre-Implement Spec

Catch problems in the spec while they are cheap. Do not write code here.

## Workflow

1. **Load.** Read the spec fully, `.ai/specs/PRODUCT.md`, `AGENTS.md`, `.ai/specs/AGENTS.md`, `.ai/lessons.md`,
   `.ai/skills/review-gate/references/review-checklist.md`, and every `backend/app/` file the spec names. Use an Explore
   subagent only if the spec touches more than four modules.
2. **Completeness.** Status line, TLDR, Decisions, Approach with one rejected alternative, Invariants Touched, Eval
   Predictions, Phases with tests per step, Risks, Done Criteria, Changelog. No Open Questions left.
3. **Invariant audit.** For each phase, walk the review checklist sections 1–6 and note any step that could break one:
   float arithmetic, HTTP outside `SecClient`, I/O in `compare_facts.py`, `None` vs `{}` confusion, single-source
   numbers, LLM influence on status, as-of off-by-one.
4. **Leakage audit.** Confirm the plan never reads `benchmarks/dev/golden/` or eval `golden*.json` outside `backend/app/pipeline/evaluate.py`, never
   tunes on a pending eval's outputs, and never uses filings after `as_of`.
5. **Prediction audit.** Every behaviour change has Eval Predictions with at least one "must not move" case. A
   relaxation without a negative test is a High finding.
6. **Cost audit.** Extra SEC requests per case are estimated and fit 60 per case / 200 per run; extra LLM calls are
   justified.
7. **Product fit.** The spec does not contradict `PRODUCT.md` (scope, MVP commitments, status contract); a
   contradiction is High unless the spec says the product owner approved it.
8. **Code reality check.** Every function, file and field the spec names exists (or is marked new). Stale names are
   High.

## Output

```markdown
# Readiness: <spec file>

Verdict: Ready | Blocked

## Findings
### Critical   (wrong answer or leakage possible)
### High       (missing tests/predictions, stale references, invariant at risk)
### Medium
### Low

## Fixes to apply to the spec
1. ...
```

Offer to apply the fixes to the spec. Do not change `Status` to `Ready` yourself unless the user agrees.
